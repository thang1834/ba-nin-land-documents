"""Tab Báo cáo ngày của trang Tiến độ (trang riêng đến 11/11/2026; tên module `tien_do_…` = router của trang Tiến độ, bản không có
trang Tiến độ thì không gắn) — TRANG MẪU của giao diện mới (07-tien-do-bao-cao-hoi-dap-quan-tri.md, phần Báo cáo ngày + "Bổ sung sau
soát"). Từ 12/11/2026 theo khung file "BÁO CÁO CÔNG VIỆC": bảng TỔNG HỢP mỗi thôn một dòng + mỗi thôn một bảng sáu dòng loại đất; số
đã bàn giao VPĐK, kỳ theo dõi và Phân khai 2026 / 2027 (không bắt buộc) nhập tay ngay trên trang (ghi thẳng vào file báo cáo). Từ
17/11/2026 Tổng phân khai tự tính từ danh sách phân loại Bước 1 theo thôn; trang hiện thêm hai sheet tờ bản đồ thôn cũ / quy đổi tờ.

Đủ mẫu hình mọi trang dùng: cổng riêng của trang (chỉ chế độ máy — dừng TRƯỚC cổng kho của vỏ nên 0 lời gọi Drive), ngữ cảnh (nc_doc /
nc_ghi), đọc file + nhớ đệm theo (đường dẫn, mtime, cỡ), lệnh ghi có khóa theo tên (tạo file, lưu số nhập tay), chạy việc qua JobService
(dừng / log ở /api/viec), tải file, câu lỗi tiếng Việt. Nghiệp vụ nằm trọn trong scripts/bao_cao_ngay.py.
"""

import zipfile
from datetime import date, datetime

import config
from core import paths, thong_bao, tien_do_hien
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field

from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_SAI, FILE_HONG, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi
from api.viec import DANG_CHAY_VIEC

NHAN = 'Báo cáo ngày'                   # nhãn việc (JobRunner) — trang khác nhận ra việc của trang này theo nhãn
LOAI = 'bao_cao_ngay'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
LOI_DOC = (ValueError, OSError, zipfile.BadZipFile, KeyError)       # BadZipFile: xlsx hỏng / 0 byte (07 A.7, B.22)
SO_TOI_DA = 9_999_999
CAU_KHO = ('Báo cáo ngày hiện chỉ đọc dữ liệu trên máy (chế độ máy) — như cả trang Tiến độ. Chế độ kho Drive chưa hỗ trợ: dùng '
           'trên máy quản trị hoặc máy đã kéo dữ liệu về.')


def cau_chua_co_thon():
    """Câu khi địa bàn chưa có thôn nào: cách khai theo bản (config.cau_khai_dia_ban — bản đóng gói không có trang Quản trị địa bàn)."""
    return ('Chưa có thôn / TDP nào trong thon.json của địa bàn — ' + config.cau_khai_dia_ban('thon')
            + ' rồi mở lại trang: file báo cáo sẽ tự tạo theo mẫu.')


CAU_DANG_MO = 'Không ghi được file báo cáo — file đang mở trong Excel? Đóng file rồi lưu lại.'


def _chi_che_do_may(dv: DichVu = Depends(dich_vu)):
    """Cổng riêng của trang (chạy trước cổng của vỏ): chế độ kho → 409 chi_che_do_may, mọi endpoint, không chạm Drive (07 D.25)."""
    if dv.kho.tren_kho():
        raise LoiApi(409, 'chi_che_do_may', CAU_KHO)


router = APIRouter(prefix='/api/bao-cao-ngay', tags=['bao-cao-ngay'], dependencies=[Depends(_chi_che_do_may)])


class BanGiao(BaseModel):
    giao_gcn: int | None = Field(None, ge=0, le=SO_TOI_DA)
    giao_don: int | None = Field(None, ge=0, le=SO_TOI_DA)


class NhapTay(BaseModel):
    """Số nhập tay của một thôn: phân khai 2026 / 2027 và số đã bàn giao VPĐK theo loại đất (None = để trống)."""
    thon: str = Field(min_length=1, max_length=120)
    phan_khai_2026: int | None = Field(None, ge=0, le=SO_TOI_DA)
    phan_khai_2027: int | None = Field(None, ge=0, le=SO_TOI_DA)
    ban_giao: dict[str, BanGiao] = Field(default_factory=dict, max_length=7)       # sáu loại đất + dòng Chưa khớp danh sách phân khai


class Ky(BaseModel):
    ky: str = Field('', max_length=80)


def _bc():
    return paths.load_script('bao_cao_ngay.py')


def _nguon(dv, nc):
    return _bc().NguonMay(nc.dia_ban, root=dv.root)


def _cau_loi_doc(e):
    if isinstance(e, zipfile.BadZipFile):
        return 'file không phải Excel (.xlsx) hoặc bị hỏng'
    return thong_bao.cau_loi(e)


