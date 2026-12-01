"""Hàng đợi việc có hạn thuê (bảng viec) — cho việc chạy lâu mà máy chủ không tự làm trong một yêu cầu: OCR, đọc DGN ở máy quản trị
("thợ"), xuất báo cáo. Bảo đảm: một việc chỉ một máy làm tại một thời điểm, máy chết giữa chừng thì việc tự về hàng đợi.

Vòng đời:  cho ──nhận──▶ dang_lam ──xong──▶ xong
                 ▲            │ ├──lỗi──▶ loi          (hoặc về `cho` nếu máy xin thử lại và còn lượt)
                 └─hết hạn thuê┘ └──hủy──▶ huy          (hủy được cả lúc đang chờ)

- NHẬN: lấy việc cũ nhất đang chờ, hoặc đang làm mà quá hạn thuê, bằng SELECT … FOR UPDATE SKIP LOCKED — hai máy hỏi cùng lúc nhận
  hai việc khác nhau, không máy nào chờ máy nào. Nhận xong: han_thue = bây giờ + số giây thuê, so_lan_nhan tăng 1.
- GIA HẠN định kỳ trong lúc làm (kèm tiến độ). Máy chết → không gia hạn → quá hạn → lượt nhận sau của máy khác lấy lại.
- SỐ LẦN NHẬN là "số rào": gia hạn / báo xong / báo lỗi phải gửi đúng so_lan_nhan của lần mình nhận và đúng thiết bị — máy cũ tỉnh lại
  sau khi việc đã sang máy khác (hoặc đã bị hủy) nhận 409 `mat_viec`, không ghi đè được gì.
- Việc có tham_so.may_tho (id thiết bị) chỉ máy đó nhận (đổi tên trên thư mục nằm ở máy thợ đó); tham_so.may_tho_cua (id người) chỉ máy
  thợ của người đó nhận (OCR gọi 9router của quản trị viên — may_tho.nham_may_tho, 18/11/2026).
- Loại trong CHI_MAY_CHU chỉ máy làm việc của máy chủ nhận (thiet_bi_id None — trung_tam/lam_viec.py): máy thợ bản cũ còn xin cũng
  không được giao.
- Việc HẸN GIỜ (`khong_truoc`): đang chờ mà chưa tới giờ đó thì chưa giao; người xếp dời giờ được (ghi sổ nền gom các lần lưu).
- Việc quá hạn mà đã nhận đủ SO_LAN_TOI_DA lần: không giao nữa, đặt `loi` kèm câu cho người dùng (việc làm sập máy lần nào cũng sập).
- QUÉT (tra_qua_han — máy làm việc của máy chủ gọi mỗi phút, KT-4 28/11/2026): việc quá hạn thuê hơn TRA_SAU_GIAY giây tự về `cho` (đủ
  SO_LAN_TOI_DA lần thì `loi`) dù không máy nào hỏi việc — máy thợ ngủ / mất mạng ngắn vẫn kịp gia hạn tiếp như trước.
- TRẢ LẠI (tra_lai): máy đang giữ dừng giữa chừng (nhận SIGTERM khi khởi động lại dịch vụ) trả việc về `cho` ngay, không chờ hết thuê.
Mọi chuyển trạng thái phát sự kiện `viec` (SSE) trong cùng giao dịch; thời điểm lấy now() của CSDL.
Đây là bản chuẩn; bản Rust của quy tắc thuê (nhận / gia hạn / trả về hàng / quét) chỉ ở rust/crates/may_chu/src/viec_chung.rs (KT-3) — đổi
quy tắc thì sửa cả hai."""

import os
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam.loi import DA_CO, KHONG_CO, LoiApi

