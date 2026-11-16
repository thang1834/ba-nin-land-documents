"""API trang Quản trị kho trên Drive giả (fixture kg) — 07-tien-do-bao-cao-hoi-dap-quan-tri.md phần Quản trị kho, "Bổ sung sau soát"
D.1–D.18, D.43–D.51, D.91–D.101 (thay 5 AppTest của tests/test_quan_tri_kho.py; giữ mọi khẳng định trên Drive giả + câu kết quả).
Mọi lệnh ghi: 409 ngữ cảnh lệch, 423 đang chạy việc / bấm lặp, 422 định danh sai — không ghi gì khi bị từ chối."""

import json

import kho
import pytest
from kho import chia_se, khoa, xac_thuc, yeu_cau
from test_giao_dien_kho import AN, BINH, DB, KHO, kg  # noqa: F401 — fixture kg

from core import kho_ui, quan_tri_kho as QT

pytestmark = pytest.mark.ngoai_goi           # phần quản trị không có trong gói phát hành
URL = '/api/quan-tri-kho'
CUONG = 'cuong@gmail.com'


@pytest.fixture
def qt(kg, monkeypatch):
    """Máy An thành máy quản trị (token kho giả); có templates / chuan; schtasks giả (chưa cài lịch)."""
    monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk if vai == 'kho' else kg.k)
    for p in ('templates', 'chuan'):
        kg.kk.dam_bao_diem_vao(p)
    monkeypatch.setattr(QT, 'doc_lich', lambda ten, chay=None: None)
    kho_ui.lam_moi()
    return kg


def _ban(dv, kich_ban):
    dv.viec.chay('thu', 'Việc thử', kich_ban('ngu.py', 'import time\ntime.sleep(30)\n'), [], dia_ban=DB)


def test_cong_che_do_may_va_thanh_vien(dia_ban_tam, app_api, may, dv, monkeypatch):
    r = may.get(f'{URL}/trang-thai')                                              # chế độ máy, máy không có token tài khoản kho (D.49)
    assert r.status_code == 401 and r.json()['ma'] == 'can_dang_nhap_tai_khoan_kho'
    assert r.json()['loi'].startswith('Máy này đang ở chế độ máy và chưa đăng nhập **tài khoản kho**')
    assert 'bấm **Đăng nhập tài khoản kho**' in r.json()['loi'] and '.py' not in r.json()['loi']        # có nút, không bắt gõ lệnh
    assert may.post(f'{URL}/viec-nen/chay-ngay').status_code == 401


@pytest.fixture
def qt_may(qt, monkeypatch):
    """Máy quản trị chạy CHẾ ĐỘ MÁY: có token tài khoản kho, chưa đăng nhập Gmail riêng (kho_ui.ket_noi → KhoChuaDangNhap)."""
    from kho.loi import KhoChuaDangNhap

    def chua():
        raise KhoChuaDangNhap('Máy này chưa đăng nhập Gmail')
    monkeypatch.setenv('KHO_BACKEND', 'local')
    monkeypatch.setattr(kho_ui, 'ket_noi', chua)
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'kho')
    kho_ui.lam_moi()
    return qt


