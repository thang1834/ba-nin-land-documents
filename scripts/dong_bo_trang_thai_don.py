"""Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2, 15/12/2026) — bước đầu: CHỈ chạy thử (dry-run).

Trạng thái đơn đánh dấu trên bản đồ nằm ở bảng quy_chu_sua của máy chủ trung tâm (gia_tri: 'Trạng thái đơn',
'In lại', 'Ghi chú đơn' — trung_tam/ban_do.py O_TRANG_THAI_DON, migration 0008/0009). Lệnh day_len kéo các ô
này về nhật ký quy chủ của máy quản trị (ban_do/nhat_ky_quy_chu.xlsx) cùng quy chủ, nhưng quy_chu.moi_nhat
bỏ qua chúng (COT_SUA không có hai cột này) nên sheet TDP trên Drive không tự đổi theo. Module này lập
KẾ HOẠCH ghi từ trạng thái phía CSDL sang sheet TDP để người quản trị xem trước; nó không ghi Drive, không
ghi sheet, không sửa file đầu vào. Phần ghi thật (tải tươi → ghi sheet nguồn → tải lại kiểm chứng → lưu mốc)
là bước sau, chỉ bật sau khi dry-run trên dữ liệu thật được duyệt (docs/dong-bo-trang-thai-don-sheet.md).

Luật an toàn (kế hoạch D2 + chốt khi triển khai):
- Chỉ đồng bộ 'Trạng thái đơn' → cột 'Trạng thái' và 'In lại' → cột 'In lại' của sheet NGUỒN ('Đất ở',
  'Đất NN', 'Đất khác' nếu có). Không bao giờ ghi 'Chi tiết' (công thức lookup), 'Tổng hợp', 'Danh mục',
  'Đã loại bỏ' hay sheet trùng như 'Đất NN trừ tờ 126'. 'Ghi chú đơn' không đồng bộ (D5).
- Cột dò theo dòng tiêu đề của từng sheet, không ghim chữ cái cột: 'In lại' là cột P ở file Mỏ Thổ nhưng
  cột Q ở các file TDP còn lại. Tờ/thửa lấy cặp 'Số tờ bản đồ'/'Số thứ tự thửa đất' đầu tiên (2 cấp).
- Ô phía CSDL trống ('chưa đánh dấu') mà chưa có mốc đồng bộ thì BỎ QUA, không xóa trạng thái sẵn có trên
  sheet: sheet đang là nơi giữ trạng thái của hàng trăm thửa chưa từng đánh dấu trên bản đồ.
- Có mốc (giá trị sheet ở lần đồng bộ trước): chỉ ghi đè khi ô sheet hiện tại vẫn bằng mốc; khác mốc =
  đã sửa tay từ lần trước → bỏ qua + liệt kê xung đột, không đè.
- Chưa có mốc (lần đầu): chỉ đề xuất ghi vào ô sheet đang trống; ô sheet đã có giá trị khác phía CSDL thì
  bỏ qua + liệt kê (cần người chốt hoặc gieo mốc), ô đã giống nhau thì ghi nhận để gieo mốc.
- Thửa không thấy ở sheet nguồn, thấy ở từ hai dòng nguồn trở lên, TDP chưa có file, giá trị phía CSDL
  ngoài danh mục, ô sheet là công thức: đều bỏ qua + liệt kê lý do, không đoán.
"""

import argparse
import json
import sys
import unicodedata
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

# Cùng danh mục với trung_tam/ban_do.py TRANG_THAI_DON / IN_LAI (gồm 'đất đấu thầu' từ migration 0009);
# '' = chưa đánh dấu. Test giữ khớp bằng cách đọc hai hằng này, không nhập trung_tam (script máy quản trị).
TRANG_THAI_DON = ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu')
IN_LAI = ('', 'đã in', 'chưa in')
# Cột phía CSDL/nhật ký → (cột trên sheet TDP, danh mục giá trị được phép)
COT_DONG_BO = {'Trạng thái đơn': ('Trạng thái', TRANG_THAI_DON), 'In lại': ('In lại', IN_LAI)}
SHEET_NGUON = ('Đất ở', 'Đất NN', 'Đất khác')
NGOAI_DS = 'Ngoài danh sách phân loại'   # = quy_chu.NGOAI_DS: thửa ngoài danh sách phân loại, TDP thường trống