SO_LAN_TOI_DA = 3
GIAY_THUE_MAC_DINH = 300
DANG_MO = ('cho', 'dang_lam')
MAT_VIEC = 'mat_viec'                       # 409 — máy này không còn giữ việc
DA_KET_THUC = 'viec_da_ket_thuc'            # 409 — hủy một việc đã xong / lỗi / hủy
CHI_MAY_CHU = ('buoc_1',)                   # 18/11/2026: Bước 1 chạy trên máy chủ (trung_tam/buoc_1.py), không giao máy thợ nữa
TRA_SAU_GIAY = 1800                         # quét: quá hạn thuê chừng này giây mới trả về hàng (máy còn sống mà chậm báo vẫn giữ được việc)
CAU_VE_HANG = 'Máy đang làm việc này mất liên lạc quá lâu — việc đã về hàng đợi, sẽ làm lại từ đầu.'
CAU_DUNG = 'Máy làm việc dừng giữa chừng (khởi động lại dịch vụ) — việc đã về hàng đợi, sẽ làm lại từ đầu.'
NEN_HANG_VIEC = 'TRUNG_TAM_NEN_HANG_VIEC'   # công tắc KT-5 phần 2 (nen_qua_hang)
# Việc ảnh / PDF / OCR cho máy thợ (docs/ke-hoach-rust.md GĐ5 — Đẩy xử lý ảnh / PDF / OCR sang máy thợ; khung GĐ A 01/12/2026): `anh_trang`
# (thay do_gt — chuẩn hóa / góc / thẻ GT / ảnh hiện của một trang Tiếp nhận, báo xong bằng tuyến chỉ-Rust POST /tho/viec/{id}/anh-xong),
# `doc_bia` (cùng tên việc nền đọc bìa của máy chủ — GĐ B mới chuyển), `anh_ra_soat`, `doc_phieu`, `anh_don`. tham_so.tep = [sha256 …] các
# tệp máy thợ cần tải: ghi vào viec_tep lúc giao việc (nhan) để GET /tho/tep/{sha256} cho tải (BM-6) — cửa Rust làm như vậy
# (viec_chung.rs LOAI_ANH). Rust viết lại cùng danh sách: đổi thì đổi cả hai.
LOAI_ANH = ('anh_trang', 'doc_bia', 'anh_ra_soat', 'doc_phieu', 'anh_don')
# Việc ảnh tính là "chờ máy thợ" (thanh bên viec_ton.anh_cho, kiem-tra van_hanh.SQL_VIEC_ANH_CHO): doc_bia còn là việc nền của máy làm
# việc máy chủ tới GĐ B — không đếm.
LOAI_ANH_MAY_THO = tuple(x for x in LOAI_ANH if x != 'doc_bia')
_SHA = re.compile(r'[0-9a-f]{64}')


def nen_qua_hang():
    """KT-5 phần 2 (29/11/2026): TRUNG_TAM_NEN_HANG_VIEC=1 → dò thẻ GT (tiep_nhan.LOAI_VIEC_GT), đồng bộ Google Sheet Báo cáo ngày
    (tien_do_bao_cao_ngay.LOAI_VIEC_SHEET) và xóa khỏi đĩa ảnh Dọn ảnh cũ vừa bỏ (tiep_nhan.LOAI_VIEC_XOA_ANH) là việc trong hàng việc —
    máy làm việc của máy chủ làm, tiến trình API chết giữa chừng không mất; báo máy tính tripod ghi ngay trong giao dịch của yêu cầu
    nhận ảnh. Cửa Rust: tuyến Dọn ảnh cũ nhường Python khi cờ bật (tuyen_ghi/tiep_nhan_anh.rs). Không đặt (mặc định) = BackgroundTasks của tiến trình API
    như trước. Đọc lúc gọi: đổi trong trung_tam.env thì khởi động lại banin-api."""
    return os.environ.get(NEN_HANG_VIEC, '').strip() == '1'


def _gio(t):
    return None if t is None else t.isoformat()


def ra_viec(v):
    return {'id': v.id, 'dia_ban_id': v.dia_ban_id, 'phien_ocr_id': v.phien_ocr_id, 'loai': v.loai, 'khoa_trung': v.khoa_trung,
            'tham_so': v.tham_so, 'trang_thai': v.trang_thai, 'tien_do': v.tien_do, 'thong_bao': v.thong_bao, 'ket_qua': v.ket_qua,
            'loi': v.loi, 'nguoi_tao_id': v.nguoi_tao_id, 'thiet_bi_nhan_id': v.thiet_bi_nhan_id, 'lan_nhan': v.so_lan_nhan,
            'han_thue': _gio(v.han_thue), 'khong_truoc': _gio(v.khong_truoc), 'qua_han': bool(v.trang_thai == 'dang_lam' and v.han_thue and v.han_thue < datetime.now(timezone.utc)),
            'tao_luc': _gio(v.tao_luc), 'bat_dau_luc': _gio(v.bat_dau_luc), 'xong_luc': _gio(v.xong_luc)}


