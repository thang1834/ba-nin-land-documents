"""Đổi tên bảng rà soát của các phiên đã có sang tên theo thôn (18/11/2026 — người dùng: "đổi tên file rà soát theo phiên đi, ví dụ "rà
soát an đức", "đơn DKDD an đức""; chốt đổi tên file thật).

  data/<tỉnh>/<xã>/dot/<mã phiên>/ra_soat.xlsx  →  "Rà soát <thôn>.xlsx" (phiên ocr_…) / "Đơn ĐKĐĐ <thôn>.xlsx" (phiên ddk_…)

Thôn lấy từ manifest.json ("don_vi") của phiên; phiên không theo thôn (không có don_vi) giữ tên cũ. Bảng phụ ra_soat_moi_<giờ>.xlsx,
sao lưu trong log/ giữ nguyên. Mọi nơi khác đọc bảng chính qua config.review_table (còn ra_soat.xlsx thì dùng nó) nên đổi hay chưa đổi
đều chạy; máy chủ trung tâm giữ tên ra_soat.xlsx (config.table_key).

Bỏ qua phiên: đã có file tên mới, hoặc bảng đang mở trong Excel (có file khóa "~$ra_soat.xlsx") — đóng Excel rồi chạy lại.

  python -X utf8 scripts/doi_ten_bang_ra_soat.py              # mọi địa bàn trong data/: chỉ in việc sẽ làm
  python -X utf8 scripts/doi_ten_bang_ra_soat.py --chay       # đổi tên thật
  python -X utf8 scripts/doi_ten_bang_ra_soat.py --dia-ban bac_ninh/cam_ly --chay

Bản Rust cùng việc (01/12/2026, mặc định tắt): `banin doi-ten-bang-ra-soat` cùng tham số, dòng in, mã thoát; bật bằng
BANIN_LENH_RUST=doi-ten-bang-ra-soat + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) — main() chạy bản Rust, nhường (mã 75: không có
--dia-ban mà data/ không đọc được) thì chạy tiếp bản này.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402


def rename_jobs(batch_dir):
    """[(old_path, new_path | None, skip_reason)] for every session under batch_dir with ra_soat.xlsx."""
    jobs = []
    sessions = sorted(p for p in Path(batch_dir).iterdir() if p.is_dir()) if Path(batch_dir).is_dir() else []
    for session_dir in sessions:
        old_path = session_dir / config.OLD_TABLE_NAME
        if not old_path.is_file():
            continue
        new_name = config.review_table_name(session_dir.name, config.session_unit(session_dir))
        if new_name == config.OLD_TABLE_NAME:
            jobs.append((old_path, None, 'phiên không theo thôn (manifest không có don_vi)'))
        elif (session_dir / new_name).exists():
            jobs.append((old_path, None, f'đã có "{new_name}"'))
        elif (session_dir / f'~${config.OLD_TABLE_NAME}').exists():
            jobs.append((old_path, None, 'bảng đang mở trong Excel — đóng rồi chạy lại'))
        else:
            jobs.append((old_path, session_dir / new_name, ''))
    return jobs


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST has doi-ten-bang-ra-soat: `banin doi-ten-bang-ra-soat` (yields code 75 -> this script)
    rust_exit = lenh_rust.run_command('doi-ten-bang-ra-soat', argv, Path(__file__).resolve().parents[1])
    if rust_exit is not None:
        return rust_exit
    parser = argparse.ArgumentParser(description='Đổi tên ra_soat.xlsx của các phiên sang "Rà soát <thôn>.xlsx" / "Đơn ĐKĐĐ <thôn>.xlsx".')
    parser.add_argument('--dia-ban', dest='locality', metavar='LOCALITY', default='', help='mã địa bàn <tỉnh>/<xã> (mặc định mọi địa bàn trong data/)')
    parser.add_argument('--data-root', default='', help='thư mục data/ (mặc định của dự án)')
    parser.add_argument('--chay', dest='run', action='store_true', help='đổi tên thật (không có: chỉ in việc sẽ làm)')
    args = parser.parse_args(argv)
    data_root = Path(args.data_root) if args.data_root else Path(config.DATA_ROOT) / 'data'
    localities = [args.locality] if args.locality else sorted(
        f'{province.name}/{commune.name}' for province in data_root.iterdir()
        if province.is_dir() and not province.name.startswith('_')
        for commune in province.iterdir() if (commune / 'dot').is_dir())
    renamed = kept = 0
    for locality in localities:
        for old_path, new_path, skip_reason in rename_jobs(data_root / locality / 'dot'):
            label = f'{locality}/{old_path.parent.name}'
            if new_path is None:
                kept += 1
                print(f'  – {label}: giữ {old_path.name} ({skip_reason})')
                continue
            if args.run:
                old_path.rename(new_path)
            renamed += 1
            print(f'  {"✓" if args.run else "→"} {label}: {old_path.name} → {new_path.name}')
    print(f'{"Đã đổi" if args.run else "Sẽ đổi"} {renamed} bảng, giữ {kept}.'
          + ('' if args.run or not renamed else ' Thêm --chay để đổi thật.'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
