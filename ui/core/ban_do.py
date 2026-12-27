"""
Trang Bản đồ: đọc tờ đã đọc từ DGN (data/<địa bàn>/ban_do/<bộ>/<tờ>.json; nhiều BỘ bản đồ — mỗi xã cũ một bộ, bộ chính là bộ
gắn Bước 1 + cập nhật), ghép với KẾT QUẢ BƯỚC 1 (PHAN_LOAI_DAT.xlsx của một đợt)
theo "Mã tờ-thửa", phủ thêm quy chủ nhập từ bản đồ — chế độ máy: ghi thẳng cột Tên chủ / Ghi chú của file phân loại Bước 1, nhật ký
ban_do/nhat_ky_quy_chu.xlsx (scripts/quy_chu.py, từ 05/11/2026; overlay_journal phủ giá trị chưa kịp ghi vào file), gán trạng thái + màu, dựng GeoJSON cho bản đồ (máy chủ giao diện: ui/api/routers/ban_do.py), ghép thửa hai bộ. Python thuần, có test.
Bước 2 (sổ theo dõi) và Bước 3 không bắt buộc với trang này.
"""

import json
import re
import shutil
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

from core import paths
import loi_rust
from ban_do import hinh_hoc  # scripts/ đã trong sys.path qua core.paths

S1 = paths.load_script('1_process_land_data.py')
T = paths.load_script('2_gcn_tracker.py')          # chỉ mượn chuan_so() để giá trị khớp sổ theo dõi

# Trạng thái → màu (thứ tự ưu tiên khi xét: đã xác minh trên bản đồ trước, rồi theo sheet Bước 1)
STATUS_COLORS = {
    'Đã xác minh': '#2962ff',
    'Có chủ': '#00c853',
    'Chưa có chủ': '#ff9100',
    'Đất UBND': '#aa00ff',
    'Cần rà soát': '#e91e63',
    'Khác': '#8d6e63',
    'Không có trong danh sách phân loại': '#9e9e9e',          # trước 04/11/2026 'Không có trong Bước 1' (người dùng đổi chữ)
    'TDP khác': '#cfd8dc',          # thửa có trong Bước 1 của TỔ DÂN PHỐ khác với TDP đang chọn ở thanh bên (ngoài phạm vi làm việc)
}
AREA_DIFF_M2 = 1.0
AREA_DIFF_RATIO = 0.01

# Sheet Bước 1 đọc vào bản đồ (header hai dòng → header=1); "Cần rà soát" chỉ lấy cột Lý do gắn thêm
STEP1_SHEETS = ['Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ', 'Đất UBND', 'Đất khác']
STEP1_REVIEW_SHEET = 'Cần rà soát'
STEP1_COLUMNS = ['Mã tờ-thửa', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Tên chủ', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
           'Diện tích', 'Mã loại đất', 'Tên loại đất', 'Ghi chú']


# ---------------------------------------------------------------- bộ bản đồ (mỗi xã cũ một bộ)
def map_sets():
    """{'chinh': mã, 'bo': {mã: {'ten', 'mau'}}} của địa bàn (config.doc_bo_ban_do)."""
    return paths.bo_ban_do()


def main_set():
    return map_sets()['chinh']


def _set_dir(ma_bo=None):
    return paths.config.thu_muc_bo_ban_do(ma_bo or main_set() or paths.config.bo_ban_do_mac_dinh()[0])


SYSTEM_DIRS = ('raw', 'sao_luu')        # thư mục hệ thống dưới ban_do/ (raw/ cũ, sao_luu/ = BAN_DO_BACKUP): không bao giờ là mã bộ


def set_code_from_name(ten, da_co=()):
    """Mã bộ (tên thư mục) tự sinh từ tên hiển thị: bỏ dấu, chữ thường, '_' ("Đan Hội-Ở" → "dan_hoi_o", "Đất ở" → "dat_o");
    trùng mã đã có hoặc thư mục hệ thống (SYSTEM_DIRS: "Sao lưu" → "sao_luu_2") thì thêm _2, _3… Tên rỗng/không có chữ số → ValueError."""
    ma = paths.config.chuan_hoa_ten(ten or '')[:40].strip('_')
    if not ma:
        raise ValueError('Tên bộ phải có ít nhất một chữ hoặc số')
    goc, i = ma, 2
    while ma in da_co or ma in SYSTEM_DIRS:
        ma, i = f'{goc}_{i}', i + 1
    return ma


def _edit_set(ham):
    """Đọc cấu hình bộ, ham(cấu hình) sửa tại chỗ, ghi lại. → (cấu hình mới, giá trị ham trả): config.sua_bo_ban_do
    (khóa + ghi tạm + os.replace; bo_ban_do.json hỏng → config.JsonHong, không ghi đè)."""
    return paths.config.sua_bo_ban_do(ham)


def _check_color(mau):
    """Màu bộ phải dạng #rrggbb (như trung_tam/quan_tri_ban_do._check_color) — màu ghép vào style của bản đồ,
    không nhận chữ tự do kiểu `red;position:fixed` (CSS injection, #1032). Rỗng/None = màu mặc định."""
    if mau and not re.fullmatch(r'#[0-9a-fA-F]{6}\n?', mau):
        raise ValueError('Màu phải dạng #rrggbb.')
    return mau


def create_set(ten, mau=None):
    """Tạo bộ mới từ TÊN HIỂN THỊ (mã thư mục tự sinh bằng set_code_from_name), thư mục .dgn + JSON, ghi cấu hình;
    bộ đầu tiên thành bộ chính (đổi được trên trang). → (mã bộ, cấu hình mới).
    Tên lưu dạng NFC gọn khoảng trắng; trùng tên xét bằng config.chuan_tdp (không phân biệt hoa/thường, cách gõ dấu)."""
    _check_color(mau)
    ten = ' '.join(paths.config.nfc(ten).split())
    khoa_ten = paths.config.chuan_tdp(ten)

    def sua(cfg):
        if any(paths.config.chuan_tdp(b['ten']) == khoa_ten for b in cfg['bo'].values()):
            raise ValueError(f'Đã có bộ tên "{ten}"')
        ma = set_code_from_name(ten, cfg['bo'])
        cfg['bo'][ma] = {'ten': ten, 'mau': mau or paths.config.BAN_DO_BO_MAU[len(cfg['bo']) % len(paths.config.BAN_DO_BO_MAU)]}
        if not cfg['chinh']:
            cfg['chinh'] = ma
        return ma
    cfg, ma = _edit_set(sua)
    tm = _set_dir(ma)
    tm['DGN'].mkdir(parents=True, exist_ok=True)
    tm['JSON'].mkdir(parents=True, exist_ok=True)
    return ma, cfg


def update_set(ma, ten=None, mau=None, xa_cu=None):
    """Sửa tên / màu / xã cũ của bộ (None = giữ nguyên; xa_cu '' = bộ không thuộc xã cũ nào)."""
    _check_color(mau)
    def sua(cfg):
        if ma not in cfg['bo']:
            raise KeyError(ma)
        if ten is not None and ten.strip():
            cfg['bo'][ma]['ten'] = ' '.join(paths.config.nfc(ten).split())
        if mau:
            cfg['bo'][ma]['mau'] = mau
        if xa_cu is not None:
            cfg['bo'][ma]['xa_cu'] = paths.config.nfc(xa_cu)
    return _edit_set(sua)[0]


