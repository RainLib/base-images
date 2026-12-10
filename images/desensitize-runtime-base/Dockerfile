# syntax=docker/dockerfile:1.7
# Ubuntu 24.04 provides the glibc used by the OfficeCLI Linux release.
FROM eclipse-temurin:21-jre-noble

ARG OFFICECLI_REPO=RainLib/Foldly
ARG OFFICECLI_VERSION=v0.1.36
ARG PDF2DOCX_REPO=RainLib/pdf2docx
ARG PDF2DOCX_REF=cf274d9a56c75249920ec8e81ba2e615a1766459
ARG TARGETARCH

RUN rm -f /etc/apt/apt.conf.d/docker-clean \
    && echo 'Binary::apt::APT::Keep-Downloaded-Packages "true";' \
        > /etc/apt/apt.conf.d/keep-cache

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        fontconfig \
        fonts-liberation \
        fonts-noto-cjk \
        libgl1 \
        libglib2.0-0 \
        locales \
        libreoffice \
        libreoffice-writer \
        libreoffice-calc \
        libreoffice-impress \
        python3 \
        python3-venv \
    && locale-gen en_US.UTF-8 \
    && locale-gen zh_CN.UTF-8 \
    && libreoffice --version \
    && ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo 'Asia/Shanghai' > /etc/timezone

COPY verify-pdf2docx-install.py /usr/local/libexec/verify-pdf2docx-install.py
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    python3 -m venv /opt/pdf2docx-venv \
    && /opt/pdf2docx-venv/bin/python -m pip install --upgrade pip \
    && /opt/pdf2docx-venv/bin/pip install "https://github.com/${PDF2DOCX_REPO}/archive/${PDF2DOCX_REF}.tar.gz" \
    && /opt/pdf2docx-venv/bin/python -c 'import json,sys; json.dump({"repo":sys.argv[1],"ref":sys.argv[2],"local":False},open("/etc/pdf2docx-source.json","w"))' "${PDF2DOCX_REPO}" "${PDF2DOCX_REF}" \
    && ln -s /opt/pdf2docx-venv/bin/pdf2docx /usr/local/bin/pdf2docx \
    && pdf2docx --help >/dev/null \
    && /opt/pdf2docx-venv/bin/python /usr/local/libexec/verify-pdf2docx-install.py "${PDF2DOCX_REPO}" "${PDF2DOCX_REF}"

RUN case "$TARGETARCH" in \
         amd64) binary=officecli-linux-x64 ;; \
         arm64) binary=officecli-linux-arm64 ;; \
         *) echo "Unsupported OfficeCLI architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac \
    && base_url="https://github.com/${OFFICECLI_REPO}/releases/download/${OFFICECLI_VERSION}" \
    && cd /tmp \
    && curl -fsSL --retry 3 --connect-timeout 20 --max-time 600 "$base_url/$binary" -o "$binary" \
    && curl -fsSL --retry 3 --connect-timeout 20 --max-time 600 "$base_url/SHA256SUMS" -o officecli.sha256 \
    && awk -v binary="$binary" '$2 == binary' officecli.sha256 > officecli-target.sha256 \
    && sha256sum --strict -c officecli-target.sha256 \
    && install -m 755 "$binary" /usr/local/bin/officecli \
    && reported_version="$(officecli --version)" \
    && printf '%s\n' "$reported_version" \
    && [ "${reported_version##* }" = "${OFFICECLI_VERSION#v}" ] \
    && printf '%s\n' "$OFFICECLI_VERSION" > /usr/local/bin/officecli.version \
    && rm -f "$binary" officecli.sha256 officecli-target.sha256

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    LANGUAGE=en_US:en \
    HOME=/tmp \
    OFFICECLI_CONVERT_ENGINE=libreoffice \
    OFFICECLI_PDF_CONVERT_ENGINE=pdf2docx \
    PDF2DOCX_IMAGE_FORMAT=preserve \
    PDF2DOCX_IMAGE_JPEG_QUALITY=100 \
    PDF2DOCX_IMAGE_MAX_DPI=0 \
    PDF2DOCX_IMAGE_PNG_COMPRESS_LEVEL=9 \
    PDF2DOCX_CLIP_IMAGE_RES_RATIO=1.0 \
    OFFICECLI_PDF2DOCX_BIN=/usr/local/bin/pdf2docx \
    OFFICECLI_REPO=${OFFICECLI_REPO}
