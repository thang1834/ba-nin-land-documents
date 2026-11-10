"""/api/kho/*: khối Kho Drive ở thanh bên (01-vo-ung-dung.md mục 3.2, 6.2, 12; D.26–D.31, D.75–D.81, D.119–D.127).

- trang-thai: thăm dò định kỳ, không chạm Drive.
- dang-nhap (+ /{lan}, /huy): một tiến trình đăng nhập cho cả máy chủ; Đăng nhập / Hủy không khóa khi đang chạy việc (bảng 3.7).
- dang-xuat, giai-phong-khoa: đang chạy việc → 423 (D.75, B5); bấm lặp → 423 dang_khoa.
- tom-tat: số liệu khối (câu dựng ở máy chủ), cổng: chế độ kho + đã đăng nhập.
- day-tiep: chạy 'Đẩy tiếp kết quả lên kho' qua JobService (nc_ghi — địa bàn của lúc bấm vào GTDD_DIA_BAN của tiến trình con).
- doc-lai: ↻ Đọc lại kho (bỏ mọi danh sách, số liệu thanh bên chỉ hết hạn).
Chế độ máy: mọi lệnh trừ trang-thai → 409 chi_che_do_kho.
"""

from fastapi import APIRouter, Depends

from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_DOI, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/kho', tags=['kho'])
CHI_CHE_DO_KHO = 'chi_che_do_kho'


def can_kho(dv):
    if not dv.kho.tren_kho():
        raise LoiApi(409, CHI_CHE_DO_KHO, 'Máy này đang ở chế độ máy (không dùng kho Drive).')


@router.get('/trang-thai')
def trang_thai(dv: DichVu = Depends(dich_vu)):
    return dv.kho.trang_thai()


@router.post('/dang-nhap', status_code=202)
def dang_nhap(dv: DichVu = Depends(dich_vu)):
    """→ {'lan', 'moi'}: mã lượt để hỏi kết quả (đang có lượt chờ thì trả lượt đó, không mở tiến trình thứ hai)."""
    can_kho(dv)
    return dv.kho.dang_nhap()


@router.get('/dang-nhap/{lan}')
def ket_qua_dang_nhap(lan: str, dv: DichVu = Depends(dich_vu)):
    return dv.kho.ket_qua(lan)


@router.post('/dang-nhap/huy')
def huy_dang_nhap(dv: DichVu = Depends(dich_vu)):
    return dv.kho.huy_dang_nhap()


@router.post('/dang-xuat')
def dang_xuat(dv: DichVu = Depends(dich_vu)):
    can_kho(dv)
    dv.viec.can_ranh()
    with dv.khoa.giu('kho:dang_xuat'):
        return dv.kho.dang_xuat()


def _can_kho_dep(dv: DichVu = Depends(dich_vu)):
    can_kho(dv)


@router.get('/tom-tat', dependencies=[Depends(_can_kho_dep)])
def tom_tat(nc: NC = Depends(nc_doc(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """Cổng: chế độ kho (409, trước) → đã đăng nhập (401, cổng của vỏ); địa bàn của nút Mở trên Drive theo ngữ cảnh đã so header."""
    return dv.kho.tom_tat(nc.dia_ban, dv.viec.runner)


@router.post('/giai-phong-khoa')
def giai_phong_khoa(dv: DichVu = Depends(dich_vu)):
    can_kho(dv)
    dv.kho.can_dang_nhap()
    dv.viec.can_ranh()
    with dv.khoa.giu('kho:giai_phong', 'Đang giải phóng khóa ở tab khác — chờ xong.'):
        return dv.kho.giai_phong_khoa()


@router.post('/day-tiep', status_code=202)
def day_tiep(nc: NC = Depends(nc_ghi(can_dia_ban=False)), dv: DichVu = Depends(dich_vu)):
    """⬆ Đẩy tiếp lên kho: máy chủ kiểm lại lúc bấm còn lần chạy dở (không tin cờ của trình duyệt); bận → 423 câu của runner. Không
    đòi địa bàn đã chọn / được chia sẻ (như kho_ui.ve_thanh_ben — lần chạy dở mang địa bàn của chính nó); có thì truyền GTDD_DIA_BAN."""
    can_kho(dv)
    dv.viec.can_ranh()
    if not dv.kho.chay_do():
        raise LoiApi(409, DU_LIEU_DOI, 'Không còn lần chạy nào chưa đẩy xong trên máy này — tải lại khối Kho Drive.')
    return dv.viec.chay('kho_day_tiep', 'Đẩy tiếp kết quả lên kho', 'chay_tren_kho.py', ['--tiep-tuc'], dia_ban=nc.dia_ban)


@router.post('/doc-lai')
def doc_lai(dv: DichVu = Depends(dich_vu)):
    can_kho(dv)
    dv.kho.doc_lai()
    return {'ok': True}
