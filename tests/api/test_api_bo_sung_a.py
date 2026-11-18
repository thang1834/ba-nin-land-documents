"""Test API thay phần nghiệp vụ / an toàn của các test AppTest Streamlit đã bỏ (nhóm A: test_rs_giao_dien, test_ui_pages, test_nfc,
test_dong_goi) — mục "Đặc tả test API mới" NEW-1 … NEW-10 của bảng đối chiếu. Dữ liệu giả (Drive + Sheets giả `kg`, cây tạm
`dia_ban_tam`), không tên / số giấy tờ thật."""

import json
import os
import time
import unicodedata
from datetime import datetime, timedelta

import openpyxl
import pandas as pd
import pytest

import config
import kho
from co_dinh_api import CONG, GOC_URL, May
from kho import khoa, xac_thuc
from kho.loi import KhoChuaDangNhap, KhoMatKetNoi
from test_api_ban_do import _ghi_to, _thua, hai_bo  # noqa: F401 — fixture hai_bo (hai bộ bản đồ + Bước 1 giả)
from test_giao_dien_kho import AN, BINH, DB, kg  # noqa: F401 — fixture kg (Drive + Sheets giả, t/p chia cho An, Bình)
from test_so_theo_doi_kho import nguon

from core import ban_do as BD
from core import kho_ui, ra_soat, tracker_io

T = tracker_io.T
CHI = 'chi@gmail.com'                    # Gmail chưa được chia sẻ địa bàn nào
SO = '/api/so-theo-doi/dong'


def nfd(s):
    return unicodedata.normalize('NFD', s)


def la_nfc(s):
    return unicodedata.is_normalized('NFC', s)


# ================================================================================================ đăng nhập Gmail đổi giữa hai yêu cầu
class _PhienDrive:
    """Bọc kết nối Drive giả của một lần đăng nhập: lần đăng nhập đã hết hiệu lực (lan trong dang['het_han']) thì mọi lời gọi ném
    KhoChuaDangNhap như drive_rest.py khi google-auth RefreshError."""
    def __init__(self, goc, lan, dang):
        self._goc, self._lan, self._dang = goc, lan, dang

    def __getattr__(self, ten):
        v = getattr(self._goc, ten)
        if not callable(v):
            return v

        def goi(*a, **kw):
            if self._lan in self._dang['het_han']:
                raise KhoChuaDangNhap('Token Google hết hiệu lực (đã đổi mật khẩu hoặc thu hồi quyền app) — đăng nhập lại')
            return v(*a, **kw)
        return goi


@pytest.fixture
def dang_nhap(kg, monkeypatch, tmp_path):
    """Token 'nguoi' của máy trong tmp_path: dang['email'] = Gmail đang đăng nhập (None = chưa); mỗi lần đăng nhập là một phiên Google
    MỚI và file token được ghi lại với mtime mới (kho_ui.moc_dang_nhap đổi) như scripts/kho_dang_nhap.py; đăng xuất xóa file token."""
    tep = tmp_path / 'token' / 'nguoi.dpapi'
    tep.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(config, 'KHO_TOKEN_FILES', {'nguoi': tep, 'kho': tmp_path / 'token' / 'kho.dpapi'})
    so_lan = [0]

    def ghi():
        so_lan[0] += 1
        tep.write_bytes(b'token %d' % so_lan[0])
        os.utime(tep, (1_900_000_000 + so_lan[0], 1_900_000_000 + so_lan[0]))
    ghi()                                                                        # An đã đăng nhập sẵn
    dang = {'email': AN, 'lan': 0, 'het_han': set()}
    ket_noi_cua_lan = {}

    def mo_theo_dang_nhap(vai=None, viec=None):
        if dang['email'] is None:
            raise KhoChuaDangNhap('Máy này chưa đăng nhập Gmail của bạn')
        lan = dang['lan']
        if lan not in ket_noi_cua_lan:
            k, b = kg.mo('MAY_A', dang['email'])
            k.dr = _PhienDrive(k.dr, lan, dang)
            ket_noi_cua_lan[lan] = (k, b)
        return ket_noi_cua_lan[lan]

    def dang_xuat(vai='nguoi'):
        dang['email'] = None
        tep.unlink(missing_ok=True)
        return True
    monkeypatch.setattr(kho, 'mo_kho_bang', mo_theo_dang_nhap)
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: mo_theo_dang_nhap())
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'nguoi' and dang['email'] is not None)
    monkeypatch.setattr(xac_thuc, 'dang_xuat', dang_xuat)

    def dang_nhap_moi(email):
        dang['email'], dang['lan'] = email, dang['lan'] + 1
        ghi()
        kho_ui.lam_moi()
    dang['dang_nhap_moi'] = dang_nhap_moi
    kho_ui.lam_moi()
    return dang