def test_may_quan_tri_che_do_may_van_quan_tri_kho(qt_may, may, monkeypatch):
    """13/11/2026, người dùng: "tôi là quản trị viên mà, tôi chạy local thì vẫn phải config cho các thành viên sử dụng env là drive" — máy
    chạy chế độ máy có token tài khoản kho đọc được số liệu kho, cấp / bỏ quyền, dọn khóa, không cần đăng nhập Gmail riêng; mất token
    kho → 401 can_dang_nhap_tai_khoan_kho (trang hiện nút đăng nhập); bản phát hành → 409 dù có token."""
    kg = qt_may
    assert kho.che_do() == 'local' and kho_ui.la_quan_tri()
    r = may.get(f'{URL}/trang-thai')
    assert r.status_code == 200 and KHO in r.json()['chu_thich']
    d = may.get(f'{URL}/tom-tat').json()
    assert [x['dia_ban'] for x in d['dia_ban']] == [DB] and d['dia_ban_mac_dinh'] == DB
    assert may.get(f'{URL}/che-do').json()['che_do'] == 'local'
    r = may.post(f'{URL}/them-nguoi', json={'dia_ban': DB, 'email': CUONG})
    assert r.status_code == 200 and CUONG in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, DB)}
    assert CUONG in may.get(f'{URL}/quyen', params={'dia_ban': DB}).json()['bo_duoc']
    r = may.post(f'{URL}/bo-quyen', json={'dia_ban': DB, 'email': CUONG})
    assert r.status_code == 200 and CUONG not in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, DB)}
    r = may.post(f'{URL}/don-khoa-het-han')
    assert r.status_code == 200 and r.json()['thong_bao'][0]['cau'] == 'Đã bỏ 0 khóa hết hạn của tài khoản kho vào thùng rác.'
    import config
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)      # bản đóng gói: không có phiên quản trị viên máy chủ trung tâm → 401 (16/11/2026)
    assert may.get(f'{URL}/trang-thai').json()['ma'] == 'can_dang_nhap_quan_tri'
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', False)
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
    r = may.get(f'{URL}/tom-tat')
    assert r.status_code == 401 and r.json()['ma'] == 'can_dang_nhap_tai_khoan_kho' and not kho_ui.la_quan_tri()


def test_token_tai_khoan_kho_het_hieu_luc_va_dang_nhap_lai(qt_may, may, monkeypatch):
    """Token tài khoản kho hết hiệu lực (mở kho bằng token kho → KhoChuaDangNhap) → 401 can_dang_nhap_tai_khoan_kho với câu chỉ nút Đăng
    nhập tài khoản kho (không phải "Đăng nhập lại ở thanh bên" của Gmail riêng). Ba tuyến đăng nhập tài khoản kho miễn cổng: mở MỘT tiến
    trình đăng nhập với cờ tài khoản kho, hỏi kết quả theo mã lượt, hủy được; xong thì nhóm đọc lại được; bản phát hành → 409."""
    from kho.loi import KhoChuaDangNhap
    from test_api_kho import _TienTrinhGia
    kg = qt_may
    het_han = [True]

    def mo_kho(vai='nguoi', viec=None):
        if vai == 'kho' and het_han[0]:
            raise KhoChuaDangNhap('Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app)')
        return kg.kk if vai == 'kho' else kg.k
    monkeypatch.setattr(kho, 'mo_kho', mo_kho)
    kho_ui.lam_moi()
    r = may.get(f'{URL}/trang-thai')
    assert r.status_code == 401 and r.json()['ma'] == 'can_dang_nhap_tai_khoan_kho'
    assert r.json()['loi'].startswith('Tài khoản kho trên máy này cần đăng nhập lại') and 'thanh bên' not in r.json()['loi']
    mo = []

    def tao(kho=False):                                   # noqa: A002 — cùng tên tham số với kho_ui._mo_dang_nhap
        p = _TienTrinhGia()
        mo.append((kho, p))
        return p
    monkeypatch.setattr(kho_ui, '_mo_dang_nhap', tao)
    kho_ui._dang_nhap.pop('p', None)
    try:
        a = may.post(f'{URL}/dang-nhap-kho')
        b = may.post(f'{URL}/dang-nhap-kho')                                          # bấm lặp / tab khác: cùng lượt, không mở thêm
        assert a.status_code == b.status_code == 202 and a.json()['lan'] == b.json()['lan'] and len(mo) == 1
        assert mo[0][0] is True                                                      # đăng nhập TÀI KHOẢN KHO, không phải Gmail riêng
        lan = a.json()['lan']
        assert may.get(f'{URL}/dang-nhap-kho/{lan}').json()['xong'] is False
        assert may.post(f'{URL}/dang-nhap-kho/huy').json() == {'da_huy': True}
        d = may.get(f'{URL}/dang-nhap-kho/{lan}').json()
        assert d['xong'] is True and d['thanh_cong'] is False and d['loi'].startswith('Đăng nhập không xong: đã hủy')
        lan = may.post(f'{URL}/dang-nhap-kho').json()['lan']                           # lượt mới: đăng nhập xong
        het_han[0] = False
        mo[1][1].xong(0, '✓ Đã đăng nhập')
        assert may.get(f'{URL}/dang-nhap-kho/{lan}').json() == {'xong': True, 'thanh_cong': True, 'loi': '', 'chi_tiet': ''}
        assert may.get(f'{URL}/trang-thai').status_code == 200 and may.get(f'{URL}/tom-tat').status_code == 200
        assert may.get(f'{URL}/dang-nhap-kho/khong_co').status_code == 404
        import config
        monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)             # bản đóng gói: chưa có phiên quản trị viên → 401 (16/11/2026)
        assert may.post(f'{URL}/dang-nhap-kho').status_code == 401 and len(mo) == 2
    finally:
        kho_ui._dang_nhap.pop('p', None)


