"""Đọc nhật ký cho trang Quản trị → Nhật ký (routers/nhat_ky.py): tên tiếng Việt của việc / loại / nguồn, bộ lọc, chi tiết từng ô của
một dòng và file Excel theo bộ lọc. Chỉ đọc — ghi ở trung_tam/nhat_ky.py và trigger của bảng lich_su.

Nối nhat_ky với lich_su: cùng `luot`. Một lượt có thể ghi nhiều dòng nhat_ky (gộp bảng): trong Excel mỗi dòng lich_su chỉ ra một lần, dưới
dòng nhat_ky của đúng bản ghi đó; không có dòng nào như vậy thì dưới dòng nhat_ky đầu tiên của lượt."""

import io
import json
from datetime import date, timedelta, timezone
from functools import lru_cache

import openpyxl
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import String, and_, cast, func, or_, select

from trung_tam import mo_hinh as MODELS
from trung_tam import ra_soat as REVIEW

GIO_VN = timezone(timedelta(hours=7))
TRAN_CHI_TIET = 200             # dòng lich_su mỗi lần xem chi tiết
TRAN_EXCEL = 50_000             # dòng (ô) của một file Excel
TRANG_TOI_DA = 1_000_000        # tham số `trang` của GET /api/v1/nhat-ky (bản Rust nhường ngoài khoảng)
LO_DOC = 500
DAI_O = 32_000                  # Excel chỉ chứa 32.767 ký tự một ô

# = NHAN_NGUON của ui/web/src/components/lich_su/nhan-nguon.ts
TEN_NGUON = {'tay': 'Sửa tay', 'ocr': 'Máy đọc', 'gop': 'Gộp bảng', 'nhap_don': 'Nhập đơn', 'thu_hoi': 'Thu hồi', 'day_len': 'Đẩy dữ liệu',
             'khoi_phuc': 'Khôi phục', 'tu_dong': 'Tự động', 'khac': 'Sửa thẳng máy chủ'}