# ---------------------------------------------------------------- cách xem "tờ 2 cấp": bộ của xã cũ → số tờ sau sáp nhập
def old_commune_of_set(bo, quy_doi):
    """{mã bộ: mục xã cũ của config.QUY_DOI_TO[địa bàn]['xa_cu'] ({'ten', 'to_tu', 'to_den', 'cong'…}) hoặc None}. Bộ đã ghi "xa_cu" trong
    bo_ban_do.json thì theo đó ('' = không thuộc xã cũ nào); chưa ghi thì nhận theo tên: tên bộ bỏ dấu là tên xã cũ hoặc bắt đầu bằng tên
    xã cũ ("Đan hội-NN" → Đan Hội; tên dài xét trước). Một xã cũ có thể có nhiều mục (nhiều khoảng tờ, vd Minh Đức 1–95 +230,
    101–106 +225, 97 +0): hàm này trả mục ĐẦU TIÊN của xã cũ đó (đủ để lấy tên), two_level_sheets xét mọi mục cùng tên (14/12/2026)."""
    muc = {}
    for m in (quy_doi or {}).get('xa_cu', ()):
        muc.setdefault(m['ten'], m)
    khoa = sorted(((paths.config.chuan_hoa_ten(t), t) for t in muc), key=lambda x: -len(x[0]))
    out = {}
    for ma, b in bo['bo'].items():
        if 'xa_cu' in b:
            out[ma] = muc.get(b['xa_cu'])
        else:
            ten = paths.config.chuan_hoa_ten(b.get('ten') or ma)
            out[ma] = next((muc[t] for k, t in khoa if ten == k or ten.startswith(k + '_')), None)
    return out


def two_level_sheets(bo, theo_bo, quy_doi):
    """{tờ 2 cấp: [{'bo': mã bộ, 'to_cu': số tờ trong bộ, 'xa_cu': tên xã cũ}, …]} — tờ sau sáp nhập ← bản vẽ của các bộ xã cũ. Tờ 2 cấp
    = tờ cũ + 'cong' khi tờ cũ trong [to_tu, to_den] của một mục xã cũ cùng tên (một xã cũ nhiều khoảng tờ thì xét từng khoảng,
    khoảng đầu khớp thắng), ngoài mọi khoảng / không phải số thì giữ nguyên (như validate.to_thua_bddc).
    Nguồn xếp theo thứ tự bộ trong bo_ban_do.json: nguồn đầu là lớp chính của tờ, các nguồn sau để so sánh. theo_bo: {mã bộ: [tờ]}.
    {} khi địa bàn không có bảng xã cũ hoặc không bộ nào thuộc xã cũ."""
    cac_muc = {}
    for m in (quy_doi or {}).get('xa_cu', ()):
        cac_muc.setdefault(m['ten'], []).append(m)
    out = {}
    for ma, m0 in old_commune_of_set(bo, quy_doi).items():
        if not m0:
            continue
        ds = cac_muc.get(m0['ten'], [m0])
        for t in theo_bo.get(ma, ()):
            t = str(t)
            m = next((x for x in ds if int(x['to_tu']) <= int(t) <= int(x['to_den'])), None) if t.isdigit() else None
            moi = str(int(t) + int(m.get('cong') or 0)) if m else t
            out.setdefault(moi, []).append({'bo': ma, 'to_cu': t, 'xa_cu': m0['ten']})
    return out


def sheet_parcel_pairs(quy_doi):
    """Tập tờ 2 cấp đã đánh lại số thửa sau sáp nhập (QUY_DOI_TO 'sheet_parcel_pairs') — số thửa trên bản vẽ xã cũ có thể lệch Bước 1."""
    return {str(t) for m in (quy_doi or {}).get('xa_cu', ()) for t in m.get('to_doi_thua', ())}


def set_main_set(ma):
    def sua(cfg):
        if ma not in cfg['bo']:
            raise KeyError(ma)
        cfg['chinh'] = ma
    return _edit_set(sua)[0]


def _old_dir(thu_muc_dgn):
    """dau_vao/ban_do/_cu_<giờ>/ — nơi dời file .dgn bỏ khỏi bộ (thu_muc_dgn = dau_vao/ban_do/<bộ>/; không xóa file người dùng đưa
    vào dau_vao/). Thư mục bắt đầu bằng '_' không bị coi là bộ."""
    return Path(thu_muc_dgn).parent / f'_cu_{datetime.now():%Y%m%d_%H%M%S}'


def delete_set(ma):
    """Bỏ bộ: dời cả thư mục .dgn của bộ sang dau_vao/ban_do/_cu_<giờ>/<bộ>/ (không xóa), xóa thư mục tờ đã đọc (JSON — đọc lại được
    từ .dgn). Không bỏ bộ chính khi còn bộ khác (đổi bộ chính trước); bộ mang mã thư mục hệ thống (SYSTEM_DIRS, ghi từ trước khi
    chặn tên) thì từ chối — thư mục tờ của nó là ban_do/sao_luu/ hay raw/. → cấu hình mới."""
    def sua(cfg):
        if ma not in cfg['bo']:
            raise KeyError(ma)
        if ma == cfg['chinh'] and len(cfg['bo']) > 1:
            raise ValueError('Đang là bộ chính: chọn bộ khác làm bộ chính rồi mới xóa')
        if ma in SYSTEM_DIRS:
            raise ValueError(f'Bộ "{ma}" trùng thư mục hệ thống ban_do/{ma}/ (sao lưu / dữ liệu thô) — không bỏ từ trang; '
                             'sửa tay ban_do/bo_ban_do.json')
        tm = _set_dir(ma)
        if tm['DGN'].exists():
            cu = _old_dir(tm['DGN'])
            cu.mkdir(parents=True, exist_ok=True)
            shutil.move(str(tm['DGN']), str(cu / tm['DGN'].name))
        if tm['JSON'].exists():
            shutil.rmtree(tm['JSON'])
        cfg['bo'].pop(ma)
        if cfg['chinh'] == ma:
            cfg['chinh'] = next(iter(cfg['bo']), None)
    return _edit_set(sua)[0]


def load_sheet(so_to, ma_bo=None, thu_muc=None):
    p = (Path(thu_muc) if thu_muc else _set_dir(ma_bo)['JSON']) / f'{so_to}.json'
    return json.loads(p.read_text(encoding='utf-8'))


def parcel_key(so_to, so_thua):
    return S1.make_key(so_to, so_thua) if so_thua is not None else ''


# ---------------------------------------------------------------- Bước 1
def load_step1(path):
    """PHAN_LOAI_DAT.xlsx → {Mã tờ-thửa: dict chuỗi theo STEP1_COLUMNS + 'Sheet nguồn' + 'Lý do rà soát'}. Khóa lặp giữa sheet giữ dòng đầu."""
    out = {}
    xl = pd.ExcelFile(path)
    for sheet in STEP1_SHEETS:
        if sheet not in xl.sheet_names:
            continue
        df = xl.parse(sheet, header=1).dropna(how='all')
        for _, r in df.iterrows():
            khoa = T.chuan_so(r.get('Mã tờ-thửa'))                 # biên đọc Excel: chuỗi NFC (file Bước 1 cũ có thể còn dấu rời)
            if not khoa or khoa in out:
                continue
            rec = {c: T.chuan_so(r.get(c)) for c in STEP1_COLUMNS}
            rec['Sheet nguồn'] = sheet
            rec['Lý do rà soát'] = ''
            out[khoa] = rec
    if STEP1_REVIEW_SHEET in xl.sheet_names:
        df = xl.parse(STEP1_REVIEW_SHEET, header=1).dropna(how='all')
        for _, r in df.iterrows():
            khoa = T.chuan_so(r.get('Mã tờ-thửa'))
            if khoa in out:
                out[khoa]['Lý do rà soát'] = T.chuan_so(r.get('Lý do'))
    xl.close()
    return out