def test_cong_may_thanh_vien(kg, may, monkeypatch):
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'nguoi')
    for r in (may.get(f'{URL}/trang-thai'), may.get(f'{URL}/tom-tat'), may.post(f'{URL}/them-nguoi', json={'dia_ban': DB, 'email': CUONG})):
        assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen' and 'máy thành viên' in r.json()['loi']   # D.1
    assert CUONG not in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, DB)}


def test_ban_phat_hanh_quan_tri_theo_dang_nhap(qt, may, monkeypatch):
    """16/11/2026 (người dùng: "Đăng nhập tài khoản admin thì hiển thị phần admin"): bản đóng gói có router quản trị kho, nhưng chỉ phiên
    của Gmail quản trị viên máy chủ trung tâm (header X-BaNin-Phien, máy chủ giao diện hỏi /api/v1/toi) dùng được: không phiên → 401,
    nhân viên → 403, quản trị viên → như bản mã nguồn; kết quả hỏi nhớ theo phiên. Thanh bên không liệt kê trang Quản trị."""
    import config
    from api import quyen_quan_tri as QQ
    from api import trang
    hoi = []
    monkeypatch.setattr(QQ, 'hoi_vai', lambda phien, goc=None: hoi.append(phien) or {'p-admin': 'admin', 'p-nv': 'nhan_vien'}.get(phien))
    monkeypatch.setattr(QQ, '_nho', {})
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    r = may.get(f'{URL}/trang-thai')
    assert r.status_code == 401 and r.json()['ma'] == 'can_dang_nhap_quan_tri'
    r = may.get(f'{URL}/trang-thai', headers={QQ.HEADER: 'p-nv'})
    assert r.status_code == 403 and r.json()['loi'] == QQ.KHONG_PHAI_QUAN_TRI
    assert may.get(f'{URL}/trang-thai', headers={QQ.HEADER: 'p-admin'}).status_code == 200
    assert may.get(f'{URL}/tom-tat', headers={QQ.HEADER: 'p-admin'}).status_code == 200
    assert hoi == ['p-nv', 'p-admin']                                                          # lần hai cùng phiên: nhớ, không hỏi lại
    assert 'quan_tri' in trang.ma_trong_ban() and trang.module_duoc_gan('quan_tri_kho')
    assert 'quan_tri' not in [t['ma'] for t in trang.ds_trang(False)]


