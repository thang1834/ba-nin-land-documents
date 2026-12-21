"""Lịch sử thao tác và Hoàn tác ở trang Tiếp nhận (CN-11, 29/11/2026 — docs/ke-hoach-cai-thien.md).

Lịch sử: các dòng nhat_ky của hồ sơ (doi_tuong 'tn_ho_so'), gộp theo lượt (một lần ghi — trung_tam/lich_su.py), mới nhất trước; lượt xem
ảnh không tính. Bản Python và cửa Rust ghi cùng các dòng đó nên khung Lịch sử đủ thao tác dù tuyến nào chạy.

Hoàn tác: trả hồ sơ về đúng như trước thao tác GẦN NHẤT của người (lượt mới nhất có người làm, chưa hoàn tác, không phải chính một lần
hoàn tác) — bấm tiếp thì lùi tiếp từng thao tác. Hàng trước / sau lấy ở bảng tn_lich_su do trigger của CSDL ghi (migration
c5e1a9d3f7b2) nên đúng với mọi đường sửa. Việc nền của máy chủ (tự dò thẻ GT, tự đọc mã bìa) không phải "thao tác gần nhất" nhưng vẫn
được tính khi so: ô / trang thao tác đó đổi mà nay khác (đã đổi tiếp) → 409 da_doi_sau, không ghi gì.

Không hoàn tác: hồ sơ Đã chuyển vào OCR (Thu hồi nếu cần sửa), hồ sơ đã dọn ảnh, lần Chuyển vào OCR, Thu hồi (kể cả lần điện thoại tự
thu hồi khi gửi thêm trang), tạo hồ sơ, dọn ảnh, thao tác làm trước khi có bảng tn_lich_su; trang đã xóa mà ảnh không còn trong kho tệp.
Hoàn tác lần Hủy: như Hủy, chỉ người gửi + quản trị viên. Trang bị bỏ — vì hoàn tác hay xóa thường — giữ khóa `op` đã dùng
(trang_da_bo): điện thoại mất phản hồi rồi gửi lại cùng op (hàng đợi gửi lại tới 24 giờ) thì trang không hiện lại. Chính lần hoàn tác vào nhật ký ('hoan_tac', sau.luot = lượt đã trả), nguồn
'khoi_phuc'."""

from datetime import datetime

from sqlalchemy import func, select, text

from trung_tam import lich_su, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky_xem as NKX
from trung_tam import tiep_nhan as TN
from trung_tam.loi import LoiApi

HOAN_TAC_DUOC = ('them_trang', 'xoa_trang', 'xoay_trang', 'sua_trang', 'doi_nhom', 'nan_trang', 'sua_ma', 'doi_thon', 'chep_gt', 'mo_lai',
                 'hoan_tat', 'huy')
TU_DONG = ('tu_do_gt', 'goi_y_ma')               # việc nền của máy chủ: hiện trong lịch sử, không phải thao tác để hoàn tác
BO_QUA = ('xem_giay_to',)
SO_DONG = 400                                    # số dòng nhật ký mới nhất của hồ sơ đọc cho khung Lịch sử
COT_HO_SO = ('thon', 'ma', 'khoa_ma', 'ma_nguon', 'can_kiem', 'ly_do_kiem', 'trang_thai', 'mo_lai', 'hoan_tat_luc', 'gt_chep_tu')
COT_TRANG = ('loai', 'stt', 'tep_id', 'rong', 'cao', 'xoay', 'goc', 'canh_bao', 'op')
COT_GIO = ('hoan_tat_luc', 'tao_luc')
TEN_RIENG = {'them': 'Tạo hồ sơ'}
KHONG_DUOC = {
    'them': 'Tạo hồ sơ không hoàn tác được — bấm Hủy hồ sơ nếu không cần.',
    'chuyen': 'Lần Chuyển vào OCR không hoàn tác được.',
    'thu_hoi': 'Thu hồi không hoàn tác được — bấm Chuyển vào OCR để chuyển lại.',
}
CAU_DA_CHUYEN = 'Hồ sơ đã chuyển vào OCR — không hoàn tác được (Thu hồi nếu cần sửa).'
CAU_DA_DON = 'Ảnh của hồ sơ đã được dọn — không hoàn tác được.'
CAU_CU = 'Thao tác này làm trước khi có Hoàn tác — không hoàn tác được.'
CAU_CHUA_CO = 'Chưa có thao tác nào để hoàn tác.'
VIEC_TRANG = {'doi_loai': 'đổi GCN ↔ GT', 'len': 'lên một chỗ', 'xuong': 'xuống một chỗ'}