def _phat(phien, v, loai='sua'):
    phien.flush()
    phien.refresh(v)
    dong_bo.phat(phien, loai, 'viec', v.id, v.dia_ban_id, ra_viec(v))
    return v


def tao(phien, nguoi_tao_id, dia_ban_id, loai, tham_so=None, phien_ocr_id=None, khoa_trung=None, khong_truoc=None):
    """Xếp một việc vào hàng đợi. Đã có việc cùng `khoa_trung` đang mở ở địa bàn → 409 da_co kèm việc đó (`hien_tai`). khong_truoc:
    thời điểm (biểu thức SQL hoặc datetime) sớm nhất được giao việc."""
    v = M.Viec(dia_ban_id=dia_ban_id, loai=loai, tham_so=tham_so or {}, phien_ocr_id=phien_ocr_id, khoa_trung=khoa_trung or None,
               nguoi_tao_id=nguoi_tao_id, khong_truoc=khong_truoc)
    lop = phien.begin_nested()
    phien.add(v)
    try:
        lop.commit()
    except IntegrityError:
        lop.rollback()
        if not khoa_trung:                      # không phải trùng khóa (khóa ngoại sai…): để lỗi gốc nổi lên
            raise
        cu = phien.execute(select(M.Viec).where(M.Viec.dia_ban_id == dia_ban_id, M.Viec.khoa_trung == khoa_trung,
                                                M.Viec.trang_thai.in_(DANG_MO))).scalar()
        if cu is None:
            raise
        raise LoiApi(409, DA_CO, 'Việc này đang chờ hoặc đang chạy rồi — chờ nó xong (hoặc hủy nó) rồi tạo lại.', hien_tai=ra_viec(cu)) from None
    return _phat(phien, v, 'them')


def _ngung(phien, v):
    """Việc quá hạn thuê đã nhận đủ SO_LAN_TOI_DA lần (dòng đã khóa) → `loi`, không giao lại."""
    v.trang_thai, v.xong_luc, v.han_thue = 'loi', func.now(), None
    v.loi = (f'Máy làm việc này đã ngừng giữa chừng {v.so_lan_nhan} lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại '
             'việc nếu vẫn cần.')
    _phat(phien, v)


def tra_qua_han(phien, sau_giay=TRA_SAU_GIAY):
    """Lượt quét: mọi việc đang làm đã quá hạn thuê hơn `sau_giay` giây (máy giữ nó đã chết / mất liên lạc lâu) → về `cho` (bỏ máy
    nhận, hạn thuê; câu CAU_VE_HANG), đã nhận đủ SO_LAN_TOI_DA lần thì `loi` như nhan(). Theo thứ tự id, dòng đang bị khóa thì bỏ qua
    (lượt sau). → số việc đã đổi. Máy cũ tỉnh lại sau đó gia hạn / báo xong nhận 409 mat_viec như khi máy khác đã nhận."""
    cac = phien.execute(select(M.Viec).where(M.Viec.trang_thai == 'dang_lam', M.Viec.han_thue < func.now() - timedelta(seconds=sau_giay))
                        .order_by(M.Viec.id).with_for_update(skip_locked=True)).scalars().all()
    for v in cac:
        if v.so_lan_nhan >= SO_LAN_TOI_DA:
            _ngung(phien, v)
        else:
            v.trang_thai, v.thiet_bi_nhan_id, v.han_thue, v.thong_bao = 'cho', None, None, CAU_VE_HANG
            _phat(phien, v)
    return len(cac)


