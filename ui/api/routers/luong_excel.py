"""Trang Chạy bước Excel (url '/', mã luong_excel) — Bước 0 kiểm tra → 1 phân loại → 2 sổ theo dõi → 3 đơn Word, chế độ máy và kho
(03-chay-buoc.md). Tuyến chung (kiểm lệnh, chạy, kết quả, mở thư mục, tải về) ở api/chay_buoc.py; theo dõi / log / dừng ở /api/viec.
Trang Streamlit tương ứng: ui/views/1_luong_excel.py → ui/trang/chay_buoc.ve('excel').
Danh sách đã làm của địa bàn (Biểu 1, dia_ban.json "da_lam") chọn và lưu ở ô "Tổng hợp thửa đã xử lý" của trang này (PUT /da-lam —
13/11/2026, người dùng: "Gộp về Bước 1, bỏ ở Quản trị"; trước đó là khung Danh sách đã làm của trang Quản trị)."""

import zipfile
from pathlib import Path

import config
import da_lam
from core import commands, paths, thong_bao, tien_trinh
from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel

from api import chay_buoc as CB
from api import dinh_danh, tai_len
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_SAI, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

router = APIRouter(prefix='/api/luong-excel', tags=['luong-excel'])
GIOI_HAN_THAN = {'/api/luong-excel/tai-len-excel': tai_len.GIOI_HAN_BYTE + 1024 ** 2}
DUOI_EXCEL = {'.xlsx', '.xls', '.xlsm', '.ods'}             # 03 B.1 / D.11: máy chủ tự lọc (Streamlit chỉ lọc ở ô chọn file)
CB.gan_tuyen_chung(router, 'excel')


def _ten_windows(ok, bo):
    """Tên Excel có ký tự Windows không nhận (a?b.xlsx…) → bỏ kèm lý do: lên kho được nhưng bộ chạy kéo về vùng tạm thì hỏng (soát PR #145)."""
    giu = []
    for t in ok:
        try:
            dinh_danh.ten_an_toan(t.ten.rsplit('/', 1)[-1], 'tep')
            giu.append(t)
        except LoiApi:
            bo = [*bo, (t.ten, 'tên có ký tự không dùng được trên Windows (\\ / : * ? " < > |, dấu chấm / khoảng trắng cuối) — đổi tên rồi tải lại')]
    return giu, bo