def test_trang_thai_tom_tat_quyen(qt, may):
    d = may.get(f'{URL}/trang-thai').json()
    assert d['kho_email'] == KHO and d['nguoi_email'] == AN and d['chu_thich'].startswith(f'Máy quản trị — tài khoản kho **{KHO}**')
    t = may.get(f'{URL}/tom-tat').json()
    assert [x['dia_ban'] for x in t['dia_ban']] == [DB] and t['dia_ban_mac_dinh'] == DB and t['yeu_cau'] == []
    assert t['dung_luong']['chu'].startswith('Kho: ') and t['ghi_lan_cuoi'] == 'Việc nền chưa ghi dung lượng kho lần nào.'
    assert t['khoa'] == [] and t['cho_chuyen']['so'] == 0
    q = may.get(f'{URL}/quyen', params={'dia_ban': DB}).json()
    assert {x['gmail']: x['quyen'] for x in q['dong']}[AN] == 'sửa' and q['bo_duoc'] == [AN, BINH]               # D.95
    for sai in ('../x', 'khong/co', 'templates'):
        assert may.get(f'{URL}/quyen', params={'dia_ban': sai}).status_code == 422, sai                       # B33


def test_them_va_bo_nguoi(qt, may, may_khac, dv, kich_ban):
    kg = qt
    r = may.post(f'{URL}/them-nguoi', json={'dia_ban': DB, 'email': 'khong-phai-gmail'})
    assert r.status_code == 422 and r.json()['loi'].startswith('Không thêm được khong-phai-gmail:')              # D.11
    assert may.post(f'{URL}/them-nguoi', json={'dia_ban': 'khong/co', 'email': CUONG}).status_code == 422
    _ban(dv, kich_ban)
    try:
        assert may.post(f'{URL}/them-nguoi', json={'dia_ban': DB, 'email': CUONG}).status_code == 423
        assert may.post(f'{URL}/bo-quyen', json={'dia_ban': DB, 'email': BINH}).status_code == 423              # D.43
    finally:
        dv.viec.runner.stop()
    may_khac.nc['dia_ban'] = 'x/y'
    assert may_khac.post(f'{URL}/them-nguoi', json={'dia_ban': DB, 'email': CUONG}).status_code == 409
    assert CUONG not in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, DB)}
    r = may.post(f'{URL}/them-nguoi', json={'dia_ban': DB, 'email': CUONG})
    tb = r.json()['thong_bao']
    assert r.status_code == 200 and tb[0]['cau'] == (f'Đã cấp cho **{CUONG}**: sửa `{DB}`, sửa `_he_thong`, xem `templates`, xem '
                                                     '`chuan`.')
    assert tb[1]['muc'] == 'warning' and tb[1]['cau'].startswith(f'App Google đang ở chế độ Testing: thêm {CUONG} vào **Test users**')
    assert {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'chuan')}[CUONG] == 'reader'               # D.10
    assert CUONG in may.get(f'{URL}/quyen', params={'dia_ban': DB}).json()['bo_duoc']                           # bảng cập nhật ngay
    r = may.post(f'{URL}/bo-quyen', json={'dia_ban': DB, 'email': KHO})                                         # chủ sở hữu (D.12)
    assert r.status_code == 422 and r.json()['truong'] == 'email'
    assert may.post(f'{URL}/bo-quyen', json={'dia_ban': DB, 'email': 'la@gmail.com'}).status_code == 422
    r = may.post(f'{URL}/bo-quyen', json={'dia_ban': DB, 'email': CUONG})
    assert r.json()['thong_bao'][0]['cau'] == f'Đã bỏ quyền của **{CUONG}** với `{DB}`.'                         # D.13
    assert CUONG in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, '_he_thong')}
    may.post(f'{URL}/them-nguoi', json={'dia_ban': DB, 'email': CUONG})
    r = may.post(f'{URL}/bo-quyen', json={'dia_ban': DB, 'email': CUONG, 'ca_chung': True})
    assert r.json()['ket_qua'] == [[DB, True], ['_he_thong', True], ['templates', True], ['chuan', True]]
    assert CUONG not in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, 'templates')}