def nhan(phien, thiet_bi_id, cac_loai, dia_ban_id=None, giay_thue=GIAY_THUE_MAC_DINH, nguoi_dung_id=None):
    """Máy làm việc xin một việc thuộc `cac_loai` → Viec đã giao cho thiết bị này, hoặc None khi không có gì để làm. nguoi_dung_id: chủ
    của thiết bị (máy thợ) — nhận cả việc nhắm máy thợ của người đó (tham_so.may_tho_cua)."""
    # việc nhắm một máy thợ (tham_so.may_tho = id thiết bị — đổi tên trên thư mục nằm ở đúng máy đó, OCR của quản trị viên trên máy đang
    # mở app) chỉ máy đó nhận; nhắm máy thợ của một người (tham_so.may_tho_cua = id người — OCR của quản trị viên đó) chỉ máy của người đó
    nham = M.Viec.tham_so['may_tho'].astext
    cua = M.Viec.tham_so['may_tho_cua'].astext
    if thiet_bi_id is not None:
        cac_loai = [x for x in cac_loai if x not in CHI_MAY_CHU]
    loc = [M.Viec.loai.in_(list(cac_loai)), nham.is_(None) | (nham == str(thiet_bi_id) if thiet_bi_id is not None else nham.is_(None)),
           cua.is_(None) | (cua == str(nguoi_dung_id) if nguoi_dung_id is not None else cua.is_(None))]
    loc += [M.Viec.dia_ban_id == dia_ban_id] if dia_ban_id is not None else []
    qua_han = (M.Viec.trang_thai == 'dang_lam') & (M.Viec.han_thue < func.now())
    for v in phien.execute(select(M.Viec).where(*loc, qua_han, M.Viec.so_lan_nhan >= SO_LAN_TOI_DA)
                           .with_for_update(skip_locked=True)).scalars().all():
        _ngung(phien, v)
    den_gio = M.Viec.khong_truoc.is_(None) | (M.Viec.khong_truoc <= func.now())            # việc hẹn giờ chưa tới giờ: chưa giao
    v = phien.execute(select(M.Viec).where(*loc, ((M.Viec.trang_thai == 'cho') & den_gio) | qua_han).order_by(M.Viec.id).limit(1)
                      .with_for_update(skip_locked=True)).scalar()
    if v is None:
        return None
    v.trang_thai, v.thiet_bi_nhan_id, v.so_lan_nhan = 'dang_lam', thiet_bi_id, v.so_lan_nhan + 1
    v.han_thue, v.bat_dau_luc, v.tien_do, v.thong_bao = func.now() + timedelta(seconds=giay_thue), func.now(), 0, ''
    v.nhat_ky_truc_tiep = None                    # nhật ký đang chạy của lần nhận trước (máy cũ ngừng giữa chừng)
    if v.loai in LOAI_ANH and (tep := tep_viec_anh(v.tham_so)):
        from trung_tam import may_tho
        may_tho.ghi_tep_goi(phien, v.id, tep)     # máy nhận được tải đúng các tệp của việc (GET /tho/tep/{sha256})
    return _phat(phien, v)


def tep_viec_anh(tham_so):
    """tham_so.tep của việc ảnh → [sha256]; không phải danh sách sha256 thường (64 hex chữ thường) → [] (không ghi viec_tep)."""
    tep = tham_so.get('tep') if isinstance(tham_so, dict) else None
    if not isinstance(tep, list) or not tep or not all(isinstance(s, str) and _SHA.fullmatch(s) for s in tep):
        return []
    return tep


def _khoa(phien, id_):
    v = phien.execute(select(M.Viec).where(M.Viec.id == id_).with_for_update().execution_options(populate_existing=True)).scalar()
    if v is None:
        raise LoiApi(404, KHONG_CO, 'Không có việc này.')
    return v


def _dang_giu(phien, thiet_bi_id, id_, lan_nhan):
    """Việc mà thiết bị này đang giữ đúng lần nhận `lan_nhan` (đã khóa dòng) — không thì 409 mat_viec."""
    v = _khoa(phien, id_)
    if not (v.trang_thai == 'dang_lam' and v.thiet_bi_nhan_id == thiet_bi_id and v.so_lan_nhan == lan_nhan):
        raise LoiApi(409, MAT_VIEC, 'Máy này không còn giữ việc đó (việc đã bị hủy, đã xong, hoặc hết hạn thuê và máy khác đã nhận) — '
                     'dừng làm, không gửi kết quả.', hien_tai=ra_viec(v))
    return v


