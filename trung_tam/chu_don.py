"""Thông tin chủ theo đơn đăng ký đất đai đã lưu trên máy chủ trung tâm (17/11/2026 — trang Nhập đơn của bản web có nốt phần của bản
trên máy; người dùng chốt 14/11/2026: Thông tin chủ = NGƯỜI ĐANG SỬ DỤNG, tức người khai đơn).

- Lưu đơn tự điền (dien_chu): thửa của đơn ở bốn sheet cần quy chủ mà ô "Thông tin chủ" còn trống nhận họ tên trên đơn; Lưu thay đổi đổi
  theo tên mới, thửa bỏ khỏi đơn và Hủy đơn trả ô về giá trị trước (chỉ khi ô vẫn đúng tên đơn này đã điền). Quy tắc là core/don_chu.tinh
  — đúng hàm của bản trên máy; `don_dkdd.dien_chu` giữ {'ten', 'thua': {mã: giá trị trước}} như 'dien_chu' của sổ đơn trên máy.
- Báo lệch chủ: số thửa của đơn có Thông tin chủ (đã có tên) khác họ tên trên đơn (core/doi_chieu_chu.dem_lech).
- Bảng Đối chiếu chủ (bang, dung_ten_don, giu_nguyen): core/doi_chieu_chu.lap_bang trên mọi đơn chưa hủy của địa bàn; "Giữ nguyên" nhớ
  ở bảng doi_chieu_giu (thay nhap_don/doi_chieu_chu.json của máy).

Không có chỗ lưu thứ hai: danh sách phân loại = Bước 1 + quy chủ của trang Bản đồ (ban_do.du_lieu cả xã), mọi lần ghi ô Thông tin chủ đi
qua ban_do.ghi_quy_chu_sua (bảng quy_chu_sua, cột 'Thông tin chủ' — nhật ký trước / sau, sự kiện 'quy_chu', khóa theo thửa); day_len kéo
về nhật ký quy chủ của máy quản trị như quy chủ trên Bản đồ. Thửa của đơn: đơn làm ở trang Nhập đơn (form.than) và đơn điện thoại Bá Nin
Quét gửi (form.form). Tuyến: routers/don_dkdd.py (lưu / hủy đơn), routers/doi_chieu_chu.py."""

import hashlib

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam.loi import LoiApi

COT = 'Thông tin chủ'
MA = 'Mã tờ-thửa'                       # quy_chu.COT_MA
CAU_CHUA_CO_BUOC1 = 'Địa bàn chưa có danh sách phân loại Bước 1 trên máy chủ trung tâm — chưa có gì để đối chiếu.'


def loi():
    """→ (core.ban_do, core.don_chu, core.doi_chieu_chu, nhap_don_form.sach) của mã dùng chung với giao diện trên máy."""
    BD = BDT.loi()[0]
    from core import doi_chieu_chu, don_chu
    from core.nhap_don_form import sach
    return BD, don_chu, doi_chieu_chu, sach


def _gon(v):
    return ' '.join(str(v if v is not None else '').split())


def thua_cua(don):
    """[{'to', 'thua'}] của một đơn đã lưu (dòng trống cả tờ lẫn thửa bỏ). Đơn làm ở trang Nhập đơn: form.than = {mau, du_lieu} như thân
    dựng đơn (mẫu nhiều thửa: du_lieu.cac_thua). Đơn điện thoại Bá Nin Quét gửi: form.form (LandFormJson — parcel / parcels {sheet,
    number})."""
    f = don.form or {}
    than = f.get('than')
    if isinstance(than, dict) and isinstance(than.get('du_lieu'), dict):
        dl = than['du_lieu']
        cap = [(t.get('to'), t.get('thua')) for t in (dl.get('cac_thua') or [] if don.mau == 'nnN' else [dl]) if isinstance(t, dict)]
    else:
        dt = f.get('form') if isinstance(f.get('form'), dict) else {}
        cap = [(t.get('sheet'), t.get('number')) for t in (dt.get('parcels') or [] if don.mau == 'nnN' else [dt.get('parcel')])
               if isinstance(t, dict)]
    return [{'to': _gon(a), 'thua': _gon(b)} for a, b in cap if _gon(a) or _gon(b)]


def _ma_cua(BD, sach):
    return lambda to, thua: BD.ma_to_thua(sach(to), sach(thua)) if to and thua else ''