def _so_tren_kho_va_spy(monkeypatch):
    """An chạy Bước 2 trên kho (sổ Google Sheet 2 thửa); spy ghi Gmail của kết nối mà máy chủ dùng để đọc sổ."""
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
    dung, goc = [], tracker_io.so_kho

    def so_kho(k, dia_ban):
        dung.append(k.ai.email)
        return goc(k, dia_ban)
    monkeypatch.setattr(tracker_io, 'so_kho', so_kho)
    return dung


# ------------------------------------------------------------------------------------------------ NEW-1
def test_so_theo_doi_doi_gmail_doc_bang_ket_noi_moi(kg, dang_nhap, may, monkeypatch):
    """Thay test_t7_101_doi_gmail_trang_so_theo_doi_van_dung_ket_noi_gmail_cu và test_t5_104b_so_theo_doi_doi_gmail_trang_van_ghi_bang_gmail_cu:
    An đăng xuất, Bình đăng nhập — sổ đọc bằng kết nối của Bình, không còn kết nối của An."""
    dung = _so_tren_kho_va_spy(monkeypatch)
    r = may.get(SO)
    assert r.status_code == 200 and r.json()['cau_dong'] == 'Dòng 1–2 / 2' and dung[-1] == AN
    assert may.post('/api/kho/dang-xuat').status_code == 200
    r = may.get(SO)
    assert r.status_code == 401 and r.json()['ma'] == 'chua_dang_nhap_kho'                      # đăng xuất rồi: không đọc bằng An
    dang_nhap['dang_nhap_moi'](BINH)
    r = may.get(SO)
    assert r.status_code == 200 and r.json()['cau_dong'] == 'Dòng 1–2 / 2'
    assert dung[-1] == BINH, f'Bình đã đăng nhập mà máy chủ đọc sổ bằng kết nối của {dung[-1]} (các lượt: {dung})'


def test_so_theo_doi_dang_nhap_lai_sau_token_het_han(kg, dang_nhap, may, monkeypatch):
    """Thay test_t7_101b_dang_nhap_lai_sau_token_het_han_trang_so_van_bao_loi và test_t5_104_so_theo_doi_dang_nhap_lai_sau_het_han_van_bao_loi_toi_30_phut:
    token hết hạn → báo lỗi kho; đăng nhập lại (token mới cùng Gmail) → sổ đọc được ngay, không còn dùng phiên cũ."""
    dung = _so_tren_kho_va_spy(monkeypatch)
    assert may.get(SO).status_code == 200 and dung[-1] == AN
    dang_nhap['het_han'].add(dang_nhap['lan'])                                                   # phiên Google của lần 0 hết hiệu lực
    kho_ui.lam_moi()
    r = may.get(SO)
    assert r.status_code in (401, 502) and r.json()['ma'] in ('chua_dang_nhap_kho', 'loi_kho')
    assert 'Token Google hết hiệu lực' in r.json()['loi'] and 'Traceback' not in r.text
    dang_nhap['dang_nhap_moi'](AN)                                                               # Đăng nhập lại xong
    r = may.get(SO)
    assert r.status_code == 200, f'Đã đăng nhập lại mà máy chủ vẫn báo: {r.json()}'
    assert r.json()['cau_dong'] == 'Dòng 1–2 / 2' and dung[-1] == AN


