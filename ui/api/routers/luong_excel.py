"""Trang Chạy bước Excel (url '/', mã luong_excel) — Bước 0 kiểm tra → 1 phân loại → 2 sổ theo dõi → 3 đơn Word
(03-chay-buoc.md). Tuyến chung (kiểm lệnh, chạy, kết quả, mở thư mục) ở api/chay_buoc.py; theo dõi / log / dừng ở /api/viec.
Trang Streamlit tương ứng: ui/views/1_luong_excel.py → ui/trang/chay_buoc.ve('excel').
Danh sách đã làm của địa bàn (Biểu 1, dia_ban.json "da_lam") chọn và lưu ở ô "Tổng hợp thửa đã xử lý" của trang này (PUT /da-lam —
13/11/2026, người dùng: "Gộp về Bước 1, bỏ ở Quản trị"; trước đó là khung Danh sách đã làm của trang Quản trị)."""

import zipfile
from pathlib import Path

import config
import da_lam
from core import commands, paths, thong_bao, tien_trinh
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from api import chay_buoc as CB
from api import dinh_danh
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_SAI, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/luong-excel', tags=['luong-excel'])
CB.gan_tuyen_chung(router, 'excel')


@router.get('/ngu-canh')
def ngu_canh(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Mở trang / đổi địa bàn / việc vừa xong / ↻: danh sách phân loại để làm việc (danh_sach — phiên, TDP do máy chủ tự chọn:
    commands.danh_sach_buoc_1, kèm trạng thái từng bước; từ hai mục là phường nhập theo từng tổ, trang hỏi ô Tổ dân phố), file Excel (tdp:
    mục của danh_sach theo tên file), phiên có Bước 1."""
    ds = commands.danh_sach_buoc_1([(ma[0], t) for t, ma in paths.list_tdp(ca_chua_gan=True).items()], config.ten_co_dau(nc.dia_ban)[1])
    raw = paths.list_raw_excel()
    return {'dia_ban': nc.dia_ban,
            'danh_sach': [{**d, 'buoc': CB.ds_buoc('excel', tien_trinh.trang_thai_dot(d['phien']))} for d in ds],
            'tep_excel': [{**t, 'tdp': commands.tdp_theo_file(ds, t['ten'])} for t in CB.ten_excel(raw)],
            'thu_muc_excel': paths.rel(nc.dd['INPUT_EXCEL']).replace('\\', '/'),
            'phien_buoc1': paths.list_runs(), 'buoc': CB.ds_buoc('excel', tien_trinh.trang_thai_dot('')),
            # danh sách đã làm đang lưu của địa bàn ({file, sheet} | None) — ô Tổng hợp thửa đã xử lý mở ra là file này
            'da_lam': da_lam.doc_khai_bao(nc.dd['DIA_BAN_PATH'])}


class DaLam(BaseModel):
    file: str | None = None
    sheet: str = ''


@router.put('/da-lam')
def luu_da_lam(than: DaLam, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Ô "Tổng hợp thửa đã xử lý" của Bước 0 / 1 (13/11/2026, người dùng: "Gộp về Bước 1, bỏ ở Quản trị"): chọn là LƯU danh sách đã làm
    (Biểu 1) của địa bàn vào dia_ban.json "da_lam" (file + sheet — da_lam.luu_khai_bao); danh sách dùng chung cho Bước 1 (lọc thửa đã xử
    lý theo tờ / thửa), Bước 4 (không OCR), Bước 5 (không xuất, không đánh dấu sổ) và trang Rà soát OCR (nhãn Hồ sơ đã làm). file None /
    '' = bỏ danh sách. File phải có trong ô chọn (dau_vao/excel/ — CB._tep); đọc thử trước (lần đầu ~10 giây qua LibreOffice),
    đọc không được → 422 và không lưu. Tuyến có ở bản đóng gói (router quản trị thì không). Đang chạy việc → 423; tab ngữ cảnh cũ → 409;
    dia_ban.json hỏng → 422. → khai báo đã lưu + câu đọc thử."""
    dv.viec.can_ranh()
    sheet = dinh_danh.nfc(than.sheet) or da_lam.SHEET_MAC_DINH
    ten, cau = None, ''
    if than.file:
        duong = CB._tep(than.file, paths.list_raw_excel(), 'file')
        ten = Path(duong).name
        try:
            dl = da_lam.doc_file(duong, sheet)
        except (da_lam.DaLamLoi, ValueError, KeyError, OSError, zipfile.BadZipFile) as e:
            raise LoiApi(422, DU_LIEU_SAI, thong_bao.cau_loi(e) if not isinstance(e, zipfile.BadZipFile) else
                         'file Excel hỏng hoặc không phải file Excel (.xlsx) — mở thử bằng Excel; hỏng thì xóa / thay file', truong='file') from None
        cau = f'Đọc được {len(dl)} mã GCN và {len(dl.to_thua)} thửa (tờ/thửa bản đồ địa chính) trong {dl.so_dong} dòng.'
    f = nc.dd['DIA_BAN_PATH']
    with dv.khoa.giu(f'dia_ban_json:{dv.root}:{nc.dia_ban}', 'Đang lưu khai báo địa bàn ở tab khác — chờ xong rồi làm lại.', cho=5):
        dv.cau_hinh.doc_json(f, {})
        da_lam.luu_khai_bao(ten, sheet, f)
    return {'khai_bao': da_lam.doc_khai_bao(f), 'cau': cau}