def dem_ngoai_ds(phien, db_id, cac):
    """Số thửa trên các đơn `cac` KHÔNG có trong danh sách phân khai Bước 1 (cả xã) — dòng đáy cột Theo ngày của trang Nhập đơn (20/11/2026,
    người dùng: "hiển thị thêm số lượng không trùng ds phân khai", chọn "Không có trong danh sách"). Thửa thiếu tờ hoặc số thửa cũng tính
    (không ghép được). Địa bàn chưa có Bước 1 trên máy chủ → None (không hiện). Danh sách đọc qua ban_do.du_lieu (nhớ theo mốc)."""
    BD, _, _, sach = loi()
    dl = BDT.du_lieu(phien, db_id, '')
    if not dl['dot']:
        return None
    ma_cua = _ma_cua(BD, sach)
    return sum(1 for d in cac for t in thua_cua(d) if (ma_cua(t['to'], t['thua']) or None) not in dl['gd1'])


def _ghi(phien, ai, db_id, dong):
    """Các dòng nhật ký quy chủ (core: cột Thông tin chủ, Cũ → Mới) → quy_chu_sua qua chỗ ghi chung của trang Bản đồ."""
    for d in dong:
        BDT.ghi_quy_chu_sua(phien, ai, db_id, d[MA], {'TDP': d['TDP'], 'Phiên': d['Phiên'], 'Sheet': d['Sheet']},
                            truoc={COT: d['Cũ']}, sau={COT: d['Mới']})


# ------------------------------------------------------------------------------------------------------------ lưu / hủy đơn
def dien_chu(phien, ai, don, xoa=False):
    """Sau khi lưu đơn `don` (mới / cập nhật; đã flush) hoặc hủy (xoa): tự điền / đổi tên / trả ô Thông tin chủ theo core/don_chu.tinh rồi
    ghi `don.dien_chu`. → {'dien': số thửa vừa điền / đổi tên, 'tra': số thửa trả về giá trị trước, 'lech': số thửa có Thông tin chủ
    khác họ tên trên đơn}. Địa bàn chưa có Bước 1 trên máy chủ, đơn không đọc được tờ / thửa → không ghi gì. Khóa các thửa liên quan
    (theo thứ tự mã) trước khi đọc giá trị — cùng khóa với thẻ thửa trang Bản đồ."""
    BD, DCH, DC, sach = loi()
    ma_cua = _ma_cua(BD, sach)
    cu = don.dien_chu
    thua = [] if xoa else [m for t in thua_cua(don) if (m := ma_cua(t['to'], t['thua']))]
    kq = {'dien': 0, 'tra': 0, 'lech': 0}
    if not thua and not cu:
        return kq
    for ma in sorted({*thua, *((cu or {}).get('thua') or {})}):
        BDT.khoa_thua(phien, don.dia_ban_id, ma)
    dl = BDT.du_lieu(phien, don.dia_ban_id, '')
    if not dl['dot']:
        return kq
    ten = '' if xoa else don.ho_ten
    tinh, dong = DCH.tinh(dl['gd1'], dl['dot'], cu, thua, ten)
    _ghi(phien, ai, don.dia_ban_id, dong)
    don.dien_chu = tinh['dien_chu']
    moi = {d[MA]: {**dl['gd1'][d[MA]], COT: d['Mới']} for d in dong}        # ô vừa ghi: so lệch trên giá trị mới, không đọc lại cả xã
    xem = {m: moi.get(m) or dl['gd1'][m] for m in thua if m in dl['gd1']}
    return {'dien': len(tinh['dien']), 'tra': len(tinh['tra']), 'lech': DC.dem_lech(thua, ten, xem)}


# ------------------------------------------------------------------------------------------------------------ bảng Đối chiếu chủ
def _bam(khoa):
    return hashlib.sha256(khoa.encode('utf-8')).hexdigest()


class _DaGiu:
    """Các dòng đã Giữ nguyên của địa bàn cho doi_chieu_chu.lap_bang (`khóa in giu`): bảng doi_chieu_giu giữ sha256 của khóa."""

    def __init__(self, bam):
        self.bam = bam

    def __contains__(self, khoa):
        return _bam(khoa) in self.bam