# ------------------------------------------------------------------------------------------------ trạng thái
@router.get('/trang-thai')
def trang_thai(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Mở trang: danh sách thôn, có file chưa, file sửa lúc nào, lần cập nhật gần nhất (bao_cao_ngay.json — ba trạng thái: chưa có /
    hỏng / có). Không ghi gì: file chưa có thì SPA gọi POST /tao-file."""
    ng = _nguon(dv, nc)
    out = {'dia_ban': nc.dia_ban, 'thon': [], 'loi_thon': '', 'co_file': False, 'tep': ng.mo_ta(), 'ten_file': config.BAO_CAO_NGAY_FILE,
           'sua_luc': '', 'tom_tat': None, 'loi_tom_tat': '', 'chu_thon': _bc().chu_thon(config.cap_xa(nc.dia_ban)) or 'Thôn / TDP'}
    try:
        out['thon'] = ng.danh_sach_thon()
    except LOI_DOC as e:
        out['loi_thon'] = f'Không đọc được file báo cáo: {_cau_loi_doc(e)}'
    out['co_file'] = ng.co_bao_cao()
    if out['co_file']:
        out['sua_luc'] = datetime.fromtimestamp(ng.tep.stat().st_mtime).strftime('%d/%m/%Y %H:%M')
    try:
        tt = ng.doc_tom_tat()
    except LOI_DOC:                          # file có mà hỏng: không nói "Chưa cập nhật lần nào" (T2-207); không lộ tên lớp lỗi (07 A.1)
        out['loi_tom_tat'] = (f'Không đọc được {_bc().TEN_TOM_TAT} (file cụt / hỏng) — thông tin lần cập nhật gần nhất không hiện; bấm '
                              '**▶ Cập nhật hôm nay** để ghi lại.')
        tt = None
    if tt:
        out['tom_tat'] = tien_do_hien.tom_tat_bao_cao_ngay(tt)
    return out


@router.post('/tao-file')
def tao_file(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Có thôn mà chưa có file → dựng file theo mẫu (SPA tự gọi khi mở trang — giữ "mở trang là có file"). Hai tab cùng gọi: khóa theo
    tên, bên sau thấy file đã có → 409 da_co (SPA coi như xong). Chưa có thôn → 422, không tạo gì. Tạo cả khi việc khác đang chạy (07 B.27)."""
    ng = _nguon(dv, nc)
    with dv.khoa.giu(f'{LOAI}:tao:{dv.root}:{nc.dia_ban}', cho=60):
        if ng.co_bao_cao():
            raise LoiApi(409, 'da_co', 'File báo cáo đã có.')
        try:
            thon = ng.danh_sach_thon()
        except LOI_DOC as e:
            raise LoiApi(422, FILE_HONG, f'Không đọc được file báo cáo: {_cau_loi_doc(e)}') from None
        if not thon:
            raise LoiApi(422, 'chua_co_thon', cau_chua_co_thon())
        try:
            ng.tao_bao_cao(thon)
        except LOI_DOC as e:
            raise LoiApi(422, 'khong_tao_duoc', f'Không tạo được file báo cáo: {_cau_loi_doc(e)}') from None
    return {'thon': thon, 'cau': f'Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: {len(thon)} thôn / TDP ({", ".join(thon)}). Bấm '
                                  '**▶ Cập nhật hôm nay** để ghi số liệu.'}


# ------------------------------------------------------------------------------------------------ đọc file
def _doc_noi_dung(dv, ng):
    st = ng.tep.stat()
    khoa = ('bcn_noi_dung', str(ng.tep), st.st_mtime_ns, st.st_size)
    nd = dv.nho.get(khoa)
    if nd is None:
        nd = _bc().doc_noi_dung(ng.doc_bao_cao())
        for k in [k for k in list(dv.nho) if k[0] == 'bcn_noi_dung']:      # list(): luồng khác có thể thêm khóa cùng lúc
            dv.nho.pop(k, None)
        dv.nho[khoa] = nd
    return nd                                       # biến cục bộ: luồng khác bỏ khóa ngay sau đó cũng không KeyError


@router.get('/bao-cao')
def bao_cao(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """Nội dung file báo cáo cho trang, các ô công thức tính lại như trong file (openpyxl không tính công thức — khuôn do
    core/tien_do_hien.bao_cao_ngay dựng, máy chủ trung tâm dùng chung cho bản web): 'tong_hop' mỗi thôn một dòng + 'tong_cong'; 'thon'
    mỗi thôn sáu dòng loại đất + dòng tổng; 'ghi_chu' cách tính Tổng phân khai; 'bang_phu' hai sheet tờ bản đồ thôn cũ / quy đổi tờ.
    File hỏng → 422 câu nêu cách xử lý (07 D.38)."""
    ng = _nguon(dv, nc)
    if not ng.co_bao_cao():
        raise LoiApi(404, 'chua_co_file', 'Chưa có file báo cáo.')
    try:
        nd = _doc_noi_dung(dv, ng)
    except LOI_DOC as e:
        raise LoiApi(422, FILE_HONG, f'Không đọc được file báo cáo ({_cau_loi_doc(e)}) — file hỏng hoặc đang được ghi: xóa file để tạo '
                     'lại theo mẫu, hoặc tải lại trang (F5).') from None
    return tien_do_hien.bao_cao_ngay(nd)


@router.get('/tai-file')
def tai_file(nc: NC = Depends(nc_doc()), dv: DichVu = Depends(dich_vu)):
    """⬇ Tải file báo cáo: tên cố định BAO_CAO_CONG_VIEC.xlsx, nội dung đọc lúc bấm (07 D.80)."""
    ng = _nguon(dv, nc)
    if not ng.co_bao_cao():
        raise LoiApi(404, 'chua_co_file', 'Chưa có file báo cáo.')
    return Response(ng.doc_bao_cao(), media_type=MIME_XLSX,
                    headers={'Content-Disposition': f'attachment; filename="{config.BAO_CAO_NGAY_FILE}"'})


# ------------------------------------------------------------------------------------------------ số nhập tay
def _sua_file(dv, nc, ham):
    """Đọc – sửa – ghi file báo cáo dưới khóa theo tên. Lượt ▶ Cập nhật hôm nay đang chạy → 423 (lượt đó cũng ghi file này); file
    đang mở trong Excel → 423; chưa có file → 404; file hỏng / thôn không có → 422."""
    ng = _nguon(dv, nc)
    if dv.viec.nhan_dang_chay() == NHAN:
        raise LoiApi(423, DANG_CHAY_VIEC, 'Đang cập nhật báo cáo — chờ xong rồi lưu lại.')
    with dv.khoa.giu(f'{LOAI}:sua:{dv.root}:{nc.dia_ban}', cho=30):
        if not ng.co_bao_cao():
            raise LoiApi(404, 'chua_co_file', 'Chưa có file báo cáo.')
        try:
            ng.sua(ham)
        except PermissionError:
            raise LoiApi(423, 'file_dang_mo', CAU_DANG_MO) from None
        except LOI_DOC as e:
            raise LoiApi(422, FILE_HONG if isinstance(e, zipfile.BadZipFile) else DU_LIEU_SAI,
                         f'Không lưu được: {_cau_loi_doc(e)}') from None


@router.put('/nhap-tay')
def nhap_tay(body: NhapTay, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu số nhập tay của một thôn: Phân khai 2026 / 2027 (sheet TỔNG HỢP) và Đã bàn giao VPĐK theo loại đất (sheet thôn); dòng có số
    bàn giao đổi ghi Ngày thực hiện = hôm nay. Mã loại đất lạ → 422."""
    bc = _bc()
    la = sorted(set(body.ban_giao) - {ma for ma, _ in bc.LOAI_DAT})
    if la:
        raise LoiApi(422, DU_LIEU_SAI, f'Loại đất không có trong mẫu: {", ".join(la)}', truong='ban_giao')
    ban_giao = {ma: (b.giao_gcn, b.giao_don) for ma, b in body.ban_giao.items()}
    _sua_file(dv, nc, lambda wb: bc.ghi_nhap_tay(wb, body.thon, (body.phan_khai_2026, body.phan_khai_2027), ban_giao, date.today()))
    return {'cau': f'Đã lưu số nhập tay của {body.thon}.'}


@router.put('/ky-theo-doi')
def ky_theo_doi(body: Ky, nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """Lưu dòng "Kỳ theo dõi: …" (ô A2 của sheet TỔNG HỢP; sheet thôn tham chiếu ô đó)."""
    _sua_file(dv, nc, lambda wb: _bc().ghi_ky(wb, body.ky))
    return {'cau': 'Đã lưu kỳ theo dõi.'}


# ------------------------------------------------------------------------------------------------ chạy việc
@router.post('/cap-nhat', status_code=202)
def cap_nhat(nc: NC = Depends(nc_ghi()), dv: DichVu = Depends(dich_vu)):
    """▶ Cập nhật hôm nay: chạy scripts/bao_cao_ngay.py --dia-ban <địa bàn của ngữ cảnh> (không --khong-tinh-lai), nhãn 'Báo cáo ngày'.
    Đang có việc → 423 'Đang chạy: …'. Theo dõi / dừng / log ở /api/viec/* (07 D.19, D.33, D.35)."""
    return dv.viec.chay(LOAI, NHAN, 'bao_cao_ngay.py', ['--dia-ban', nc.dia_ban], dia_ban=nc.dia_ban)
