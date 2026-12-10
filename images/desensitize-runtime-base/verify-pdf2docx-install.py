"""Verify the installed fork and native-image conversion before publishing a runtime."""
import hashlib
import importlib.metadata
import io
import json
import random
import sys
import tempfile
from pathlib import Path
import zipfile
from xml.etree import ElementTree

import fitz
from PIL import Image
import pdf2docx
from pdf2docx import Converter


def verify_mrc_images(jpeg, padded_overscan=False):
    with tempfile.TemporaryDirectory(prefix='pdf2docx-mrc-check-') as folder:
        pdf = Path(folder) / 'mrc.pdf'
        docx = pdf.with_suffix('.docx')
        with fitz.open() as document:
            page = document.new_page(width=400, height=300)
            page.insert_image(page.rect, stream=jpeg)
            if padded_overscan:
                name = page.get_images(full=True)[0][7]
                document.update_stream(page.get_contents()[0],
                                       f'q 400.2 0 0 300.68 0 0 cm /{name} Do Q'.encode())
            mask = document.get_new_xref()
            document.update_object(mask, '<< /Type /XObject /Subtype /Image /Width 1280 '
                                   '/Height 960 /ImageMask true /BitsPerComponent 1 >>')
            document.update_stream(mask, b'\x55' * (160 * 960))
            resources = int(document.xref_get_key(page.xref, 'Resources')[1].split()[0])
            document.xref_set_key(resources, 'XObject/Stencil', f'{mask} 0 R')
            stream = document.get_new_xref()
            document.update_object(stream, '<< >>')
            padding = b'\x00' * 745 if padded_overscan else b''
            color = b'0.945 0.588 0.667 rg' if padded_overscan else b'0.22 g'
            document.update_stream(stream, b'q ' + color + b' 400 0 0 300 0 0 cm /Stencil Do Q' + padding)
            contents = page.get_contents() + [stream]
            document.xref_set_key(page.xref, 'Contents', '[' + ' '.join(f'{x} 0 R' for x in contents) + ']')
            document.fullcopy_page(0)
            document.save(pdf)
        converter = Converter(str(pdf))
        try:
            converter.convert(str(docx), image_format='preserve', image_max_dpi=0)
        finally:
            converter.close()
        with zipfile.ZipFile(docx) as archive:
            images = [archive.read(n) for n in archive.namelist() if n.startswith('word/media/')]
            if len(images) != 4 or images.count(jpeg) != 2:
                raise RuntimeError('MRC JPEG bytes or independently replaceable page layers changed')
            for data in images:
                if data != jpeg:
                    with Image.open(io.BytesIO(data)) as image:
                        if image.format != 'PNG' or image.mode != 'P' or image.size != (1280, 960) or image.info.get('transparency') != 0:
                            raise RuntimeError('MRC stencil pixels or lossless transparency changed')
                        if padded_overscan and image.getpalette()[:6] != [241, 150, 170] * 2:
                            raise RuntimeError('Colored MRC stencil has hidden RGB scaling fringes')
            ns = {'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'}
            root = ElementTree.fromstring(archive.read('word/document.xml'))
            metadata = [json.loads(p.get('descr').removeprefix('pdf2docx:mrc-v1:'))
                        for p in root.findall('.//wp:docPr', ns)]
            if [(m['group'], m['order'], m['layers']) for m in metadata] != [(1, 0, 2), (1, 1, 2), (2, 0, 2), (2, 1, 2)]:
                raise RuntimeError('MRC recognition/masking metadata missing or unordered')
            if docx.stat().st_size > 2 * len(jpeg) + 150000:
                raise RuntimeError('MRC conversion unexpectedly expanded the native layers')
        return {'mrc_image_check': 'passed', 'media_count': 4, 'pages': 2,
                'docx_size': docx.stat().st_size}