def ten(hanh_dong):
    return TEN_RIENG.get(hanh_dong) or NKX.TEN_HANH_DONG.get(hanh_dong, hanh_dong)


def _nhom(phien, h):
    """Các lượt của hồ sơ, mới nhất trước: [{luot, dong: [NhatKy cũ → mới]}]."""
    N = M.NhatKy
    ds = phien.execute(select(N).where(N.doi_tuong == TN.DOI_TUONG, N.doi_tuong_id == str(h.id), N.hanh_dong.not_in(BO_QUA))
                       .order_by(N.id.desc()).limit(SO_DONG)).scalars().all()
    cac, theo = [], {}
    for d in ds:
        if d.luot not in theo:
            theo[d.luot] = {'luot': d.luot, 'dong': []}
            cac.append(theo[d.luot])
        theo[d.luot]['dong'].insert(0, d)
    return cac


def _da_hoan_tac(cac):
    return {d.sau.get('luot') for g in cac for d in g['dong'] if d.hanh_dong == 'hoan_tac' and isinstance(d.sau, dict)}


def _gan_nhat(cac):
    """Lượt sẽ được hoàn tác: mới nhất có người làm, không phải lần hoàn tác, chưa bị hoàn tác — None khi không có."""
    da = _da_hoan_tac(cac)
    for g in cac:
        hd = [d.hanh_dong for d in g['dong']]
        if 'hoan_tac' in hd or g['luot'] in da:
            continue
        if all(d.nguoi_dung_id is None for d in g['dong']) or all(x in TU_DONG for x in hd):
            continue
        return g
    return None


def _ly_do(phien, ai, h, g):
    """Chữ vì sao lượt g không hoàn tác được — '' khi được."""
    if g is None:
        return CAU_CHUA_CO
    if h.trang_thai == 'da_chuyen':
        return CAU_DA_CHUYEN
    if (h.chuyen or {}).get('don_anh'):
        return CAU_DA_DON
    for d in g['dong']:
        if d.hanh_dong not in HOAN_TAC_DUOC and d.hanh_dong not in TU_DONG:
            return KHONG_DUOC.get(d.hanh_dong) or f'{ten(d.hanh_dong)} không hoàn tác được.'
    if any(d.hanh_dong == 'huy' for d in g['dong']) and not TN.xoa_duoc(ai, h):
        return 'Chỉ người gửi hồ sơ này hoặc quản trị viên mới hoàn tác lần hủy được.'
    L = M.TnLichSu
    if not phien.execute(select(func.count()).where(L.ho_so_id == h.id, L.luot == g['luot'])).scalar():
        return CAU_CU
    return ''


def _chi_tiet(d, nhan_trang):
    t = d.truoc if isinstance(d.truoc, dict) else {}
    s = d.sau if isinstance(d.sau, dict) else {}
    trang = nhan_trang.get(s.get('trang', t.get('trang')), '')
    hd = d.hanh_dong
    if hd == 'them':
        return s.get('thon') or ''
    if hd == 'them_trang':
        return ' '.join(x for x in (f"{s.get('loai', '')} {s.get('stt', '')}".strip(), '(thay trang cũ)' if s.get('thay') else '',
                                    '— từ file' if s.get('may_tinh') else '') if x)
    if hd == 'xoa_trang':
        return f"{t.get('loai', '')} {t.get('stt', '')}".strip()
    if hd == 'xoay_trang':
        return ' · '.join(x for x in (trang, f"{s.get('xoay', 0)}°") if x)
    if hd == 'sua_trang':
        return ' · '.join(x for x in (trang, VIEC_TRANG.get(s.get('viec'), '')) if x)
    if hd == 'nan_trang':
        return ' · '.join(x for x in (trang, 'lấy lại ảnh gốc' if s.get('goc') is None else '') if x)
    if hd == 'sua_ma':
        return f"{t.get('ma') or '(trống)'} → {s.get('ma') or ''}"
    if hd == 'doi_thon':
        return f"{t.get('thon') or ''} → {s.get('thon') or ''}"
    if hd == 'chep_gt':
        return f"{s.get('so_trang', 0)} trang GT"
    if hd == 'chuyen':
        return s.get('ly_do') or TN.TEN_TRANG_THAI.get(s.get('trang_thai'), '')
    if hd == 'goi_y_ma':
        return s.get('ma') or ''
    if hd == 'hoan_tac':
        return ', '.join(ten(x) for x in s.get('viec') or ())
    return ''


