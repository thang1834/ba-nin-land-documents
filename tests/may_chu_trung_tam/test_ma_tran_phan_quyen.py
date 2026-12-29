"""Ma trận phân quyền theo đối tượng (BM-2 của docs/ke-hoach-cai-thien.md): MỌI tuyến của máy chủ trung tâm phải khai vào BANG dưới đây
đúng một nhóm, và từng nhóm bị gọi thử bằng những người không được phép. Tuyến mới chưa khai → test_moi_tuyen_da_khai_vao_ma_tran đỏ.

Sáu nhóm:
- X / S  `dia_ban`   theo địa bàn của đối tượng: cần quyền xem (X) / sửa (S) ở địa bàn đó (xac_thuc.kiem_quyen);
- QT     `quan_tri`  chỉ quản trị viên (xac_thuc.ADMIN);
- THO    `tho`       quản trị viên hoặc khóa máy thợ (xac_thuc.TUYEN_CUA_THO);
- CK     `cong_khai` không cần đăng nhập, có chủ đích — kèm lý do;
- TOI    `cua_toi`   chỉ đối tượng của chính người gọi (lệnh chụp của điện thoại mình) — kèm lý do;
- CHUNG  `chung`     đã đăng nhập, không nhận id đối tượng nào (tự lọc theo quyền của người gọi) — kèm lý do.

Thế giới mẫu (fixture `tg`): địa bàn A và địa bàn B; B có đủ đối tượng (thôn, phiên OCR + dòng rà soát, thửa sổ theo dõi, việc, báo cáo, hồ sơ
tiếp nhận + trang, đơn, đơn đang mở, lệnh tripod…), chữ nào của B cũng mang dấu DAU_B. Người gọi thử:
- chưa đăng nhập, phiên đã thu hồi → 401 ở mọi tuyến cần đăng nhập;
- khóa máy thợ → 403 ở mọi tuyến ngoài TUYEN_CUA_THO;
- phiên điện thoại (ghép bằng mã QR, kể cả của quản trị viên, máy khai loại gì cũng vậy — cả `windows` / `mac`) → 403 ở mọi tuyến ngoài
  TUYEN_CUA_DIEN_THOAI, CSDL không đổi; tuyến trong bảng qua được lớp đăng nhập (đối chứng); phiên của mã cài máy thợ → như vậy với
  TUYEN_CUA_CAI_MAY_THO;
- nhân viên (có quyền sửa cả hai địa bàn) → 403 ở tuyến quản trị / máy thợ;
- người chỉ có quyền ở A gọi id của B → 403 (mã riêng của tuyến thì ghi `cheo=`), CSDL không đổi một dòng;
- người chỉ có quyền XEM ở B: tuyến S → 403, CSDL không đổi; tuyến X → không bị chặn quyền (đối chứng: mẫu và thân yêu cầu tới được chỗ
  kiểm quyền);
- người khác (cùng địa bàn, và ngoài địa bàn) gọi đối tượng `cua_toi` → mã từ chối của tuyến, CSDL không đổi;
- TRON: người có quyền ở A đưa địa bàn A lên đường dẫn kèm id đối tượng của B ở thân / query / khúc sau → không lộ, không đổi dữ liệu B.

Thêm tuyến mới: thêm một dòng vào BANG (đúng 'PHƯƠNG THỨC đường dẫn' của FastAPI). Tuyến theo địa bàn có thân thì ghi thân tối thiểu hợp lệ
(json= / params= / files= / data= / content=; giá trị phụ thuộc thế giới mẫu thì viết hàm nhận `tg`) — tuyến trả 422 trước khi kiểm quyền
làm ca của nó đỏ. Đối tượng mới thì thêm vào fixture `tg` và ID_THEO_DAU. Chưa dựng được mẫu thì ghi chua_co_mau='lý do' (ca ma trận bỏ, kiểm
kê vẫn tính). Thiếu kiểm quyền thật thì KHÔNG nới bảng: ghi lo={'<người gọi>': 'lý do'} (ca đó xfail strict) và báo để sửa mã.

Mỗi (tuyến × người gọi) là một CA CON mang tên tuyến (fixture `subtests` của pytest; báo cáo: SUBFAILED[<PHƯƠNG THỨC đường dẫn>] <tên
test>), không phải một ca `parametrize`: app FastAPI dựng lại bảng tuyến ở lần gọi đầu (~0,4 giây mỗi app) nên hơn nghìn ca parametrize
chạy 7–8 phút (đo 28/11/2026: 448 giây), còn các ca của cùng một người gọi dùng chung một app và một thế giới mẫu thì cả file chưa tới
một phút. Riêng ca khai lo= là ca parametrize thật mang xfail(strict=True) — test_thieu_kiem_quyen_da_biet.

Chạy được cả hai chế độ (trong tiến trình, HTTP thật): dữ liệu dựng bằng `phien`, gọi bằng `may_khach`; chỉ phần kiểm kê đọc bảng tuyến
của FastAPI là chi_python."""

import collections
import hashlib
import re
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, text, update

from trung_tam import mo_hinh as M
from trung_tam.kho_tep import KhoTep

from .gia_lap import b64

DAU_B = 'BIMATB'                            # mọi chữ của địa bàn B mang dấu này — trả lời cho người ngoài B không được có
SHA = 'a' * 64
JPEG = b'\xff\xd8\xff\xe0' + b'\0' * 32
ANH = ('anh.jpg', JPEG, 'image/jpeg')
HOM_NAY = datetime.now(timezone(timedelta(hours=7))).date().isoformat()
DS_HO_SO = b'[]'                            # danh sách hồ sơ xuất kèm báo cáo mẫu (gói ZIP rỗng) — cũng là tệp B đã tải lên, có trong kho
SHA_DS = hashlib.sha256(DS_HO_SO).hexdigest()


# ---------------------------------------------------------------------------------------------------------------- bảng khai
def X(**kw):
    return {'nhom': 'dia_ban', 'can': 'xem', **kw}


def S(**kw):
    return {'nhom': 'dia_ban', 'can': 'sua', **kw}


def QT(**kw):
    return {'nhom': 'quan_tri', **kw}


def THO():
    return {'nhom': 'tho'}


def CK(ly_do, **kw):
    return {'nhom': 'cong_khai', 'ly_do': ly_do, **kw}


def TOI(ly_do, tu_choi, **kw):
    return {'nhom': 'cua_toi', 'ly_do': ly_do, 'tu_choi': tu_choi, **kw}


def CHUNG(ly_do, **kw):
    return {'nhom': 'chung', 'ly_do': ly_do, **kw}


_APP = 'app hỏi bản mới / tải bộ cài trước khi đăng nhập (mục 5k)'
_VE = 'trình duyệt tải thẳng bằng vé 256 bit cấp cho người có quyền, quyền kiểm lại mỗi lần dùng vé'
_WEB = 'bản dựng tĩnh của bản web và cấu hình đăng nhập của nó'
_CUA_MINH = 'chỉ người gọi và thứ của chính họ'
_LOC = 'danh sách tự lọc theo địa bàn người gọi có quyền'
_LENH = 'lệnh chụp của đúng điện thoại đang giữ lệnh — máy khác coi như lệnh đã hết (409)'
_CHI_CHU = 'cùng địa bàn sửa được của nhau nhưng không xóa (24/11/2026)'
_DON_WEB = {'mau': 'x', 'du_lieu': {}}