# mọi hành động / loại mà mã ghi vào nhat_ky (test_nhat_ky_trang.py quét mã); không có ở đây thì trang hiện nguyên mã
TEN_HANH_DONG = {
    'dang_nhap': 'Đăng nhập', 'dang_xuat': 'Đăng xuất', 'dang_nhap_hong': 'Đăng nhập không được', 'tai_ve': 'Tải về', 'nhan': 'Máy thợ nhận', 'them': 'Thêm', 'sua': 'Sửa', 'xoa': 'Xóa', 'nhap': 'Nhập dữ liệu',
    'cap_nhat': 'Cập nhật', 'khoi_phuc': 'Khôi phục', 'day_len': 'Đẩy dữ liệu', 'tai_len': 'Tải lên', 'tai_zip': 'Tải gói ZIP',
    'xuat_excel': 'Xuất Excel', 'cap_quyen': 'Cấp quyền', 'bo_quyen': 'Bỏ quyền', 'thu_hoi': 'Thu hồi', 'tao_ma_ghep': 'Tạo mã ghép',
    'cap_khoa_tho': 'Cấp khóa máy thợ', 'tho_ocr': 'Máy thợ trả kết quả OCR', 'tho_tep': 'Máy thợ trả tệp', 'tho_buoc_1': 'Áp kết quả Bước 1',
    'tho_ban_do': 'Áp kết quả đọc bản đồ', 'giu_nguyen': 'Giữ nguyên', 'luu_ho_so': 'Lưu vào hồ sơ', 'go_ocr': 'Gỡ khỏi OCR',
    'ky_bu': 'Ký bù', 'bo_sung_cccd': 'Bổ sung CCCD', 'gan_cccd': 'Gắn CCCD', 'chu_ky_cho': 'Gửi chữ ký chờ ghép', 'huy': 'Hủy', 'chuyen': 'Chuyển vào OCR',
    'cat': 'Cất', 'dua_lai': 'Đưa lại', 'chia': 'Chia bảng', 'gop': 'Gộp bảng', 'xong': 'Làm xong', 'loi': 'Báo lỗi',
    'danh_dau': 'Đánh dấu bàn giao', 'bo_danh_dau': 'Bỏ đánh dấu bàn giao', 'them_trang': 'Thêm trang', 'xoa_trang': 'Xóa trang',
    'xoay_trang': 'Xoay trang', 'sua_trang': 'Sửa trang', 'doi_nhom': 'Đổi nhóm GCN / GT', 'nan_trang': 'Chỉnh 4 góc trang',
    'sua_ma': 'Sửa mã', 'doi_thon': 'Đổi thôn', 'hoan_tat': 'Hoàn tất', 'mo_lai': 'Mở lại', 'chep_gt': 'Chép GT', 'tu_do_gt': 'Tự dò thẻ GT',
    'goi_y_ma': 'Tự đọc mã bìa', 'don_anh': 'Dọn ảnh', 'hoan_tac': 'Hoàn tác', 'them_bo': 'Thêm bộ bản đồ', 'sua_bo': 'Sửa bộ bản đồ', 'bo_chinh': 'Đổi bộ chính',
    'sua_thang': 'Sửa thẳng CSDL', 'bo_bo': 'Bỏ bộ bản đồ', 'xoa_to_khong_ro': 'Xóa tờ không rõ nguồn',
    'gui_anh': 'Gửi ảnh', 'xoa_anh': 'Xóa ảnh', 'ghi_ket_qua': 'Ghi kết quả đọc ảnh', 'dong': 'Đóng', 'bat': 'Bật', 'tat': 'Tắt',
    'ra_lenh_chup': 'Ra lệnh chụp', 'doc': 'Đọc', 'xem_giay_to': 'Xem giấy tờ', 'tim_cccd': 'Tìm theo số CCCD',
    'han_luu': 'Dọn theo hạn lưu', 'xoa_theo_yeu_cau': 'Xóa theo yêu cầu', 'xoa_anh_ban_giao': 'Xóa ảnh đã bàn giao 12 tháng',
}
TEN_DOI_TUONG = {
    'ra_soat_dong': 'dòng rà soát', 'ra_soat_bang': 'bảng rà soát', 'ho_so_phien': 'hồ sơ đã OCR', 'phien_ocr': 'phiên OCR', 'don_dkdd': 'đơn ĐKĐĐ',
    'tn_ho_so': 'hồ sơ tiếp nhận', 'ho_so_quet': 'hồ sơ quét chờ OCR', 'theo_doi_thua': 'thửa của sổ theo dõi', 'theo_doi': 'sổ theo dõi',
    'quy_chu': 'quy chủ thửa', 'doi_chieu_chu': 'dòng đối chiếu chủ', 'ban_do': 'bản đồ', 'bao_cao': 'báo cáo', 'bao_cao_ngay': 'báo cáo ngày',
    'ban_giao': 'sổ bàn giao', 'da_lam': 'danh sách đã làm', 'tien_do_moc': 'mốc tiến độ', 'tep_dia_ban': 'tệp của địa bàn', 'viec': 'việc',
    'nguoi_dung': 'người dùng', 'thiet_bi': 'thiết bị', 'quyen_dia_ban': 'quyền địa bàn', 'ma_ghep': 'mã ghép điện thoại', 'dia_ban': 'địa bàn',
    'thon': 'thôn', 'tinh': 'tỉnh', 'so_theo_doi_chia_se': 'chia sẻ Sheet sổ theo dõi', 'phan_loai_chia_se': 'chia sẻ Sheet phân loại',
    'bao_cao_ngay_chia_se': 'chia sẻ Sheet báo cáo ngày', 'nhat_ky': 'nhật ký',
    'csdl': 'cơ sở dữ liệu', 'dang_nhap': 'đăng nhập', 'don_mo': 'đơn đang mở', 'tripod': 'điện thoại tripod', 'phieu_ke_thua': 'phiếu kê thửa',
    'kiem_trung': 'kiểm trùng', 'ho_so': 'hồ sơ', 'sheet_tdp_drive': 'sheet TDP trên Drive', 'vbdlis_tien_do': 'tiến độ VBDLIS',
}
# loại của dòng nhat_ky về đúng một bản ghi → bảng của lich_su
BANG_CUA = {'ra_soat_dong': 'ra_soat_dong', 'theo_doi_thua': 'theo_doi_thua', 'quy_chu': 'quy_chu_sua', 'don_dkdd': 'don_dkdd'}
TEN_BANG = {b: TEN_DOI_TUONG[dt] for dt, b in BANG_CUA.items()}
TEN_VIEC = {'them': 'Thêm', 'sua': 'Sửa', 'xoa': 'Xóa'}

