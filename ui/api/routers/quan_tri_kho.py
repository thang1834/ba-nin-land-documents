"""Trang Quản trị kho (07-tien-do-bao-cao-hoi-dap-quan-tri.md phần Quản trị kho + "Bổ sung sau soát" — D.1–D.18, D.43–D.51, D.91–D.101).

Chỉ máy quản trị (Gmail đang đăng nhập là tài khoản kho, hoặc máy có token kho; bản phát hành không bao giờ) — ở chế độ kho, và từ
13/11/2026 cả máy quản trị chạy CHẾ ĐỘ MÁY có token tài khoản kho (người dùng: "tôi là quản trị viên mà, tôi chạy local thì vẫn phải
config cho các thành viên sử dụng env là drive": quản trị viên làm dữ liệu trên máy mình nhưng vẫn cấp quyền, duyệt yêu cầu, xem việc
nền cho các máy thành viên dùng kho). Module
tên = mã trang nên bản phát hành / bản một trang không import (api/trang.py), và nằm trong dong_goi.QUAN_TRI (không vào gói).
Phần quản trị (core.quan_tri_kho, kho_nhan_so_huu, kho.chia_se) chỉ import TRONG hàm (tests/test_dong_goi.py canh).

Cổng (mỗi tuyến): chế độ máy mà máy không có token tài khoản kho → 401 can_dang_nhap_tai_khoan_kho (cổng riêng, chạy trước cổng của
vỏ — không chạm Drive; bản phát hành ở chế độ máy → 409 chi_che_do_kho); token tài khoản kho hết hiệu lực → cũng 401 mã đó — trang hiện nút
Đăng nhập tài khoản kho: POST /dang-nhap-kho (+ GET /dang-nhap-kho/{lượt}, POST /dang-nhap-kho/huy — ba tuyến này miễn cổng, 13/11/2026); rồi ba cổng của vỏ (nc_doc / nc_ghi: đăng nhập, chia sẻ, địa bàn); rồi máy thành viên → 403 khong_du_quyen với lời
nhắc máy quản trị. Mọi lời gọi kho của trang dùng kết nối tài khoản kho (kho_ui.ket_noi_quan_tri).
Ghi: đang chạy việc → 423 cho Tạo và chia sẻ, Từ chối, Thêm người, Bỏ quyền, ▶ Chạy ngay, Cài lịch, Gỡ lịch (D.43); Dọn khóa hết hạn
và ↻ Đọc lại vẫn làm được (D.44). Mọi định danh (id yêu cầu, địa bàn, Gmail bỏ quyền) đối chiếu danh sách máy chủ đọc lại lúc đó; người
được cấp quyền là email xác thực từ Drive, không nhận từ trình duyệt (D.5, D.12). Duyệt / từ chối yêu cầu không còn chờ → 409, không
ghi gì (D.7). Câu có dữ liệu do thành viên ghi trên kho: dữ liệu qua _tho (bỏ ký tự markdown) — trình duyệt hiện qua MarkdownNhe (D.17).
"""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api import dinh_danh
from api.dich_vu import DichVu, dich_vu
from api.loi import DU_LIEU_DOI, LOI_KHO, LoiApi
from api.ngu_canh import NC, nc_doc, nc_ghi

CAU_CHE_DO_MAY = 'Trang này chỉ dùng ở chế độ kho Drive.'
CAN_DANG_NHAP_TK_KHO = 'can_dang_nhap_tai_khoan_kho'
CAU_CHUA_CO_TK_KHO = ('Máy này đang ở chế độ máy và chưa đăng nhập **tài khoản kho**. Muốn quản trị kho từ máy này (cấp quyền, duyệt yêu '
                      'cầu, việc nền cho các máy thành viên dùng kho Drive) thì bấm **Đăng nhập tài khoản kho** bên dưới — Google mở trang '
                      'đăng nhập trong trình duyệt; đăng nhập bằng tài khoản kho, không phải Gmail riêng.')