def test_so_theo_doi_gmail_khong_duoc_chia_se_khong_thay_so(kg, dang_nhap, may, monkeypatch):
    """Thay test_t7_101c_gmail_khong_co_quyen_van_xem_so_bang_ket_noi_gmail_cu và test_t7_104_gmail_khong_duoc_chia_se_dia_ban_dang_lam_trang_so_bao_chua_co_so:
    Gmail Chi chưa được chia sẻ t/p → 403 'chưa được chia sẻ' (không hiện sổ bằng quyền của An, không nói 'chưa có sổ')."""
    _so_tren_kho_va_spy(monkeypatch)
    assert may.get(SO).status_code == 200
    assert may.post('/api/kho/dang-xuat').status_code == 200
    dang_nhap['dang_nhap_moi'](CHI)
    assert T.mo_so_kho(kho_ui.ket_noi()[0], DB, chuyen_xlsx=False) is None                     # Chi tự đọc thì không thấy sổ t/p
    r = may.get(SO)
    assert r.status_code == 403 and r.json()['ma'] == 'dia_ban_chua_chia_se' and DB in r.json()['loi']
    assert 'Dòng 1–2' not in r.text and 'Chưa có sổ theo dõi' not in r.text
    d = may.get('/api/dia-ban/danh-sach').json()
    assert d['chua_chia_se'] is True and d['loi'] == '' and d['ds'][0]['ma'] == DB             # ô Địa bàn giữ t/p, cờ chưa chia sẻ


def test_ra_soat_danh_sach_phien_theo_gmail_dang_nhap(kg, dang_nhap, may, monkeypatch):
    """Thay test_t7_101_ra_soat_ket_noi_va_danh_sach_phien_theo_dang_nhap: danh sách phiên Rà soát trên kho (nhớ 60 s) liệt kê lại
    bằng Gmail mới khi đổi Gmail."""
    dung = []
    monkeypatch.setattr(ra_soat, 'phien_kho', lambda k, db: dung.append(k.ai.email) or [])
    for email in (AN, BINH):
        dang_nhap['dang_nhap_moi'](email)
        r = may.get('/api/ra-soat/phien')
        assert r.status_code == 200 and r.json()['phien'] == [], r.json()
    assert dung == [AN, BINH], dung


# ------------------------------------------------------------------------------------------------ NEW-2
def _giai_phong_loi_drive(kg, monkeypatch):
    def mat_mang(*a, **kw):
        raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ReadTimeout)')
    monkeypatch.setattr(kg.k.dr, 'vao_thung_rac', mat_mang)
    return 'Drive không phản hồi'


def _giai_phong_mat_mang(kg, monkeypatch):
    def nem(k, ten=None):
        raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (mất mạng)')
    monkeypatch.setattr(khoa, 'giai_phong_cua_may', nem)
    return 'mất mạng'


@pytest.mark.parametrize('lam_loi', [_giai_phong_loi_drive, _giai_phong_mat_mang], ids=['xoa_khoa_loi', 'mat_mang'])
def test_giai_phong_khoa_kho_loi_502_khoa_con_giu(kg, may, monkeypatch, lam_loi):
    """Thay test_t2_103_giai_phong_khoa_loi_kho_khong_vo_thanh_ben và test_t2_304_giai_phong_khoa_mat_ket_noi_vo_thanh_ben:
    Giải phóng khóa lúc Drive lỗi → 502 câu tiếng Việt kèm lỗi kho, không traceback; khóa vẫn còn, khối Kho Drive vẫn đọc được."""
    assert khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0) is not None
    kho_ui.lam_moi()
    chu = lam_loi(kg, monkeypatch)
    r = may.post('/api/kho/giai-phong-khoa')
    assert r.status_code == 502 and r.json()['ma'] == 'loi_kho'
    loi = r.json()['loi']
    assert loi.startswith('Không giải phóng được khóa:') and chu in loi, loi
    assert 'Traceback' not in r.text and 'KhoMatKetNoi' not in r.text
    assert khoa.khoa_cua_may(kg.k)
    assert may.get('/api/kho/tom-tat').status_code == 200


