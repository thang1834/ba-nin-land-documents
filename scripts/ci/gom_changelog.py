#!/usr/bin/env python3
"""Gom các mảnh changelog.d/*.md vào mục Unreleased của CHANGELOG.md.

Mỗi PR thêm một mảnh `changelog.d/<issue>-<tên>.md` thay vì sửa trực tiếp
CHANGELOG.md + dòng số test README (điểm chạm chung gây xung đột hàng loạt
khi gộp tuần tự, Walter chốt 28/12/2026). Lúc chốt đợt/deploy chạy script
này một lần: mảnh vào đầu `Unreleased`, mảnh bị xoá, `--so-test N` cập nhật
dòng số test của README.md. `--kiem-tra` chỉ liệt kê, không sửa file.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEN_MANH = re.compile(r'^\d+-[a-z0-9][a-z0-9-]*\.md$')
# PR thêm/bỏ test khai trong mảnh đúng mẫu này, không sửa README (điểm chạm chung);
# test khoá cộng các khai báo chưa gom vào số README để so collect-only.
KHAI_SO_TEST = re.compile(r'README\s+([+-]\d+)\s+test\b')


def cac_manh(thu_muc: Path) -> list[Path]:
    return sorted(p for p in thu_muc.glob('*.md') if p.name != 'README.md')


def kiem_manh(p: Path) -> str:
    if not TEN_MANH.match(p.name):
        raise ValueError(f'{p.name}: tên mảnh phải là <số-issue>-<tên-không-dấu>.md')
    noi_dung = p.read_text(encoding='utf-8').strip()
    if not noi_dung.startswith('- '):
        raise ValueError(f'{p.name}: nội dung phải bắt đầu bằng "- "')
    return noi_dung


def tong_thay_doi_so_test(root: Path) -> int:
    """Tổng số test thay đổi khai trong các mảnh chưa gom (`README +N test` / `README -N test`)."""
    tong = 0
    for p in cac_manh(root / 'changelog.d'):
        tong += sum(int(x) for x in KHAI_SO_TEST.findall(kiem_manh(p)))
    return tong


def gom(root: Path, so_test: int | None = None) -> list[str]:
    manh = cac_manh(root / 'changelog.d')
    muc = [kiem_manh(p) for p in manh]
    # Validate + tính nội dung mới của cả CHANGELOG lẫn README trước khi
    # ghi/xoá bất cứ file nào: README thiếu dòng số test thì mảnh phải còn
    # nguyên và CHANGELOG chưa đổi, không mất mảnh giữa chừng (Codex P2 #1689).
    changelog_moi: tuple[Path, str] | None = None
    if muc:
        changelog = root / 'CHANGELOG.md'
        text = changelog.read_text(encoding='utf-8')
        dau = '## [Unreleased]\n'
        if dau not in text:
            raise ValueError('CHANGELOG.md không có mục ## [Unreleased]')
        changelog_moi = (changelog,
                         text.replace(dau, dau + '\n' + '\n'.join(muc) + '\n', 1))
    readme_moi: tuple[Path, str] | None = None
    if so_test is not None:
        readme = root / 'README.md'
        text, n = re.subn(r'^\d[\d .]* test, chỉ dữ liệu giả',
                          f'{so_test} test, chỉ dữ liệu giả',
                          readme.read_text(encoding='utf-8'), count=1, flags=re.M)
        if n != 1:
            raise ValueError('README.md không còn dòng "<N> test, chỉ dữ liệu giả"')
        readme_moi = (readme, text)
    if changelog_moi is not None:
        changelog_moi[0].write_text(changelog_moi[1], encoding='utf-8')
    if readme_moi is not None:
        readme_moi[0].write_text(readme_moi[1], encoding='utf-8')
    for p in manh:
        p.unlink()
    return [p.name for p in manh]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--so-test', type=int, help='số test pytest --collect-only thật, ghi vào README.md')
    ap.add_argument('--kiem-tra', action='store_true', help='chỉ liệt kê mảnh sẽ gom, không sửa file')
    args = ap.parse_args()
    if args.kiem_tra:
        for p in cac_manh(ROOT / 'changelog.d'):
            kiem_manh(p)
            print(p.name)
        return 0
    da_gom = gom(ROOT, args.so_test)
    print(f'Đã gom {len(da_gom)} mảnh: {", ".join(da_gom) or "(không có)"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
