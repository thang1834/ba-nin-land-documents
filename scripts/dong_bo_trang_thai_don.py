"""Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2) — CLI máy quản trị.

Lõi dùng chung với máy chủ ở trung_tam/dong_bo_tdp.py (nút "Đẩy lên Drive" trên bản đồ); file này chỉ
giữ giao diện dòng lệnh: mặc định dry-run, --ghi-that ghi bản sao .xlsx tại máy (không ghi Drive).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # gốc repo
from trung_tam.dong_bo_tdp import *  # noqa: E402,F401,F403
from trung_tam.dong_bo_tdp import FILE_TDP_MAC_DINH, chuan, doc_json_may_chu, doc_nhat_ky, doc_sheet_tdp, ghi_that, lap_ke_hoach  # noqa: E402


def in_bao_cao(bc, gioi_han=200):
    print(f'DRY-RUN đồng bộ trạng thái đơn CSDL → sheet TDP: sẽ ghi {len(bc["se_ghi"])} ô, '
          f'giống nhau {bc["giong_nhau"]} ô, bỏ qua {len(bc["bo_qua"])} mục. Chưa ghi gì vào sheet/Drive.')
    for x in bc['se_ghi'][:gioi_han]:
        dau = f' [XUNG ĐỘT {x["xung_dot"]}: DB thắng]' if x.get('xung_dot') else ''
        print(f'  GHI {x["tdp"]} {x["ma"]} {x["sheet"]}!{x["dia_chi"]} {x["cot"]}: {x["tren_sheet"]!r} → {x["phia_csdl"]!r}{dau}')
    for x in bc['bo_qua'][:gioi_han]:
        noi = f' {x["sheet"]}!{x["dia_chi"]} {x["cot"]}' if 'dia_chi' in x else ''
        print(f'  BỎ QUA [{x["loai"]}] {x["tdp"] or "(không rõ TDP)"} {x["ma"]}{noi}: {x["ly_do"]}')
    thua = len(bc['se_ghi']) + len(bc['bo_qua']) - 2 * gioi_han
    if thua > 0:
        print('  … còn mục chưa in (xem --bao-cao để lấy đủ).')


def main(argv=None):
    p = argparse.ArgumentParser(description='Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2), DB thắng khi xung đột. '
                                            'Mặc định dry-run; --ghi-that mới ghi bản sao tại máy, không ghi Drive.')
    p.add_argument('--nhat-ky', help='nhật ký quy chủ máy quản trị sau day_len (ban_do/nhat_ky_quy_chu.xlsx)')
    p.add_argument('--json-may-chu', help='bản xuất quy_chu_sua dạng JSON (thay --nhat-ky)')
    p.add_argument('--tep', action='append', default=[], metavar='TDP=DUONG_DAN',
                   help='bản sao .xlsx sheet TDP tại máy, lặp lại cho từng TDP (vd --tep "Mỏ Thổ=...xlsx")')
    p.add_argument('--moc', help='file mốc JSON của lần đồng bộ trước ({"o": {"TDP|mã|Cột": "giá trị"}})')
    p.add_argument('--cau-hinh', help='JSON ánh xạ TDP → {drive_id, ten_file} ghi đè/thêm vào ánh xạ mặc định')
    p.add_argument('--tdp', action='append', default=[], help='chỉ xét TDP này (lặp lại được)')
    p.add_argument('--bao-cao', help='ghi báo cáo kế hoạch đầy đủ (JSON) vào đường dẫn này')
    p.add_argument('--liet-ke-file', action='store_true', help='in ánh xạ TDP → file Drive rồi thoát')
    p.add_argument('--ma', action='append', default=[], help='chỉ xét mã tờ-thửa này (lặp lại được; thử một chủ)')
    p.add_argument('--ghi-that', action='store_true',
                   help='ghi thật vào bản sao .xlsx tại máy theo kế hoạch (DB thắng); mặc định chỉ dry-run')
    p.add_argument('--xac-nhan-ghi-that', action='store_true',
                   help='xác nhận đã duyệt bảng diff dry-run; bắt buộc kèm --ghi-that')
    p.add_argument('--thu-muc-sao-luu', help='thư mục sao lưu file trước ghi (bắt buộc khi --ghi-that)')
    p.add_argument('--moc-ra', help='ghi moc_de_xuat thành file mốc sau khi ghi thật + đối chiếu đạt')
    a = p.parse_args(argv)

    file_tdp = dict(FILE_TDP_MAC_DINH)
    if a.cau_hinh:
        file_tdp.update(json.loads(Path(a.cau_hinh).read_text(encoding='utf-8')))
    if a.liet_ke_file:
        for tdp, f in sorted(file_tdp.items()):
            print(f'{tdp}: {f.get("ten_file", "")} (Drive {f.get("drive_id", "?")})')
        return 0
    if bool(a.nhat_ky) == bool(a.json_may_chu):
        p.error('cần đúng một trong --nhat-ky / --json-may-chu')
    try:
        phia_csdl = doc_nhat_ky(a.nhat_ky) if a.nhat_ky else doc_json_may_chu(a.json_may_chu)
        sheet_theo_tdp = {}
        for muc in a.tep:
            tdp, sep, duong = muc.partition('=')
            if not sep:
                p.error(f'--tep phải dạng TDP=DUONG_DAN, nhận được {muc!r}')
            sheet_theo_tdp[chuan(tdp)] = doc_sheet_tdp(duong)
        moc = json.loads(Path(a.moc).read_text(encoding='utf-8')) if a.moc else None
    except (OSError, ValueError) as e:
        print(f'✗ {e}', file=sys.stderr)
        return 2
    if a.tdp:
        chon = {chuan(t) for t in a.tdp}
        phia_csdl = {k: v for k, v in phia_csdl.items() if k[0] in chon}
    if a.ma:
        chon_ma = {chuan(m) for m in a.ma}
        phia_csdl = {k: v for k, v in phia_csdl.items() if k[1] in chon_ma}
    # Đường dẫn bản sao theo TDP để ghi thật (sheet_theo_tdp chỉ giữ dữ liệu đã đọc).
    duong_theo_tdp = {}
    for muc in a.tep:
        tdp, _, duong = muc.partition('=')
        duong_theo_tdp[chuan(tdp)] = duong
    bc = lap_ke_hoach(phia_csdl, sheet_theo_tdp, moc, file_tdp)
    in_bao_cao(bc)
    if a.ghi_that:
        if not a.xac_nhan_ghi_that or not a.thu_muc_sao_luu:
            p.error('--ghi-that cần --xac-nhan-ghi-that (đã duyệt diff) và --thu-muc-sao-luu')
        try:
            for tdp in sorted({x['tdp'] for x in bc['se_ghi']}):
                kq = ghi_that(duong_theo_tdp[tdp], [x for x in bc['se_ghi'] if x['tdp'] == tdp],
                              a.thu_muc_sao_luu)
                print(f'ĐÃ GHI {tdp}: {kq["da_ghi"]} ô vào {duong_theo_tdp[tdp]}; sao lưu {kq["sao_luu"]}; '
                      f'đối chiếu sau ghi đạt. Chưa tải lên Drive — bước tay riêng.')
        except (OSError, ValueError) as e:
            print(f'✗ {e}', file=sys.stderr)
            return 2
        if a.moc_ra:
            Path(a.moc_ra).write_text(json.dumps(bc['moc_de_xuat'], ensure_ascii=False, indent=1),
                                       encoding='utf-8')
            print(f'Đã lưu mốc: {a.moc_ra}')
    if a.bao_cao:
        Path(a.bao_cao).write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'Báo cáo đầy đủ: {a.bao_cao} (moc_de_xuat chỉ lưu thành mốc sau khi ghi thật + kiểm chứng).')
    return 3 if bc['bo_qua'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