def lich_su_ho_so(phien, ai, h):
    """GET /tiep-nhan/{id}/lich-su → {thao_tac: [{luot, luc (giờ VN), ai, tu_dong, viec: [{hanh_dong, ten, chi_tiet}], da_hoan_tac,
    hoan_tac_duoc}], hoan_tac: {luot, ten} | null, ly_do}: `hoan_tac` là thao tác nút Hoàn tác sẽ trả; null thì `ly_do` nói vì sao."""
    cac = _nhom(phien, h)
    g = _gan_nhat(cac)
    ly_do = _ly_do(phien, ai, h, g)
    da = _da_hoan_tac(cac)
    nhan_trang = {t.id: f'{t.loai} {t.stt}' for t in TN.cac_trang(phien, [h.id])[h.id]}
    ids = {d.nguoi_dung_id for x in cac for d in x['dong']} - {None}
    ten_nd = {nd.id: nd.ho_ten.strip() or nd.email.split('@')[0]
              for nd in phien.execute(select(M.NguoiDung).where(M.NguoiDung.id.in_(ids))).scalars()} if ids else {}
    duoc = g is not None and not ly_do
    ra = []
    for x in cac:
        dau = x['dong'][-1]
        nguoi = next((d.nguoi_dung_id for d in x['dong'] if d.nguoi_dung_id is not None), None)
        ra.append({'luot': x['luot'], 'luc': dau.luc.astimezone(TN.GIO_VN).isoformat(timespec='seconds'),
                   'ai': ten_nd.get(nguoi, '') if nguoi is not None else '', 'tu_dong': nguoi is None,
                   'viec': [{'hanh_dong': d.hanh_dong, 'ten': ten(d.hanh_dong), 'chi_tiet': _chi_tiet(d, nhan_trang)} for d in x['dong']],
                   'da_hoan_tac': x['luot'] in da, 'hoan_tac_duoc': duoc and x is g})
    return {'thao_tac': ra, 'hoan_tac': {'luot': g['luot'], 'ten': ', '.join(ten(d.hanh_dong) for d in g['dong'])} if duoc else None,
            'ly_do': '' if duoc else ly_do}


# ------------------------------------------------------------------------------------------------------------ hoàn tác
def trang_da_bo(phien, ho_so_id, op):
    """Trang mang khóa `op` của hồ sơ đã bị bỏ (Xóa trang, chụp lại / Thay bằng file, Hoàn tác lần thêm, Dọn ảnh cũ — mọi đường xóa, cả
    cửa Rust, vì trigger ghi tn_lich_su) → bản dựng lại từ dòng xóa mới nhất (không thêm vào phiên CSDL) để nhan_trang trả như trang
    đã có; không thì None. Trang xóa trước khi có tn_lich_su (29/11/2026) không có dấu."""
    L = M.TnLichSu
    cu = phien.execute(select(L.truoc).where(L.ho_so_id == ho_so_id, L.bang == 'tn_trang', L.viec == 'xoa', L.truoc['op'].astext == op)
                       .order_by(L.id.desc()).limit(1)).scalar()
    if cu is None:
        return None
    return M.TnTrang(id=cu['id'], ho_so_id=ho_so_id, op=op, tao_luc=_gia_tri('tao_luc', cu.get('tao_luc')),
                     **{c: cu.get(c) for c in COT_TRANG if c != 'op'})


def _doi():
    return LoiApi(409, 'da_doi_sau', 'Hồ sơ đã đổi sau thao tác này — không hoàn tác được.')


_CAU_HIEN_TAI = {
    'tn_ho_so': text("SELECT to_jsonb(t) - 'chuyen' - 'ma_ung_vien' FROM tn_ho_so t WHERE id = :id"),
    'tn_trang': text("SELECT to_jsonb(t) - 'chuyen' - 'ma_ung_vien' FROM tn_trang t WHERE id = :id"),
}


def _hien_tai(phien, bang, id_):
    """Hàng đang có, cùng dạng với tn_lich_su (to_jsonb) — None khi không còn."""
    cau = _CAU_HIEN_TAI[bang]   # tên bảng không bind được: chỉ 2 câu hằng dựng sẵn, bang lạ → KeyError
    return phien.execute(cau, {'id': id_}).scalar()