# Ánh xạ TDP Việt Yên → file sheet trên Drive (15/12/2026). Chỉ 5 TDP đã có file trạng thái riêng; TDP khác
# (kể cả Đức Liễn đã nhập CSDL nhưng chưa có file sheet trạng thái) chưa ánh xạ — thửa của chúng bị bỏ qua
# và liệt kê, không ghi nhầm sang file TDP khác. Ghi đè/thêm bằng --cau-hinh (JSON cùng dạng).
FILE_TDP_MAC_DINH = {
    'Mỏ Thổ': {'drive_id': '1Acd0b974ybLI6IBg3r0imycEsJQ023EN', 'ten_file': 'TDP Mỏ Thổ'},
    'Ngân Xuân': {'drive_id': '1iXdlaLrjHU1CK_aQwtLLWZXFm7dPEC5B', 'ten_file': 'TDP Ngân Xuân'},
    'Minh Đức': {'drive_id': '14fy2EkkWdFXs0xmfQYq733UiSOk3tOww', 'ten_file': 'TDP Minh Đức'},
    'Dục Quang': {'drive_id': '185YdS3swuVwnVXUNt5kG3WaH0Zu53R-f', 'ten_file': 'TDP Dục Quang'},
    'Như Thiết': {'drive_id': '1E7IV45sOH8hAEpmFKC-XL_Kx1_iwrLt2', 'ten_file': 'TDP Như Thiết'},
}


def chuan(v):
    """Giá trị ô → chữ NFC đã cắt khoảng trắng; None → ''. Số nguyên dạng 251.0 → '251' (mã tờ-thửa)."""
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return unicodedata.normalize('NFC', str(v)).strip()


def _ma(to, thua):
    to, thua = chuan(to), chuan(thua)
    return f'{to}_{thua}' if to and thua else ''


# ------------------------------------------------------------------ phía CSDL (đã kéo về máy quản trị)
def doc_nhat_ky(path):
    """Nhật ký quy chủ của máy quản trị (sau day_len) → {(tdp, mã): {cột CSDL: giá trị mới nhất}}.

    Chỉ lấy hai cột đồng bộ; 'Ghi chú đơn' và các cột quy chủ bỏ qua. Mới nhất theo cột Thời điểm (chữ
    'YYYY-MM-DD HH:MM:SS' so sánh được), hòa thì dòng sau thắng — như quy_chu.moi_nhat."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb['NHAT KY'] if 'NHAT KY' in wb.sheetnames else wb[wb.sheetnames[0]]
        rows = ws.iter_rows(values_only=True)
        header = [chuan(c) for c in next(rows, ())]
        idx = {ten: i for i, ten in enumerate(header)}
        thieu = [c for c in ('Thời điểm', 'TDP', 'Mã tờ-thửa', 'Cột', 'Mới') if c not in idx]
        if thieu:
            raise ValueError(f'{path}: nhật ký thiếu cột {", ".join(thieu)} — đúng file ban_do/nhat_ky_quy_chu.xlsx chưa?')
        out, luc = {}, {}
        for r in rows:
            cot = chuan(r[idx['Cột']])
            if cot not in COT_DONG_BO:
                continue
            ma, tdp = chuan(r[idx['Mã tờ-thửa']]), chuan(r[idx['TDP']])
            if not ma:
                continue
            khoa, thoi_diem = (tdp, ma, cot), chuan(r[idx['Thời điểm']])
            if khoa in luc and thoi_diem < luc[khoa]:
                continue
            luc[khoa] = thoi_diem
            out.setdefault((tdp, ma), {})[cot] = chuan(r[idx['Mới']])
        return out
    finally:
        wb.close()


def doc_json_may_chu(path):
    """Bản xuất quy_chu_sua dạng ds_quy_chu_sua ([{'ma', 'gia_tri': {'TDP', 'Trạng thái đơn', 'In lại', …}}])
    → cùng dạng doc_nhat_ky. Dùng khi muốn dry-run thẳng từ dữ liệu máy chủ mà chưa qua day_len."""
    ds = json.loads(Path(path).read_text(encoding='utf-8'))
    if isinstance(ds, dict):
        ds = ds.get('ds') or ds.get('quy_chu_sua') or []
    out = {}
    for r in ds:
        g = r.get('gia_tri') or {}
        ma = chuan(r.get('ma') or r.get('ma_to_thua'))
        if not ma:
            continue
        o = {cot: chuan(g[cot]) for cot in COT_DONG_BO if cot in g}
        if o:
            out[(chuan(g.get('TDP')), ma)] = o
    return out


# ------------------------------------------------------------------ phía sheet TDP (bản sao .xlsx tại máy)
def doc_sheet_tdp(path):
    """File sheet TDP (.xlsx tải về máy) → {mã tờ-thửa: [{'sheet', 'dong', 'o': {cột sheet: {'dia_chi',
    'gia_tri', 'cong_thuc'}}}]} chỉ từ sheet nguồn. Dòng tiêu đề dò trong 5 dòng đầu (có 'Trạng thái' +
    'In lại'); tờ/thửa lấy cặp 'Số tờ bản đồ'/'Số thứ tự thửa đất' đầu tiên (2 cấp). Thửa trùng nhiều dòng
    nguồn giữ cả để bên gọi bỏ qua. Đọc một lượt iter_rows (cell() trên read_only quét lại từ đầu mỗi ô)."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        out = {}
        for sn in SHEET_NGUON:
            if sn not in wb.sheetnames:
                continue
            cot = None
            for r, row in enumerate(wb[sn].iter_rows(values_only=True), 1):
                if cot is None:
                    if r > 5:
                        break
                    ten = [chuan(c) for c in row]
                    if all(c in ten for c in ('Trạng thái', 'In lại', 'Số tờ bản đồ', 'Số thứ tự thửa đất')):
                        cot = {c: ten.index(c) for c in ('Trạng thái', 'In lại', 'Số tờ bản đồ', 'Số thứ tự thửa đất')}
                    continue
                ma = _ma(row[cot['Số tờ bản đồ']], row[cot['Số thứ tự thửa đất']])
                if not ma:
                    continue
                o = {}
                for cot_sheet in ('Trạng thái', 'In lại'):
                    v = row[cot[cot_sheet]]
                    cong_thuc = isinstance(v, str) and v.startswith('=')
                    o[cot_sheet] = {'dia_chi': f'{get_column_letter(cot[cot_sheet] + 1)}{r}',
                                    'gia_tri': '' if cong_thuc else chuan(v), 'cong_thuc': cong_thuc}
                out.setdefault(ma, []).append({'sheet': sn, 'dong': r, 'o': o})
        return out
    finally:
        wb.close()