# ------------------------------------------------------------------------------------------------ NEW-3
def test_danh_sach_dia_ban_loi_kho_khong_thanh_chua_chia_se(kg, may, monkeypatch):
    """Thay test_t2_301_thanh_ben_bao_chua_duoc_chia_se_khi_kho_mat_ket_noi, test_t2_104_loi_liet_ke_dia_ban_khong_thanh_cau_chua_duoc_chia_se,
    test_t2_104_da_co_dia_ban_loi_liet_ke_thi_bao_khong_chan_trang, test_t2_an_toan_kho_chua_duoc_chia_se_dia_ban_nao: lỗi mạng khi
    liệt kê địa bàn báo đúng lỗi kho, không thành 'chưa được chia sẻ'; danh sách rỗng thật thì không có câu lỗi."""
    def mat_mang():
        raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ConnectionError)')
    monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', mat_mang)
    kho_ui.lam_moi()
    # đã có địa bàn t/p: báo lỗi kho, địa bàn đang làm vẫn ở ô, trang dữ liệu 502 (không 403)
    d = may.get('/api/dia-ban/danh-sach').json()
    assert 'Drive không phản hồi' in d['loi'] and d['chua_chia_se'] is False and d['tren_kho'] is True
    assert [x['ma'] for x in d['ds']] == [DB]
    r = may.get(SO)
    assert r.status_code == 502 and r.json()['ma'] == 'loi_kho' and 'chưa được chia sẻ' not in r.json()['loi']
    # máy chưa chọn địa bàn
    monkeypatch.setattr(config, 'DIA_BAN', '')
    d = may.c.get('/api/dia-ban/danh-sach', headers={'X-GTDD': '1'}).json()
    assert 'Drive không phản hồi' in d['loi'] and d['chua_chia_se'] is False and d['ds'] == []
    # rỗng thật: không câu lỗi, không lẫn với lỗi mạng
    monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', lambda: [])
    kho_ui.lam_moi()
    d = may.c.get('/api/dia-ban/danh-sach', headers={'X-GTDD': '1'}).json()
    assert d['ds'] == [] and d['loi'] == '' and d['chua_chia_se'] is False
    monkeypatch.setattr(config, 'DIA_BAN', DB)
    d = may.get('/api/dia-ban/danh-sach').json()
    assert d['chua_chia_se'] is True and d['loi'] == '' and [x['ma'] for x in d['ds']] == [DB]


# ================================================================================================ NEW-4 bản chỉ Rà soát / chỉ Đổi tên
def _row(_id, ma, **kw):
    """Dòng bảng rà soát giả (chép từ tests/test_review_roundtrip.py)."""
    from ocr import review
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': _id, '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf',
              '_rel': 'Chủ trên GCN', '_so_trang': '2 / 2', '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}})
    r.update(kw)
    return r


def _app_ban_rieng(monkeypatch, tmp_path, co, web_gia, runner_tam):
    """Máy cài bản một trang (cờ co = 'CHI_RA_SOAT' / 'CHI_DOI_TEN') mà còn KHO_BACKEND=drive; cây data/ tạm chưa có địa bàn nào."""
    from fastapi.testclient import TestClient

    from api.ung_dung import tao_ung_dung
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(config, co, True)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    goc = tmp_path / 'may_ban_rieng'
    goc.mkdir()
    config.dat_dia_ban(None, root=goc, root_mau=config.PROJECT_ROOT)        # dia_ban_tam trả lại địa bàn cũ khi xong
    app = tao_ung_dung(root=config.DATA_ROOT, root_mau=config.MAU_ROOT, web_dist=web_gia, cong=CONG, runner=runner_tam)
    m = May(TestClient(app, base_url=GOC_URL))
    m.lay_nc()
    return app, m, goc