def _gia_tri(cot, v):
    return datetime.fromisoformat(v) if cot in COT_GIO and isinstance(v, str) else v


def _tra_cot(ban_ghi, cac_cot, x, hien):
    """Ô lượt đó đổi: nay phải còn đúng giá trị sau lượt (không thì 409) → đặt lại giá trị trước lượt."""
    for c in cac_cot:
        cu, moi = (x.truoc or {}).get(c), (x.sau or {}).get(c)
        if _gia_tri(c, cu) == _gia_tri(c, moi):
            continue
        if _gia_tri(c, hien.get(c)) != _gia_tri(c, moi):
            raise _doi()
        setattr(ban_ghi, c, _gia_tri(c, cu))


def _tra(phien, kho, h, x):
    """Trả một dòng tn_lich_su của lượt (gọi từ dòng mới nhất về cũ nhất)."""
    phien.flush()
    hien = _hien_tai(phien, x.bang, x.ban_ghi_id)
    if x.bang == 'tn_ho_so':
        if x.ban_ghi_id == h.id and x.viec == 'sua':
            _tra_cot(h, COT_HO_SO, x, hien or {})
        return
    if x.viec == 'them':                                   # trang lượt đó thêm → bỏ
        if hien is None or hien.get('ho_so_id') != h.id:
            raise _doi()
        phien.delete(phien.get(M.TnTrang, x.ban_ghi_id))
    elif x.viec == 'xoa':                                  # trang lượt đó xóa / thay → thêm lại đúng như cũ (cùng id, ảnh, xoay, góc)
        cu = x.truoc or {}
        if hien is not None or cu.get('ho_so_id') != h.id:
            raise _doi()
        tep = phien.get(M.Tep, cu.get('tep_id'))
        if tep is None or kho is None or not kho.co(tep.sha256):
            raise LoiApi(409, 'mat_anh', 'Ảnh của trang đã xóa không còn trong kho tệp — không hoàn tác được.')
        op = cu.get('op')
        if op and phien.execute(select(M.TnTrang.id).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.op == op)).first():
            op = None
        phien.add(M.TnTrang(id=cu['id'], ho_so_id=h.id, op=op, tao_luc=_gia_tri('tao_luc', cu.get('tao_luc')),
                            **{c: cu.get(c) for c in COT_TRANG if c != 'op'}))
    else:
        if hien is None or hien.get('ho_so_id') != h.id:
            raise _doi()
        _tra_cot(phien.get(M.TnTrang, x.ban_ghi_id), COT_TRANG, x, hien)


def hoan_tac(phien, ai, kho, h, luot):
    """POST /tiep-nhan/{id}/hoan-tac {luot} (h đã khóa hàng): luot phải đúng thao tác nút Hoàn tác đang chỉ — có thao tác mới hơn thì 409
    da_co_thao_tac_moi. → True khi bìa đổi (tuyến hẹn đọc lại mã bìa)."""
    cac = _nhom(phien, h)
    g = _gan_nhat(cac)
    if g is None or g['luot'] != luot:
        raise LoiApi(409, 'da_co_thao_tac_moi', 'Hồ sơ vừa có thao tác mới hơn — xem lại lịch sử rồi hoàn tác.')
    hd = [d.hanh_dong for d in g['dong']]
    if 'huy' in hd:
        TN.kiem_xoa(ai, h, 'hoàn tác lần hủy')
    if ly_do := _ly_do(phien, ai, h, g):
        raise LoiApi(409, 'khong_hoan_tac_duoc', ly_do)
    lich_su.dat(phien, nguon='khoi_phuc')
    bia_truoc = TN._hinh_bia(phien, h.id)
    L = M.TnLichSu
    for x in phien.execute(select(L).where(L.ho_so_id == h.id, L.luot == luot).order_by(L.id.desc())).scalars().all():
        _tra(phien, kho, h, x)
    doi_bia = TN._sau_doi_bia(phien, h, bia_truoc)
    TN._sua(h)
    nhat_ky.ghi(phien, ai, 'hoan_tac', TN.DOI_TUONG, h.id, sau={'luot': luot, 'viec': [x for x in hd if x not in TU_DONG]},
                dia_ban_id=h.dia_ban_id)
    TN.phat(phien, 'sua', h)
    return doi_bia
