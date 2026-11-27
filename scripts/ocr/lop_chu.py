"""Trợ thủ của `banin buoc-4` (rust/crates/banin/src/buoc_4/trang.rs): in JSON danh sách lớp chữ từng trang của một PDF — đúng
extract.text_layer (pypdf extract_text), phần bản Rust chưa làm trùng. Chỉ được gọi khi pdfium thấy PDF có chữ.

  python -X utf8 scripts/ocr/lop_chu.py <file.pdf>
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocr import extract  # noqa: E402


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps(extract.text_layer(argv[0]), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
