"""Discover build contexts and produce the GitHub Actions job matrix."""

import argparse
import json
import re
from pathlib import Path

IMAGES = Path(__file__).resolve().parents[1] / "images"
IMAGE_NAME = r"[a-z0-9]+(?:[._-][a-z0-9]+)*"
VERSION = r"[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-[0-9A-Za-z][0-9A-Za-z._-]*)?"
RUNNERS = {
    "linux/amd64": "ubuntu-24.04",
    "linux/arm64": "ubuntu-24.04-arm",
}


def matrix_entry(directory):
    if not re.fullmatch(IMAGE_NAME, directory.name):
        raise ValueError(f"Invalid image name: {directory.name!r}")

    config_file = directory / "image.json"
    config = json.loads(config_file.read_text()) if config_file.exists() else {}
    if not isinstance(config, dict) or config.keys() - {"platform"}:
        raise ValueError(f"{config_file} accepts only the platform field")
    platform = config.get("platform", "linux/amd64")
    if not isinstance(platform, str) or platform not in RUNNERS:
        raise ValueError(f"{config_file} platform must be one of {', '.join(RUNNERS)}")

    return {"image": directory.name, "platform": platform, "runner": RUNNERS[platform]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--image", help="Build a single image directory")
    selection.add_argument("--tag", help="Release tag in the form image/v1.2.3")
    args = parser.parse_args()

    image, version = args.image, ""
    if args.tag is not None:
        release = re.fullmatch(f"({IMAGE_NAME})/v({VERSION})", args.tag)
        if not release or len(release[2]) > 128:
            parser.error("release tag must use the form image/v1.2.3")
        image, version = release.groups()

    directories = [path.parent for path in sorted(IMAGES.glob("*/Dockerfile")) if path.is_file()]
    if image is not None:
        directories = [directory for directory in directories if directory.name == image]
        if not directories:
            parser.error(f"unknown image: {image!r}")
    if not directories:
        parser.error("no images/<name>/Dockerfile found")

    try:
        matrix = {"include": [matrix_entry(directory) for directory in directories]}
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"matrix={json.dumps(matrix, separators=(',', ':'))}")
    print(f"version={version}")


if __name__ == "__main__":
    main()
