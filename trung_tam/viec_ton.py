"""Việc tồn của một địa bàn + trạng thái máy thợ, cho thanh bên của giao diện (28/11/2026 — docs/ke-hoach-cai-thien.md CN-1, CN-3):
GET /api/v1/dia-ban/{id}/viec-ton (routers/viec.py). Một lượt đọc NHẸ — chỉ đếm bằng SQL trên chỉ mục sẵn có, không bảng mới, không ghi
gì; trang hỏi lúc mở, khi đổi địa bàn, khi có sự kiện liên quan và mỗi phút.

- may_tho: có máy thợ nào còn hỏi việc trong PHUT_HOAT_DONG phút không (cùng quy tắc may_tho._hoat_dong; so bằng now() của CSDL) + lần
  nghe thấy gần nhất. KHÔNG trả tên máy / id / chủ máy: người thường chỉ cần biết việc OCR có được nhận không (danh sách máy thợ là
  tuyến của quản trị viên — GET /quan-tri/may-tho). Máy thợ ghi lần dùng cuối tối đa 5 phút một lần (xac_thuc.CHAM_DUNG_CUOI) nên máy vừa
  tắt còn được coi là sống thêm 5–10 phút.
- viec: số việc đang chờ / đang làm của địa bàn (bỏ việc nền VIEC_NEN máy chủ tự xếp) + việc đang mở do CHÍNH người gọi xếp
  (`so_cua_toi` đếm đủ, `cua_toi` chỉ SO_VIEC_CUA_TOI việc mới nhất — giao diện đếm theo so_cua_toi); `anh_cho` = việc ảnh / PDF / OCR
  cho máy thợ (viec.LOAI_ANH_MAY_THO — trừ doc_bia còn là việc nền máy chủ; GĐ A đẩy ảnh sang máy thợ 01/12/2026) đang chờ — không nằm trong `cho` (việc nền), máy thợ tắt thì tăng.
- ton: hồ sơ Tiếp nhận chưa chuyển (đang chụp, chờ chuyển, trùng mã, lỗi chuyển — tiep_nhan.chua_chuyen) nhận từ NGAY_TON_TIEP_NHAN
  ngày trước trở về trước, kèm tổng chưa chuyển; dòng Chưa kiểm của bảng ra_soat.xlsx ở mọi phiên OCR của địa bàn (như trang Tiến độ —
  bảng ra_soat_moi_… dựng lại không tính); báo cáo Bước 5 CHỜ BÀN GIAO = chưa đánh dấu đã bàn giao VÀ còn ít nhất một hồ sơ chưa có
  trong sổ bàn giao (báo cáo xuất lại rồi bàn giao bản sau thì bản trước không còn tính — không thì huy hiệu không bao giờ về 0)."""

from datetime import timedelta

from sqlalchemy import func, select, text

from trung_tam import bo_chay
from trung_tam import may_tho as MT
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_nen
from trung_tam import tiep_nhan as TN
from trung_tam import viec as V
from trung_tam.routers.tien_do_bao_cao_ngay import LOAI_VIEC_SHEET

NGAY_TON_TIEP_NHAN = 3                  # hồ sơ Tiếp nhận nhận từ chừng này ngày trước mà chưa chuyển vào OCR: tính là tồn
VIEC_NEN = (so_nen.LOAI_VIEC, TN.LOAI_VIEC_BIA, TN.LOAI_VIEC_GT, LOAI_VIEC_SHEET, TN.LOAI_VIEC_XOA_ANH, *V.LOAI_ANH)     # việc nền máy chủ tự xếp — giao diện không hiện (api/hang-viec.ts BO_QUA)
SO_VIEC_CUA_TOI = 5
CHUA_CHUYEN = ('dang_chup', *TN.CHO)
# Mã hồ sơ của các báo cáo chưa đánh dấu bàn giao (kiem.ho_so {mã: …}); chỉ lấy khóa, không kéo cả `kiem`
_MA_BAO_CAO_CHUA_GIAO = text("""
    SELECT bc.id, k.ma
    FROM bao_cao bc
    CROSS JOIN LATERAL jsonb_object_keys(CASE WHEN jsonb_typeof(bc.kiem -> 'ho_so') = 'object' THEN bc.kiem -> 'ho_so' ELSE '{}'::jsonb END) AS k(ma)
    WHERE bc.dia_ban_id = :id
      AND NOT EXISTS (SELECT 1 FROM ban_giao bg WHERE bg.dia_ban_id = bc.dia_ban_id AND bg.bao_cao = bc.duong_dan)""")