CAU_TK_KHO_HET_HAN = ('Tài khoản kho trên máy này cần đăng nhập lại (phiên đăng nhập Google đã hết hiệu lực — đổi mật khẩu, thu hồi quyền, '
                      'hoặc quá hạn) — bấm **Đăng nhập tài khoản kho** bên dưới và đăng nhập bằng tài khoản kho.')
TUYEN_DANG_NHAP = '/api/quan-tri-kho/dang-nhap-kho'
CAU_THANH_VIEN = ('Phần **Kho Drive** của trang Quản trị chỉ dùng được ở **máy quản trị** (máy đã đăng nhập tài khoản kho, hoặc Gmail đang đăng nhập chính '
                  'là tài khoản kho). Máy này là máy thành viên — cần thêm người, địa bàn hay dọn kho thì báo quản trị.')
NGUON_CHE_DO = {'bien': 'biến môi trường `KHO_BACKEND`', 'cau_hinh': '`data/cau_hinh.json` (khóa `"kho"`)',
                'mac_dinh': 'mặc định (không đặt gì → `local`)'}
TEST_USERS = ('App Google đang ở chế độ Testing: thêm {email} vào **Test users** (Google Auth Platform → Audience) trước khi người đó '
              'đăng nhập; token hết hạn sau 7 ngày thì đăng nhập lại.')


def _chi_che_do_kho(request: Request, dv: DichVu = Depends(dich_vu)):
    """Chế độ kho: qua (các cổng sau lo). Chế độ máy: chỉ máy có token tài khoản kho (kiểm file trên máy, không gọi mạng) — chưa có →
    401 để trang hiện nút Đăng nhập tài khoản kho. Ba tuyến đăng nhập tài khoản kho miễn cổng này (bản phát hành thì không)."""
    import config
    if request.url.path.startswith(TUYEN_DANG_NHAP):
        if config.BAN_PHAT_HANH:
            raise LoiApi(409, 'chi_che_do_kho', CAU_CHE_DO_MAY)
        return
    if not dv.kho.tren_kho():
        from kho import xac_thuc
        if config.BAN_PHAT_HANH:
            raise LoiApi(409, 'chi_che_do_kho', CAU_CHE_DO_MAY)
        if not xac_thuc.co_token('kho'):
            raise LoiApi(401, CAN_DANG_NHAP_TK_KHO, CAU_CHUA_CO_TK_KHO)


router = APIRouter(prefix='/api/quan-tri-kho', tags=['quan-tri-kho'], dependencies=[Depends(_chi_che_do_kho)])


def _tho(s):
    """Dữ liệu (mã, Gmail, tên, máy) ghép vào câu có markdown: bỏ * ` [ ] (ký tự MarkdownNhe đổi thành đậm / mã / liên kết) — HTML đã
    được MarkdownNhe thoát."""
    return ''.join(c for c in str(s if s is not None else '?') if c not in '*`[]')


def _loi_kho(cau, e):
    from core import thong_bao
    return LoiApi(502, LOI_KHO, f'{cau}{thong_bao.cau_loi(e)}')


def quan_tri(dv: DichVu = Depends(dich_vu)):
    """Máy thành viên → 403 khong_du_quyen (lời nhắc); token tài khoản kho hết hiệu lực → 401 can_dang_nhap_tai_khoan_kho (trang hiện
    nút Đăng nhập tài khoản kho); lỗi khác khi mở kho bằng tài khoản kho → 502 câu riêng (D.50, B41)."""
    from kho.loi import KhoChuaDangNhap, KhoLoi
    from core import kho_ui
    try:
        if not dv.kho.la_quan_tri():
            raise LoiApi(403, 'khong_du_quyen', CAU_THANH_VIEN)
        nguoi = kho_ui._ket_noi_nguoi()                  # chế độ máy: máy có thể chưa đăng nhập Gmail riêng
        try:
            kq = kho_ui.ket_noi_quan_tri()
        except KhoChuaDangNhap:                          # Gmail riêng đã qua ở trên → đây là token tài khoản kho
            raise LoiApi(401, CAN_DANG_NHAP_TK_KHO, CAU_TK_KHO_HET_HAN) from None
        return {'kho_email': kq.ai.email, 'nguoi_email': nguoi.ai.email if nguoi is not None else ''}
    except KhoLoi as e:
        raise _loi_kho('Không mở được kho bằng tài khoản kho: ', e) from None