def step1_path(ma_dot):
    return paths.thu_muc_dot(ma_dot)['PHAN_LOAI'] / paths.config.PHAN_LOAI_FILE


def load_step1_by_tdp(cac, tdp_chon=''):
    """Gộp Bước 1 của nhiều đợt — mỗi TDP một đợt: cac = [(tdp, đường dẫn PHAN_LOAI_DAT), …] (tdp '' = đợt chưa gắn TDP).
    Mỗi bản ghi thêm 'TDP'. Thửa có ở ≥2 TDP: giữ bản của tdp_chon (so bằng config.chuan_tdp — khác hoa/thường, cách gõ dấu vẫn là
    một TDP; không thì bản gặp trước), ghi 'Trùng TDP' = các TDP còn lại."""
    return merge_step1_by_tdp([(tdp, load_step1(path)) for tdp, path in cac], tdp_chon)


def merge_step1_by_tdp(cac, tdp_chon=''):
    """Như load_step1_by_tdp với từng file đã đọc sẵn: cac = [(tdp, {Mã tờ-thửa: dòng} của load_step1), …] — trang Bản đồ nhớ phần đọc
    file theo file + phiên bản, đổi TDP chỉ gộp lại (không đọc file). Không sửa các dict đầu vào."""
    cfg = paths.config
    out, trung = {}, {}
    for tdp, ds in cac:
        for khoa, rec in ds.items():
            rec = dict(rec, TDP=tdp)
            if khoa in out:
                trung.setdefault(khoa, [out[khoa]['TDP']]).append(tdp)
                if tdp_chon and cfg.chuan_tdp(tdp) == cfg.chuan_tdp(tdp_chon) and cfg.chuan_tdp(out[khoa]['TDP']) != cfg.chuan_tdp(tdp_chon):
                    out[khoa] = rec
                continue
            out[khoa] = rec
    for khoa, ds in trung.items():
        out[khoa]['Trùng TDP'] = ', '.join(dict.fromkeys([d or '(chưa gắn TDP)' for d in ds if d != out[khoa]['TDP']]))
    return out


def out_of_scope(rec, tdp_chon=''):
    """Thửa Bước 1 thuộc TDP khác TDP đang chọn (đợt chưa gắn TDP coi như trong phạm vi)."""
    cfg = paths.config
    return bool(tdp_chon and rec and rec.get('TDP') and cfg.chuan_tdp(rec['TDP']) != cfg.chuan_tdp(tdp_chon))


# ---------------------------------------------------------------- quy chủ chế độ máy: nhật ký → file phân loại (scripts/quy_chu.py)
def overlay_journal(gd1, moi):
    """gd1 phủ giá trị mới nhất trong nhật ký quy chủ (moi = quy_chu.moi_nhat): cột Tên chủ / Ghi chú (sửa trên bản đồ), Trạng thái đơn /
    In lại / Ghi chú đơn (tab Tiến độ đơn, 13/12/2026) và Thông tin chủ (lưu đơn ở trang Nhập đơn đăng ký — core/don_chu) của thửa cùng
    TDP (dòng nhật ký hay thửa chưa gắn TDP coi là khớp) — trang thấy ngay ô vừa sửa, không chờ luồng nền ghi xong file phân loại. Không
    sửa gd1."""
    cfg = paths.config
    out = dict(gd1)
    for khoa, d in moi.items():
        r = out.get(khoa)
        if r is None or (d.get('TDP') and r.get('TDP') and cfg.chuan_tdp(d['TDP']) != cfg.chuan_tdp(r['TDP'])):
            continue
        out[khoa] = {**r, **{c: d[c] for c in ('Tên chủ', 'Ghi chú', 'Thông tin chủ', 'Trạng thái đơn', 'In lại', 'Ghi chú đơn') if c in d}}
    return out


def updates_from_journal(moi):
    """Nhật ký quy chủ (quy_chu.moi_nhat) → dạng bảng cập nhật của merge_parcels / owner_assignment_list ({Mã tờ-thửa: {'Chủ sử dụng xác minh',
    'Ghi chú', 'Cập nhật lúc'}}): thửa đã sửa trên bản đồ có viền nét đứt, lọc "chưa cập nhật" như trước. Thửa chỉ có dòng nhật ký
    Thông tin chủ (lưu đơn ở trang Nhập đơn đăng ký tự điền) không phải sửa trên bản đồ — không tính."""
    return {khoa: {'Chủ sử dụng xác minh': d.get('Tên chủ', ''), 'Ghi chú': d.get('Ghi chú', ''), 'Cập nhật lúc': d.get('Thời điểm', '')}
            for khoa, d in moi.items() if 'Tên chủ' in d or 'Ghi chú' in d}


def machine_updates(moi, ngoai, gd1):
    """Bảng cập nhật của trang Bản đồ chế độ máy / máy chủ trung tâm: updates_from_journal(moi) thêm tên quy chủ của thửa KHÔNG có trong
    danh sách phân loại gd1 (ngoai = quy_chu.ngoai_danh_sach, 18/11/2026 — chỉ để nhận diện: nhãn, tooltip, tìm theo tên; trạng thái vẫn
    "Không có trong danh sách phân loại", không vào Cần quy chủ). Thửa nay đã có trong gd1 (Bước 1 chạy lại có thửa) thì bỏ tên đó."""
    return {**updates_from_journal(moi), **{k: v for k, v in updates_from_journal(ngoai or {}).items() if k not in gd1}}


# ---------------------------------------------------------------- ghép
def parcel_status(rec, cn=None, tdp_chon=''):
    """rec: dòng Bước 1 (dict) hoặc None; cn: dòng cập nhật từ bản đồ (dict) hoặc None; tdp_chon: TDP đang làm ('' = cả xã)."""
    if out_of_scope(rec, tdp_chon):
        return 'TDP khác'
    if cn and T.chuan_so(cn.get('Xác minh chủ')) == 'Đã xác minh':
        return 'Đã xác minh'
    if rec is None:
        return 'Không có trong danh sách phân loại'
    if rec.get('Lý do rà soát'):
        return 'Cần rà soát'
    nguon = rec.get('Sheet nguồn') or ''
    if 'Chưa có chủ' in nguon:
        return 'Chưa có chủ'
    if 'Có chủ' in nguon:
        return 'Có chủ'
    if 'UBND' in nguon:
        return 'Đất UBND'
    return 'Khác'


def merge_parcels(to_json, gd1, cap_nhat=None, tdp_chon=''):
    """to_json: dict tờ đã xuất; gd1: {khóa: dòng Bước 1}; cap_nhat: {khóa: dòng cập nhật}; tdp_chon: TDP đang làm → danh sách thửa đã ghép."""
    so_to = to_json['to']
    cap_nhat = cap_nhat or {}
    out = []
    for t in to_json['thua']:
        khoa = parcel_key(so_to, t['so_thua'])
        rec = gd1.get(khoa) if khoa else None
        cn = cap_nhat.get(khoa) if khoa else None
        tt = parcel_status(rec, cn, tdp_chon)
        r, c = rec or {}, cn or {}
        out.append({
            **t, 'to': so_to, 'ma_to_thua': khoa, 'trang_thai': tt, 'mau': STATUS_COLORS[tt],
            'tdp': r.get('TDP', ''), 'trung_tdp': r.get('Trùng TDP', ''),
            'sheet_nguon': r.get('Sheet nguồn', ''), 'ly_do_ra_soat': r.get('Lý do rà soát', ''),
            'chu_gd1': r.get('Tên chủ', '') or r.get('Thông tin chủ', ''),
            'loai_dat_gd1': r.get('Mã loại đất', ''), 'ten_loai_dat_gd1': r.get('Tên loại đất', ''),
            'dien_tich_gd1': r.get('Diện tích', ''), 'dia_chi_gd1': r.get('Địa chỉ thửa đất chi tiết', ''),
            'da_cap_nhat': bool(cn),
            'chu_xac_minh': c.get('Chủ sử dụng xác minh', ''), 'xac_minh': c.get('Xác minh chủ', ''),
            'tinh_trang_gcn': c.get('Tình trạng cấp GCN', ''), 'dien_thoai': c.get('Số điện thoại', ''),
            'ghi_chu_cap_nhat': c.get('Ghi chú', ''), 'cap_nhat_luc': c.get('Cập nhật lúc', ''),
            'trang_thai_don': r.get('Trạng thái đơn', ''), 'in_lai': r.get('In lại', ''), 'ghi_chu_don': r.get('Ghi chú đơn', ''),
        })
    return out