def gia_han(phien, thiet_bi_id, id_, lan_nhan, giay_thue=GIAY_THUE_MAC_DINH, tien_do=None, thong_bao=None):
    """Máy đang giữ báo còn sống: lùi hạn thuê, cập nhật tiến độ. Sự kiện chỉ phát khi tiến độ / câu tiến độ đổi."""
    v = _dang_giu(phien, thiet_bi_id, id_, lan_nhan)
    doi = (tien_do is not None and tien_do != v.tien_do) or (thong_bao is not None and thong_bao != v.thong_bao)
    v.han_thue = func.now() + timedelta(seconds=giay_thue)
    if tien_do is not None:
        v.tien_do = tien_do
    if thong_bao is not None:
        v.thong_bao = thong_bao
    if doi:
        return _phat(phien, v)
    phien.flush()
    phien.refresh(v)
    return v


def xong(phien, thiet_bi_id, id_, lan_nhan, ket_qua=None):
    v = _dang_giu(phien, thiet_bi_id, id_, lan_nhan)
    v.trang_thai, v.ket_qua, v.tien_do, v.xong_luc, v.han_thue = 'xong', ket_qua, 100, func.now(), None
    v.nhat_ky_truc_tiep = None                    # nhật ký cuối nằm trong ket_qua — không giữ hai bản (việc lỗi / hủy thì giữ để xem lý do)
    return _phat(phien, v)


def bao_loi(phien, thiet_bi_id, id_, lan_nhan, cau, thu_lai=False, ket_qua=None):
    """Máy đang giữ báo việc hỏng. thu_lai=True và còn lượt → việc về hàng đợi (máy khác / lượt sau làm lại); không thì `loi`.
    ket_qua: thứ để lại cho người xem lý do (ví dụ {'nhat_ky': …}) — chỉ ghi khi việc kết thúc ở `loi`."""
    v = _dang_giu(phien, thiet_bi_id, id_, lan_nhan)
    if thu_lai and v.so_lan_nhan < SO_LAN_TOI_DA:
        v.trang_thai, v.thiet_bi_nhan_id, v.han_thue, v.thong_bao = 'cho', None, None, cau
    else:
        v.trang_thai, v.loi, v.xong_luc, v.han_thue = 'loi', cau, func.now(), None
        if ket_qua is not None:
            v.ket_qua = ket_qua
    return _phat(phien, v)


def tra_lai(phien, thiet_bi_id, id_, lan_nhan, cau=CAU_DUNG):
    """Máy đang giữ việc dừng giữa chừng (SIGTERM — trung_tam/lam_viec.py): trả việc về `cho` ngay để lượt nhận sau làm lại, không chờ
    hết hạn thuê. so_lan_nhan giữ nguyên ở đây nhưng lượt nhận sau vẫn cộng 1 như mọi lần nhận — so_lan_nhan cũng là mã lần nhận chống
    máy cũ ghi đè, nên không lùi lại được; vì vậy lần dừng êm VẪN tính vào trần SO_LAN_TOI_DA (xét lúc việc quá hạn thuê / báo lỗi thử
    lại): dừng êm 2 lần rồi máy chết 1 lần thì việc thành `loi`. → True; máy không còn giữ đúng lần nhận đó (đã xong / lỗi / hủy / máy
    khác nhận) hay không có việc → False, không ghi gì."""
    try:
        v = _dang_giu(phien, thiet_bi_id, id_, lan_nhan)
    except LoiApi:
        return False
    v.trang_thai, v.thiet_bi_nhan_id, v.han_thue, v.thong_bao = 'cho', None, None, cau
    _phat(phien, v)
    return True


def huy(phien, id_):
    """Hủy việc đang chờ / đang làm (máy đang làm biết ở lần gia hạn kế: 409 mat_viec). Việc đã kết thúc → 409."""
    v = _khoa(phien, id_)
    if v.trang_thai not in DANG_MO:
        raise LoiApi(409, DA_KET_THUC, 'Việc này đã kết thúc, không hủy được nữa.', hien_tai=ra_viec(v))
    v.trang_thai, v.xong_luc, v.han_thue = 'huy', func.now(), None
    return _phat(phien, v)