def _tom_tat(dv):
    from kho.loi import KhoLoi
    from core import kho_ui
    dv.kho.sau_viec(dv.viec.runner)
    try:
        return kho_ui.quan_tri_tom_tat()
    except KhoLoi as e:
        raise _loi_kho('Không đọc được kho bằng tài khoản kho: ', e) from None


def _ds_dia_ban_kho(dv):
    return [t.duong_dan for t in _tom_tat(dv)['dia_ban']]


# ---------------------------------------------------------------- đăng nhập tài khoản kho (miễn cổng — _chi_che_do_kho)
@router.post('/dang-nhap-kho', status_code=202)
def dang_nhap_kho(dv: DichVu = Depends(dich_vu)):
    """Nút Đăng nhập tài khoản kho: mở trang đăng nhập Google cho TÀI KHOẢN KHO (kho_dang_nhap.py với cờ tài khoản kho) → {'lan', 'moi'};
    đang có lượt đăng nhập chờ (kể cả lượt đăng nhập Gmail riêng) thì trả lượt đó. Không khóa khi đang chạy việc (như Đăng nhập Google)."""
    return dv.kho.dang_nhap(tai_khoan_kho=True)


@router.get('/dang-nhap-kho/{lan}')
def ket_qua_dang_nhap_kho(lan: str, dv: DichVu = Depends(dich_vu)):
    return dv.kho.ket_qua(lan)


@router.post('/dang-nhap-kho/huy')
def huy_dang_nhap_kho(dv: DichVu = Depends(dich_vu)):
    return dv.kho.huy_dang_nhap()


