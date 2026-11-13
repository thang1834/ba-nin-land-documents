#!/usr/bin/env bash
# Cross-build the offline PNG reader. Requires CMake, Ninja and MinGW-w64.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
work="$repo/build/windows-ocr"
prefix="$work/prefix"
payload="$work/ocr"
mkdir -p "$work/cache" "$work/src" "$prefix" "$payload/tessdata"

fetch() {
  local file="$1" url="$2" sha="$3"
  if [[ ! -f "$file" ]]; then
    curl --fail --silent --show-error --location --retry 2 "$url" -o "$file.part"
    mv "$file.part" "$file"
  fi
  printf '%s  %s\n' "$sha" "$file" | shasum -a 256 -c
}

source_package() {
  local name="$1" project="$2" tag="$3" sha="$4"
  local archive="$work/cache/$name-$tag.tgz"
  fetch "$archive" "https://codeload.github.com/$project/tar.gz/refs/tags/$tag" "$sha"
  mkdir -p "$work/src/$name-$tag"
  tar -xzf "$archive" --strip-components 1 -C "$work/src/$name-$tag"
}
source_package zlib madler/zlib v1.4 4331355048e286908260fdbeaa0b8cf75ceaf2907c75855a093a6487c7032aaa
source_package libpng pnggroup/libpng v1.6.59 2540302a1844ad2b2b501977abecfa850f265f97b78f065a712ab4074a89f5b5
source_package leptonica DanBloomberg/leptonica 1.87.0 fa2b40c5caea96d1bb93a97486262aed8731b69ce25a84a6bf5d25323e33f631
source_package tesseract tesseract-ocr/tesseract 5.5.4 a8dbf8b8c8ee427ff6ad1d99116502feaf59440af1adb893caf60a6576826cf4
for language in eng vie; do
  if [[ "$language" == eng ]]; then
    sha=7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2
  else
    sha=79df64caf7bcfb2a27df5042ecb6121e196eada34da774956995747636d5bfa1
  fi
  fetch "$work/cache/$language.traineddata" "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/$language.traineddata" "$sha"
  cp "$work/cache/$language.traineddata" "$payload/tessdata/"
done

# No optional host libraries should be linked into the Windows executable.
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
unset PKG_CONFIG_PATH
compile() {
  local name="$1"
  shift
  cmake -S "$work/src/$name" -B "$work/obj/$name" -G Ninja \
    -DCMAKE_SYSTEM_NAME=Windows -DCMAKE_SYSTEM_PROCESSOR=x86_64 \
    -DCMAKE_C_COMPILER=x86_64-w64-mingw32-gcc -DCMAKE_CXX_COMPILER=x86_64-w64-mingw32-g++ \
    -DCMAKE_RC_COMPILER=x86_64-w64-mingw32-windres -DCMAKE_INSTALL_PREFIX="$prefix" \
    -DCMAKE_FIND_ROOT_PATH="$prefix" -DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER \
    -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY \
    -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_SHARED_LIBS=OFF -DCMAKE_EXE_LINKER_FLAGS="-static -static-libgcc -static-libstdc++" "$@"
  cmake --build "$work/obj/$name" --parallel 6
  cmake --install "$work/obj/$name"
}
compile zlib-v1.4 -DZLIB_BUILD_SHARED=OFF -DZLIB_BUILD_TESTING=OFF
ln -sf libzs.a "$prefix/lib/libz.a"
compile libpng-v1.6.59 -DPNG_SHARED=OFF -DPNG_TESTS=OFF -DPNG_TOOLS=OFF
compile leptonica-1.87.0 -DSW_BUILD=OFF -DBUILD_PROG=OFF -DSTRICT_CONF=ON \
  -DENABLE_GIF=OFF -DENABLE_JPEG=OFF -DENABLE_TIFF=OFF -DENABLE_WEBP=OFF -DENABLE_OPENJPEG=OFF
compile tesseract-5.5.4 -DBUILD_TRAINING_TOOLS=OFF -DBUILD_TESTS=OFF -DGRAPHICS_DISABLED=ON \
  -DDISABLE_TIFF=ON -DDISABLE_ARCHIVE=ON -DDISABLE_CURL=ON -DLEPT_TIFF_RESULT=1 -DINSTALL_CONFIGS=OFF
cp "$prefix/bin/tesseract.exe" "$payload/"
x86_64-w64-mingw32-strip "$payload/tesseract.exe"
extra_dlls="$(x86_64-w64-mingw32-objdump -p "$payload/tesseract.exe" |
  awk '/DLL Name:/ {print tolower($NF)}' | grep -Ev '^(kernel32\.dll|api-ms-win-crt-.*\.dll)$' || true)"
if [[ -n "$extra_dlls" ]]; then
  printf 'The OCR executable requires additional Windows libraries:\n%s\n' "$extra_dlls" >&2
  exit 1
fi
{
  echo "Tesseract 5.5.4 and tessdata_fast 4.1.0 (eng, vie)"
  cat "$work/src/tesseract-5.5.4/LICENSE"
  echo "Leptonica 1.87.0"
  cat "$work/src/leptonica-1.87.0/leptonica-license.txt"
  echo "libpng 1.6.59"
  cat "$work/src/libpng-v1.6.59/LICENSE"
  echo "zlib 1.4"
  cat "$work/src/zlib-v1.4/LICENSE"
} > "$payload/Licenses.txt"