def test_ban_chi_ra_soat_nhan_dia_ban_chi_co_dot(dia_ban_tam, web_gia, runner_tam, monkeypatch, tmp_path):
    """Thay test_app_ban_chi_ra_soat (phần còn thiếu): bản chỉ Rà soát luôn chế độ máy, không ô Thôn; chép dot/<phiên>/ của máy chạy
    Bước 4 sang (không có dau_vao/) là địa bàn hiện trong danh sách và trang mở được phiên, bảng."""
    from ocr import review
    app, m, goc = _app_ban_rieng(monkeypatch, tmp_path, 'CHI_RA_SOAT', web_gia, runner_tam)
    try:
        assert m.get('/api/kho/trang-thai').json()['che_do'] == 'local'
        nc = m.lay_nc()
        assert nc['dia_ban'] is None and nc['co_o_thon'] is False
        assert m.get('/api/dia-ban/danh-sach').json()['ds'] == []
        r = m.get('/api/ra-soat/phien')
        assert r.status_code == 409 and str(goc / 'data') in r.json()['loi'] and 'dot' in r.json()['loi']
        dot = goc / 'data' / 'bac_ninh' / 'cam_ly' / 'dot'                         # máy rà soát chép thư mục phiên sang
        (dot / 'ocr_to_1' / 'ho_so' / 'HS1').mkdir(parents=True)
        (dot / 'ocr_to_1' / 'tong_ket.json').write_text('{}', encoding='utf-8')
        review.write_review(dot / 'ocr_to_1' / 'ra_soat.xlsx', [_row('HS1#1', 'HS1', H='NGUYEN VAN A')], [], {'HS1': (1, 1)})
        assert config.liet_ke_dia_ban(goc) == ['bac_ninh/cam_ly']
        monkeypatch.setattr(config, 'CHI_RA_SOAT', False)
        assert config.liet_ke_dia_ban(goc) == []                                  # bản đầy đủ: chỉ nhận địa bàn có dau_vao/
        monkeypatch.setattr(config, 'CHI_RA_SOAT', True)
        ds = m.get('/api/dia-ban/danh-sach').json()['ds']
        assert [(x['ma'], x['ten_xa']) for x in ds] == [('bac_ninh/cam_ly', 'Cẩm Lý')]
        assert m.post('/api/ngu-canh/tu-chon').json()['dia_ban'] == 'bac_ninh/cam_ly'
        nc = m.lay_nc()
        assert nc['dia_ban'] == 'bac_ninh/cam_ly' and nc['co_o_thon'] is False
        d = m.get('/api/ra-soat/phien').json()
        assert d['che_do'] == 'local' and d['phien'] == [{'ma': 'ocr_to_1', 'ten': 'ocr_to_1', 'xong': True, 'bang': ['ra_soat.xlsx']}]
        bang = m.get('/api/ra-soat/bang', params={'phien': 'ocr_to_1'}).json()
        assert [x['H'] for x in bang['dong']] == ['NGUYEN VAN A']
    finally:
        app.state.dv.noi_bo.dung_het()


def test_ban_chi_doi_ten_khong_o_dia_ban_khong_o_thon(dia_ban_tam, web_gia, runner_tam, monkeypatch, tmp_path):
    """Thay test_app_ban_chi_doi_ten (phần còn thiếu): bản chỉ Đổi tên không có ô Địa bàn, ô Thôn; chế độ máy dù KHO_BACKEND=drive."""
    app, m, _ = _app_ban_rieng(monkeypatch, tmp_path, 'CHI_DOI_TEN', web_gia, runner_tam)
    try:
        nc = m.lay_nc()
        assert nc['co_o_dia_ban'] is False and nc['co_o_thon'] is False and nc['dia_ban'] is None
        assert m.get('/api/kho/trang-thai').json() == {'che_do': 'local', 'da_dang_nhap': False, 'dang_cho_dang_nhap': False}
    finally:
        app.state.dv.noi_bo.dung_het()


# ================================================================================================ NEW-5 nhắc "Đọc bản đồ xong"
def test_nhac_doc_ban_do_xong_cau_va_han_30_phut(dv, may):
    """Thay test_app_bao_doc_ban_do_xong_o_trang_khac: Đọc bản đồ xong → câu kết quả đúng; xong quá 30 phút trước hoặc việc gần nhất
    không phải Đọc bản đồ thì không nhắc."""
    from test_ban_do import LOG_DOC_KHO
    r = dv.viec.runner
    with r._lock:
        r.label, r.returncode, r._finished = 'Đọc bản đồ', 0, 3
        r.started_at, r.ended_at = datetime.now() - timedelta(minutes=6), datetime.now()
        r._lines.clear()
        r._lines.extend(LOG_DOC_KHO.splitlines())
    assert may.get('/api/vo/doc-ban-do').json() == {'co': True, 'so_viec_xong': 3, 'muc': 'success',
                                                    'cau': 'Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo'}
    r.ended_at = datetime.now() - timedelta(hours=1)
    assert may.get('/api/vo/doc-ban-do').json() == {'co': False}
    r.label, r.ended_at = 'Bước 1', datetime.now()
    assert may.get('/api/vo/doc-ban-do').json() == {'co': False}