def bang(phien, db_id, ai=None):
    """(dòng lệch, số dòng đã Giữ nguyên bị ẩn, dữ liệu ghép) — mọi đơn chưa hủy của địa bàn so với Thông tin chủ của danh sách phân loại
    (Bước 1 + quy chủ, cả xã). Địa bàn chưa có Bước 1 trên máy chủ → 422. `ai` không phải quản trị viên: chỉ đơn do người đó lưu (đơn
    của ai người đó thấy — routers/don_dkdd.loc_nguoi, 17/11/2026)."""
    BD, _, DC, sach = loi()
    dl = BDT.du_lieu(phien, db_id, '')
    if not dl['dot']:
        raise LoiApi(422, 'chua_co_buoc_1', CAU_CHUA_CO_BUOC1)
    cau = select(M.DonDkdd).where(M.DonDkdd.dia_ban_id == db_id, M.DonDkdd.trang_thai != 'huy')
    if ai is not None and not ai.la_admin:
        cau = cau.where(M.DonDkdd.nguoi_dung_id == ai.nguoi.id)
    cac = phien.execute(cau.order_by(M.DonDkdd.id)).scalars()
    don_ds = [(d.ngay_luu.isoformat(), {'id': str(d.id), 'ho_ten': d.ho_ten, 'thua': thua_cua(d), 'ma': d.ma, 'thon': d.thon}) for d in cac]
    giu = _DaGiu(set(phien.execute(select(M.DoiChieuGiu.bam).where(M.DoiChieuGiu.dia_ban_id == db_id)).scalars()))
    dong, an = DC.lap_bang(don_ds, dl['gd1'], _ma_cua(BD, sach), giu)
    return dong, an, dl


def ra_bang(phien, db_id, ai=None):
    """Khuôn GET /api/nhap-don/doi-chieu-chu của 8501: dòng lệch, số theo kiểu lệch, số dòng đã Giữ nguyên, nhãn kiểu."""
    DC = loi()[2]
    dong, an, _ = bang(phien, db_id, ai)
    dem = {k: 0 for k in DC.KIEU}
    for d in dong:
        dem[d['kieu']] += 1
    return {'dong': dong, 'dem': dem, 'da_giu': an, 'kieu': DC.KIEU}


def _chon(dong, ids):
    """Dòng của bảng hiện tại có id trong ids (dòng đã đổi / đã hết lệch từ lúc trang đọc: bỏ qua)."""
    co = set(ids)
    return [d for d in dong if d['id'] in co]


def dung_ten_don(phien, ai, db_id, ids):
    """Ghi họ tên trên đơn vào ô Thông tin chủ của các dòng chọn (một dòng hay áp hàng loạt). Hai dòng khác tên cùng một thửa → 422, chưa
    ghi gì. Khóa các thửa rồi lập lại bảng: ô người khác vừa sửa thì ghi theo giá trị mới nhất, dòng đã hết lệch bỏ qua. Ghi đè hẳn — hủy
    đơn sau đó không trả ô về tên cũ. → {'so_thua', 'bo_qua'}."""
    DC = loi()[2]
    dong, _, dl = bang(phien, db_id, ai)
    chon = _chon(dong, ids)
    ten_thua = {}
    for d in chon:
        ten_thua.setdefault(d['ma_thua'], set()).add(DC.chuan(d['ten_don']))
    trung = sorted(m for m, t in ten_thua.items() if len(t) > 1)
    if trung:
        raise LoiApi(422, 'nhieu_ten', f'Thửa {", ".join(trung[:5])} có nhiều đơn khác tên đang được chọn cùng lúc — chọn một tên cho mỗi thửa.')
    for ma in sorted(ten_thua):
        BDT.khoa_thua(phien, db_id, ma)
    dong, _, dl = bang(phien, db_id, ai)
    chon = _chon(dong, ids)
    ghi = DC.dong_ghi(dl['dot'], chon)
    _ghi(phien, ai, db_id, ghi)
    return {'so_thua': len(ghi), 'bo_qua': len(set(ids)) - len(chon)}


def giu_nguyen(phien, ai, db_id, ids):
    """Đánh dấu đã xem, giữ Thông tin chủ hiện tại: dòng không hiện lại cho tới khi tên trên đơn hay Thông tin chủ đổi.
    → {'so_dong' (dòng mới giữ), 'bo_qua'}."""
    DC = loi()[2]
    dong, _, _ = bang(phien, db_id, ai)
    chon = _chon(dong, ids)
    n = 0
    for bam, ma in {_bam(DC.khoa_giu(d['ma_thua'], d['ten_don'], d['chu_hien'])): d['ma_thua'] for d in chon}.items():
        n += phien.execute(pg_insert(M.DoiChieuGiu).values(dia_ban_id=db_id, bam=bam, ma_to_thua=ma, nguoi_dung_id=ai.nguoi.id)
                           .on_conflict_do_nothing(index_elements=['dia_ban_id', 'bam']).returning(M.DoiChieuGiu.id)).scalar() is not None
    if n:
        nhat_ky.ghi(phien, ai, 'giu_nguyen', 'doi_chieu_chu', sau={'so_dong': n, 'thua': sorted({d['ma_thua'] for d in chon})[:50]},
                    dia_ban_id=db_id)
    return {'so_dong': n, 'bo_qua': len(set(ids)) - len(chon)}