OWNER_SHEETS = ('Đất ở - Chưa có chủ', 'NN - Chưa có chủ', 'Đất khác')


def _sort_key(k):
    a, _, b = str(k).partition('_')
    return (int(a) if a.isdigit() else 10**9, a, int(b) if b.isdigit() else 10**9, b)


def owner_assignment_list(gd1, cap_nhat=None, tdp_chon='', tu_ban_do=()):
    """Thửa Bước 1 cần quy chủ ở thực địa: sheet "Đất ở / NN - Chưa có chủ", và "Đất khác" không có Tên chủ lẫn Thông tin chủ;
    chỉ thửa trong phạm vi tdp_chon. → danh sách dict phẳng theo tờ, thửa. tu_ban_do = tập mã đã sửa Tên chủ trên bản đồ; gd1 đã phủ
    nhật ký (overlay_journal): 'Đã quy chủ' = cột Tên chủ có tên; thửa "Đất khác" quy chủ trên bản đồ vẫn trong danh sách dù file phân loại
    giờ đã có Tên chủ."""
    cap_nhat = cap_nhat or {}
    out = []
    for khoa, r in gd1.items():
        sheet = r.get('Sheet nguồn') or ''
        sua_ban_do = khoa in tu_ban_do
        if (sheet not in OWNER_SHEETS or out_of_scope(r, tdp_chon)
                or (sheet == 'Đất khác' and (r.get('Tên chủ') or r.get('Thông tin chủ')) and not sua_ban_do)):
            continue
        cn = cap_nhat.get(khoa) or {}
        chu = r.get('Tên chủ') or ''
        out.append({'Mã tờ-thửa': khoa, 'Tờ': r.get('Số tờ bản đồ', ''), 'Thửa': r.get('Số thứ tự thửa đất', ''), 'TDP': r.get('TDP', ''),
                    'Loại đất': r.get('Mã loại đất', ''), 'Diện tích': r.get('Diện tích', ''), 'Sheet': sheet,
                    'Chủ xác minh': chu, 'Xác minh': cn.get('Xác minh chủ') or '', 'Cập nhật lúc': cn.get('Cập nhật lúc') or '',
                    'Đã quy chủ': bool(chu)})
    return sorted(out, key=lambda r: _sort_key(r['Mã tờ-thửa']))


@loi_rust.chon('khong_dau_gon')
def strip_accents(s):
    """Chữ thường bỏ dấu (đ → d), khoảng trắng gộp một — so tên chủ khi tìm."""
    s = unicodedata.normalize('NFD', str(s or '').casefold())
    return ' '.join(''.join(c for c in s if unicodedata.category(c) != 'Mn').replace('đ', 'd').split())


@loi_rust.chon('tim_theo_chu')
def search_by_owner(gd1, cap_nhat=None, chuoi='', toi_da=200):
    """Thửa Bước 1 (mọi TDP) có tên chủ chứa mọi từ của chuoi — không phân biệt dấu / hoa thường, một phần tên ("van tuan") được. Tên so
    gồm chủ xác minh (bảng cập nhật), Tên chủ, Thông tin chủ (gd1 chế độ máy đã phủ nhật ký quy chủ). → (tối đa toi_da dòng theo tờ, thửa,
    tổng số khớp); mỗi dòng {'ma', 'to', 'thua', 'chu', 'loai_dat', 'dien_tich', 'tdp', 'trang_thai_don', 'in_lai', 'ghi_chu_don'} — 'chu' là tên như thẻ thửa hiện. Thửa không có
    trong gd1 mà có tên quy chủ trong cap_nhat (thửa ngoài danh sách phân loại — machine_updates) cũng tìm được."""
    tu = strip_accents(chuoi).split()
    if not tu:
        return [], 0
    cap_nhat = cap_nhat or {}
    ngoai = {k: {} for k in cap_nhat if k not in gd1}
    out = []
    for khoa, r in [*gd1.items(), *ngoai.items()]:
        cn = cap_nhat.get(khoa) or {}
        ten = [cn.get('Chủ sử dụng xác minh') or '', r.get('Tên chủ') or '', r.get('Thông tin chủ') or '']
        goc = strip_accents(' '.join(ten))
        if not all(t in goc for t in tu):
            continue
        to, _, thua = khoa.partition('_')                               # khóa đã chuẩn hóa (make_key) — số tờ khớp danh sách tờ bản đồ
        out.append({'ma': khoa, 'to': to, 'thua': thua, 'chu': next((x for x in ten if x), ''),
                    'loai_dat': r.get('Mã loại đất') or '', 'dien_tich': r.get('Diện tích') or '', 'tdp': r.get('TDP') or '',
                    'trang_thai_don': r.get('Trạng thái đơn') or '', 'in_lai': r.get('In lại') or '',
                    'ghi_chu_don': r.get('Ghi chú đơn') or ''})
    out.sort(key=lambda d: _sort_key(d['ma']))
    return out[:toi_da], len(out)


def search_field_names(cac_to, chuoi='', toi_da=50):
    """Xứ đồng khớp mọi từ của chuoi (không dấu cũng được) trong [(tờ hiện, [{'ten', 'tam'}])] → tối đa toi_da
    [{'ten', 'to', 'tam': [kinh độ, vĩ độ]}] theo tờ rồi tên; trùng (tờ, tên chuẩn hóa) chỉ lấy mục đầu."""
    tu = strip_accents(chuoi).split()
    if not tu:
        return []
    thay, out = set(), []
    for to, ds in cac_to:
        for e in ds or []:
            ten = e.get('ten') or ''
            if not all(t in strip_accents(ten) for t in tu):
                continue
            khoa = (str(to), _field_key(ten))
            if khoa in thay:
                continue
            thay.add(khoa)
            out.append({'ten': ten, 'to': str(to), 'tam': list(e.get('tam') or [])})
    out.sort(key=lambda d: (_sort_key(d['to'] + '_0'), strip_accents(d['ten'])))
    return out[:toi_da]


# ---------------------------------------------------------------- hai bộ bản đồ: ghép thửa, so sánh
CENTER_SHIFT_M = 0.5          # m: tâm thửa dịch quá mức này coi là ranh khác