# ================================================================================================ NEW-6 thôn NFD
def test_thon_nfd_mot_muc_nfc_va_luu_nfc(dia_ban_tam, may):
    """Thay test_app_tdp_nfd_trong_log_khong_lap_va_luu_nfc: phan_loai.json và cau_hinh.json ghi thôn dạng NFD → danh sách chỉ MỘT
    mục NFC; đổi chọn rồi chọn lại (kể cả gửi NFD) ghi cau_hinh.json dạng NFC."""
    cfg = dia_ban_tam
    td = cfg.thu_muc_dot('d1')
    td['PHAN_LOAI'].mkdir(parents=True)
    (td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE).write_bytes(b'')
    (td['PHAN_LOAI'] / 'phan_loai.json').write_text(json.dumps({'tdp': nfd('Bích Động')}, ensure_ascii=False), encoding='utf-8')
    ch = cfg.DATA_ROOT / 'data' / 'cau_hinh.json'
    ch.write_text(json.dumps({'dia_ban': DB, 'tdp': {DB: nfd('Bích Động')}}, ensure_ascii=False), encoding='utf-8')
    may.lay_nc()
    d = may.get('/api/thon/danh-sach').json()
    assert d['lua_chon'] == ['Bích Động'] and la_nfc(d['lua_chon'][0])
    assert d['dang_chon'] == 'Bích Động' and la_nfc(d['dang_chon'])
    assert may.put('/api/thon/dang-chon', json={'tdp': ''}).status_code == 200
    r = may.put('/api/thon/dang-chon', json={'tdp': nfd('Bích Động')})
    assert r.status_code == 200 and r.json()['tdp'] == 'Bích Động' and la_nfc(r.json()['tdp'])
    tdp = json.loads(ch.read_text(encoding='utf-8'))['tdp'][DB]
    assert tdp == 'Bích Động' and la_nfc(tdp)


# ================================================================================================ NEW-7 … NEW-10 trang Bản đồ
def _gd1_xlsx(cfg, ma_dot='dot1'):
    """Kết quả Bước 1 giả: 81_1 có chủ, 81_2 NN chưa chủ (chép từ tests/test_nfc.py)."""
    td = cfg.thu_muc_dot(ma_dot)
    td['PHAN_LOAI'].mkdir(parents=True)
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
    with pd.ExcelWriter(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot, [1, '81_1', None, 'Anh A', 81, 1, 'A', '', 100.0, 'ODT', '']]).to_excel(
            w, sheet_name='Đất ở - Có chủ', index=False, header=False)
        pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', '']]).to_excel(
            w, sheet_name='NN - Chưa có chủ', index=False, header=False)
    return td


def test_the_thua_nhat_ky_quy_chu_nfd(dia_ban_tam, may):
    """Thay test_map_card_cap_nhat_nfd_khong_vo_khong_tu_luu: nhật ký quy chủ sửa tay có giá trị và tên cột gõ dấu rời (NFD) → thẻ
    thửa hiện đúng (NFC), không báo nhật ký hỏng; mở thẻ không ghi file."""
    import quy_chu
    cfg = dia_ban_tam
    BD.tao_bo('Sau quy hoạch')
    _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0), _thua(2, 10)])
    _gd1_xlsx(cfg)
    p = cfg.BAN_DO_NHAT_KY
    quy_chu.ghi_nhat_ky(p, [{'Mã tờ-thửa': m, 'Cột': 'Tên chủ', 'Mới': v} for m, v in (('81_1', 'Phạm Văn Sắc'), ('81_2', 'B'))])
    wb = openpyxl.load_workbook(p)
    ws = wb[quy_chu.SHEET]
    ws.cell(2, 9, nfd('Phạm Văn Sắc'))
    ws.cell(3, 7, nfd('Tên chủ'))
    wb.save(p)
    truoc = p.read_bytes()
    r = may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_1'})
    assert r.status_code == 200, r.json()
    assert r.json()['o']['chu'] == 'Phạm Văn Sắc' and la_nfc(r.json()['o']['chu'])
    r = may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_2'})
    assert r.status_code == 200 and r.json()['o']['chu'] == 'B'
    assert p.read_bytes() == truoc                                                       # mở thẻ không tự lưu