TEN_O = {
    'ma': 'Mã', 'ma_dong': 'ID dòng', 'ma_ho_so': 'Mã hồ sơ', 'ma_to_thua': 'Mã tờ-thửa', 'trang_thai': 'Trạng thái', 'ghi_chu': 'Ghi chú',
    'bang': 'Bảng', 'tab': 'Sheet', 'phien_ocr_id': 'Phiên OCR số', 'phien': 'Phiên', 'thon': 'Thôn', 'ho_ten': 'Họ tên', 'mau': 'Mẫu đơn',
    'so_thua': 'Số thửa', 'ngay_luu': 'Ngày lưu', 'ky_bu_luc': 'Ký bù lúc', 'nguon': 'Nguồn', 'tep_don_id': 'Tệp đơn', 'tep_cccd_id': 'Tệp CCCD',
    'tep_chu_ky_id': 'Tệp chữ ký', 'tep_truoc_id': 'Ảnh mặt trước', 'tep_sau_id': 'Ảnh mặt sau', 'ten': 'Tên', 'email': 'Gmail', 'vai': 'Vai',
    'khoa': 'Khóa', 'loai': 'Loại', 'so_dong': 'Số dòng', 'so_ho_so': 'Số hồ sơ', 'ly_do': 'Lý do', 'tham_so': 'Tham số', 'loi': 'Lỗi',
    'bao_cao': 'Báo cáo', 'thu_tu': 'Thứ tự', 'to_ban_do': 'Tờ bản đồ', 'thon_cu': 'Thôn cũ', 'ten_tinh': 'Tỉnh', 'ten_xa': 'Xã', 'ma_xa': 'Mã xã',
    'trang': 'Trang', 'xoay': 'Xoay', 'goc': '4 góc', 'cap': 'Cấp', 'ghi_de': 'Ghi đè', 'them': 'Thêm', 'sua': 'Sửa', 'xoa': 'Xóa',
    'don_vi': 'Đơn vị', 'bang_csdl': 'Bảng', 'role': 'Tài khoản CSDL', 'gia_tri': 'Giá trị', 'may': 'Máy đọc', 'so_tep': 'Số tệp', 'loc': 'Bộ lọc',
    '_phan_loai': 'Phân loại C, D, I, J (OCR)', '_rel': 'Quan hệ theo tài liệu', '_issues': 'Vấn đề tự phát hiện', '_file_gcn': 'File GCN',
    '_file_gt': 'File GT', '_so_trang': 'Trang GCN / GT', '_yellow': 'Ô tô vàng', '_khong_cot': 'Cột bảng không có',
    'anh': 'Ảnh', 'doc_the': 'Đọc được thẻ', 'dien_thoai': 'Điện thoại', 'thay': 'Thay điện thoại', 'chup': 'Chụp', 'tu_don': 'Từ đơn đã lưu',
    'tep': 'Tệp', 'so_trang': 'Số trang', 'giay': 'Giấy tờ', 'md5': 'MD5 file sheet', 'so_o': 'Số ô đã ghi', 'sao_luu': 'Bản sao lưu trước ghi',
    'dot': 'Đợt', 'ghi': 'Số TB đã ghi', 'bo_qua': 'Số TB bỏ qua',
}


# ------------------------------------------------------------------------------------------------------------ chữ
@lru_cache(maxsize=1)
def _review_columns():
    return {c: n if c.startswith('_') else f'{c} · {n}' for c, n in REVIEW.loi()[1].DATA_COLUMNS}


def ten_o(cot, bang=None):
    """Tên ô cho người đọc: cột rà soát theo bảng của Bước 4, ô của form đơn theo đường dẫn trong form, còn lại theo TEN_O (không có thì
    giữ nguyên — cột sổ theo dõi / quy chủ đã là chữ Việt)."""
    if bang == 'ra_soat_dong' and cot in (rs := _review_columns()):
        return rs[cot]
    if cot.startswith('form.'):
        return 'Form đơn: ' + cot[5:].replace('.', ' › ')
    return TEN_O.get(cot, cot)


def chu(v):
    """Giá trị JSON → chữ một ô: ngày {"ngay": …} thành dd/mm/yyyy, danh sách chữ nối bằng dấu phẩy."""
    if v is None or v == {} or v == []:
        return ''
    if isinstance(v, bool):
        return 'có' if v else 'không'
    if isinstance(v, dict) and set(v) == {'ngay'}:
        try:
            return date.fromisoformat(v['ngay']).strftime('%d/%m/%Y')
        except (TypeError, ValueError):
            pass
    if isinstance(v, list) and all(isinstance(x, (str, int, float)) and not isinstance(x, bool) for x in v):
        return ', '.join(map(str, v))
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