def _differs(a, b):
    """Lý do thửa a (bộ chính) khác thửa b (bộ phụ): loại đất, chủ, diện tích, ranh."""
    ly_do = []
    if (a.get('ma_loai_dat') or '') != (b.get('ma_loai_dat') or ''):
        ly_do.append(f'loại đất {b.get("ma_loai_dat") or "—"} → {a.get("ma_loai_dat") or "—"}')
    if paths.config.chuan_tdp(a.get('chu')) != paths.config.chuan_tdp(b.get('chu')):      # NFC, không phân biệt hoa/thường, khoảng trắng
        ly_do.append(f'chủ "{b.get("chu") or "—"}" → "{a.get("chu") or "—"}"')
    da, db_ = a.get('dien_tich_tinh'), b.get('dien_tich_tinh')
    lech_dt = da is not None and db_ is not None and abs(da - db_) > AREA_DIFF_M2 and abs(da - db_) > AREA_DIFF_RATIO * max(da, db_)
    if lech_dt:
        ly_do.append(f'diện tích {db_:g} → {da:g} m²')
    if a.get('vn2000') and b.get('vn2000'):
        (x1, y1), (x2, y2) = hinh_hoc.tam(a['vn2000']), hinh_hoc.tam(b['vn2000'])
        if ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5 > CENTER_SHIFT_M and not lech_dt:
            ly_do.append('ranh khác (tâm dịch)')
    return ly_do


def merge_two_sets(thua_chinh, thua_phu):
    """
    Ghép thửa bộ chính với bộ phụ trên cùng một tờ: cùng số thửa trước; còn lại theo vị trí (tâm thửa này nằm trong đa giác thửa kia).
    Gắn vào mỗi thửa chính 'doi_ung' = {'so_thua', 'cach': 'so'|'vi_tri', 'khac': [...], 'chu', 'ma_loai_dat', 'dien_tich',
    'dien_tich_tinh', 'so_khac', 'canh_bao'} hoặc None. → danh sách thửa phụ không ghép được (chỉ có ở bộ phụ).
    """
    theo_so = {}
    for u in thua_phu:
        if u.get('so_thua') is not None:
            theo_so.setdefault(u['so_thua'], u)
    con = {id(u): u for u in thua_phu}
    for t in thua_chinh:
        m, cach = None, None
        if t.get('so_thua') is not None and t['so_thua'] in theo_so:
            m, cach = theo_so[t['so_thua']], 'so'
        elif t.get('vn2000'):
            tam = hinh_hoc.tam(t['vn2000'])
            for u in con.values():
                if u.get('vn2000') and (hinh_hoc.diem_trong_da_giac(tam, u['vn2000']) or hinh_hoc.diem_trong_da_giac(hinh_hoc.tam(u['vn2000']), t['vn2000'])):
                    m, cach = u, 'vi_tri'
                    break
        if m is None:
            t['doi_ung'] = None
            continue
        con.pop(id(m), None)
        khac = _differs(t, m)
        t['doi_ung'] = {'so_thua': m.get('so_thua'), 'cach': cach, 'khac': khac, 'chu': m.get('chu') or '',
                        'ma_loai_dat': m.get('ma_loai_dat') or '', 'dien_tich': m.get('dien_tich'), 'dien_tich_tinh': m.get('dien_tich_tinh'),
                        'so_khac': ', '.join(str(x) for x in m.get('so_khac', [])), 'canh_bao': m.get('canh_bao') or ''}
        m['doi_ung'] = {'so_thua': t.get('so_thua'), 'cach': cach, 'khac': khac}       # chiều ngược, để lớp bản phụ lọc "chỉ thửa khác nhau"
    for u in con.values():
        u['doi_ung'] = None
    return list(con.values())


def geojson(thua, bo=''):
    """Thửa đã ghép → FeatureCollection (tọa độ WGS84 [lon, lat]) với thuộc tính để tô màu / tooltip / thẻ thửa.
    bo: mã bộ bản đồ ghi vào thuộc tính; 'doi_ung' là thửa tương ứng ở bộ kia (merge_two_sets) hoặc None."""
    feats = []
    for t in thua:
        if not t.get('wgs84'):
            continue
        ring = [list(p) for p in t['wgs84']] + [list(t['wgs84'][0])]
        feats.append({
            'type': 'Feature',
            'geometry': {'type': 'Polygon', 'coordinates': [ring]},
            'properties': {
                'bo': bo, 'doi_ung': t.get('doi_ung'), 'khac': '; '.join((t.get('doi_ung') or {}).get('khac') or []),
                'to': t['to'], 'so_thua': t['so_thua'] if t['so_thua'] is not None else '',
                'ma_to_thua': t['ma_to_thua'], 'trang_thai': t['trang_thai'], 'mau': t['mau'], 'tdp': t.get('tdp', ''), 'trung_tdp': t.get('trung_tdp', ''),
                'chu': t['chu_xac_minh'] or t['chu_gd1'] or t['chu'] or '', 'chu_ban_do': t['chu'] or '', 'chu_gd1': t['chu_gd1'] or '',
                'sheet_nguon': t['sheet_nguon'], 'ly_do_ra_soat': t['ly_do_ra_soat'],
                'loai_dat': t['ma_loai_dat'] or '', 'loai_dat_gd1': t['loai_dat_gd1'] or '', 'ten_loai_dat_gd1': t['ten_loai_dat_gd1'] or '',
                'dien_tich': t['dien_tich'] if t['dien_tich'] is not None else '', 'dien_tich_tinh': t['dien_tich_tinh'],
                'dien_tich_gd1': t['dien_tich_gd1'] or '', 'dia_chi': t['dia_chi_gd1'] or t['dia_chi'] or '',
                'so_khac': ', '.join(str(x) for x in t.get('so_khac', [])), 'ghi_chu': t.get('ghi_chu', ''),
                'canh_bao': t['canh_bao'] or '', 'tam_lon': t['tam'][0], 'tam_lat': t['tam'][1],
                'da_cap_nhat': t['da_cap_nhat'], 'chu_xac_minh': t['chu_xac_minh'], 'xac_minh': t['xac_minh'],
                'tinh_trang_gcn': t['tinh_trang_gcn'], 'dien_thoai': t['dien_thoai'], 'ghi_chu_cap_nhat': t['ghi_chu_cap_nhat'],
                'cap_nhat_luc': t['cap_nhat_luc'], 'trang_thai_don': t.get('trang_thai_don', ''), 'in_lai': t.get('in_lai', ''),
                'ghi_chu_don': t.get('ghi_chu_don', ''),
            },
        })
    return {'type': 'FeatureCollection', 'features': feats}


def geojson_compact(thua):
    """Thửa đã ghép (merge_parcels) → FeatureCollection chỉ gồm thuộc tính lớp tất cả tờ cần: tô màu, lọc, chú thích nổi, nhãn, mở thửa. Giá trị
    từng khóa như geojson (test giữ hai bên khớp) — thẻ thửa lấy đủ thuộc tính khi trang mở tờ đó. Dùng chung cho máy chủ giao diện
    (ui/api/routers/ban_do.py) và máy chủ trung tâm (trung_tam/ban_do.py)."""
    feats = []
    for t in thua:
        w = t.get('wgs84')
        if not w:
            continue
        feats.append({'type': 'Feature', 'geometry': {'type': 'Polygon', 'coordinates': [[*w, w[0]]]}, 'properties': {
            'to': t['to'], 'so_thua': t['so_thua'] if t['so_thua'] is not None else '', 'ma_to_thua': t['ma_to_thua'],
            'trang_thai': t['trang_thai'], 'mau': t['mau'], 'tdp': t.get('tdp', ''),
            'chu': t['chu_xac_minh'] or t['chu_gd1'] or t['chu'] or '', 'loai_dat': t['ma_loai_dat'] or '',
            'dien_tich': t['dien_tich'] if t['dien_tich'] is not None else '', 'dien_tich_tinh': t['dien_tich_tinh'],
            'tam_lon': t['tam'][0], 'tam_lat': t['tam'][1], 'da_cap_nhat': t['da_cap_nhat'], 'cap_nhat_luc': t['cap_nhat_luc']}})
    return {'type': 'FeatureCollection', 'features': feats}