BANG = {
    # ---- trang_dau, suc_khoe, ban_app
    'GET /': CK('trang đầu tĩnh cho điện thoại quét mã ghép'),
    'GET /api/v1/suc-khoe': CK('kiểm máy chủ sống, không có dữ liệu'),
    'GET /api/v1/ban-app/{nen}': CK(_APP),
    'GET /api/v1/ban-app/{nen}/tep/{ten}': CK(_APP),
    'GET /api/v1/ban-app/{nen}/bo-cai': CK(_APP),
    # ---- dang_nhap
    'POST /api/v1/dang-nhap/google': CK('cửa đăng nhập: kiểm ID token Google, Gmail phải có sẵn'),
    'POST /api/v1/dang-xuat': CHUNG(_CUA_MINH),
    'POST /api/v1/phien-web/cookie': CHUNG(_CUA_MINH),         # đổi chuỗi của chính phiên đang gọi sang cookie
    'GET /api/v1/toi': CHUNG(_CUA_MINH, loc=True),
    'POST /api/v1/ma-ghep': X(json=lambda tg: {'dia_ban_id': tg['b']}),
    'POST /api/v1/dang-nhap/ma-ghep': CK('cửa đăng nhập bằng mã ghép một lần'),
    # ---- quan_tri_nguoi
    'GET /api/v1/quan-tri/nguoi-dung': QT(),
    'POST /api/v1/quan-tri/nguoi-dung': QT(),
    'PATCH /api/v1/quan-tri/nguoi-dung/{id_}': QT(),
    'PUT /api/v1/quan-tri/nguoi-dung/{id_}/quyen/{dia_ban:path}': QT(),
    'DELETE /api/v1/quan-tri/nguoi-dung/{id_}/quyen/{dia_ban:path}': QT(),
    'GET /api/v1/quan-tri/thiet-bi': QT(),
    'POST /api/v1/quan-tri/thiet-bi/{id_}/thu-hoi': QT(),
    'POST /api/v1/quan-tri/dia-ban/{id_}/xoa-ho-so': QT(),
    'POST /api/v1/quan-tri/dia-ban/{id_}/xoa-anh-ban-giao': QT(),
    # ---- quan_tri_dia_ban
    'GET /api/v1/quan-tri-dia-ban/tong-quan': QT(),
    'POST /api/v1/quan-tri-dia-ban/cat': QT(),
    'POST /api/v1/quan-tri-dia-ban/tinh': QT(),
    'PUT /api/v1/quan-tri-dia-ban/tinh': QT(),
    'POST /api/v1/quan-tri-dia-ban/kiem-ten': QT(),
    'POST /api/v1/quan-tri-dia-ban/tao': QT(),
    'PUT /api/v1/quan-tri-dia-ban/xa': QT(),
    'GET /api/v1/quan-tri-dia-ban/thon-moi-xa': QT(),
    'POST /api/v1/quan-tri-dia-ban/thon/kiem': QT(),
    'PUT /api/v1/quan-tri-dia-ban/thon': QT(),
    'GET /api/v1/quan-tri-dia-ban/to': QT(),
    'PUT /api/v1/quan-tri-dia-ban/to': QT(),
    'GET /api/v1/quan-tri-dia-ban/quy-doi-to': QT(),
    'PUT /api/v1/quan-tri-dia-ban/quy-doi-to': QT(),
    'POST /api/v1/quan-tri-dia-ban/quy-doi-to/thu': QT(),
    'PUT /api/v1/quan-tri-dia-ban/vbdlis/cau-hinh': QT(),
    # ---- quan_tri_ban_do
    'GET /api/v1/dia-ban/{id_}/quan-tri-ban-do/bo': QT(),
    'GET /api/v1/dia-ban/{id_}/quan-tri-ban-do/bo/file': QT(),
    'POST /api/v1/dia-ban/{id_}/quan-tri-ban-do/bo': QT(),
    'PUT /api/v1/dia-ban/{id_}/quan-tri-ban-do/bo': QT(),
    'PUT /api/v1/dia-ban/{id_}/quan-tri-ban-do/bo-chinh': QT(),
    'DELETE /api/v1/dia-ban/{id_}/quan-tri-ban-do/bo': QT(),
    'POST /api/v1/dia-ban/{id_}/quan-tri-ban-do/doc': QT(),
    'DELETE /api/v1/dia-ban/{id_}/quan-tri-ban-do/to-khong-ro-nguon': QT(),
    # ---- dia_ban
    'GET /api/v1/dia-ban': CHUNG(_LOC, loc=True),
    'POST /api/v1/dia-ban': QT(),
    'PATCH /api/v1/dia-ban/{id_}': QT(),
    'GET /api/v1/dia-ban/{id_}/vbdlis/cau-hinh': X(),
    'POST /api/v1/dia-ban/{id_}/vbdlis/tien-do': S(json={'dot': 'dot-thu', 'ban_ghi': [
        {'tb': '1', 'trang_thai': 'chua', 'cap_nhat_luc': '2026-12-20T08:00:00+07:00'}]}),
    'GET /api/v1/dia-ban/{id_}/vbdlis/tien-do': X(params={'dot': 'dot-thu'}),
    'GET /api/v1/dia-ban/{id_}/vbdlis/tien-do/xuat': X(params={'dot': 'dot-thu'}),
    'GET /api/v1/dia-ban/{id_}/thon': X(),
    'POST /api/v1/dia-ban/{id_}/thon': S(json={'ten': 'Thôn Thêm'}),
    'PATCH /api/v1/thon/{id_}': S(json={'phien_ban': 1, 'ten': 'Thôn Đổi'}),
    'DELETE /api/v1/thon/{id_}': S(params={'phien_ban': 1}),
    # ---- ra_soat
    'GET /api/v1/dia-ban/{id_}/phien-ocr': X(),
    'GET /api/v1/phien-ocr/{id_}/ra-soat': X(),
    'GET /api/v1/phien-ocr/{id_}/so-nen': X(),
    'PATCH /api/v1/ra-soat-dong/{id_}': S(json={'phien_ban': 1, 'trang_thai': 'Đã kiểm'}),
    'POST /api/v1/ra-soat-dong/{id_}/chep': S(json={'phien_ban': 1, 'trang_thai': 'Đã kiểm'}),
    'DELETE /api/v1/ra-soat-dong/{id_}': S(params={'phien_ban': 1}),
    'PUT /api/v1/dia-ban/{id_}/dang-lam': X(json={'tab': 't1'}),
    'DELETE /api/v1/dia-ban/{id_}/dang-lam': X(params={'tab': 't1'}),
    # ---- ra_soat_anh
    'GET /api/v1/ra-soat-dong/{id_}/trang-anh': X(),
    'GET /api/v1/ra-soat-dong/{id_}/anh': X(params={'trang': 0}),
    # ---- ra_soat_chia_gop
    'GET /api/v1/phien-ocr/{id_}/chia-gop': X(),
    'POST /api/v1/phien-ocr/{id_}/chia-gop/chia': S(json={'giao': [{'ten': 'Người Một', 'ma': []}]}),
    'GET /api/v1/phien-ocr/{id_}/chia-gop/{ma_chia}/zip': S(params={'phan': 'Người Một'}),
    'POST /api/v1/phien-ocr/{id_}/chia-gop/{ma_chia}/ve-tai': S(json={'phan': 'Người Một'}),
    'GET /api/v1/tai-zip-chia/{ve}': CK(_VE, ve_la=404),
    'PUT /api/v1/phien-ocr/{id_}/chia-gop/nap': S(content=b'khong phai xlsx', params={'ten': 'bang.xlsx'}),
    'POST /api/v1/phien-ocr/{id_}/chia-gop/so-sanh': S(json={'token': 'x'}),
    'POST /api/v1/phien-ocr/{id_}/chia-gop/ghi': S(json={'token': 'x'}),
    # ---- lich_su
    'GET /api/v1/phien-ocr/{id_}/lich-su': X(),
    'GET /api/v1/phien-ocr/{id_}/o-da-sua': X(params={'bang': 'ra_soat.xlsx'}),
    'GET /api/v1/phien-ocr/{id_}/dong-da-xoa': X(params={'bang': 'ra_soat.xlsx'}),
    'GET /api/v1/dia-ban/{id_}/lich-su': X(params={'loai': 'theo_doi', 'ma': '1/1'}),
    'POST /api/v1/ra-soat-dong/{id_}/khoi-phuc': S(json={'phien_ban': 1, 'lich_su_id': 1}),
    'POST /api/v1/phien-ocr/{id_}/khoi-phuc-dong': S(json={'lich_su_id': 1}),
    'POST /api/v1/phien-ocr/{id_}/khoi-phuc-luot': S(json={'luot': 'x'}),
    # ---- so_sach
    'GET /api/v1/dia-ban/{id_}/da-lam': X(),
    'PUT /api/v1/dia-ban/{id_}/da-lam': S(json={'tep': 'da_lam.xlsx'}),
    'GET /api/v1/dia-ban/{id_}/ban-giao': X(),
    'GET /api/v1/dia-ban/{id_}/ban-giao/ho-so': X(),
    'POST /api/v1/dia-ban/{id_}/ban-giao': S(json={'bao_cao': 'bao_cao/x.xlsx', 'ho_so': {'AB 111': {}}}),
    'DELETE /api/v1/dia-ban/{id_}/ban-giao': S(params={'bao_cao': 'bao_cao/x.xlsx'}),
    # ---- so_theo_doi
    'GET /api/v1/dia-ban/{id_}/so-theo-doi': X(),
    'POST /api/v1/dia-ban/{id_}/so-theo-doi/google-sheet': X(),
    'GET /api/v1/dia-ban/{id_}/so-theo-doi/chia-se': S(),
    'POST /api/v1/dia-ban/{id_}/so-theo-doi/chia-se': S(json={'email': 'ai@thu.vn'}),
    'DELETE /api/v1/dia-ban/{id_}/so-theo-doi/chia-se': S(params={'email': 'ai@thu.vn'}),
    'GET /api/v1/so-theo-doi/{id_}/ho-so': X(),
    'GET /api/v1/so-theo-doi/{id_}/ho-so/tep/{tep_id}': X(),
    'PATCH /api/v1/so-theo-doi/{id_}': S(json={'phien_ban': 1, 'thay_doi': {'ghi_chu': 'x'}}),
    # ---- viec
    'POST /api/v1/dia-ban/{id_}/viec': S(json={'loai': 'thu'}),
    'GET /api/v1/dia-ban/{id_}/viec': X(),
    'GET /api/v1/dia-ban/{id_}/viec-ton': X(),
    'GET /api/v1/dia-ban/{id_}/tim': X(params={'q': 'AB'}),                # tìm toàn cục Ctrl K (#811)
    'GET /api/v1/dia-ban/{id_}/kiem-trung': X(params={'ma': 'AB 111'}),    # kiểm trùng xuyên trang (CN-5): quyền xem
    'POST /api/v1/dia-ban/{id_}/kiem-trung': X(json={'cccd': '001234567890'}),    # như GET, số CCCD ở thân (không nằm trong địa chỉ)
    'POST /api/v1/viec/nhan': THO(),
    'GET /api/v1/viec/{id_}': X(),
    'POST /api/v1/viec/{id_}/huy': S(),
    'POST /api/v1/viec/{id_}/gia-han': THO(),
    'POST /api/v1/viec/{id_}/xong': THO(),
    'POST /api/v1/viec/{id_}/loi': THO(),
    # ---- bao_cao
    'POST /api/v1/phien-ocr/{id_}/bao-cao': S(json={}),
    'GET /api/v1/phien-ocr/{id_}/bao-cao': X(),
    'GET /api/v1/phien-ocr/{id_}/ban-giao': X(),
    'GET /api/v1/dia-ban/{id_}/bao-cao-gom': X(),
    'GET /api/v1/dia-ban/{id_}/ban-giao-drive': X(),
    'POST /api/v1/dia-ban/{id_}/bao-cao-gom': S(json={}),
    'GET /api/v1/bao-cao/{id_}/tai': X(),
    'GET /api/v1/bao-cao/{id_}/thong-bao': X(),
    'GET /api/v1/bao-cao/{id_}/ho-so': X(),
    'POST /api/v1/bao-cao/{id_}/ho-so/ve-tai': X(),
    'GET /api/v1/tai-zip-ho-so/{ve}': CK(_VE, ve_la=404),
    'POST /api/v1/bao-cao/{id_}/ban-giao': S(json={}),
    'DELETE /api/v1/bao-cao/{id_}/ban-giao': S(),
    # ---- ban_do
    'GET /api/v1/dia-ban/{id_}/ban-do/tong-quan': X(),
    'GET /api/v1/dia-ban/{id_}/ban-do/to': X(params={'so_to': '1'}),
    'GET /api/v1/dia-ban/{id_}/ban-do/nhieu-to': X(params={'so_to': '1'}),
    'GET /api/v1/dia-ban/{id_}/ban-do/can-quy-chu': X(),
    'GET /api/v1/dia-ban/{id_}/ban-do/tim-chu': X(params={'q': 'x'}),
    'GET /api/v1/dia-ban/{id_}/ban-do/thua': X(params={'so_to': '1', 'ma': '1'}),
    'GET /api/v1/dia-ban/{id_}/ban-do/sheet-drive': X(params={'tdp': 'Mỏ Thổ'}),
    'POST /api/v1/dia-ban/{id_}/ban-do/dong-bo-sheet': S(json={'tdp': 'Mỏ Thổ', 'che_do': 'thu'}),
    'PUT /api/v1/dia-ban/{id_}/ban-do/quy-chu': S(json={'so_to': '1', 'ma': '1', 'gia_tri': {}, 'goc': {}}),
    'PUT /api/v1/dia-ban/{id_}/ban-do/trang-thai-don': S(json={'so_to': '1', 'ma': '1', 'gia_tri': {}, 'goc': {}}),
    'PUT /api/v1/dia-ban/{id_}/ban-do/trang-thai-don/hang-loat': S(json={'ma': ['1_1'], 'trang_thai': 'đã thu đơn'}),
    'GET /api/v1/dia-ban/{id_}/ban-do/dien-thoai': X(),
    'GET /api/v1/dia-ban/{id_}/ban-do/dien-thoai/to': X(params={'so_to': '1'}),
    # ---- nhap (lệnh day_len của máy quản trị; vài tuyến máy thợ cũng gọi)
    'GET /api/v1/nhap/dia-ban': QT(),
    'PUT /api/v1/nhap/dia-ban': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/da-lam': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/ban-giao': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/so-theo-doi': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/phien-ocr/{ma_phien}': THO(),
    'PUT /api/v1/nhap/phien-ocr/{id_}/bang/{ten}': QT(),
    'GET /api/v1/nhap/phien-ocr/{id_}/bang/{ten}': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/bao-cao': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/tien-do-moc': QT(),
    'POST /api/v1/nhap/tep/thieu': THO(),
    'PUT /api/v1/nhap/tep/{sha256}': THO(),
    'PUT /api/v1/nhap/phien-ocr/{id_}/ho-so': THO(),
    'PUT /api/v1/nhap/dia-ban/{id_}/ho-so-quet': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/don': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/tep': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/ban-do/bo': QT(),
    'POST /api/v1/nhap/dia-ban/{id_}/ban-do/to-khac': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/ban-do/to': QT(),
    'PUT /api/v1/nhap/dia-ban/{id_}/ban-do/phan-loai': QT(),
    'GET /api/v1/nhap/dia-ban/{id_}/ban-do/quy-chu-sua': QT(),
    # ---- tiep_nhan
    'GET /api/v1/dia-ban/{id_}/tiep-nhan': X(),
    'GET /api/v1/dia-ban/{id_}/tiep-nhan/tim': X(params={'tu': 'AB'}),
    'GET /api/v1/dia-ban/{id_}/tiep-nhan/bo-sung': X(),
    'POST /api/v1/dia-ban/{id_}/tiep-nhan': S(json={'thon': 'Thôn ' + DAU_B}),
    'GET /api/v1/tiep-nhan/{id_}': X(),
    'POST /api/v1/tiep-nhan/{id_}/trang': S(files={'anh': ANH}, data={'loai': 'GCN'}),
    'DELETE /api/v1/tiep-nhan/{id_}/trang/{trang_id}': S(),
    'POST /api/v1/tiep-nhan/{id_}/trang/{trang_id}/xoay': S(json={'do': 90}),
    'POST /api/v1/tiep-nhan/{id_}/trang/{trang_id}/sua': S(json={'viec': 'doi_loai'}),
    'POST /api/v1/tiep-nhan/{id_}/trang/{trang_id}/nan': S(json={}),
    'POST /api/v1/tiep-nhan/{id_}/trang/{trang_id}/doc-vung': X(json={'vung': [0.1, 0.1, 0.5, 0.5]}),
    'POST /api/v1/tiep-nhan/{id_}/doi-nhom': S(json={}),
    'POST /api/v1/tiep-nhan/{id_}/thu-hoi': S(json={}, chi_chu=True),
    'GET /api/v1/tiep-nhan/{id_}/trang/{trang_id}/anh': X(),
    'PUT /api/v1/tiep-nhan/{id_}/ma': S(json={'ma': 'AB 12345678'}),
    'PUT /api/v1/tiep-nhan/{id_}/thon': S(json={'thon': 'Thôn ' + DAU_B}),
    'POST /api/v1/tiep-nhan/{id_}/hoan-tat': S(json={}),
    'POST /api/v1/tiep-nhan/{id_}/mo-lai': S(json={}),
    'GET /api/v1/tiep-nhan/{id_}/nguon-gt': X(),
    'POST /api/v1/tiep-nhan/{id_}/gt-tu/{nguon_id}': S(json={}),
    'DELETE /api/v1/tiep-nhan/{id_}': S(chi_chu=True),
    'GET /api/v1/tiep-nhan/{id_}/lich-su': X(),
    'POST /api/v1/tiep-nhan/{id_}/hoan-tac': S(json={'luot': 'luot-' + DAU_B}),
    'POST /api/v1/dia-ban/{id_}/tiep-nhan/don-anh': S(json={}),
    'POST /api/v1/dia-ban/{id_}/tiep-nhan/chuyen': S(json={'ngay': HOM_NAY}),
    # ---- don_dkdd
    'POST /api/v1/dia-ban/{id_}/tep/thieu': S(json={'sha256': [SHA]}),
    'PUT /api/v1/dia-ban/{id_}/tep/{sha256}': S(content=b'abc'),
    'POST /api/v1/dia-ban/{id_}/don': S(json={'ma_khach': 'khach-moi-1', 'ma': 'AB 333', 'thon': 'Thôn ' + DAU_B}),
    'GET /api/v1/dia-ban/{id_}/don': X(),
    'GET /api/v1/dia-ban/{id_}/cau-hinh-app': X(),
    'GET /api/v1/dia-ban/{id_}/don/tim': X(params={'tu': 'AB'}),
    'GET /api/v1/dia-ban/{id_}/don/in': X(params={'ngay': HOM_NAY}),
    'GET /api/v1/don/{id_}': X(),
    'GET /api/v1/don/{id_}/tep/{loai}': X(ts={'loai': 'don'}),
    'POST /api/v1/don/{id_}/ky-bu': S(json={'phien_ban': 1, 'chu_ky': SHA, 'don': SHA}),
    'POST /api/v1/don/{id_}/bo-sung-cccd': S(json={'phien_ban': 1, 'cccd': SHA}),
    'GET /api/v1/dia-ban/{id_}/don/chua-ky': X(),
    'POST /api/v1/don/{id_}/chu-ky-cho': S(files={'anh': ANH}),
    'DELETE /api/v1/don/{id_}': S(params={'phien_ban': 1}, chi_chu=True),
    'POST /api/v1/dia-ban/{id_}/don/chuyen': S(json={}),
    # ---- don_mo
    'POST /api/v1/dia-ban/{id_}/don-mo': S(json={}),
    'GET /api/v1/dia-ban/{id_}/don-mo': S(),
    'GET /api/v1/don-mo/{id_}': X(),
    'POST /api/v1/don-mo/{id_}/anh': S(files={'anh': ANH}, data={'loai': 'truoc'}),
    'GET /api/v1/don-mo/{id_}/anh/{loai}': X(),
    'DELETE /api/v1/don-mo/{id_}/anh/{loai}': S(),
    'PUT /api/v1/don-mo/{id_}/ket-qua': S(json={}),
    'POST /api/v1/don-mo/{id_}/dong': S(chi_chu=True),
    # ---- nhap_don, nhap_don_phieu, doi_chieu_chu
    'GET /api/v1/dia-ban/{id_}/nhap-don/mac-dinh': X(),
    'POST /api/v1/dia-ban/{id_}/nhap-don/xem-truoc': X(json=_DON_WEB),
    'POST /api/v1/dia-ban/{id_}/nhap-don/word': X(json=_DON_WEB),
    'GET /api/v1/dia-ban/{id_}/nhap-don/da-luu/{don_id}/word': X(),
    'POST /api/v1/dia-ban/{id_}/nhap-don/pdf': X(json=_DON_WEB),
    'POST /api/v1/dia-ban/{id_}/nhap-don/dung-don': S(json=_DON_WEB),
    'POST /api/v1/dia-ban/{id_}/nhap-don/thua': X(json={}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/phien': S(json={}),
    'GET /api/v1/dia-ban/{id_}/nhap-don/phien': S(params={'id': '1'}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/anh': S(files={'tep': ANH}, data={'don_id': '1', 'loai': 'truoc'}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/mo-da-luu': S(json=lambda tg: {'id': str(tg['don'])}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/luu-ho-so': S(json={'id': '1', 'phien_ban': 1}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua': X(json={}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua/word': X(json={}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua/pdf': X(json={}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua/doc': S(files={'tep': ANH}),
    'GET /api/v1/dia-ban/{id_}/nhap-don/doi-chieu-chu': S(),
    'POST /api/v1/dia-ban/{id_}/nhap-don/doi-chieu-chu/dung-ten-don': S(json={'ids': ['x']}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/doi-chieu-chu/giu-nguyen': S(json={'ids': ['x']}),
    'GET /api/v1/dia-ban/{id_}/nhap-don/anh-the/{loai}': S(params={'don_id': '1'}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/chi-in-cccd/pdf': S(json={'trang': []}),
    'POST /api/v1/dia-ban/{id_}/nhap-don/chi-in-cccd/gan': S(json={'tu_don_id': '1', 'den_don_id': '2'}),
    # ---- hoi_dap
    'GET /api/v1/hoi-dap/cau-hoi': CHUNG('nội dung Hỏi đáp chung, không có dữ liệu địa bàn'),
    'GET /api/v1/hoi-dap/huong-dan': CHUNG('nội dung Hỏi đáp chung, không có dữ liệu địa bàn'),
    # ---- tien_do, tien_do_bao_cao_ngay
    'GET /api/v1/dia-ban/{id_}/tien-do': X(),
    'GET /api/v1/dia-ban/{id_}/tien-do/theo-thoi-gian': X(),
    'GET /api/v1/tien-do/tong-quan': CHUNG(_LOC, loc=True),
    'POST /api/v1/tien-do/moc': CHUNG('chụp mốc cho các địa bàn người gọi xem được — ' + _LOC),
    'GET /api/v1/dia-ban/{id_}/bao-cao-ngay/trang-thai': X(),
    'GET /api/v1/dia-ban/{id_}/bao-cao-ngay/bao-cao': X(),
    'GET /api/v1/dia-ban/{id_}/bao-cao-ngay/tai-file': X(),
    'POST /api/v1/dia-ban/{id_}/bao-cao-ngay/tao-file': S(),
    'PUT /api/v1/dia-ban/{id_}/bao-cao-ngay/nhap-tay': S(json={'thon': 'Thôn ' + DAU_B}),
    'PUT /api/v1/dia-ban/{id_}/bao-cao-ngay/ky-theo-doi': S(json={}),
    'POST /api/v1/dia-ban/{id_}/bao-cao-ngay/cap-nhat': S(),
    'POST /api/v1/dia-ban/{id_}/bao-cao-ngay/google-sheet': X(),
    'GET /api/v1/dia-ban/{id_}/bao-cao-ngay/chia-se': S(),
    'POST /api/v1/dia-ban/{id_}/bao-cao-ngay/chia-se': S(json={'email': 'ai@thu.vn'}),
    'DELETE /api/v1/dia-ban/{id_}/bao-cao-ngay/chia-se': S(params={'email': 'ai@thu.vn'}),
    # ---- tripod
    'POST /api/v1/dia-ban/{id_}/tripod/bat': S(json={}),
    'POST /api/v1/dia-ban/{id_}/tripod/tat': S(),
    'GET /api/v1/dia-ban/{id_}/tripod/lenh': S(),
    'POST /api/v1/tripod/lenh/{lenh_id}/anh': TOI(_LENH, 409, files={'anh': ANH}),
    'POST /api/v1/tripod/lenh/{lenh_id}/loi': TOI(_LENH, 409, json={}),
    'GET /api/v1/dia-ban/{id_}/tripod': S(),
    'POST /api/v1/dia-ban/{id_}/tripod/chup': S(json=lambda tg: {'kieu': 'ho_so', 'ho_so_id': tg['ho_so'], 'loai': 'GCN'}),
    # ---- tho
    'POST /api/v1/quan-tri/may-tho': QT(),
    'GET /api/v1/quan-tri/may-tho': QT(),
    'GET /api/v1/dia-ban/{id_}/ho-so-quet': X(),
    'PUT /api/v1/dia-ban/{id_}/ho-so-quet': S(json={'don_vi': 'Thôn ' + DAU_B, 'tep': [{'duong': 'AB 111/GCN.pdf', 'sha256': SHA}]}),
    'PUT /api/v1/dia-ban/{id_}/ho-so-quet/zip': S(content=b'khong phai zip', params={'don_vi': 'Thôn ' + DAU_B}),
    'POST /api/v1/dia-ban/{id_}/ocr': S(json={'don_vi': 'Thôn ' + DAU_B}),
    'POST /api/v1/dia-ban/{id_}/day-len': QT(),
    'GET /api/v1/dia-ban/{id_}/ocr/tinh-trang': X(params={'don_vi': 'Thôn ' + DAU_B}),
    'POST /api/v1/dia-ban/{id_}/ocr/tao-lai': S(json={'phien': 'phien_b'}),
    'GET /api/v1/tho/viec/{id_}/goi': THO(),
    'GET /api/v1/tho/tep/{sha256}': THO(),
    'POST /api/v1/tho/viec/{id_}/ocr-xong': THO(),
    'POST /api/v1/tho/viec/{id_}/tep-xong': THO(),
    'POST /api/v1/tho/viec/{id_}/nhat-ky': THO(),
    'GET /api/v1/viec/{id_}/nhat-ky-truc-tiep': X(),
    'GET /api/v1/dia-ban/{id_}/tep': X(),
    'GET /api/v1/dia-ban/{id_}/tep/tai': X(params={'duong': 'x.xlsx'}),
    'PUT /api/v1/dia-ban/{id_}/tep-excel': S(content=b'khong phai xlsx', params={'ten': 'x.xlsx'}),
    'GET /api/v1/dia-ban/{id_}/buoc-1/ngu-canh': X(),
    'POST /api/v1/dia-ban/{id_}/buoc-1/kiem': X(json={'dot': 'dot_1'}),
    'POST /api/v1/dia-ban/{id_}/buoc-0': S(json={'dot': 'dot_1'}),
    'POST /api/v1/dia-ban/{id_}/buoc-1': S(json={'dot': 'dot_1'}),
    'POST /api/v1/dia-ban/{id_}/buoc-1/google-sheet': X(json={'dot': 'dot_1'}),
    'GET /api/v1/dia-ban/{id_}/buoc-1/google-sheet/chia-se': S(params={'dot': 'dot_1'}),
    'POST /api/v1/dia-ban/{id_}/buoc-1/google-sheet/chia-se': S(json={'email': 'ai@thu.vn'}, params={'dot': 'dot_1'}),
    'DELETE /api/v1/dia-ban/{id_}/buoc-1/google-sheet/chia-se': S(params={'dot': 'dot_1', 'email': 'ai@thu.vn'}),
    'PUT /api/v1/tho/thong-tin': THO(),
    'GET /api/v1/may-tho/doi-ten': CHUNG('tên các máy thợ nhận việc đổi tên — danh sách máy, không có dữ liệu địa bàn'),
    'GET /api/v1/may-tho/cua-toi': CHUNG(_CUA_MINH),
    'POST /api/v1/dia-ban/{id_}/doi-ten/doc': S(json={}),
    'POST /api/v1/dia-ban/{id_}/doi-ten/doi': S(json={}),
    'POST /api/v1/viec/{id_}/doi-ten/ke-hoach': X(json={}),
    'GET /api/v1/viec/{id_}/anh/{sha256}': X(),
    'POST /api/v1/dia-ban/{id_}/ban-do/doc': QT(),
    'PUT /api/v1/dia-ban/{id_}/ban-do/dgn': QT(),
    # ---- su_kien, nhat_ky, goi_ma, web
    'GET /api/v1/su-kien': CHUNG('luồng sự kiện tự lọc theo địa bàn người gọi có quyền (dong_bo.doc_su_kien)', tu_kiem=True),
    'GET /api/v1/nhat-ky': QT(),
    'GET /api/v1/nhat-ky/loc': QT(),
    'GET /api/v1/nhat-ky/xuat': QT(),
    'GET /api/v1/nhat-ky/{id_}/chi-tiet': QT(),
    'GET /api/v1/quan-tri/so-do': QT(),                                    # số đo máy chủ (PC-1, routers/so_do.py)
    'GET /api/v1/quan-tri/truy-van-cham': QT(),
    'GET /api/v1/goi-ma/{loai}': CHUNG('gói mã của thư mục Bá Nin cho app đã đăng nhập — {loai} là loại gói, không phải id đối tượng'),
    'GET /api/v1/goi-ma/{loai}/tep/{ten}': CHUNG('gói mã của thư mục Bá Nin cho app đã đăng nhập — {loai} là loại gói, không phải id đối tượng'),
    'GET /api/v1/tho/ban-rust': THO(),
    'GET /api/v1/tho/ban-rust/{ban}/tep/{ten}': THO(),
    'GET /lam-viec': CK(_WEB),
    'GET /lam-viec/{duong:path}': CK(_WEB),
    'GET /api/v1/web/cau-hinh': CK(_WEB),
    'GET /api/v1/web/ban': CK(_WEB),
}

# Đưa địa bàn A (người gọi có quyền sửa) lên đường dẫn, kèm id đối tượng của B ở thân / query / khúc sau của đường dẫn.
# tên: (phương thức, đường, tham số yêu cầu, các mã được trả — None: mã nào dưới 500 cũng được). Ca nào cũng phải không lộ chữ của B và
# không đổi dữ liệu B; tham số 'phai_co': chuỗi phải có trong trả lời; 'nhai': trả lời nhại lại chữ người gọi gửi nên không soát dấu của B.
TRON = {
    'word-cua-don-B': ('GET', '/api/v1/dia-ban/{a}/nhap-don/da-luu/{don}/word', {}, (404,)),
    'tripod-chup-vao-ho-so-B': ('POST', '/api/v1/dia-ban/{a}/tripod/chup',
                                {'json': lambda tg: {'kieu': 'ho_so', 'ho_so_id': tg['ho_so'], 'loai': 'GCN'}}, (404,)),
    'tripod-chup-vao-don-mo-B': ('POST', '/api/v1/dia-ban/{a}/tripod/chup',
                                 {'json': lambda tg: {'kieu': 'don', 'don_mo_id': tg['don_mo'], 'loai': 'truoc'}}, (403,)),
    'viec-tren-phien-ocr-B': ('POST', '/api/v1/dia-ban/{a}/viec', {'json': lambda tg: {'loai': 'thu', 'phien_ocr_id': tg['phien_ocr']}}, (422,)),
    'dang-lam-o-phien-ocr-B': ('PUT', '/api/v1/dia-ban/{a}/dang-lam',
                               {'json': lambda tg: {'tab': 't1', 'phien_ocr_id': tg['phien_ocr'], 'ma_ho_so': 'AB 111'}}, (404,)),
    'chuyen-ho-so-tiep-nhan-B': ('POST', '/api/v1/dia-ban/{a}/tiep-nhan/chuyen',
                                 {'json': lambda tg: {'ngay': HOM_NAY, 'ids': [tg['ho_so']], 'ca_chua_kiem': True}}, (409,)),
    'chuyen-don-B': ('POST', '/api/v1/dia-ban/{a}/don/chuyen', {'json': lambda tg: {'ids': [tg['don']]}}, (409,)),
    'lich-su-cua-don-B': ('GET', '/api/v1/dia-ban/{a}/lich-su', {'params': lambda tg: {'loai': 'don', 'ma': 'AB 222', 'don_id': tg['don']}}, (403,)),
    'chep-gt-tu-ho-so-B': ('POST', '/api/v1/tiep-nhan/{ho_so_a}/gt-tu/{ho_so}', {'json': {}}, (409,)),
    'xoa-trang-B-qua-ho-so-A': ('DELETE', '/api/v1/tiep-nhan/{ho_so_a}/trang/{trang}', {}, (404,)),
    'xoay-trang-B-qua-ho-so-A': ('POST', '/api/v1/tiep-nhan/{ho_so_a}/trang/{trang}/xoay', {'json': {'do': 90}}, (404,)),
    'doi-loai-trang-B-qua-ho-so-A': ('POST', '/api/v1/tiep-nhan/{ho_so_a}/trang/{trang}/sua', {'json': {'viec': 'doi_loai'}}, (404,)),
    'anh-trang-B-qua-ho-so-A': ('GET', '/api/v1/tiep-nhan/{ho_so_a}/trang/{trang}/anh', {}, (404,)),
    'anh-phien-don-mo-B': ('GET', '/api/v1/dia-ban/{a}/nhap-don/phien', {'params': lambda tg: {'id': str(tg['don_mo'])}}, (404,)),
    'gui-anh-vao-don-mo-B': ('POST', '/api/v1/dia-ban/{a}/nhap-don/anh',
                             {'files': {'tep': ANH}, 'data': lambda tg: {'don_id': str(tg['don_mo']), 'loai': 'truoc'}}, (404,)),
    'luu-ho-so-tu-don-mo-B': ('POST', '/api/v1/dia-ban/{a}/nhap-don/luu-ho-so',
                              {'json': lambda tg: {'id': str(tg['don_mo']), 'phien_ban': 1}}, (404,)),
    'mo-lai-don-mo-B': ('POST', '/api/v1/dia-ban/{a}/don-mo', {'json': lambda tg: {'id': tg['don_mo']}}, (200,)),      # mở đơn MỚI của người gọi ở A
    'mo-don-da-luu-B': ('POST', '/api/v1/dia-ban/{a}/nhap-don/mo-da-luu', {'json': lambda tg: {'id': str(tg['don'])}}, (404,)),
    'ho-so-ban-giao-cua-bao-cao-B': ('GET', '/api/v1/dia-ban/{a}/ban-giao/ho-so', {'params': {'bao_cao': 'bao_cao/' + DAU_B + '.xlsx'}}, (200,)),
    'bo-ban-giao-cua-bao-cao-B': ('DELETE', '/api/v1/dia-ban/{a}/ban-giao',       # trả lời nhại lại tên báo cáo người gọi gửi lên
                                  {'params': {'bao_cao': 'bao_cao/' + DAU_B + '.xlsx'}, 'nhai': True, 'phai_co': lambda tg: '"so_ho_so":0'}, (200,)),
    'ocr-lai-phien-cua-B': ('POST', '/api/v1/dia-ban/{a}/ocr/tao-lai', {'json': {'phien': 'phien_b'}}, (422,)),
    'ho-so-quet-dung-tep-cua-B': ('PUT', '/api/v1/dia-ban/{a}/ho-so-quet',
                                  {'json': lambda tg: {'don_vi': 'Thôn A', 'tep': [{'duong': 'AC 999/GCN.pdf', 'sha256': tg['sha_b']}]}},
                                  (409,)),
    'hoi-tep-cua-B-co-chua': ('POST', '/api/v1/dia-ban/{a}/tep/thieu', {'json': lambda tg: {'sha256': [tg['sha_b']]},
                                                                       'phai_co': lambda tg: tg['sha_b']}, (200,)),      # trả lời: thiếu
    'tim-don': ('GET', '/api/v1/dia-ban/{a}/don/tim', {'params': {'tu': DAU_B}}, (200,)),
    'tim-ho-so-tiep-nhan': ('GET', '/api/v1/dia-ban/{a}/tiep-nhan/tim', {'params': {'tu': DAU_B}}, (200,)),
    'tim-so-theo-doi': ('GET', '/api/v1/dia-ban/{a}/so-theo-doi', {'params': {'tim': DAU_B}}, (200,)),
    'tim-chu-ban-do': ('GET', '/api/v1/dia-ban/{a}/ban-do/tim-chu', {'params': {'q': DAU_B}}, (200,)),
    'tim-toan-cuc': ('GET', '/api/v1/dia-ban/{a}/tim', {'params': {'q': DAU_B}}, (200,)),
    'tim-toan-cuc-ma-cua-B': ('GET', '/api/v1/dia-ban/{a}/tim', {'params': {'q': DAU_B + ' 1'}}, (200,)),
    'kiem-trung-ma-hoso-cua-B': ('GET', '/api/v1/dia-ban/{a}/kiem-trung', {'params': {'ma': 'AB 111'}}, (200,)),      # mã hồ sơ tiếp nhận / rà soát của B
    'kiem-trung-ma-don-cua-B': ('GET', '/api/v1/dia-ban/{a}/kiem-trung', {'params': {'ma': 'AB 222'}}, (200,)),
    'kiem-trung-to-thua-cua-B': ('GET', '/api/v1/dia-ban/{a}/kiem-trung', {'params': {'to_thua': '1/1'}}, (200,)),
    'kiem-trung-cccd': ('POST', '/api/v1/dia-ban/{a}/kiem-trung', {'json': {'cccd': '001234567890'}}, (200,)),
    'kiem-trung-ma-cua-B-post': ('POST', '/api/v1/dia-ban/{a}/kiem-trung', {'json': {'ma': 'AB 111', 'to_thua': '1/1'}}, (200,)),
    'danh-sach-viec': ('GET', '/api/v1/dia-ban/{a}/viec', {}, (200,)),
}


# ---------------------------------------------------------------------------------------------------------------- dựng yêu cầu
# đường bắt đầu thế này thì {id_} là id đối tượng nào của thế giới mẫu
ID_THEO_DAU = (('/api/v1/dia-ban/', 'b'), ('/api/v1/thon/', 'thon'), ('/api/v1/phien-ocr/', 'phien_ocr'), ('/api/v1/ra-soat-dong/', 'dong'),
               ('/api/v1/so-theo-doi/', 'thua'), ('/api/v1/viec/', 'viec'), ('/api/v1/bao-cao/', 'bao_cao'), ('/api/v1/tiep-nhan/', 'ho_so'),
               ('/api/v1/don/', 'don'), ('/api/v1/don-mo/', 'don_mo'))
THAM_SO_KHAC = {'trang_id': 'trang', 'nguon_id': 'ho_so_a', 'don_id': 'don', 'lenh_id': 'lenh'}
CO_DINH = {'sha256': SHA, 'ma_chia': 'chia1', 'tep_id': '1', 'loai': 'truoc', 'ten': 'x', 'ma_phien': 'p', 'nen': 'windows', 've': 'v' * 43,
           'duong': 'x', 'dia_ban': 'tinh_thu/xa_b'}
_THAM_SO = re.compile(r'\{(\w+)(?::path)?\}')
ID_GIA = collections.defaultdict(lambda: 1)             # ca bị chặn trước khi tra đối tượng (401, khóa thợ, không phải quản trị viên)


def _duong(mau, tg, rieng=None):
    def thay(m):
        ten = m.group(1)
        if rieng and ten in rieng:
            return str(rieng[ten])
        if ten == 'id_':
            return str(tg[next((k for dau, k in ID_THEO_DAU if mau.startswith(dau + '{id_}')), 'id_')])
        if ten in THAM_SO_KHAC:
            return str(tg[THAM_SO_KHAC[ten]])
        return CO_DINH.get(ten) or str(tg[ten])
    return _THAM_SO.sub(thay, mau)


def _than(khai, tg):
    return {k: (khai[k](tg) if callable(khai[k]) else khai[k]) for k in ('json', 'params', 'files', 'data', 'content') if k in khai}


def _goi(kh, khoa, tg, headers, kem_than=True):
    """Gọi tuyến `khoa` của BANG với id của thế giới `tg`. kem_than=False: không gửi thân (ca bị chặn ở lớp đăng nhập)."""
    pt, mau = khoa.split(' ', 1)
    khai = BANG[khoa]
    return kh.request(pt, _duong(mau, tg, khai.get('ts')), headers=headers, **(_than(khai, tg) if kem_than else {}))


def _nhom(*ten):
    return [k for k, v in BANG.items() if v['nhom'] in ten]


CAN_DANG_NHAP = [k for k, v in BANG.items() if v['nhom'] != 'cong_khai']
THEO_DIA_BAN = [k for k in _nhom('dia_ban') if not BANG[k].get('chua_co_mau')]
CUA_THO = {tuple(k.split(' ', 1)) for k in _nhom('tho')} | {('GET', '/api/v1/toi')}
# (tuyến, người gọi) thiếu kiểm quyền đã biết: ca trong ma trận bỏ qua, test_thieu_kiem_quyen_da_biet giữ nó ở dạng xfail chặt
LO = {(k, nguoi): ly_do for k, v in BANG.items() for nguoi, ly_do in v.get('lo', {}).items()}


def _chua_lo(cac_khoa, nguoi):
    return [k for k in cac_khoa if (k, nguoi) not in LO]


# ---------------------------------------------------------------------------------------------------------------- thế giới mẫu
@pytest.fixture
def tg(phien, app_thu, goc_may_chu):
    """Địa bàn A (trống, chỉ một hồ sơ tiếp nhận) và địa bàn B đủ đối tượng → {tên: id}. Người `chu-b@thu.vn` (quyền sửa ở B) là người
    lưu / gửi mọi thứ của B."""
    kho = app_thu.state.kho_tep = KhoTep(goc_may_chu / 'kho_tep')
    kho.nhan(SHA_DS, [DS_HO_SO])
    a = M.DiaBan(ma='tinh_thu/xa_a', ten_tinh='Tỉnh Thử', ten_xa='Xã A')
    b = M.DiaBan(ma='tinh_thu/xa_b', ten_tinh='Tỉnh Thử', ten_xa='Xã ' + DAU_B)
    chu = M.NguoiDung(email='chu-b@thu.vn', ho_ten='Chủ ' + DAU_B)
    tep, tep_ds = M.Tep(sha256=SHA, co=3), M.Tep(sha256=SHA_DS, co=len(DS_HO_SO))       # tep_ds: tệp có thật trong kho, B tải lên
    phien.add_all([a, b, chu, tep, tep_ds])
    phien.flush()
    tb = M.ThietBi(nguoi_dung_id=chu.id, ten='Điện thoại ' + DAU_B, loai='android')
    thon = M.Thon(dia_ban_id=b.id, ten='Thôn ' + DAU_B)
    po = M.PhienOcr(dia_ban_id=b.id, ma='phien_b')
    thua = M.TheoDoiThua(dia_ban_id=b.id, tab='ONT', ma_to_thua='1/1', thu_tu=1, gia_tri={'chu': DAU_B}, khoa_tim=DAU_B.lower())
    viec = M.Viec(dia_ban_id=b.id, loai='thu', tham_so={'ghi': DAU_B}, nguoi_tao_id=chu.id)
    hs = M.TnHoSo(dia_ban_id=b.id, ngay=datetime.now(timezone(timedelta(hours=7))).date(), thon='Thôn ' + DAU_B, ma='AB 111', khoa_ma='AB111', nguoi_dung_id=chu.id,
                  ten_thiet_bi=DAU_B)
    hs_a = M.TnHoSo(dia_ban_id=a.id, ngay=datetime.now(timezone(timedelta(hours=7))).date(), thon='Thôn A', ma='AC 999', khoa_ma='AC999')
    don = M.DonDkdd(dia_ban_id=b.id, ma_khach='khach-b-0001', ma='AB 222', khoa_ma='AB222', thon='Thôn ' + DAU_B, ho_ten=DAU_B + ' Văn Chủ',
                    ngay_luu=datetime.now(timezone(timedelta(hours=7))).date(), nguon='may_tinh', nguoi_dung_id=chu.id, form={'than': {'mau': 'x', 'du_lieu': {'ho_ten': DAU_B}}})
    don_mo = M.DonMo(dia_ban_id=b.id, nguoi_dung_id=chu.id, ket_qua={'cccd': {'ho_ten': DAU_B}})
    phien.add_all([M.QuyenDiaBan(nguoi_dung_id=chu.id, dia_ban_id=b.id, vai='sua'), tb, thon, po, thua, viec, hs, hs_a, don, don_mo])
    phien.flush()
    dong = M.RaSoatDong(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong='AB 111 #1', ma_ho_so='AB 111', gia_tri={'chu': DAU_B})
    bc = M.BaoCao(dia_ban_id=b.id, phien_ocr_id=po.id, ten=DAU_B + '.xlsx', duong_dan='bao_cao/' + DAU_B + '.xlsx', tep_id=tep.id,
                  kiem={'ho_so': {'AB 111': {'chu': DAU_B}}, 'xuat_ho_so': {'tep_id': tep_ds.id}})
    trang = M.TnTrang(ho_so_id=hs.id, loai='GCN', stt=1, tep_id=tep.id, rong=100, cao=100)
    phien.add_all([
        dong, bc, trang, M.TepTaiLen(dia_ban_id=b.id, tep_id=tep_ds.id, nguoi_dung_id=chu.id),
        M.BanGiao(dia_ban_id=b.id, bao_cao=bc.duong_dan, ma_ho_so='AB 111', khoa_ma='AB111', thon='Thôn ' + DAU_B, ngay=datetime.now(timezone(timedelta(hours=7))).date()),
        M.Tripod(dia_ban_id=b.id, nguoi_dung_id=chu.id, thiet_bi_id=tb.id, ten=tb.ten, thong_so={}, lan_cuoi=func.now(), lenh_id='lenh-cua-b',
                 lenh_thiet_bi_id=tb.id, lenh={'kieu': 'ho_so', 'dich': {'ho_so_id': hs.id, 'loai': 'GCN', 'thay': None}, 'nhan': DAU_B},
                 lenh_luc=func.now()),
        M.SuKien(dia_ban_id=b.id, loai='sua', doi_tuong='don_dkdd', doi_tuong_id=str(don.id), du_lieu={'ho_ten': DAU_B}),
        M.LichSu(bang='don_dkdd', viec='sua', ban_ghi_id=don.id, dia_ban_id=b.id, ma='AB 222', truoc={'ho_ten': 'cũ'}, sau={'ho_ten': DAU_B},
                 nguoi_dung_id=chu.id, email=chu.email, nguon='tay', luot='luot-b'),
    ])
    phien.commit()
    return {'a': a.id, 'b': b.id, 'chu': chu.id, 'thon': thon.id, 'phien_ocr': po.id, 'dong': dong.id, 'thua': thua.id, 'viec': viec.id,
            'bao_cao': bc.id, 'ho_so': hs.id, 'ho_so_a': hs_a.id, 'trang': trang.id, 'don': don.id, 'don_mo': don_mo.id, 'lenh': 'lenh-cua-b', 'sha_b': SHA_DS}


# Bảng đổi ở mọi yêu cầu đã đăng nhập, không phải dữ liệu: mốc lần dùng cuối của thiết bị, hạn phiên web
_KHONG_SO = {'thiet_bi', 'phien_dang_nhap'}


def _dau_van(phien):
    """{bảng: (số dòng, băm nội dung)} của cả CSDL thử — yêu cầu bị từ chối không được đổi một dòng nào."""
    cau = ' UNION ALL '.join(f"SELECT '{t.name}', count(*), md5(coalesce(string_agg(md5(x::text), '' ORDER BY md5(x::text)), '')) FROM \"{t.name}\" x"
                             for t in M.Base.metadata.sorted_tables if t.name not in _KHONG_SO)
    return {ten: (n, bam) for ten, n, bam in phien.execute(text(cau))}


def _dau_b(phien, tg):
    """Như _dau_van nhưng chỉ phần của địa bàn B (bảng có cột dia_ban_id + bảng con của phiên OCR / hồ sơ tiếp nhận) — cho ca người gọi
    được ghi ở địa bàn A."""
    con = {'ra_soat_dong': 'phien_ocr_id IN (SELECT id FROM phien_ocr WHERE dia_ban_id = :b)',
           'ho_so': 'phien_ocr_id IN (SELECT id FROM phien_ocr WHERE dia_ban_id = :b)',
           'tn_trang': 'ho_so_id IN (SELECT id FROM tn_ho_so WHERE dia_ban_id = :b)'}
    loc = {t.name: 'dia_ban_id = :b' for t in M.Base.metadata.sorted_tables if 'dia_ban_id' in t.c} | con
    cau = ' UNION ALL '.join(f"SELECT '{ten}', count(*), md5(coalesce(string_agg(md5(x::text), '' ORDER BY md5(x::text)), '')) FROM \"{ten}\" x "
                             f'WHERE {dk}' for ten, dk in loc.items() if ten not in _KHONG_SO)
    return {ten: (n, bam) for ten, n, bam in phien.execute(text(cau), {'b': tg['b']})}


def _tu_choi(r, ma_http=403, ma='khong_du_quyen'):
    assert r.status_code == ma_http, f'{r.status_code}: {r.text[:300]}'
    if ma is not None:
        assert r.json()['ma'] == ma, r.text[:300]


# ---------------------------------------------------------------------------------------------------------------- kiểm kê (chỉ bản Python)
def _tuyen_cua_app():
    """{'PHƯƠNG THỨC đường dẫn': 'quan_tri' | 'dang_nhap' | 'khong'} của mọi tuyến app gắn, theo phụ thuộc xác thực của tuyến."""
    from trung_tam.ung_dung import ROUTERS

    def phu_thuoc(d):
        return {x.call.__name__ for x in d.dependencies} | {t for x in d.dependencies for t in phu_thuoc(x)}
    ra = {}
    for mod in ROUTERS:
        for r in mod.router.routes:
            pt = phu_thuoc(r.dependant)
            kieu = 'quan_tri' if 'chi_admin' in pt else 'dang_nhap' if pt & {'nguoi_hien_tai', 'nguoi_moi_ban'} else 'khong'
            for m in set(r.methods) - {'HEAD'}:
                ra[f'{m} {r.path}'] = kieu
    return ra


@pytest.mark.chi_python('đọc bảng tuyến của app FastAPI (trung_tam/ung_dung.ROUTERS)')
def test_moi_tuyen_da_khai_vao_ma_tran():
    thuc = _tuyen_cua_app()
    assert len(thuc) > 250                                   # app đổi cách gắn tuyến mà không đọc được gì thì hỏng ở đây, không qua lặng lẽ
    chua = sorted(set(thuc) - set(BANG))
    assert not chua, ''.join(f'\ntuyến mới chưa khai vào ma trận phân quyền: {k}' for k in chua) + \
        '\n→ thêm vào BANG của tests/may_chu_trung_tam/test_ma_tran_phan_quyen.py đúng một nhóm (X / S / QT / THO / CK / TOI / CHUNG).'
    thua = sorted(set(BANG) - set(thuc))
    assert not thua, f'BANG có tuyến không còn: {thua} — bỏ khỏi bảng.'


@pytest.mark.chi_python('đọc phụ thuộc xác thực của từng tuyến FastAPI và xac_thuc.TUYEN_CUA_THO')
def test_nhom_khai_khop_cach_xac_thuc_cua_tuyen():
    """Khai nhóm không được lệch mã: tuyến quản trị phải có ADMIN, tuyến công khai không có phụ thuộc đăng nhập (trừ tuyến tự kiểm phiên),
    các nhóm còn lại phải có DANG_NHAP; nhóm THO đúng bằng TUYEN_CUA_THO."""
    from trung_tam.xac_thuc import TUYEN_CUA_THO
    thuc = _tuyen_cua_app()
    dung = {'quan_tri': ('quan_tri',), 'tho': ('quan_tri',), 'cong_khai': ('khong',), 'dia_ban': ('dang_nhap',), 'cua_toi': ('dang_nhap',),
            'chung': ('dang_nhap',)}
    lech = [f'{k}: khai {v["nhom"]}, mã {thuc[k]}' for k, v in BANG.items()
            if k in thuc and thuc[k] not in (('khong',) if v.get('tu_kiem') else dung[v['nhom']])]
    assert not lech, lech
    assert CUA_THO == set(TUYEN_CUA_THO), sorted(CUA_THO ^ set(TUYEN_CUA_THO))
    assert all(len(v['ly_do']) > 15 for v in BANG.values() if v['nhom'] in ('cong_khai', 'cua_toi', 'chung'))
    assert all(len(v) > 15 for khai in BANG.values() for v in list(khai.get('lo', {}).values()) + [khai.get('chua_co_mau') or 'x' * 16])


# ---------------------------------------------------------------------------------------------------------------- lớp đăng nhập
def test_chua_dang_nhap_401(may_khach, subtests):
    for khoa in CAN_DANG_NHAP:
        with subtests.test(khoa):
            _tu_choi(_goi(may_khach, khoa, ID_GIA, None, kem_than=False), 401, 'chua_dang_nhap')
            _tu_choi(_goi(may_khach, khoa, ID_GIA, {'Authorization': 'Bearer ' + 'x' * 43}, kem_than=False), 401, 'chua_dang_nhap')


def test_phien_da_thu_hoi_401(may_khach, vao, phien, subtests):
    """Quản trị viên (qua được mọi lớp quyền) mà thiết bị vừa bị thu hồi: tuyến nào cũng 401 ngay."""
    admin = vao('thu-hoi@thu.vn', vai='admin')
    assert may_khach.get('/api/v1/toi', headers=admin).status_code == 200
    phien.execute(update(M.ThietBi).values(thu_hoi_luc=func.now()))
    phien.commit()
    for khoa in CAN_DANG_NHAP:
        with subtests.test(khoa):
            _tu_choi(_goi(may_khach, khoa, ID_GIA, admin, kem_than=False), 401, 'chua_dang_nhap')


def test_khoa_may_tho_khong_goi_duoc_tuyen_ngoai_tuyen_tho(may_khach, vao, subtests):
    """Khóa máy thợ là thiết bị của quản trị viên, nằm trên máy chạy không người trông: ngoài TUYEN_CUA_THO thì 403."""
    r = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ thử'}, headers=vao('qt@thu.vn', vai='admin'))
    assert r.status_code == 200, r.text
    tho = {'Authorization': f'Bearer {r.json()["khoa"]}'}
    assert may_khach.get('/api/v1/toi', headers=tho).json()['thiet_bi']['loai'] == 'tho'
    for khoa in CAN_DANG_NHAP:
        if tuple(khoa.split(' ', 1)) not in CUA_THO:
            with subtests.test(khoa):
                _tu_choi(_goi(may_khach, khoa, ID_GIA, tho, kem_than=False))


def test_khoa_may_tho_khong_tai_duoc_tep_ngoai_viec_dang_giu(may_khach, vao, tg):
    """BM-6: GET /tho/tep/{sha256} của khóa máy thợ chỉ mở tệp trong gói của việc máy đang giữ — tệp có thật của địa bàn B (máy không giữ
    việc nào) và tệp không có trong kho cùng một 403, không lộ nội dung; quản trị viên vẫn tải được (đối chứng)."""
    admin = vao('qt@thu.vn', vai='admin')
    r = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ thử'}, headers=admin)
    tho = {'Authorization': f'Bearer {r.json()["khoa"]}'}
    ra = [may_khach.get(f'/api/v1/tho/tep/{s}', headers=tho) for s in (tg['sha_b'], 'f' * 64)]
    for r in ra:
        _tu_choi(r)
    assert ra[0].json() == ra[1].json()
    assert may_khach.get(f'/api/v1/tho/tep/{tg["sha_b"]}', headers=admin).content == DS_HO_SO


@pytest.mark.parametrize('muc_dich, loai', [('dien_thoai', 'android'), ('dien_thoai', 'windows'), ('dien_thoai', 'mac'),
                                             ('cai_may_tho', 'windows'), ('cai_may_tho', 'android')])
def test_phien_ma_ghep_chi_goi_duoc_nhom_tuyen_cua_ma(may_khach, vao, phien, tg, subtests, muc_dich, loai):
    """Máy ghép bằng mã của quản trị viên (qua được mọi lớp quyền khác): quyền theo MỤC ĐÍCH của mã người tạo chọn, không theo loại thiết
    bị máy khai — mã điện thoại (kể cả máy khai `windows` / `mac` như bộ cài) chỉ TUYEN_CUA_DIEN_THOAI, mã cài máy thợ chỉ
    TUYEN_CUA_CAI_MAY_THO; ngoài nhóm thì 403, CSDL không đổi; tuyến trong nhóm không bị chặn ở lớp đăng nhập / quyền."""
    from trung_tam import xac_thuc as X
    bang, cau = ((X.TUYEN_CUA_DIEN_THOAI, X.CAU_DIEN_THOAI) if muc_dich == 'dien_thoai' else (X.TUYEN_CUA_CAI_MAY_THO, X.CAU_CAI_MAY_THO))
    admin = vao('qt-dt@thu.vn', vai='admin')
    ma = may_khach.post('/api/v1/ma-ghep', headers=admin, json={'muc_dich': muc_dich}).json()['ma']
    r = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': {'ten': 'Máy thử', 'loai': loai}})
    assert r.status_code == 200, r.text
    dt = {'Authorization': f'Bearer {r.json()["phien"]}'}
    truoc = _dau_van(phien)
    for khoa in CAN_DANG_NHAP:
        if tuple(khoa.split(' ', 1)) not in bang:
            with subtests.test(khoa):
                r = _goi(may_khach, khoa, ID_GIA, dt, kem_than=False)
                _tu_choi(r)
                assert r.json()['loi'] == cau
    assert _dau_van(phien) == truoc, 'yêu cầu bị từ chối mà CSDL đổi'
    for khoa in sorted((f'{pt} {d}' for pt, d in bang), key=lambda k: (k == 'POST /api/v1/dang-xuat', k)):   # đăng xuất cuối
        with subtests.test(khoa):
            r = _goi(may_khach, khoa, {**tg, 'id_': 999999999}, dt)     # thu hồi thiết bị: số không có (404), không thu hồi máy nào
            assert r.status_code not in (401, 403) and (r.status_code < 500 or r.status_code == 503), f'{r.status_code}: {r.text[:300]}'


def test_nhan_vien_khong_goi_duoc_tuyen_quan_tri_va_may_tho(may_khach, vao, tg, subtests):
    nv = vao('nv@thu.vn', quyen={tg['a']: 'sua', tg['b']: 'sua'})
    for khoa in _nhom('quan_tri', 'tho'):
        with subtests.test(khoa):
            _tu_choi(_goi(may_khach, khoa, ID_GIA | {'b': tg['b']}, nv, kem_than=False))


# ---------------------------------------------------------------------------------------------------------------- theo địa bàn
def _kiem_dia_ban_khac(may_khach, phien, tg, ngoai, khoa, truoc):
    r = _goi(may_khach, khoa, tg, ngoai)
    _tu_choi(r, BANG[khoa].get('cheo', 403), 'khong_du_quyen' if 'cheo' not in BANG[khoa] else None)
    assert DAU_B not in r.text
    assert _dau_van(phien) == truoc, 'yêu cầu bị từ chối mà CSDL đổi'


def test_nguoi_dia_ban_khac_bi_tu_choi(may_khach, vao, phien, tg, subtests):
    """Người có quyền SỬA ở A gọi id của B: bị từ chối đúng mã của tuyến, không lộ chữ nào của B, CSDL không đổi."""
    ngoai = vao('ngoai@thu.vn', quyen={tg['a']: 'sua'})
    truoc = _dau_van(phien)
    for khoa in _chua_lo(THEO_DIA_BAN, 'ngoai'):
        with subtests.test(khoa):
            _kiem_dia_ban_khac(may_khach, phien, tg, ngoai, khoa, truoc)


def _kiem_chi_xem(may_khach, phien, tg, xem, khoa, truoc):
    r = _goi(may_khach, khoa, tg, xem)
    if BANG[khoa]['can'] == 'sua':
        _tu_choi(r)
        assert _dau_van(phien) == truoc, 'yêu cầu bị từ chối mà CSDL đổi'
    else:
        assert r.status_code not in (401, 403) and (r.status_code < 500 or r.status_code == 503), f'{r.status_code}: {r.text[:300]}'


def test_nguoi_chi_quyen_xem(may_khach, vao, phien, tg, gia_lap, subtests):
    """Người chỉ có quyền XEM ở B: tuyến cần quyền sửa → 403, CSDL không đổi; tuyến cần quyền xem → qua được lớp quyền (đối chứng: mẫu
    và thân yêu cầu của bảng tới được chỗ kiểm quyền — 403 của người ngoài không phải vì lý do khác)."""
    gia_lap.dat('find_browser', co=True)
    gia_lap.dat('pdf_from_html', pdf=b64(b'%PDF-1.4 gia'))       # tuyến in PDF không bật trình duyệt thật
    xem = vao('xem@thu.vn', quyen={tg['b']: 'xem'})
    for khoa in _chua_lo(THEO_DIA_BAN, 'chi_xem'):
        with subtests.test(khoa):
            _kiem_chi_xem(may_khach, phien, tg, xem, khoa, _dau_van(phien) if BANG[khoa]['can'] == 'sua' else None)


def test_cung_dia_ban_khong_xoa_cua_nhau(may_khach, vao, phien, tg, subtests):
    """Người có quyền sửa ở B nhưng không phải người lưu / gửi: hủy, thu hồi của người khác → 403."""
    cung = vao('cung@thu.vn', quyen={tg['b']: 'sua'})
    truoc = _dau_van(phien)
    for khoa in [k for k in THEO_DIA_BAN if BANG[k].get('chi_chu')]:
        with subtests.test(khoa):
            _tu_choi(_goi(may_khach, khoa, tg, cung))
            assert _dau_van(phien) == truoc


NGUOI_KIEM = {'ngoai': (lambda tg: {tg['a']: 'sua'}, _kiem_dia_ban_khac), 'chi_xem': (lambda tg: {tg['b']: 'xem'}, _kiem_chi_xem)}


if LO:          # không có chỗ nào đang chờ sửa thì không sinh ca (tham số rỗng thành một ca "bỏ qua" nằm mãi trong báo cáo)
    @pytest.mark.parametrize('khoa,nguoi', [pytest.param(k, n, id=f'{n}: {k}', marks=pytest.mark.xfail(strict=True, reason=ly_do))
                                            for (k, n), ly_do in LO.items()])
    def test_thieu_kiem_quyen_da_biet(may_khach, vao, phien, tg, khoa, nguoi):
        """Các ca ma trận bỏ qua vì khai lo= ở BANG: phải ĐỎ (xfail chặt). Sửa mã xong thì ca này báo XPASS → bỏ lo= để ca về ma trận.
        Ca đầu tiên của loại này: DELETE /dia-ban/{id}/dang-lam không kiểm quyền (28/11/2026, sửa ngay trong PR đó)."""
        quyen, kiem = NGUOI_KIEM[nguoi]
        kiem(may_khach, phien, tg, vao(f'{nguoi}@thu.vn', quyen=quyen(tg)), khoa, _dau_van(phien))


# ---------------------------------------------------------------------------------------------------------------- của chính người gọi
@pytest.mark.parametrize('nguoi', ['cung_dia_ban', 'dia_ban_khac'])
def test_cua_toi_nguoi_khac_khong_dung_duoc(may_khach, vao, phien, tg, subtests, nguoi):
    khac = vao('khac@thu.vn', quyen={tg['b' if nguoi == 'cung_dia_ban' else 'a']: 'sua'})
    truoc = _dau_van(phien)
    for khoa in _nhom('cua_toi'):
        with subtests.test(khoa):
            r = _goi(may_khach, khoa, tg, khac)
            _tu_choi(r, BANG[khoa]['tu_choi'], None)
            assert DAU_B not in r.text
            assert _dau_van(phien) == truoc


# ---------------------------------------------------------------------------------------------------------------- trộn id hai địa bàn
def test_tron_dia_ban_a_voi_id_cua_b(may_khach, vao, phien, tg, subtests):
    ngoai = vao('ngoai@thu.vn', quyen={tg['a']: 'sua'})
    truoc = _dau_b(phien, tg)
    for ten, (pt, mau, than, duoc) in TRON.items():
        with subtests.test(ten):
            r = may_khach.request(pt, mau.format(**tg), headers=ngoai, **_than(than, tg))
            assert r.status_code < 500 and (duoc is None or r.status_code in duoc), f'{r.status_code}: {r.text[:300]}'
            assert than.get('nhai') or DAU_B not in r.text, r.text[:300]
            assert 'phai_co' not in than or than['phai_co'](tg) in r.text, r.text[:300]
            assert _dau_b(phien, tg) == truoc, 'dữ liệu của địa bàn B đổi'


# ---------------------------------------------------------------------------------------------------------------- tự lọc, vé, sự kiện
def test_danh_sach_chi_gom_dia_ban_co_quyen(may_khach, vao, tg, subtests):
    ngoai = vao('ngoai@thu.vn', quyen={tg['a']: 'xem'})
    for khoa in [k for k in _nhom('chung') if BANG[k].get('loc')]:
        with subtests.test(khoa):
            r = _goi(may_khach, khoa, tg, ngoai)
            assert r.status_code == 200, r.text[:300]
            assert 'tinh_thu/xa_a' in r.text and 'tinh_thu/xa_b' not in r.text and DAU_B not in r.text


def test_chup_moc_tien_do_chi_cho_dia_ban_co_quyen(may_khach, vao, phien, tg):
    r = may_khach.post('/api/v1/tien-do/moc', headers=vao('ngoai@thu.vn', quyen={tg['a']: 'sua'}))
    assert r.status_code == 200 and 'tinh_thu/xa_b' not in r.text, r.text[:300]
    assert phien.query(M.TienDoMoc).filter_by(dia_ban_id=tg['b']).count() == 0


def test_luong_su_kien_khong_co_su_kien_cua_dia_ban_khac(may_khach, vao, tg):
    def doc(headers):
        r = may_khach.get('/api/v1/su-kien', params={'tu': 0, 'mot_lan': 'true'}, headers=headers)
        assert r.status_code == 200, r.text[:300]
        return r.text
    assert DAU_B not in doc(vao('ngoai@thu.vn', quyen={tg['a']: 'sua'}))
    assert DAU_B in doc(vao('xem@thu.vn', quyen={tg['b']: 'xem'}))      # đối chứng: sự kiện mẫu có thật, người của B nhận được


def test_ve_tai_la_khong_dung_duoc(may_khach, tg, subtests):
    for khoa in [k for k in _nhom('cong_khai') if 've_la' in BANG[k]]:
        with subtests.test(khoa):
            _tu_choi(_goi(may_khach, khoa, tg, None), BANG[khoa]['ve_la'], 'khong_co')


def test_ve_tai_het_dung_khi_mat_quyen_hoac_bi_khoa(may_khach, vao, phien, tg):
    """Vé tải gói hồ sơ của báo cáo cấp cho người có quyền xem: bỏ quyền địa bàn, hoặc khóa người → vé đó 404 ngay ở lần dùng kế."""
    xem = vao('xem@thu.vn', quyen={tg['b']: 'xem'})
    r = may_khach.post(f'/api/v1/bao-cao/{tg["bao_cao"]}/ho-so/ve-tai', headers=xem)
    assert r.status_code == 200, r.text[:300]
    duong = r.json()['duong']
    assert may_khach.get(duong).status_code == 200
    nd = phien.query(M.NguoiDung).filter_by(email='xem@thu.vn').one()
    quyen = phien.query(M.QuyenDiaBan).filter_by(nguoi_dung_id=nd.id).one()
    quyen.dia_ban_id = tg['a']                              # còn quyền, nhưng ở địa bàn khác
    phien.commit()
    assert may_khach.get(duong).status_code == 404
    quyen.dia_ban_id, nd.khoa = tg['b'], True
    phien.commit()
    assert may_khach.get(duong).status_code == 404