def _flatten(d, head=''):
    """dict / danh sách dict lồng nhau → {đường dẫn: giá trị} (ngày {"ngay": …} là một giá trị)."""
    ra = {}
    for k, v in d.items():
        k = f'{head}{k}'
        if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            v = {str(i): x for i, x in enumerate(v, 1)}
        if isinstance(v, dict) and v and set(v) != {'ngay'}:
            ra.update(_flatten(v, f'{k}.'))
        else:
            ra[k] = v
    return ra


def cac_o(truoc, sau, bang=None):
    """Hai ảnh trước / sau → [{cot, ten, cu, moi}] (chữ) của các ô khác nhau; chỉ có một bên thì mọi ô có giá trị của bên đó."""
    a, b = (_flatten(x if isinstance(x, dict) else {} if x is None else {'gia_tri': x}) for x in (truoc, sau))
    ra = []
    for k in [*a, *(k for k in b if k not in a)]:
        old, new = chu(a.get(k)), chu(b.get(k))
        if old != new:
            ra.append({'cot': k, 'ten': ten_o(k, bang), 'cu': old, 'moi': new})
    return ra


def _summary(v):
    """Ảnh trước / sau của dòng nhat_ky → một ô chữ."""
    if not isinstance(v, dict):
        return chu(v)
    return '; '.join(f'{ten_o(k)}: {c}' for k, x in _flatten(v).items() if (c := chu(x)))


# ------------------------------------------------------------------------------------------------------------ lọc, dòng
def ma_co_ten(ten, tim):
    """Các mã của bảng tên {mã: tên} mà tên có chứa `tim` (không phân biệt hoa thường) — tìm theo chữ người đọc thấy ở cột Việc / Nguồn."""
    t = tim.lower()
    return [k for k, v in ten.items() if t in v.lower()]


def dieu_kien(nguoi_dung_id=None, thiet_bi_id=None, dia_ban_id=None, doi_tuong=None, hanh_dong=None, nguon=None, luot=None, tim=None,
              tu_luc=None, den_luc=None, truoc_id=None):
    """Điều kiện WHERE của bộ lọc. `tim` (không phân biệt hoa thường): mã hồ sơ / đơn / dòng / tờ-thửa có chứa chữ này — cột ma, doi_tuong_id
    của dòng nhật ký, hoặc dòng lịch sử cùng lượt (việc cả lô: OCR, gộp, đẩy dữ liệu); hoặc chữ trong phần trước / sau (tên, Gmail, giá trị
    ô), Gmail / họ tên của người làm, tên máy, tên xã của địa bàn, tên việc / loại / nguồn (TEN_HANH_DONG, TEN_DOI_TUONG, TEN_NGUON)."""
    N, L = MODELS.NhatKy, MODELS.LichSu
    conditions = [cot == v for cot, v in ((N.thiet_bi_id, thiet_bi_id), (N.dia_ban_id, dia_ban_id), (N.doi_tuong, doi_tuong), (N.hanh_dong, hanh_dong),
                                  (N.nguon, nguon), (N.luot, luot)) if v is not None]
    if nguoi_dung_id is not None:                        # việc nền, đẩy dữ liệu: dòng chỉ có email của người đó (cột Người của trang)
        email = select(MODELS.NguoiDung.email).where(MODELS.NguoiDung.id == nguoi_dung_id).scalar_subquery()
        conditions.append(or_(N.nguoi_dung_id == nguoi_dung_id, and_(N.nguoi_dung_id.is_(None), N.email == email)))
    if tu_luc is not None:
        conditions.append(N.luc >= tu_luc)
    if den_luc is not None:
        conditions.append(N.luc < den_luc)
    if truoc_id is not None:
        conditions.append(N.id < truoc_id)
    if tim:
        def co(*cot):
            return or_(*(func.strpos(func.lower(c), func.lower(tim)) > 0 for c in cot))
        # không viết "… OR luot IN (…)": lịch sử vài trăm nghìn dòng thì PostgreSQL dò danh sách lượt lại cho từng dòng nhật ký (hàng phút)
        matching_turns = select(L.luot).where(co(L.ma, L.ma_ho_so)).distinct().subquery()
        ten = [cot.in_(ma) for cot, bang in ((N.hanh_dong, TEN_HANH_DONG), (N.doi_tuong, TEN_DOI_TUONG), (N.nguon, TEN_NGUON))
               if (ma := ma_co_ten(bang, tim))]
        users = select(MODELS.NguoiDung.id).where(co(MODELS.NguoiDung.email, MODELS.NguoiDung.ho_ten))
        devices = select(MODELS.ThietBi.id).where(co(MODELS.ThietBi.ten))
        localities = select(MODELS.DiaBan.id).where(co(MODELS.DiaBan.ten_xa))
        own = or_(co(N.ma, N.doi_tuong_id, N.email, cast(N.truoc, String), cast(N.sau, String)), N.nguoi_dung_id.in_(users),
                    N.thiet_bi_id.in_(devices), N.dia_ban_id.in_(localities), *ten)
        conditions.append(N.id.in_(select(N.id).where(own).union(select(N.id).join(matching_turns, matching_turns.c.luot == N.luot))))
    return conditions