def test_yeu_cau_dia_ban(qt, may, dv, kich_ban):
    """Tạo và chia sẻ → thư mục tên có dấu, người gửi xác thực có quyền, yêu cầu sang da_xu_ly/ 'xong'; bấm lại → 409 không sinh lại file
    (D.7); từ chối → 'tu_choi'; yêu cầu giả danh → 403 khi duyệt, từ chối được (D.5, D.6)."""
    kg = qt
    assert kho_ui.gui_yeu_cau_dia_ban('Bắc Ninh/Cẩm Lý')['ma'] == 'bac_ninh/cam_ly'
    kb = kg.mo('MAY_B', BINH)[0]
    yeu_cau.gui(kb, 'dia_ban', [], dia_ban='Bắc Ninh/Quế Võ')
    gia = yeu_cau.gui(kb, 'dia_ban', [], dia_ban='Bắc Ninh/Tiên Du')
    d = json.loads(kb.doc_bytes(gia.duong_dan))
    d['tu'] = AN                                                                                                # Bình khai là An
    kb.ghi_bytes(gia.duong_dan, json.dumps(d).encode('utf-8'))
    kho_ui.lam_moi()
    ds = may.get(f'{URL}/tom-tat').json()['yeu_cau']
    yc = {x['ma']: x for x in ds}
    assert yc['bac_ninh/cam_ly']['nguoi_gui'] == AN and yc['bac_ninh/que_vo']['nguoi_gui'] == BINH
    assert yc['bac_ninh/tien_du']['xac_thuc'] is False and yc['bac_ninh/tien_du']['tu'] == AN
    _ban(dv, kich_ban)
    try:
        assert may.post(f'{URL}/yeu-cau-dia-ban/tao-chia-se', json={'id': yc['bac_ninh/cam_ly']['id']}).status_code == 423
    finally:
        dv.viec.runner.stop()
    r = may.post(f'{URL}/yeu-cau-dia-ban/tao-chia-se', json={'id': yc['bac_ninh/tien_du']['id']})
    assert r.status_code == 403 and kg.kk.thong_tin('bac_ninh/tien_du') is None
    assert may.post(f'{URL}/yeu-cau-dia-ban/tao-chia-se', json={'id': '../x'}).status_code in (409, 422)
    r = may.post(f'{URL}/yeu-cau-dia-ban/tao-chia-se', json={'id': yc['bac_ninh/cam_ly']['id']})
    assert r.status_code == 200 and r.json()['thong_bao'][0]['cau'].startswith('Đã tạo `bac_ninh/cam_ly` (tên trên Drive "Bắc Ninh/Cẩm Lý") '
                                                                                f'và cấp cho **{AN}**')
    assert kg.kk.thong_tin('bac_ninh/cam_ly').ten_drive == 'Cẩm Lý'
    assert {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'templates')}[AN] == 'reader'
    r = may.post(f'{URL}/yeu-cau-dia-ban/tao-chia-se', json={'id': yc['bac_ninh/cam_ly']['id']})               # tab thứ hai bấm lại
    assert r.status_code == 409 and r.json()['ma'] == 'du_lieu_doi'
    r = may.post(f'{URL}/yeu-cau-dia-ban/tu-choi', json={'id': yc['bac_ninh/que_vo']['id']})
    assert r.json()['thong_bao'][0]['cau'] == f'Đã từ chối yêu cầu `bac_ninh/que_vo` của {BINH}; yêu cầu chuyển sang `da_xu_ly/`.'
    assert may.post(f'{URL}/yeu-cau-dia-ban/tu-choi', json={'id': yc['bac_ninh/tien_du']['id']}).status_code == 200
    assert yeu_cau.dang_cho(kg.kk, 'dia_ban') == []
    xong = {json.loads(kg.kk.doc_bytes(x.duong_dan))['ma']: json.loads(kg.kk.doc_bytes(x.duong_dan))['ket_qua']
            for x in kg.kk.liet_ke(yeu_cau.DA_XU_LY)}
    assert xong == {'bac_ninh/cam_ly': 'xong', 'bac_ninh/que_vo': 'tu_choi: quản trị từ chối',
                    'bac_ninh/tien_du': 'tu_choi: quản trị từ chối'}                                            # D.8
    assert len([x for x in kg.kk.liet_ke('_he_thong/yeu_cau') if x.duong_dan.endswith('.json')]) == 0            # không có yêu cầu "ma"