# ---------------------------------------------------------------- nhãn tờ / bộ của trang (dùng chung hai máy chủ)
def set_name(bo, ma):
    return bo['bo'].get(ma, {}).get('ten', ma or '')


def sheet_number_from_json(so_to):
    return int(so_to) if str(so_to).isdigit() else so_to


def two_level_sheet(tj, so_to):
    """JSON tờ của bộ xã cũ mang số tờ 2 cấp (bản sao nông — JSON nhớ đệm giữ nguyên)."""
    return {**tj, 'to': sheet_number_from_json(so_to)}


_FIELD_SURNAMES = ('nguyễn', 'trần', 'lê', 'phạm', 'vũ', 'đỗ', 'đặng', 'bùi', 'hoàng', 'ngô', 'dương', 'đinh', 'lý')
_FIELD_RE = re.compile(r'^(xứ đồng|đồng|xứ)\b', re.I)
_FIELD_PREFIX_RE = re.compile(r'^(xứ đồng|đồng|xứ)\b\s*', re.I)


def _is_field_name(v):
    """Giá trị thửa có phải tên xứ đồng không (quy tắc khảo sát 12/12/2026 trên 313 tờ Việt Yên):
    bắt đầu bằng 'xứ đồng' / 'đồng' / 'xứ' hoặc đúng 'giữa đồng'; loại tên người mở đầu bằng họ thường."""
    s = (v or '').strip()
    if not s:
        return False
    low = s.lower()
    if low.startswith(_FIELD_SURNAMES):
        return False
    return bool(_FIELD_RE.match(low)) or low == 'giữa đồng'


def _field_key(ten):
    """Khóa gom tên xứ đồng: NFC, chữ thường, bỏ tiền tố 'xứ đồng' / 'đồng' / 'xứ', gộp khoảng trắng."""
    s = _FIELD_PREFIX_RE.sub('', unicodedata.normalize('NFC', ten.strip().casefold()))
    return ' '.join(s.split())