def dong(d):
    return {'id': d.id, 'luc': d.luc.isoformat(), 'nguoi_dung_id': d.nguoi_dung_id, 'thiet_bi_id': d.thiet_bi_id, 'dia_ban_id': d.dia_ban_id,
            'hanh_dong': d.hanh_dong, 'doi_tuong': d.doi_tuong, 'doi_tuong_id': d.doi_tuong_id, 'truoc': d.truoc, 'sau': d.sau,
            'email': d.email, 'nguon': d.nguon, 'luot': d.luot, 'ma': d.ma}


def chi_tiet(phien, d):
    """Một dòng nhat_ky (`o`: ô khác nhau của chính dòng đó) + các dòng lich_su cùng lượt (`dong`, dòng của đúng bản ghi đó trước, tối đa
    TRAN_CHI_TIET); `con` = số dòng lich_su chưa trả."""
    L = MODELS.LichSu
    total = phien.execute(select(func.count()).select_from(L).where(L.luot == d.luot)).scalar()
    order = [L.id]
    if (bang := BANG_CUA.get(d.doi_tuong)) and d.doi_tuong_id:
        khoa = L.ma if bang == 'quy_chu_sua' else cast(L.ban_ghi_id, String)
        order.insert(0, func.coalesce(and_(L.bang == bang, khoa == d.doi_tuong_id), False).desc())
    ds = [{'bang': x.bang, 'ten_bang': TEN_BANG.get(x.bang, x.bang), 'viec': x.viec, 'ma': x.ma, 'nhom': x.nhom, 'o': cac_o(x.truoc, x.sau, x.bang)}
          for x in phien.execute(select(L).where(L.luot == d.luot).order_by(*order).limit(TRAN_CHI_TIET)).scalars()]
    truoc = d.truoc
    if isinstance(truoc, dict) and isinstance(d.sau, dict):      # khóa của dòng (dòng sửa ô ghi ở `truoc`), không phải ô vừa bị xóa
        truoc = {k: v for k, v in truoc.items() if k in d.sau or k not in ('ma_dong', 'ma_to_thua')}
    return {**dong(d), 'o': cac_o(truoc, d.sau, d.doi_tuong), 'dong': ds, 'con': total - len(ds)}


# ------------------------------------------------------------------------------------------------------------ Excel
COT_EXCEL = (('Lúc', 19), ('Người', 28), ('Máy', 22), ('Địa bàn', 20), ('Nguồn', 16), ('Việc', 26), ('Loại', 20), ('Mã', 26), ('Ô', 34),
             ('Giá trị cũ', 44), ('Giá trị mới', 44))


class QuaNhieu(Exception):
    """Bộ lọc ra hơn TRAN_EXCEL dòng."""


def _history_by_turn(phien, luot):
    """{lượt: [(id, (bảng, khóa bản ghi), việc, mã, các ô)]} của các lượt — quá TRAN_EXCEL ô → QuaNhieu."""
    L, ra, cell_count = MODELS.LichSu, {}, 0
    query = select(L.id, L.luot, L.bang, L.ban_ghi_id, L.ma, L.viec, L.truoc, L.sau).where(L.luot.in_(luot)).order_by(L.id)
    for id_, lt, bang, record_id, ma, viec, truoc, sau in phien.execute(query.execution_options(yield_per=LO_DOC)):
        o = cac_o(truoc, sau, bang)
        cell_count += len(o)
        if cell_count > TRAN_EXCEL:
            raise QuaNhieu
        ra.setdefault(lt, []).append((id_, (bang, ma if bang == 'quy_chu_sua' else str(record_id)), viec, ma or '', o))
    return ra


