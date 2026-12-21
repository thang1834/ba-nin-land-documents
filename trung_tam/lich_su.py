"""Ngữ cảnh của lịch sử từng ô: ai, máy nào, nguồn nào, lượt nào — đặt vào biến phiên của giao dịch CSDL (banin.*) để trigger ghi bảng
`lich_su` (và điền cột của `nhat_ky`) biết. Trigger ở migration c4f8a1e6d2b7; bảng có lịch sử: ra_soat_dong, theo_doi_thua, quy_chu_sua,
don_dkdd. Không đặt gì thì vẫn có lịch sử, nguồn là 'khac' (sửa thẳng CSDL).

Yêu cầu ghi của người đăng nhập: xac_thuc._nguoi đặt sẵn (nguồn 'tay'; máy thợ: 'ocr'). Đường khác gọi dat() ở đầu giao dịch; gọi lại chỉ
đổi những gì truyền vào (vd `lich_su.dat(phien, nguon='gop')` trong một tuyến giữ nguyên người và lượt)."""

import uuid
from contextlib import contextmanager

from sqlalchemy import event, text
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M

# tay: người sửa trên trang / app; ocr: máy thợ OCR; gop: gộp bảng chia; nhap_don: Lưu vào hồ sơ từ Nhập đơn; thu_hoi: gỡ hồ sơ / đơn khỏi
# OCR; day_len: đẩy dữ liệu từ máy quản trị; khoi_phuc: khôi phục từ Lịch sử; tu_dong: việc chạy nền của máy chủ; khac: sửa thẳng CSDL
NGUON = ('tay', 'ocr', 'gop', 'nhap_don', 'thu_hoi', 'day_len', 'khoi_phuc', 'tu_dong', 'khac')
_BIEN = ('nguoi_dung_id', 'email', 'thiet_bi_id', 'nguon', 'luot', 'bo_them')
_CAU = text("SELECT set_config('banin.nguoi_dung_id', :nguoi_dung_id, true), set_config('banin.email', :email, true), "
            "set_config('banin.thiet_bi_id', :thiet_bi_id, true), set_config('banin.nguon', :nguon, true), "
            "set_config('banin.luot', :luot, true), set_config('banin.bo_them', :bo_them, true)")


def dat(phien, ai=None, nguon=None, bo_them=None, nguoi=None):
    """Đặt ngữ cảnh cho phiên (giao dịch đang mở và mọi giao dịch sau của phiên). ai: NguoiHienTai; nguon: một trong NGUON; bo_them=True:
    dòng THÊM không vào lịch sử (nạp cả sổ theo dõi hàng chục nghìn dòng); nguoi: NguoiDung không kèm thiết bị (việc nền)."""
    bc = phien.info.get('lich_su') or {**dict.fromkeys(_BIEN, ''), 'luot': uuid.uuid4().hex}
    if ai is not None:
        bc = {**bc, 'nguoi_dung_id': str(ai.nguoi.id), 'email': ai.nguoi.email, 'thiet_bi_id': str(ai.thiet_bi.id)}
    if nguoi is not None:
        bc = {**bc, 'nguoi_dung_id': str(nguoi.id), 'email': nguoi.email, 'thiet_bi_id': ''}
    if nguon is not None:
        if nguon not in NGUON:
            raise ValueError(f'nguồn lịch sử không có: {nguon}')
        bc = {**bc, 'nguon': nguon}
    if bo_them is not None:
        bc = {**bc, 'bo_them': '1' if bo_them else ''}
    phien.info['lich_su'] = bc
    phien.execute(_CAU, bc)


def dat_viec(phien, nguoi_dung_id, bo_them=None):
    """Đầu giao dịch ghi của một việc nền trên máy chủ: nguồn 'tu_dong', người = người đã xếp việc (None: không rõ)."""
    dat(phien, nguon='tu_dong', bo_them=bo_them, nguoi=phien.get(M.NguoiDung, nguoi_dung_id) if nguoi_dung_id else None)


@contextmanager
def voi_nguon(phien, nguon):
    """Một đoạn của giao dịch mang nguồn khác (vd gỡ OCR giữa lúc lưu đơn): thay đổi trước đó ghi xuống với nguồn cũ, hết đoạn thì nguồn
    quay lại như cũ. Đoạn ném lỗi thì giao dịch bỏ — không khôi phục."""
    phien.flush()
    cu = (phien.info.get('lich_su') or {}).get('nguon', '')
    dat(phien, nguon=nguon)
    yield
    phien.flush()
    phien.info['lich_su'] = {**phien.info['lich_su'], 'nguon': cu}
    phien.execute(_CAU, phien.info['lich_su'])


@event.listens_for(Session, 'after_begin')
def _dat_lai(phien, _giao_dich, ket_noi):
    """Biến phiên hết hiệu lực khi giao dịch xong: phiên mở giao dịch mới thì đặt lại."""
    if (bc := phien.info.get('lich_su')) is not None:
        ket_noi.execute(_CAU, bc)