@router.get('/ngu-canh')
def ngu_canh(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Mở trang / đổi địa bàn / việc vừa xong / ↻: danh sách phân loại để làm việc (danh_sach — phiên, TDP do máy chủ tự chọn:
    commands.danh_sach_buoc_1, kèm trạng thái từng bước; từ hai mục là phường nhập theo từng tổ, trang hỏi ô Tổ dân phố), file Excel (tdp:
    mục của danh_sach theo tên file), phiên có Bước 1. Chế độ kho: đọc từ kho (nhớ 60 s), lỗi đọc → loi_kho và danh_sach rỗng (không
    thành "chưa có Bước 1" rồi mở phiên mới)."""
    CB.lam_moi_kho(nc, dv)
    lk = CB.LoiKho(nc)
    ds = commands.danh_sach_buoc_1([(ma[0], t) for t, ma in paths.list_tdp(ca_chua_gan=True).items()], config.ten_co_dau(nc.dia_ban)[1])
    raw = paths.list_raw_excel()
    out = {'che_do': 'drive' if nc.tren_kho else 'local', 'dia_ban': nc.dia_ban,
           'danh_sach': [{**d, 'buoc': CB.ds_buoc('excel', tien_trinh.trang_thai_dot(d['phien']))} for d in ds],
           'tep_excel': [{**t, 'tdp': commands.tdp_theo_file(ds, t['ten'])} for t in CB.ten_excel(raw)],
           'thu_muc_excel': 'dau_vao/excel/' if nc.tren_kho else paths.rel(nc.dd['INPUT_EXCEL']).replace('\\', '/'),
           'phien_buoc1': paths.list_runs(), 'buoc': CB.ds_buoc('excel', tien_trinh.trang_thai_dot('')),
           # danh sách đã làm đang lưu của địa bàn ({file, sheet} | None) — ô Tổng hợp thửa đã xử lý mở ra là file này
           'da_lam': da_lam.doc_khai_bao(nc.dd['DIA_BAN_PATH'])}
    out['loi_kho'] = lk.lay()
    if out['loi_kho']:
        out['danh_sach'] = []
    return out


class DaLam(BaseModel):
    file: str | None = None
    sheet: str = ''


@router.put('/da-lam')
def luu_da_lam(than: DaLam, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Ô "Tổng hợp thửa đã xử lý" của Bước 0 / 1 (13/11/2026, người dùng: "Gộp về Bước 1, bỏ ở Quản trị"): chọn là LƯU danh sách đã làm
    (Biểu 1) của địa bàn vào dia_ban.json "da_lam" (file + sheet — da_lam.luu_khai_bao); danh sách dùng chung cho Bước 1 (lọc thửa đã xử
    lý theo tờ / thửa), Bước 4 (không OCR), Bước 5 (không xuất, không đánh dấu sổ) và trang Rà soát OCR (nhãn Hồ sơ đã làm). file None /
    '' = bỏ danh sách. File phải có trong ô chọn (dau_vao/excel/ — CB._tep); chế độ máy đọc thử trước (lần đầu ~10 giây qua LibreOffice),
    đọc không được → 422 và không lưu; chế độ kho chỉ lưu tên (file nằm trên kho, bước đọc khi chạy) — dia_ban.json vẫn là file TRÊN MÁY
    như các khai báo khác (R10). Tuyến có ở bản đóng gói (router quản trị thì không). Đang chạy việc → 423; tab ngữ cảnh cũ → 409;
    dia_ban.json hỏng → 422. → khai báo đã lưu + câu đọc thử."""
    dv.viec.can_ranh()
    sheet = dinh_danh.nfc(than.sheet) or da_lam.SHEET_MAC_DINH
    ten, cau = None, ''
    if than.file:
        CB.lam_moi_kho(nc, dv)
        duong = CB._tep(than.file, paths.list_raw_excel(), 'file')
        ten = Path(duong).name
        if not nc.tren_kho:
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


@router.post('/tai-len-excel')
def tai_len_excel(tep: list[UploadFile] = File(...), duong_dan: list[str] = Form([]), nc: NC = Depends(nc_ghi()),
                  dv: DichVu = Depends(dich_vu)):
    """⬆ Tải lên kho (chỉ chế độ kho — chế độ máy chép bằng Explorer, 03 câu hỏi 13): Excel TDP → dau_vao/excel/ trên kho, không đè, tên
    NFC; kho ≥ 95 % → 507 không tải file nào (03 D.10, D.11). Không bị khóa khi đang chạy việc (03 mục 7.3)."""
    if not nc.tren_kho:
        raise LoiApi(409, 'chi_che_do_kho', 'Chế độ máy: chép file Excel vào thư mục dau_vao/excel/ của địa bàn bằng Explorer.')
    ok, bo = tai_len.nhan(tep, duong_dan, DUOI_EXCEL)
    ok, bo = _ten_windows(ok, bo)
    from core import kho_ui
    from kho.loi import KhoLoi
    with dv.khoa.giu(f'tai_len_excel:{dv.root}:{nc.dia_ban}', cau='Đang tải Excel lên kho ở tab khác — chờ xong rồi tải lại.'):
        out = [{'ten': t, 'dich': None, 'ghi_chu': ly_do} for t, ly_do in bo]
        if ok:
            try:                                                # kho ≥ 95 % (kho_ui tự kiểm, một lần) → 507; lỗi khác → "Không tải lên kho được: …"
                kq = kho_ui.tai_len_excel([(t.ten, t.doc()) for t in ok])
            except (KhoLoi, ValueError, OSError) as e:
                raise tai_len.loi_luu(e, True) from None
            out = [{'ten': t, 'dich': d, 'ghi_chu': g} for t, d, g in kq] + out
    return {'ket_qua': out}