def test_tong_quan_chi_to_cua_dia_ban_dang_chon(dia_ban_tam, may):
    """Thay test_map_page_chi_thay_to_cua_dia_ban_dang_chon: trang Bản đồ chỉ liệt kê tờ của địa bàn đang chọn; đổi địa bàn là danh
    sách tờ đổi theo, không lẫn tờ của địa bàn khác."""
    cfg = dia_ban_tam
    root, mau = cfg.DATA_ROOT, cfg.MAU_ROOT

    def to_cua(dia_ban, so):
        cfg.dat_dia_ban(dia_ban, root=root, root_mau=mau)
        BD.tao_bo('Sau quy hoạch')
        _ghi_to(cfg, 'sau_quy_hoach', so, [_thua(1, 0)])

    cfg.tao_dia_ban('u', 'q', root=root)
    to_cua('u/q', 82)
    to_cua(DB, 81)                                                              # kết thúc ở t/p — địa bàn của máy chủ
    assert [t['to'] for t in may.get('/api/ban-do/tong-quan').json()['to']] == ['81']
    r = may.put('/api/dia-ban/dang-chon', json={'dia_ban': 'u/q'})
    assert r.status_code == 200 and r.json()['dia_ban'] == 'u/q'
    assert [t['to'] for t in may.get('/api/ban-do/tong-quan').json()['to']] == ['82']
    assert cfg.thu_muc_bo_ban_do('sau_quy_hoach')['DGN'] == root / 'data' / 'u' / 'q' / 'dau_vao' / 'ban_do' / 'sau_quy_hoach'


def test_the_thua_dien_san_chu_buoc_1(hai_bo, may):
    """Thay test_map_card_prefills_owner_from_step1: Bước 1 đã có chủ → ô Chủ sử dụng xác minh điền sẵn tên; chưa có chủ → ô trống;
    mở thẻ không ghi nhật ký."""
    the = may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_1'}).json()
    assert the['chu_b1'] == 'Chủ Giả Một' and the['o']['chu'] == 'Chủ Giả Một' and the['trang_thai'] == 'Có chủ'
    assert may.get('/api/ban-do/thua', params={'so_to': '81', 'ma': '81_2'}).json()['o']['chu'] == ''
    assert not hai_bo.BAN_DO_NHAT_KY.exists()


@pytest.mark.ngoai_goi
def test_ket_qua_doc_nhieu_to_sap_theo_so_to_va_ten_bo_da_doc(hai_bo, may, dv, kich_ban):
    """Thay test_ban_do_tai_len_xong_o_trong_va_ket_qua_sap_theo_to (phần máy chủ): kết quả lần đọc ghi tên bộ ĐÃ ĐỌC (không phải bộ
    chính đang xem); chi tiết tờ tăng dần theo số tờ dù log theo thứ tự đọc xong 11, 4, 15."""
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    dong = ['GIAI ĐOẠN 1/2: đọc 3 file DGN', 'GIAI ĐOẠN 2/2: dựng thửa 3 tờ',
            *[f'  [{i}/3] tờ {t} (DC{t}.dgn): level "Level 10", {t} thửa, {t} có số thửa, trùng số không, 1 cảnh báo'
              + (', tờ ghi 14 thửa (thiếu 1 số, 2 số mới, 0 không số, 0 trùng)' if t == 15 else '')
              for i, t in enumerate((11, 4, 15), 1)],
            'XONG: 3/3 tờ ghi vào x']
    ma = ''.join(f'print({json.dumps(x, ensure_ascii=False)})\n' for x in dong)
    dv.viec.chay(LOAI_DOC, NHAN_DOC, kich_ban('doc.py', ma), [], dia_ban=DB,
                 du_lieu={'bo': 'truoc_quy_hoach', 'file': None, 'to_du_kien': [], 'kho': False})
    for _ in range(100):
        if not dv.viec.dang_chay():
            break
        time.sleep(0.1)
    d = may.get('/api/quan-tri-ban-do/doc').json()
    assert d['tinh_trang'] == 'xong' and d['cau'].startswith('Bộ "Trước quy hoạch" — Đọc xong'), d.get('cau')
    assert [c['to'] for c in d['chi_tiet']] == [4, 11, 15]
    # 14/11/2026: cột tách độ lệch so với "Tổng số thửa" ghi trên tờ (Thiếu số / Số mới / Không số / Trùng số)
    assert {k: d['chi_tiet'][2][k] for k in ('to_ghi', 'thieu', 'so_moi', 'khong_so', 'trung')} ==         {'to_ghi': 14, 'thieu': 1, 'so_moi': 2, 'khong_so': 0, 'trung': 0}
    assert d['chi_tiet'][0]['thieu'] is None