def test_viec_nen_lenh_va_khoa(qt, may, dv, kich_ban, monkeypatch):
    kg = qt
    d = may.get(f'{URL}/viec-nen').json()
    assert not d['da_cai'] and d['mo_ta'].startswith('○ **Chưa cài lịch** "GTDD kho nhan so huu"') and d['lan_chay_cuoi'] is None
    r = may.post(f'{URL}/viec-nen/go-lich')
    assert r.status_code == 409                                                                                   # D.45 ở máy chủ
    log = dv.root / 'data' / '_he_thong' / 'kho_nhan_so_huu'
    log.mkdir(parents=True)
    (log / '2026-11-10.log').write_text('--- 2026-11-10 08:00:00\n✗ abc: lỗi\n', encoding='utf-8')
    lc = may.get(f'{URL}/viec-nen').json()['lan_chay_cuoi']
    assert lc['loi'] and lc['cau'].startswith('Lần chạy theo lịch gần nhất trên máy này: **2026-11-10 08:00:00** — có lỗi')   # D.97
    goi = []
    monkeypatch.setattr(dv.viec.runner, 'start', lambda nhan, script, args, extra_env=None: goi.append((nhan, script, args)))
    assert may.post(f'{URL}/viec-nen/chay-ngay').status_code == 202
    assert may.post(f'{URL}/viec-nen/cai-lich').status_code == 202
    monkeypatch.setattr(QT, 'doc_lich', lambda ten, chay=None: {'ten': ten, 'tho': 'x'})
    assert may.post(f'{URL}/viec-nen/go-lich').status_code == 202
    assert goi == [('Việc nền kho — chạy ngay', 'kho_nhan_so_huu.py', []), ('Việc nền kho — cài lịch', 'kho_nhan_so_huu.py', ['--cai-lich']),
                   ('Việc nền kho — gỡ lịch', 'kho_nhan_so_huu.py', ['--go-lich'])]                               # D.47


def test_khoa_don_khi_dang_chay_va_che_do(qt, may, dv, kich_ban):
    kg = qt
    assert khoa.gianh_khoa(kg.k, f'{DB}:cua_an', cho=0) and khoa.gianh_khoa(kg.kk, f'{DB}:cua_kho', cho=0)
    kg.mc.tien_gio(khoa.TTL + 1)
    assert khoa.gianh_khoa(kg.k, f'{DB}:moi', cho=0)
    kho_ui.lam_moi()
    t = may.get(f'{URL}/tom-tat').json()
    assert (t['so_khoa_con'], t['so_khoa_het']) == (1, 2) and [k['trang_thai'] for k in t['khoa']] == ['hết hạn', 'hết hạn', 'còn hạn']
    assert all('Z' not in k['het_han'] for k in t['khoa'])                                                       # D.94
    _ban(dv, kich_ban)
    try:
        assert may.post(f'{URL}/viec-nen/chay-ngay').status_code == 423                                           # D.43
        r = may.post(f'{URL}/don-khoa-het-han')                                                                  # D.44: vẫn làm được
        assert r.status_code == 200 and r.json()['thong_bao'][0]['cau'] == ('Đã bỏ 2 khóa hết hạn của tài khoản kho và của Gmail '
                                                                           'đang đăng nhập vào thùng rác.')
        assert may.post(f'{URL}/doc-lai').status_code == 200
    finally:
        dv.viec.runner.stop()
    assert [(k.ten, c) for k, c in khoa.liet_ke_khoa(kg.kk)] == [(f'{DB}:moi', True)]                           # D.15
    d = may.get(f'{URL}/che-do').json()
    assert d['che_do'] == 'drive' and d['cau'].startswith('Máy này đang ở chế độ **drive** — đặt bằng biến môi trường')   # D.18