# ------------------------------------------------------------------ lập kế hoạch (dry-run)
def khoa_moc(tdp, ma, cot_sheet):
    return f'{tdp}|{ma}|{cot_sheet}'


def lap_ke_hoach(phia_csdl, sheet_theo_tdp, moc=None, file_tdp=None):
    """Kế hoạch đồng bộ (không ghi gì) → báo cáo dict: 'se_ghi', 'bo_qua' (kèm 'loai' + 'ly_do'),
    'giong_nhau' (số ô), 'moc_de_xuat' (mốc sau khi ghi thành công — chỉ lưu mốc khi đã ghi + kiểm chứng
    thật, dry-run không tự lưu). phia_csdl = doc_nhat_ky/doc_json_may_chu; sheet_theo_tdp = {tdp: doc_sheet_tdp};
    moc = {'o': {khoa_moc: giá trị sheet lần đồng bộ trước}} hoặc None."""
    moc_o = dict((moc or {}).get('o') or {})
    file_tdp = FILE_TDP_MAC_DINH if file_tdp is None else file_tdp
    se_ghi, bo_qua, giong = [], [], 0
    moc_moi = dict(moc_o)

    def bo(tdp, ma, loai, ly_do, **them):
        bo_qua.append({'tdp': tdp, 'ma': ma, 'loai': loai, 'ly_do': ly_do, **them})

    for (tdp, ma), o_csdl in sorted(phia_csdl.items()):
        if not tdp:
            bo(tdp, ma, 'khong_ro_tdp', 'Phía CSDL không ghi TDP (thửa ngoài danh sách phân loại?) — không biết ghi file nào.')
            continue
        if tdp not in file_tdp:
            bo(tdp, ma, 'tdp_chua_co_file', f'TDP {tdp} chưa có file sheet trạng thái trong ánh xạ — chưa đồng bộ.')
            continue
        if tdp not in sheet_theo_tdp:
            bo(tdp, ma, 'chua_cung_cap_tep', f'Chưa cung cấp bản sao .xlsx của TDP {tdp} (--tep) để đối chiếu.')
            continue
        dong_ds = sheet_theo_tdp[tdp].get(ma) or []
        if not dong_ds:
            bo(tdp, ma, 'khong_thay_tren_sheet', f'Không thấy thửa {ma} ở sheet nguồn của TDP {tdp}.')
            continue
        if len(dong_ds) > 1:
            noi = ', '.join(f'{d["sheet"]} dòng {d["dong"]}' for d in dong_ds)
            bo(tdp, ma, 'trung_dong_nguon', f'Thửa {ma} có {len(dong_ds)} dòng nguồn ({noi}) — không đoán dòng nào.')
            continue
        dong = dong_ds[0]
        for cot_csdl, (cot_sheet, danh_muc) in COT_DONG_BO.items():
            if cot_csdl not in o_csdl:
                continue
            moi, o = o_csdl[cot_csdl], dong['o'][cot_sheet]
            cu, khoa = o['gia_tri'], khoa_moc(tdp, ma, cot_sheet)
            chung = {'cot': cot_sheet, 'sheet': dong['sheet'], 'dia_chi': o['dia_chi'],
                     'tren_sheet': cu, 'phia_csdl': moi, 'moc': moc_o.get(khoa)}
            if moi not in danh_muc:
                bo(tdp, ma, 'gia_tri_la', f'Giá trị phía CSDL {moi!r} ngoài danh mục cột {cot_sheet}.', **chung)
            elif o['cong_thuc']:
                bo(tdp, ma, 'o_cong_thuc', f'Ô {dong["sheet"]}!{o["dia_chi"]} là công thức — không ghi đè.', **chung)
            elif cu == moi:
                giong += 1
                moc_moi[khoa] = cu
            elif khoa in moc_o and cu == moc_o[khoa]:
                se_ghi.append({'tdp': tdp, 'ma': ma, **chung})
                moc_moi[khoa] = moi
            elif khoa in moc_o:
                bo(tdp, ma, 'xung_dot_sua_tay',
                   f'Ô sheet đã sửa tay từ lần đồng bộ trước (mốc {moc_o[khoa]!r}, nay {cu!r}) — giữ nguyên, xử lý tay.', **chung)
            elif not moi:
                bo(tdp, ma, 'chua_danh_dau',
                   'Phía CSDL chưa đánh dấu và chưa có mốc — giữ trạng thái sẵn có trên sheet, không xóa.', **chung)
            elif not cu:
                se_ghi.append({'tdp': tdp, 'ma': ma, **chung})
                moc_moi[khoa] = moi
            else:
                bo(tdp, ma, 'xung_dot_chua_co_moc',
                   f'Chưa có mốc mà sheet đã có {cu!r} khác phía CSDL {moi!r} — cần chốt tay hoặc gieo mốc trước.', **chung)
    return {'se_ghi': se_ghi, 'bo_qua': bo_qua, 'giong_nhau': giong,
            'moc_de_xuat': {'phien_ban': 1, 'o': moc_moi}}