def _may_tho(phien):
    luc, song = phien.execute(
        select(func.max(M.ThietBi.dung_cuoi_luc), func.max(M.ThietBi.dung_cuoi_luc) >= func.now() - timedelta(minutes=MT.PHUT_HOAT_DONG))
        .where(M.ThietBi.loai == 'tho', M.ThietBi.thu_hoi_luc.is_(None))).one()
    return {'song': bool(song), 'nghe_luc': luc.isoformat() if luc else None}


def _viec(phien, dia_ban_id, nguoi_id):
    mo = phien.execute(select(M.Viec.id, M.Viec.loai, M.Viec.trang_thai, M.Viec.tien_do, M.Viec.nguoi_tao_id)
                       .where(M.Viec.dia_ban_id == dia_ban_id, M.Viec.trang_thai.in_(V.DANG_MO), M.Viec.loai.notin_(VIEC_NEN))
                       .order_by(M.Viec.id.desc())).all()
    cua_toi = [{'id': v.id, 'loai': v.loai, 'trang_thai': v.trang_thai, 'tien_do': v.tien_do} for v in mo if v.nguoi_tao_id == nguoi_id]
    anh_cho = phien.execute(select(func.count()).select_from(M.Viec).where(
        M.Viec.dia_ban_id == dia_ban_id, M.Viec.trang_thai == 'cho', M.Viec.loai.in_(V.LOAI_ANH_MAY_THO))).scalar()
    return {'cho': sum(1 for v in mo if v.trang_thai == 'cho'), 'dang_lam': sum(1 for v in mo if v.trang_thai == 'dang_lam'),
            'so_cua_toi': len(cua_toi), 'cua_toi': cua_toi[:SO_VIEC_CUA_TOI], 'anh_cho': anh_cho}       # số đếm đủ; danh sách chỉ SO_VIEC_CUA_TOI việc mới nhất


def _tiep_nhan(phien, dia_ban_id):
    moc = TN.hom_nay() - timedelta(days=NGAY_TON_TIEP_NHAN)
    tong, ton = phien.execute(select(func.count(), func.count().filter(M.TnHoSo.ngay <= moc))
                              .where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.trang_thai.in_(CHUA_CHUYEN))).one()
    return ton, tong


def _chua_kiem(phien, dia_ban_id):
    return phien.execute(select(func.count()).select_from(M.RaSoatDong)
                         .where(M.RaSoatDong.phien_ocr_id.in_(select(M.PhienOcr.id).where(M.PhienOcr.dia_ban_id == dia_ban_id)),
                                M.RaSoatDong.bang == bo_chay.BANG_MAC_DINH, M.RaSoatDong.trang_thai == M.TRANG_THAI_RA_SOAT[0])).scalar()


def _bao_cao_cho(phien, dia_ban_id):
    ma_cua = {}
    for bc_id, ma in phien.execute(_MA_BAO_CAO_CHUA_GIAO, {'id': dia_ban_id}):
        ma_cua.setdefault(bc_id, []).append(ma)
    if not ma_cua:
        return 0
    RS.loi()                                # nạp scripts/ vào sys.path
    import config
    da_giao = set(phien.execute(select(M.BanGiao.khoa_ma).where(M.BanGiao.dia_ban_id == dia_ban_id)).scalars())
    return sum(1 for cac_ma in ma_cua.values() if any(config.khoa_ma_ho_so(m) not in da_giao for m in cac_ma))


def tinh(phien, dia_ban_id, nguoi_id):
    ton, tong = _tiep_nhan(phien, dia_ban_id)
    return {'may_tho': _may_tho(phien), 'viec': _viec(phien, dia_ban_id, nguoi_id),
            'ton': {'tiep_nhan': ton, 'tiep_nhan_tong': tong, 'so_ngay': NGAY_TON_TIEP_NHAN,
                    'chua_kiem': _chua_kiem(phien, dia_ban_id), 'bao_cao': _bao_cao_cho(phien, dia_ban_id)}}