# ---------------------------------------------------------------- đọc
@router.get('/trang-thai')
def trang_thai(nc: NC = Depends(nc_doc()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    """Cổng + hai email + câu đầu trang. Việc của trang (nhãn QT.NHAN) lấy ở /api/viec/trang-thai."""
    from core import quan_tri_kho as QT
    return {**qt, 'nhan_viec': list(QT.NHAN.values()), 'dia_ban': nc.dia_ban,
            'chu_thich': f'Máy quản trị — tài khoản kho **{_tho(qt["kho_email"])}**. Tạo địa bàn mới: nút **Thêm xã / phường** ở mục '
                         'Xã / phường, hoặc từ yêu cầu của thành viên ở mục Địa bàn & thành viên.'}


@router.get('/tom-tat')
def tom_tat(nc: NC = Depends(nc_doc()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    """Số liệu ba tab đầu (nhớ 30 s ở kho_ui). Giờ của Drive / khóa / bản ghi / yêu cầu theo giờ máy (D.94)."""
    from core import quan_tri_kho as QT
    from core.tien_trinh import gio_may
    from kho import dung_luong
    tt = _tom_tat(dv)
    dl = tt['dung_luong']
    muc, cau = dung_luong.danh_gia_kho(dl)
    ks = tt['khoa']
    con, het = [k for k, c in ks if c], [k for k, c in ks if not c]
    cc = tt['cho_chuyen']
    bg = tt['ban_ghi']
    return {
        'yeu_cau': [{'id': t.id, 'ma': d.get('ma') or '?', 'ten': d.get('dia_ban') or '?', 'tu': d.get('tu') or '?',
                     'may': d.get('may') or '?', 'luc': gio_may(d.get('luc')), 'nguoi_gui': ng, 'xac_thuc': bool(ng)}
                    for t, d, ng in tt['yeu_cau_dia_ban']],
        'dia_ban': [{'dia_ban': t.duong_dan, 'ten_drive': t.ten_drive, 'drive': f'https://drive.google.com/drive/folders/{t.id}'}
                    for t in tt['dia_ban']],
        'dia_ban_mac_dinh': nc.dia_ban if nc.dia_ban in [t.duong_dan for t in tt['dia_ban']] else
                            (tt['dia_ban'][0].duong_dan if tt['dia_ban'] else ''),
        'dung_luong': {'chu': f'Kho: {dung_luong.gb(dl.da_dung)} / {dung_luong.gb(dl.gioi_han)}' if dl.gioi_han else
                       f'Kho: {dung_luong.gb(dl.da_dung)} (không giới hạn)', 'ty_le': min(1.0, dl.ty_le) if dl.gioi_han else None,
                       'muc': {dung_luong.OK: 'success', dung_luong.WARN: 'warning'}.get(muc, 'error'), 'cau': cau},
        'ghi_lan_cuoi': (('Dung lượng kho ghi lần cuối ' + (gio_may(bg.luc) or '?')) if bg else 'Việc nền chưa ghi dung lượng kho lần nào')
                        + (f'; siết khóa tiêu đề Sheet tới {gio_may(tt["siet_khoa_den"]) or tt["siet_khoa_den"]}.'
                           if tt['siet_khoa_den'] else '.'),
        'cho_chuyen': {'so': len(cc), 'theo_nguoi': QT.gom_cho_chuyen(cc),
                       'tung_file': [{'ten': f.get('name') or '', 'chu': f.get('chu') or '?', 'tao_luc': gio_may(f.get('tao_luc')),
                                      'da_de_nghi': '✓' if f.get('quyen_id') else ''} for f in cc]},
        'khoa': [{'khoa': k.ten, 'may': k.may, 'gmail': k.email, 'het_han': gio_may(k.het_han), 'trang_thai': 'còn hạn' if c else 'hết hạn'}
                 for k, c in ks],
        'so_khoa_con': len(con), 'so_khoa_het': len(het),
    }


@router.get('/quyen')
def quyen(dia_ban: str, nc: NC = Depends(nc_doc()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    """Ai có quyền với thư mục địa bàn (địa bàn phải có trên kho — B33). Lỗi đọc → câu riêng, bảng rỗng, phần còn lại vẫn dùng (D.50)."""
    from kho import chia_se
    from kho.loi import KhoLoi
    from core import kho_ui, thong_bao
    db = dinh_danh.dia_ban(dia_ban, _ds_dia_ban_kho(dv))
    try:
        ds = kho_ui.quan_tri_quyen(db)
    except KhoLoi as e:
        return {'dia_ban': db, 'dong': [], 'bo_duoc': [], 'loi': f'Không đọc được quyền của {db}: {thong_bao.cau_loi(e)}'}
    return {'dia_ban': db, 'loi': '',
            'dong': [{'gmail': q['email'] or q['loai'], 'quyen': chia_se.TEN_VAI.get(q['vai'], q['vai']),
                      'cho_nhan': '✓' if q['cho_nhan'] else ''} for q in ds],
            'bo_duoc': _bo_duoc(ds)}


def _bo_duoc(ds):
    return [q['email'] for q in ds if q['loai'] == 'user' and q['vai'] != 'owner' and q['email']]


@router.get('/viec-nen')
def viec_nen(nc: NC = Depends(nc_doc()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    """Tab Việc nền: lịch Task Scheduler (chỉ gọi schtasks khi mở tab) + lượt chạy theo lịch gần nhất (log trên máy)."""
    import kho_nhan_so_huu as VN
    from core import paths, quan_tri_kho as QT
    lich = QT.doc_lich(VN.TEN_LICH)
    lc = QT.lan_chay_cuoi(dv.root / 'data' / '_he_thong' / 'kho_nhan_so_huu')
    return {'da_cai': lich is not None, 'mo_ta': QT.mo_ta_lich(VN.TEN_LICH, lich, 'mỗi 10 phút'), 'ten_lich': VN.TEN_LICH,
            'lan_chay_cuoi': None if not lc else {
                'luc': lc['luc'] or '?', 'loi': lc['loi'], 'dong': lc['dong'],
                'cau': f'Lần chạy theo lịch gần nhất trên máy này: **{lc["luc"] or "?"}** — {"có lỗi" if lc["loi"] else "không lỗi"} '
                       f'(`{paths.rel(lc["tep"])}`).'}}


@router.get('/che-do')
def che_do(nc: NC = Depends(nc_doc()), qt: dict = Depends(quan_tri)):
    import kho
    return {'che_do': kho.che_do(), 'cau': f'Máy này đang ở chế độ **{kho.che_do()}** — đặt bằng {NGUON_CHE_DO[kho.nguon_che_do()]}. App '
                                          'không tự đổi biến môi trường.'}


# ---------------------------------------------------------------- yêu cầu địa bàn mới
class IdYeuCau(BaseModel):
    id: str


def _tim_yeu_cau(dv, id_):
    """Đọc lại danh sách chờ NGAY lúc làm (bỏ nhớ 30 s) — yêu cầu đã được tab khác xử lý → 409, không gọi ket_thuc (A.13, D.7)."""
    from core import kho_ui
    kho_ui.lam_moi(('yeu_cau_dia_ban_qt',))
    for t, d, ng in kho_ui.yeu_cau_dia_ban_cho_quan_tri():
        if t.id == id_:
            return t, d, ng
    raise LoiApi(409, DU_LIEU_DOI, 'Yêu cầu này không còn chờ (vừa được xử lý ở tab / máy khác) — bấm ↻ Đọc lại.')


@router.post('/yeu-cau-dia-ban/tao-chia-se')
def tao_chia_se(than: IdYeuCau, nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    from kho import yeu_cau as YC
    from kho.loi import KhoLoi
    from core import kho_ui, thong_bao
    dv.viec.can_ranh()
    with dv.khoa.giu('qt:yeu_cau', 'Đang xử lý một yêu cầu ở tab khác — chờ xong rồi làm lại.'):
        t, d, nguoi_gui = _tim_yeu_cau(dv, dinh_danh.ten_an_toan(than.id, 'id'))
        ma = _tho(d.get('ma'))
        if not d.get('dia_ban'):
            raise LoiApi(422, 'du_lieu_sai', f'Yêu cầu `{ma}` không ghi tên địa bàn — chỉ từ chối được.', truong='id')
        if not nguoi_gui:
            raise LoiApi(403, 'khong_du_quyen', f'Không xác thực được người gửi yêu cầu `{ma}` (chủ file yêu cầu trên Drive khác tên khai) '
                         '— chỉ từ chối được.')
        try:
            kq = kho_ui.ket_noi_quan_tri()
            ma_db, _ = YC.ten_dia_ban(d.get('dia_ban') or '')
            da_co = kq.thong_tin(ma_db) is not None
            ma_moi = kho_ui.tao_dia_ban(d['dia_ban'], [nguoi_gui])
            YC.ket_thuc(kq, t, d, 'xong', neu_phien_ban=t.phien_ban)
        except (KhoLoi, ValueError) as e:
            raise LoiApi(422 if isinstance(e, ValueError) else 502, 'du_lieu_sai' if isinstance(e, ValueError) else LOI_KHO,
                         f'Không làm được yêu cầu `{ma}`: {thong_bao.cau_loi(e)}') from None
        finally:
            kho_ui.lam_moi(('yeu_cau_dia_ban_qt',), ('quan_tri_tom_tat',))
    cau = (('Địa bàn đã có từ trước' if da_co else 'Đã tạo') + f' `{_tho(ma_moi)}`' + ('' if da_co else f' (tên trên Drive "{_tho(d.get("dia_ban"))}")')
           + f' và cấp cho **{_tho(nguoi_gui)}** quyền sửa địa bàn và `_he_thong`, xem `templates`, `chuan`; yêu cầu chuyển sang `da_xu_ly/`.')
    return {'ma': ma_moi, 'da_co': da_co, 'nguoi_gui': nguoi_gui, 'thong_bao': [{'muc': 'success', 'cau': cau}]}


@router.post('/yeu-cau-dia-ban/tu-choi')
def tu_choi(than: IdYeuCau, nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    from kho import yeu_cau as YC
    from kho.loi import KhoLoi
    from core import kho_ui, thong_bao
    dv.viec.can_ranh()
    with dv.khoa.giu('qt:yeu_cau', 'Đang xử lý một yêu cầu ở tab khác — chờ xong rồi làm lại.'):
        t, d, _ = _tim_yeu_cau(dv, dinh_danh.ten_an_toan(than.id, 'id'))
        ma = _tho(d.get('ma'))
        try:
            YC.ket_thuc(kho_ui.ket_noi_quan_tri(), t, d, 'tu_choi: quản trị từ chối', neu_phien_ban=t.phien_ban)
        except KhoLoi as e:
            raise LoiApi(502, LOI_KHO, f'Không từ chối được yêu cầu `{ma}`: {thong_bao.cau_loi(e)}') from None
        finally:
            kho_ui.lam_moi(('yeu_cau_dia_ban_qt',), ('quan_tri_tom_tat',))
    return {'thong_bao': [{'muc': 'success', 'cau': f'Đã từ chối yêu cầu `{ma}` của {_tho(d.get("tu"))}; yêu cầu chuyển sang `da_xu_ly/`.'}]}


# ---------------------------------------------------------------- thêm / bỏ người
class ThemNguoi(BaseModel):
    dia_ban: str
    email: str


class BoQuyen(BaseModel):
    dia_ban: str
    email: str
    ca_chung: bool = False


@router.post('/them-nguoi')
def them_nguoi(than: ThemNguoi, nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    from kho import chia_se
    from kho.loi import KhoLoi
    from core import kho_ui, thong_bao
    dv.viec.can_ranh()
    db = dinh_danh.dia_ban(than.dia_ban, _ds_dia_ban_kho(dv))
    email = (than.email or '').strip()
    if not chia_se.email_hop_le(email):
        raise LoiApi(422, 'du_lieu_sai', f'Không thêm được {_tho(email)}: Email không hợp lệ: {_tho(email)}', truong='email')
    with dv.khoa.giu(f'qt:quyen:{db}', 'Đang đổi quyền địa bàn này ở tab khác — chờ xong rồi làm lại.'):
        try:
            goi = kho_ui.them_nguoi(db, email)
        except (KhoLoi, ValueError) as e:
            raise LoiApi(422 if isinstance(e, ValueError) else 502, 'du_lieu_sai' if isinstance(e, ValueError) else LOI_KHO,
                         f'Không thêm được {_tho(email)}: {thong_bao.cau_loi(e)}') from None
        finally:
            kho_ui.lam_moi(('quan_tri_quyen',), ('quan_tri_tom_tat',), ('dia_ban',))          # lỗi giữa chừng: bảng không cũ (B37)
    return {'goi': goi, 'thong_bao': [
        {'muc': 'success', 'cau': f'Đã cấp cho **{_tho(email)}**: ' + ', '.join(f'{chia_se.TEN_VAI[v]} `{p}`' for p, v in goi) + '.'},
        {'muc': 'warning', 'cau': TEST_USERS.format(email=_tho(email))}]}


@router.post('/bo-quyen')
def bo_quyen(than: BoQuyen, nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    """Gmail phải nằm trong danh sách quyền loại user, khác chủ sở hữu, đọc lại lúc bấm (D.12)."""
    from kho.loi import KhoLoi
    from core import kho_ui, thong_bao
    dv.viec.can_ranh()
    db = dinh_danh.dia_ban(than.dia_ban, _ds_dia_ban_kho(dv))
    with dv.khoa.giu(f'qt:quyen:{db}', 'Đang đổi quyền địa bàn này ở tab khác — chờ xong rồi làm lại.'):
        kho_ui.lam_moi(('quan_tri_quyen', db))
        try:
            bo_duoc = _bo_duoc(kho_ui.quan_tri_quyen(db))
        except KhoLoi as e:
            raise _loi_kho(f'Không đọc được quyền của {db}: ', e) from None
        bo = dinh_danh.trong_danh_sach((than.email or '').strip(), bo_duoc, 'email', khoa=lambda s: str(s).strip().casefold())
        try:
            kq = kho_ui.thu_quyen(db, bo, than.ca_chung)
        except KhoLoi as e:
            raise LoiApi(502, LOI_KHO, f'Không bỏ được quyền của {_tho(bo)}: {thong_bao.cau_loi(e)}') from None
        finally:
            kho_ui.lam_moi(('quan_tri_quyen',), ('quan_tri_tom_tat',), ('dia_ban',))
    da = [p for p, co in kq if co]
    khong = [p for p, co in kq if not co]
    tb = [{'muc': 'success', 'cau': f'Đã bỏ quyền của **{_tho(bo)}** với ' + ', '.join(f'`{p}`' for p in da) + '.' if da else
           f'{_tho(bo)} vốn không có quyền riêng với `{db}`.'}]
    if da and khong:
        tb.append({'muc': 'caption', 'cau': f'Vốn không có quyền riêng: {", ".join(khong)}.'})
    return {'ket_qua': kq, 'thong_bao': tb}


# ---------------------------------------------------------------- việc nền + khóa + đọc lại
def _chay(dv, khoa, args):
    from core import quan_tri_kho as QT
    dv.viec.can_ranh()
    return dv.viec.chay('quan_tri_kho', QT.NHAN[khoa], 'kho_nhan_so_huu.py', args)


@router.post('/viec-nen/chay-ngay', status_code=202)
def chay_ngay(nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    return _chay(dv, 'chay', [])


@router.post('/viec-nen/cai-lich', status_code=202)
def cai_lich(nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    return _chay(dv, 'cai_lich_vn', ['--cai-lich'])


@router.post('/viec-nen/go-lich', status_code=202)
def go_lich(nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    """Gỡ lịch: máy chủ kiểm lại lịch còn đó (không tin nút của trình duyệt) — chưa cài → 409."""
    import kho_nhan_so_huu as VN
    from core import quan_tri_kho as QT
    dv.viec.can_ranh()
    if QT.doc_lich(VN.TEN_LICH) is None:
        raise LoiApi(409, DU_LIEU_DOI, f'Chưa cài lịch "{VN.TEN_LICH}" trên máy này — không có gì để gỡ.')
    return _chay(dv, 'go_lich_vn', ['--go-lich'])


@router.post('/don-khoa-het-han')
def don_khoa(nc: NC = Depends(nc_ghi()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    """Bỏ vào thùng rác khóa hết hạn của tài khoản kho (và Gmail đang đăng nhập) — vẫn làm được khi có việc đang chạy (D.44)."""
    from kho.loi import KhoLoi
    from core import kho_ui, thong_bao
    with dv.khoa.giu('qt:don_khoa', 'Đang dọn khóa ở tab khác — chờ xong.'):
        try:
            so = kho_ui.don_khoa_het_han()
        except KhoLoi as e:
            raise LoiApi(502, LOI_KHO, f'Không dọn được: {thong_bao.cau_loi(e)}') from None
    them = '' if qt['kho_email'].casefold() == (qt['nguoi_email'] or qt['kho_email']).casefold() else ' và của Gmail đang đăng nhập'
    return {'so': so, 'thong_bao': [{'muc': 'success', 'cau': f'Đã bỏ {so} khóa hết hạn của tài khoản kho{them} vào thùng rác.'}]}


@router.post('/doc-lai')
def doc_lai(nc: NC = Depends(nc_doc()), qt: dict = Depends(quan_tri), dv: DichVu = Depends(dich_vu)):
    dv.kho.doc_lai()
    return {'ok': True}
