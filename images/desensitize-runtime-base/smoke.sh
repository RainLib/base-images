#!/usr/bin/env bash
set -euo pipefail

image="$1"
platform="$2"
docker run --rm --network none --platform "$platform" "$image" sh -euc '
  java -version
  libreoffice --version
  pdf2docx --help >/dev/null
  version="$(cat /usr/local/bin/officecli.version)"
  reported_version="$(officecli --version)"
  printf "%s\n" "$reported_version"
  test "$reported_version" = "officecli ${version#v}"

  work="$(mktemp -d)"
  officecli create "$work/sample.docx"
  officecli add "$work/sample.docx" /body --type paragraph --prop text="OfficeCLI 镜像验证"
  libreoffice --headless --convert-to pdf --outdir "$work" "$work/sample.docx"
  test -s "$work/sample.pdf"
  pdf2docx convert "$work/sample.pdf" "$work/converted.docx"
  test -s "$work/converted.docx"
'