def _excel_rows(phien, conditions):
    """Bộ sinh các hàng (11 chữ) theo bộ lọc, mới trước."""
    N = MODELS.NhatKy
    ten = [dict(phien.execute(select(b.id, c)).all()) for b, c in ((MODELS.NguoiDung, MODELS.NguoiDung.email), (MODELS.ThietBi, MODELS.ThietBi.ten), (MODELS.DiaBan, MODELS.DiaBan.ten_xa))]

    def label(i, id_):
        return '' if id_ is None else ten[i].get(id_) or f'số {id_}'

    emitted, truoc_id = set(), None                       # da_ra: id các dòng lich_su đã ra ở hàng trên
    while True:
        query = select(N).where(*conditions, *([N.id < truoc_id] if truoc_id is not None else [])).order_by(N.id.desc()).limit(LO_DOC)
        ds = phien.execute(query).scalars().all()
        if not ds:
            return
        truoc_id = ds[-1].id
        by_turn = _history_by_turn(phien, {d.luot for d in ds})
        own = {(lt, BANG_CUA[dt], khoa) for lt, dt, khoa in phien.execute(
            select(N.luot, N.doi_tuong, N.doi_tuong_id).where(N.luot.in_(list(by_turn)), N.doi_tuong.in_(list(BANG_CUA))))}
        for d in ds:
            head = [d.luc.astimezone(GIO_VN).strftime('%d/%m/%Y %H:%M:%S'), d.email or label(0, d.nguoi_dung_id) or 'lệnh trên máy chủ',
                   label(1, d.thiet_bi_id), label(2, d.dia_ban_id), TEN_NGUON.get(d.nguon, d.nguon or '')]
            viec, own_key, has_cell = TEN_HANH_DONG.get(d.hanh_dong, d.hanh_dong), (BANG_CUA.get(d.doi_tuong), d.doi_tuong_id), False
            for id_, khoa, cell_action, ma, o in by_turn.get(d.luot, ()):
                if id_ in emitted or khoa != own_key and (d.luot, *khoa) in own:
                    continue
                emitted.add(id_)
                action_name = viec if cell_action == d.hanh_dong else f'{viec} · {TEN_VIEC[cell_action]}'
                for x in o:
                    has_cell = True
                    yield [*head, action_name, TEN_BANG.get(khoa[0], khoa[0]), ma, x['ten'], x['cu'], x['moi']]
            if not has_cell:
                yield [*head, viec, TEN_DOI_TUONG.get(d.doi_tuong, d.doi_tuong), d.ma or d.doi_tuong_id or '', '', _summary(d.truoc), _summary(d.sau)]


def _cell(sheet, v):
    """Chữ thuần: chữ bắt đầu bằng = + - @ không thành công thức khi mở bằng Excel, kể cả khi bấm sửa ô (quotePrefix)."""
    v = ILLEGAL_CHARACTERS_RE.sub('', v)[:DAI_O]
    if not v.startswith(('=', '+', '-', '@', '#')):
        return v
    o = WriteOnlyCell(sheet, value=v)
    o.data_type = 's'
    o.quotePrefix = True
    return o


def xuat_excel(phien, conditions):
    """(nội dung xlsx, số hàng) của nhật ký theo điều kiện `dk`; quá TRAN_EXCEL hàng → QuaNhieu."""
    workbook = openpyxl.Workbook(write_only=True)
    sheet = workbook.create_sheet('Nhật ký')
    for j, (_, width) in enumerate(COT_EXCEL, 1):
        sheet.column_dimensions[get_column_letter(j)].width = width
    sheet.freeze_panes = 'A2'
    head = [WriteOnlyCell(sheet, value=t) for t, _ in COT_EXCEL]
    for o in head:
        o.font = Font(bold=True)
    sheet.append(head)
    n, ra = 0, io.BytesIO()
    try:
        for row in _excel_rows(phien, conditions):
            n += 1
            if n > TRAN_EXCEL:
                raise QuaNhieu
            sheet.append([_cell(sheet, v) for v in row])
    finally:
        workbook.save(ra)                                     # openpyxl chỉ xóa file tạm của bảng khi lưu
    return ra.getvalue(), n