def verify_bilevel_images():
    """Reject runtimes that expand PDF one-bit samples to gray/RGB PNGs."""
    binary = Image.frombytes('1', (1024, 768), random.Random(23).randbytes(128 * 768))
    expected_hashes = set()
    expanded_bytes = 0
    with tempfile.TemporaryDirectory(prefix='pdf2docx-bilevel-check-') as folder:
        pdf = Path(folder) / 'bilevel.pdf'
        docx = pdf.with_suffix('.docx')
        with fitz.open() as document:
            for indexed in (False, True):
                page = document.new_page(width=400, height=400)
                xref = document.get_new_xref()
                color = '[/Indexed /DeviceRGB 1 <102030102031>]' if indexed else '/DeviceGray'
                document.update_object(xref, '<< /Type /XObject /Subtype /Image /Width 1024'
                                       f' /Height 768 /ColorSpace {color} /BitsPerComponent 1 >>')
                document.update_stream(xref, binary.tobytes())
                page.insert_image(fitz.Rect(50, 50, 350, 300), xref=xref, rotate=90)
                expanded = document.extract_image(xref)['image']
                expanded_bytes += len(expanded)
                with Image.open(io.BytesIO(expanded)) as image:
                    expected_hashes.add(hashlib.sha256(image.convert('RGB').tobytes()).hexdigest())
            document.save(pdf)
        converter = Converter(str(pdf))
        try:
            converter.convert(str(docx), image_format='preserve', image_max_dpi=0,
                              image_png_compress_level=9, ignore_page_error=False)
        finally:
            converter.close()
        actual_hashes = set()
        with zipfile.ZipFile(docx) as archive:
            images = [archive.read(n) for n in archive.namelist() if n.startswith('word/media/')]
        if len(images) != 2 or sum(map(len, images)) >= expanded_bytes:
            raise RuntimeError('One-bit PDF scans were not compacted losslessly')
        for data in images:
            with Image.open(io.BytesIO(data)) as image:
                if image.format != 'PNG' or data[24] != 1 or image.size != binary.size:
                    raise RuntimeError('One-bit scan format, depth or native dimensions changed')
                actual_hashes.add(hashlib.sha256(image.convert('RGB').tobytes()).hexdigest())
        if actual_hashes != expected_hashes:
            raise RuntimeError('One-bit scan pixel values changed during conversion')
        return {'bilevel_image_check': 'passed', 'media_count': 2, 'pages': 2,
                'expanded_bytes': expanded_bytes, 'media_bytes': sum(map(len, images)),
                'docx_size': docx.stat().st_size}


def verify_soft_masks(jpeg):
    """Keep opaque masks from expanding JPEGs, without dropping real alpha."""
    for opacity in (255, 254):
        with tempfile.TemporaryDirectory(prefix='pdf2docx-soft-mask-check-') as folder:
            pdf = Path(folder) / 'masked.pdf'
            docx = pdf.with_suffix('.docx')
            with fitz.open() as document:
                page = document.new_page(width=400, height=400)
                xref = page.insert_image(fitz.Rect(50, 50, 350, 300), stream=jpeg)
                mask = document.get_new_xref()
                document.update_object(mask, '<< /Type /XObject /Subtype /Image /Width 640'
                                       ' /Height 480 /ColorSpace /DeviceGray /BitsPerComponent 8 >>')
                samples = b'\xff' * (640 * 480 - 1) + bytes([opacity])
                document.update_stream(mask, samples, compress=True)
                document.xref_set_key(xref, 'SMask', f'{mask} 0 R')
                document.save(pdf)
            converter = Converter(str(pdf))
            try:
                converter.convert(str(docx), image_format='preserve', image_max_dpi=0,
                                  ignore_page_error=False)
            finally:
                converter.close()
            with zipfile.ZipFile(docx) as archive:
                images = [archive.read(n) for n in archive.namelist() if n.startswith('word/media/')]
            if len(images) != 1:
                raise RuntimeError('Soft-mask conversion changed the image count')
            if opacity == 255:
                if images[0] != jpeg:
                    raise RuntimeError('Fully opaque soft mask expanded the original JPEG')
            else:
                with Image.open(io.BytesIO(images[0])) as image:
                    if (image.format != 'PNG' or image.mode != 'RGBA' or image.size != (640, 480)
                            or image.getextrema()[3] != (254, 255)):
                        raise RuntimeError('Real soft-mask transparency was lost')
    return {'opaque_soft_mask_check': 'passed', 'cases': 2,
            'native_jpeg_retained': True, 'real_transparency_retained': True}


