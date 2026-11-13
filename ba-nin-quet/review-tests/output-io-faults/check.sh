#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
temp=$(mktemp -d "${TMPDIR:-/tmp}/CodexZipRead-XXXXXXXX")
trap 'rm -rf "$temp"' EXIT
dd if=/dev/zero of="$temp/nguon.pdf" bs=1048576 count=3 2>/dev/null
xcrun clang -dynamiclib "$here/fault.c" -o "$temp/fault.dylib"
swift build -c release --package-path "$here" --scratch-path "$temp/build"
bin=$(swift build -c release --package-path "$here" --scratch-path "$temp/build" --show-bin-path)
unset SMARTDOC_ZIP_TEST_INPUT SMARTDOC_TEST_PDF_DIR
DYLD_INSERT_LIBRARIES="$temp/fault.dylib" "$bin/ZIPReadFault" "$temp" control
SMARTDOC_ZIP_TEST_INPUT="$temp/nguon.pdf" DYLD_INSERT_LIBRARIES="$temp/fault.dylib" \
    "$bin/ZIPReadFault" "$temp" fault
mkdir "$temp/pdf-control" "$temp/pdf-short"
"$bin/PDFWriteFault" "$temp" pdf-control
SMARTDOC_TEST_PDF_DIR="$temp/pdf-short" DYLD_INSERT_LIBRARIES="$temp/fault.dylib" \
    "$bin/PDFWriteFault" "$temp" pdf-short 2>"$temp/partial.log"
grep -q 'Injected positive short write' "$temp/partial.log"