def in_bao_cao(bc, gioi_han=200):
    print(f'DRY-RUN đồng bộ trạng thái đơn CSDL → sheet TDP: sẽ ghi {len(bc["se_ghi"])} ô, '
          f'giống nhau {bc["giong_nhau"]} ô, bỏ qua {len(bc["bo_qua"])} mục. Chưa ghi gì vào sheet/Drive.')
    for x in bc['se_ghi'][:gioi_han]:
        print(f'  GHI {x["tdp"]} {x["ma"]} {x["sheet"]}!{x["dia_chi"]} {x["cot"]}: {x["tren_sheet"]!r} → {x["phia_csdl"]!r}')
    for x in bc['bo_qua'][:gioi_han]:
        noi = f' {x["sheet"]}!{x["dia_chi"]} {x["cot"]}' if 'dia_chi' in x else ''
        print(f'  BỎ QUA [{x["loai"]}] {x["tdp"] or "(không rõ TDP)"} {x["ma"]}{noi}: {x["ly_do"]}')
    thua = len(bc['se_ghi']) + len(bc['bo_qua']) - 2 * gioi_han
    if thua > 0:
        print('  … còn mục chưa in (xem --bao-cao để lấy đủ).')


def main(argv=None):
    p = argparse.ArgumentParser(description='Dry-run đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2). '
                                            'Chỉ lập kế hoạch, không ghi Drive/sheet.')
    p.add_argument('--nhat-ky', help='nhật ký quy chủ máy quản trị sau day_len (ban_do/nhat_ky_quy_chu.xlsx)')
    p.add_argument('--json-may-chu', help='bản xuất quy_chu_sua dạng JSON (thay --nhat-ky)')
    p.add_argument('--tep', action='append', default=[], metavar='TDP=DUONG_DAN',
                   help='bản sao .xlsx sheet TDP tại máy, lặp lại cho từng TDP (vd --tep "Mỏ Thổ=...xlsx")')
    p.add_argument('--moc', help='file mốc JSON của lần đồng bộ trước ({"o": {"TDP|mã|Cột": "giá trị"}})')
    p.add_argument('--cau-hinh', help='JSON ánh xạ TDP → {drive_id, ten_file} ghi đè/thêm vào ánh xạ mặc định')
    p.add_argument('--tdp', action='append', default=[], help='chỉ xét TDP này (lặp lại được)')
    p.add_argument('--bao-cao', help='ghi báo cáo kế hoạch đầy đủ (JSON) vào đường dẫn này')
    p.add_argument('--liet-ke-file', action='store_true', help='in ánh xạ TDP → file Drive rồi thoát')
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
    bc = lap_ke_hoach(phia_csdl, sheet_theo_tdp, moc, file_tdp)
    in_bao_cao(bc)
    if a.bao_cao:
        Path(a.bao_cao).write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'Báo cáo đầy đủ: {a.bao_cao} (moc_de_xuat chỉ lưu thành mốc sau khi ghi thật + kiểm chứng).')
    return 3 if bc['bo_qua'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