def verify(repo, ref, metadata_file='/etc/pdf2docx-source.json'):
    metadata_path = Path(metadata_file)
    source = json.loads(metadata_path.read_text())
    if source.get('repo') != repo:
        raise RuntimeError('Installed pdf2docx repository does not match the build input')
    if source.get('local') or source.get('dirty'):
        raise RuntimeError('Runtime pdf2docx must be installed from the pinned cloud source')
    if source.get('ref') != ref:
        raise RuntimeError('Installed pdf2docx revision does not match the build input')
    direct_url = importlib.metadata.distribution('pdf2docx').read_text('direct_url.json')
    expected_url = f'https://github.com/{repo}/archive/{ref}.tar.gz'
    if not direct_url or json.loads(direct_url).get('url') != expected_url:
        raise RuntimeError('Installed pdf2docx package did not come from the pinned fork URL')

    jpeg = io.BytesIO()
    pixels = random.Random(42).randbytes(640 * 480 * 3)
    Image.frombytes('RGB', (640, 480), pixels).save(jpeg, 'JPEG', quality=80)
    png = io.BytesIO()
    Image.new('RGB', (320, 240), (128, 64, 32)).save(png, 'PNG')
    originals = [jpeg.getvalue(), png.getvalue()]
    expected_hashes = set()

    with tempfile.TemporaryDirectory(prefix='pdf2docx-runtime-check-') as folder:
        pdf = Path(folder) / 'native-images.pdf'
        docx = pdf.with_suffix('.docx')
        with fitz.open() as document:
            for data, rotation in ((originals[0], 0), (originals[0], 90), (originals[1], 0)):
                page = document.new_page(width=400, height=400)
                xref = page.insert_image(fitz.Rect(50, 50, 350, 300),
                                         stream=data, rotate=rotation)
                extracted = document.extract_image(xref)['image']
                if data == originals[0] and extracted != data:
                    raise RuntimeError('PDF fixture did not retain the native JPEG stream')
                expected_hashes.add(hashlib.sha256(extracted).hexdigest())
            document.save(pdf)
        converter = Converter(str(pdf))
        try:
            converter.convert(str(docx), image_format='preserve', image_jpeg_quality=100,
                              image_max_dpi=0, clip_image_res_ratio=1.0)
        finally:
            converter.close()
        with zipfile.ZipFile(docx) as archive:
            images = [archive.read(name) for name in archive.namelist()
                      if name.startswith('word/media/') and not name.endswith('/')]
        actual_hashes = {hashlib.sha256(data).hexdigest() for data in images}
        if actual_hashes != expected_hashes:
            raise RuntimeError('Native JPEG/PNG bytes changed during PDF to DOCX conversion')
        for data in images:
            with Image.open(io.BytesIO(data)) as image:
                expected = (640, 480) if image.format == 'JPEG' else (320, 240)
                if image.size != expected:
                    raise RuntimeError('Native image pixel dimensions changed during conversion')
        result = {'native_image_check': 'passed', 'pdf_size': pdf.stat().st_size,
                  'docx_size': docx.stat().st_size, 'media_count': len(images)}

    package = Path(pdf2docx.__file__).parent
    source['installed_files_sha256'] = {
        name: hashlib.sha256((package / name).read_bytes()).hexdigest()
        for name in ('image/ImageSettings.py', 'image/ImagesExtractor.py',
                     'image/MrcLayers.py', 'image/Image.py', 'image/ImageBlock.py',
                     'layout/Sections.py', 'converter.py', 'common/docx.py')
    }
    source['native_image_check'] = result
    source['mrc_image_check'] = verify_mrc_images(originals[0])
    source['mrc_padding_overscan_check'] = verify_mrc_images(originals[0], padded_overscan=True)
    source['bilevel_image_check'] = verify_bilevel_images()
    source['opaque_soft_mask_check'] = verify_soft_masks(originals[0])
    metadata_path.write_text(json.dumps(source, sort_keys=True))
    print(json.dumps({'source': source, 'verification': result}, sort_keys=True))


if __name__ == '__main__':
    verify(*sys.argv[1:4])