def field_name_of_parcel(thua):
    """Tên xứ đồng từ thửa của tờ đã xuất → [{'ten', 'tam', 'ranh'}] (ranh None: chưa có ranh đa giác).
    Tên lấy từ ghi_chu (tách ';'), chu, dia_chi của thửa — cùng quy tắc khảo sát 12/12/2026; gom theo khóa chuẩn hóa
    (hoa/thường + tiền tố, vd 'Đồng Thóc' / 'ĐỒNG THÓC' / 'Xứ đồng Bãi Cháy' / 'Đồng Bãi Cháy' là một); tên hiện là
    dạng viết thường gặp nhất trong nhóm; tam = tâm có trọng số diện tích của các thửa mang tên (WGS84 [kinh độ, vĩ độ]);
    sắp xếp theo khóa chuẩn hóa để thứ tự ổn định. Dùng khi tờ chưa có lớp xứ đồng từ bộ xuất (tờ xuất trước bản mới)."""
    gom = {}
    for t in thua or []:
        tam = t.get('tam')
        if not tam:
            continue
        vals = [p.strip() for p in (t.get('ghi_chu') or '').split(';') if p.strip()]
        for k in ('chu', 'dia_chi'):
            if (t.get(k) or '').strip():
                vals.append(t[k].strip())
        dt = t.get('dien_tich_tinh') or 0
        w = dt if isinstance(dt, (int, float)) and dt > 0 else 1.0
        for v in vals:
            if not _is_field_name(v):
                continue
            k = _field_key(v)
            if not k:
                continue
            g = gom.setdefault(k, {'ten': Counter(), 'x': 0.0, 'y': 0.0, 'w': 0.0})
            g['ten'][v.strip()] += 1
            g['x'] += tam[0] * w
            g['y'] += tam[1] * w
            g['w'] += w
    ra = []
    for k, g in gom.items():
        ten = sorted(g['ten'].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        ra.append({'ten': ten, 'tam': (round(g['x'] / g['w'], 7), round(g['y'] / g['w'], 7)), 'ranh': None})
    return sorted(ra, key=lambda e: _field_key(e['ten']))


def sheet_label(t, bo, theo_bo, tdp, so_thua_to):
    """'81 (cả 2 bộ)' / '82 (chỉ Vũ Xá)' / '81' + ' · N thửa <TDP>' (V:1341–1347)."""
    co = [m for m in bo['bo'] if t in theo_bo[m]]
    phan = '' if len(bo['bo']) < 2 else f' (cả {len(co)} bộ)' if len(co) == len(bo['bo']) else f' (chỉ {", ".join(set_name(bo, m) for m in co)})'
    return f'{t}{phan}' + (f' · {so_thua_to.get(str(t), 0)} thửa {tdp}' if tdp else '')


def two_level_sheet_label(t, nguon, tdp, so_thua_to):
    """'236 · Đan Hội 60' / '12 · Cẩm Lý' (tờ cũ cùng số) + ' · N thửa <TDP>'."""
    n = nguon[0]
    return f'{t} · {n["xa_cu"]}' + ('' if n['to_cu'] == t else f' {n["to_cu"]}') + (f' · {so_thua_to.get(str(t), 0)} thửa {tdp}' if tdp else '')


def bounds_wgs84(thua):
    """→ [[lat_min, lon_min], [lat_max, lon_max]] cho folium fit_bounds; None nếu không có thửa."""
    pts = [p for t in thua for p in t.get('wgs84', [])]
    if not pts:
        return None
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    return [[min(lats), min(lons)], [max(lats), max(lons)]]


# ---------------------------------------------------------------- file DGN của địa bàn: liệt kê, trạng thái, xóa, tiến độ đọc


def list_dgn(input_dir=None, ban_do_dir=None, ma_bo=None):
    """
    Một bộ bản đồ (ma_bo, mặc định bộ chính; hoặc hai thư mục truyền thẳng cho test).
    → (danh sách file .dgn, danh sách tờ không rõ nguồn). Mỗi file: ten, kich_thuoc (byte), sua_luc (datetime), to (tờ đọc từ file,
    theo trường 'nguon' trong JSON tờ), parcel_status: 'Đã đọc' | 'Chưa đọc' | 'Cần đọc lại' (nội dung .dgn khác lúc đọc — so sha256 'sha_nguon'
    của tờ; tờ không ghi sha thì file .dgn mới hơn lần đọc) | 'Lỗi',
    doc_luc (chuỗi ISO lần đọc mới nhất), loi (danh sách thông báo lỗi của các tờ). Tờ không rõ nguồn: JSON tờ mà file nguồn không còn.
    """
    if input_dir is None or ban_do_dir is None:
        tm = _set_dir(ma_bo)
        input_dir, ban_do_dir = input_dir or tm['DGN'], ban_do_dir or tm['JSON']
    input_dir, ban_do_dir = Path(input_dir), Path(ban_do_dir)
    theo_nguon = {}
    if ban_do_dir.exists():
        for pj in ban_do_dir.glob('*.json'):
            try:
                tj = json.loads(pj.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            theo_nguon.setdefault(tj.get('nguon') or '', []).append(
                {'to': pj.stem, 'xuat_luc': tj.get('xuat_luc') or '', 'loi': tj.get('loi') or '', 'so_thua': (tj.get('thong_ke') or {}).get('so_da_giac', 0),
                 'sha': tj.get('sha_nguon') or ''})
    files = sorted(input_dir.glob('*.dgn'), key=lambda p: p.name.lower()) if input_dir.exists() else []
    from kho import to_ban_do as tb                  # luật trạng thái dùng chung với máy chủ trung tâm
    from kho.drive_rest import sha256_tep

    def _sha(f, sua_luc):
        """sha256 của .dgn chỉ khi cần: tờ của nó có ghi sha_nguon (đọc từ 04/11/2026) và file sửa sau lần đọc — chép / kéo dữ liệu về
        máy đổi giờ sửa mà nội dung giữ nguyên, so sha thì vẫn "Đã đọc" (trước chỉ so giờ: 01/11/2026 kéo Cẩm Lý từ Drive về, cả bộ
        báo "Cần đọc lại"). Tờ đọc trước đó không có sha_nguon → so giờ như cũ."""
        ds = theo_nguon.get(f.name) or []
        if not any(t['sha'] for t in ds):
            return None
        try:
            moi_hon = sua_luc > datetime.fromisoformat(max(t['xuat_luc'] for t in ds))
        except ValueError:
            moi_hon = True
        return sha256_tep(f) if moi_hon else None

    ds_file = []
    for f in files:
        st = f.stat()
        sua_luc = datetime.fromtimestamp(st.st_mtime)
        ds_file.append((f.name, st.st_size, sua_luc, _sha(f, sua_luc)))
    return tb.xep_dgn(ds_file, theo_nguon)


def delete_sheet(so_to, ban_do_dir=None, ma_bo=None):
    """Xóa JSON và raw của một tờ trong một bộ. → số file đã xóa."""
    ban_do_dir = Path(ban_do_dir) if ban_do_dir else _set_dir(ma_bo)['JSON']
    n = 0
    for p in (ban_do_dir / f'{so_to}.json', ban_do_dir / 'raw' / f'{so_to}.raw.json'):
        if p.exists():
            p.unlink()
            n += 1
    return n


def read_progress(log):
    """
    Đọc log của xuat_ban_do.py → {'giai_doan': 1|2|0, 'xong': i, 'tong': n, 'dong': dòng mô tả hiện tại, 'to_xong': [tờ đã dựng xong]}.
    Giai đoạn 1 đọc từng file qua MicroStation ("[i/n] [file] tờ X"), giai đoạn 2 dựng thửa ("  [i/n] tờ X (file): …").
    """
    gd, xong, tong, dong, to_xong = 0, 0, 0, '', []
    for ln in (log or '').splitlines():
        s = ln.strip()
        if s.startswith('GIAI ĐOẠN 1'):
            gd, xong, tong = 1, 0, 0
        elif s.startswith('GIAI ĐOẠN 2'):
            gd, xong, tong = 2, 0, 0
        elif s.startswith('[') and ']' in s:
            a, _, b = s[1:s.index(']')].partition('/')
            if a.isdigit() and b.isdigit():
                xong, tong, dong = int(a), int(b), s
                if gd == 2 and '✗' not in s:
                    phan = s[s.index(']') + 1:].strip()
                    if phan.startswith('tờ '):
                        to_xong.append(phan[3:].split(' ', 1)[0])
        elif s.startswith('XONG'):
            dong = s
    if gd == 1 and xong and ' — phiên ' not in dong:
        xong -= 1                       # tuần tự: dòng "[i/n]" in ra lúc bắt đầu file i → mới xong i-1; song song in khi xong (có "— phiên k")
    return {'giai_doan': gd, 'xong': xong, 'tong': tong, 'dong': dong, 'to_xong': to_xong}


# ---------------------------------------------------------------- thông báo khi đọc .dgn: pha, câu cho người dùng, kết quả, log gọn
# Đọc từ log của xuat_ban_do.py. Log giữ nguyên dòng gốc; chỉ phần hiện lên giao diện được viết lại thành câu thường.
READ_PHASES = (('doc', 'Đọc (MicroStation)'), ('dung', 'Dựng thửa'))
READ_FILE_RE = re.compile(r'^\[(\d+)/(\d+)\] \[(.+?)\] tờ (\S+)')                      # giai đoạn 1: "[i/n] [dc79.dgn] tờ 79 (ứng viên …)"
BUILD_SHEET_RE = re.compile(r'^(?:\[\d+/\d+\] )?tờ (\S+) \((.+?)\): level "[^"]*", (\d+) thửa, (\d+) có số thửa(?:.*?, (\d+) cảnh báo)?'
                        r'(?:.*?, tờ ghi (\d+) thửa(?: \(thiếu (\d+) số, (\d+) số mới, (\d+) không số, (\d+) trùng\))?)?')
BUILD_ERROR_RE = re.compile(r'^(?:\[\d+/\d+\] )?✗ tờ (\S+) \((.+?)\): (.+)$')
DONE_RE = re.compile(r'^XONG: (\d+)/(\d+) tờ')
ERROR_HINTS = (('không đoán được số tờ', 'đổi tên file cho có số tờ (dc79.dgn), hoặc tải lại riêng file đó và gõ ô Số tờ'),
             ('không có đoạn nào làm ranh', 'mở file trong MicroStation kiểm tra: file trống, chỉ có khung tờ, hoặc nhầm file'),
             ('MicroStation đang mở', ''),               # câu của doc_dgn.MicroStationDangMo đã nói cách đóng / Hủy / Task Manager
             ('không phải Windows', 'đọc ở máy Windows có MicroStation V8i (tờ đọc xong chép thư mục ban_do/<bộ>/ sang)'),
             ('thiếu thư viện pywin32', ''),
             ('MicroStation', 'kiểm MicroStation V8i trên máy này (mở tay được không, còn giấy phép không) rồi đọc lại'),
             ('Không có file .dgn', 'tải file .dgn lên bộ này trước'))


def _short_number(n):
    return f'{n:,}'.replace(',', '.')


def read_job(argv):
    """argv của việc Đọc bản đồ (runner.status()['argv']) → (mã bộ, [tên file .dgn] | None = mọi file của bộ)."""
    argv, ma_bo, ten, i = list(argv), None, None, 0
    while i < len(argv):
        if argv[i] == '--bo' and i + 1 < len(argv):
            ma_bo, i = argv[i + 1], i + 2
        elif argv[i] == '--dgn':
            ten, i = [], i + 1
            while i < len(argv) and not argv[i].startswith('--'):
                ten.append(re.split(r'[\\/:]', argv[i])[-1])
                i += 1
        else:
            i += 1
    return ma_bo, ten


def read_status(log):
    """Log lần đọc đang chạy → {'pha': 'doc'|'dung', 'dai_pha': '● Đọc (MicroStation) → ○ Dựng thửa', 'cau': câu nói đang làm gì,
    'ti_le': 0..1 khi đếm được (đọc file i/N, dựng tờ i/N) | None — pha không đếm được thì không vẽ thanh đứng 0 % hay đầy 100 %}."""
    from core.tien_trinh import bieu_tuong
    pha, con = 'doc', 'ms'
    for ln in (log or '').splitlines():
        s = ln.strip()
        if s.startswith('GIAI ĐOẠN 1'):
            pha, con = 'doc', 'ms'
        elif s.startswith('GIAI ĐOẠN 2'):
            pha, con = 'dung', ''
        elif s.startswith('XONG'):
            pha, con = 'dung', 'xong'
        elif 'khởi động MicroStation' in s:
            con = 'ms_mo'
        elif s.startswith('MicroStation đã mở file') or 'sẵn sàng (ustation' in s:
            con = 'quet'
    td = read_progress(log)
    ti_le = td['xong'] / td['tong'] if td['tong'] and td['giai_doan'] == {'doc': 1, 'dung': 2}.get(pha) else None
    if pha == 'doc':
        m = READ_FILE_RE.match(td['dong']) if td['giai_doan'] == 1 else None
        if m and ' — phiên ' in td['dong']:         # song song: dòng "[i/n]" in lúc file xong
            cau = f'MicroStation đang đọc {m[2]} file song song — xong {td["xong"]}/{m[2]}'
        elif m and con != 'ms_mo':
            cau = f'Đang đọc {m[3]} (tờ {m[4]}) — file {m[1]}/{m[2]}'
        else:
            cau = 'Đang mở MicroStation ngầm (lần đầu mất khoảng 30 giây)…' + (f' rồi đọc {m[3]}' if m else '')
    elif con == 'xong':
        cau, ti_le = 'Dựng thửa xong, đang kết thúc…', None
    else:
        to = read_result(log)['to']
        cau = ((f'Đang dựng thửa — xong {td["xong"]}/{td["tong"]} tờ' if td['tong'] else 'Đang dựng thửa…')
               + (f' · tờ {to[-1]["to"]}: {_short_number(to[-1]["so_thua"])} thửa' if to else ''))
    hien = len(READ_PHASES) if con == 'xong' else [k for k, _ in READ_PHASES].index(pha)
    dai = ' → '.join(f'{bieu_tuong("xong" if j < hien else "dang" if j == hien else "chua")} {ten}' for j, (_, ten) in enumerate(READ_PHASES))
    return {'pha': pha, 'dai_pha': dai, 'cau': cau, 'ti_le': ti_le}


def _read_error(ten, ly_do):
    return {'ten': ten, 'ly_do': ly_do, 'goi_y': next((g for k, g in ERROR_HINTS if k in ly_do), '')}


def read_result(log):
    """Log lần đọc → {'to': [{'to', 'file', 'so_thua', 'co_so', 'canh_bao', 'tong_ghi', 'thieu', 'so_moi', 'khong_so', 'trung', 'loi'}]
    (tờ dựng xong, theo thứ tự xong; tong_ghi: "Tổng số thửa" ghi dưới khung tờ, None nếu tờ không ghi; thieu / so_moi / khong_so /
    trung: tách độ lệch so với tong_ghi — xuat_ban_do.lech_so_ghi, None khi log không có), 'loi': [{'ten',
    'ly_do', 'goi_y'}] (file / tờ lỗi, dòng cuối traceback), 'ok', 'tong' (dòng XONG; None khi script chưa tới đó), 'huy': bool}."""
    from core.tien_trinh import RE_LOI_PY
    to, loi, ok, tong, huy = [], [], None, None, False
    gd, file_dang, to_dang, traceback = 0, '', '', False
    for ln in (log or '').splitlines():
        s = ln.strip()
        if s.startswith('GIAI ĐOẠN 1'):
            gd = 1
        elif s.startswith('GIAI ĐOẠN 2'):
            gd = 2
        elif m := DONE_RE.match(s):
            ok, tong = int(m[1]), int(m[2])
        elif s == '--- đã dừng theo yêu cầu ---':
            huy = True
        elif s.startswith('Không có file .dgn'):
            loi.append(_read_error('Đọc bản đồ', s))
        elif s.startswith('✗ Máy này'):                 # doc_dgn.co_the_doc: lỗi chung của lượt đọc, không gắn vào file nào
            loi.append(_read_error('Đọc bản đồ', s[2:]))
        elif s.startswith('Traceback'):
            traceback = True
        elif traceback and RE_LOI_PY.match(s):
            from core import thong_bao
            loi.append(_read_error('Lỗi chương trình', thong_bao.cau_chuoi(s)))   # bỏ tên lớp lỗi Python (03/11/2026)
        elif gd == 1 and (m := READ_FILE_RE.match(s)):
            file_dang, to_dang = m[3], m[4]
        elif gd == 2 and (m := BUILD_SHEET_RE.match(s)):
            to.append({'to': m[1], 'file': m[2], 'so_thua': int(m[3]), 'co_so': int(m[4]), 'canh_bao': int(m[5] or 0),
                       'tong_ghi': int(m[6]) if m[6] else None,
                       **{k: int(m[i]) if m[i] else None for i, k in enumerate(('thieu', 'so_moi', 'khong_so', 'trung'), 7)}, 'loi': ''})
            if '✗' in s:                                # dựng lại tuần tự: lỗi in cùng dòng
                to[-1]['loi'] = s.split('✗', 1)[1].strip()
                loi.append(_read_error(f'Tờ {m[1]} ({m[2]})', to[-1]['loi']))
        elif gd == 2 and (m := BUILD_ERROR_RE.match(s)):
            loi.append(_read_error(f'Tờ {m[1]} ({m[2]})', m[3]))
        elif s.startswith('✗ '):
            if gd == 2 and to:
                to[-1]['loi'] = s[2:]
                ten = f'Tờ {to[-1]["to"]} ({to[-1]["file"]})'
            elif file_dang:
                ten = file_dang + (f' (tờ {to_dang})' if to_dang not in ('', 'None') else '')
            else:
                ten = 'Đọc bản đồ'
            loi.append(_read_error(ten, s[2:]))
    return {'to': to, 'loi': loi, 'ok': ok, 'tong': tong, 'huy': huy}


def result_summary(kq, ma_thoat):
    """Kết quả read_result + mã thoát → (câu một dòng, mức 'success'|'warning'|'error') cho khung kết quả và thông báo nổi."""
    to, so_loi = kq['to'], len(kq['loi'])
    thua = (f'{_short_number(sum(t["so_thua"] for t in to))} thửa ({_short_number(sum(t["co_so"] for t in to))} có số)'
            + (f', {_short_number(sum(t["canh_bao"] for t in to))} cảnh báo' if any(t['canh_bao'] for t in to) else ''))
    tong = kq['tong'] if kq['tong'] is not None else len(to)
    if kq['huy']:
        cau = 'Đã hủy' + (f' — {len(to)} tờ dựng xong trước đó vẫn giữ' if to else '')
    elif not to:
        cau = 'Không đọc được tờ nào' + (' — xem Log' if ma_thoat and not so_loi else '')
    elif len(to) == 1 and tong == 1:
        cau = f'Đọc xong tờ {to[0]["to"]}: {thua}'
    else:
        cau = f'Đọc xong {len(to)}/{tong} tờ: {thua}'
    if so_loi:
        cau += f' · {so_loi} lỗi (xem bên dưới)'
    muc = 'error' if not to and not kq['huy'] else 'warning' if so_loi or ma_thoat or kq['huy'] else 'success'
    return cau, muc


def compact_log(log):
    """Log lần đọc chỉ còn dòng mốc và dòng lỗi / cảnh báo: GIAI ĐOẠN, [i/n], ✗ / ⚠, XONG, khởi động MicroStation,
    traceback, dòng kết thúc — bỏ dòng chi tiết (đã quét N phần tử, phiên MicroStation, bỏ qua phần tử lỗi…)."""
    from core.tien_trinh import RE_LOI_PY
    out = []
    for ln in (log or '').splitlines():
        s = ln.strip()
        if (s.startswith(('GIAI ĐOẠN', 'XONG', '---', 'Traceback', 'Không có file')) or re.match(r'\[\d+/\d+\]', s) or '✗' in s
                or '⚠' in s or 'khởi động MicroStation' in s
                or RE_LOI_PY.match(s)):
            out.append(ln)
    return '\n'.join(out)
