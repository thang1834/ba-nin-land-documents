"""Rà soát C2a — thanh bên chế độ kho (ui/core/kho_ui.py ve_thanh_ben, ui/app.py _chon_dia_ban) không traceback, báo đúng nguyên nhân:
bản ghi dung lượng kho lạ dạng (T7-102), Gmail không được chia sẻ địa bàn đang làm (T7-104), Đẩy tiếp bị runner từ chối (T7-103),
Giải phóng khóa lúc mất mạng (T2-103, T2-304), lỗi kho khi liệt kê địa bàn (T2-301, T2-104), đăng nhập không xong vì lỗi ngoài KhoLoi
(T2-105, T2-311). Chép từ bộ test tái lập của đợt rà soát (test_rs_t7a_kho_ui.py, test_rs_t2a_chay_buoc_thanh_ben.py,
test_rs_t2_thong_bao.py), giữ ID trong tên hàm; `test_control_*` / `test_t2_an_toan_*` là rào chắn có sẵn (xanh trước và sau khi sửa).
Chỉ Drive / Sheets giả (fixture kg của test_giao_dien_kho), không gọi Google."""

import json
import sys
from types import SimpleNamespace

import pytest

import config
import kho
from conftest import load_script
from kho import dung_luong, khoa, xac_thuc
from kho.loi import KhoMatKetNoi
from test_giao_dien_kho import DB, KHO, ROOT, THANH_BEN, kg  # noqa: F401 — kg là fixture dùng lại
from test_rs_c1a_ket_noi_kho import CHI, dang_nhap  # noqa: F401 — fixture mô phỏng đăng nhập / đổi Gmail (file token có mtime)
from test_so_theo_doi_kho import T, nguon

sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui, tien_trinh  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
APP = str(ROOT / 'ui' / 'app.py')
SO_PAGE = 'views/4_so_theo_doi.py'


def _xoa_cache():
    import streamlit as st
    st.cache_resource.clear()
    st.cache_data.clear()


def _loi(at):
    return [e.value for e in at.exception]


# ---------------------------------------------------------------- T7-102: bản ghi dung lượng kho lạ làm vỡ thanh bên mọi máy
BAN_GHI = {'email': KHO, 'gioi_han': 100, 'da_dung': 50, 'trong_drive': 40, 'thung_rac': 0, 'luc': '2026-10-29T01:00:00Z'}


@pytest.mark.parametrize('ten,noi_dung,hong', [
    ('them_truong', json.dumps({**BAN_GHI, 'con_trong': 50}).encode(), False),          # máy quản trị chạy mã mới hơn: bỏ trường lạ
    ('json_hong', b'{"email": "kho.gtdd@gmail.com", "gioi_han": 10', True),             # sửa tay trên Drive / file cụt
    ('luc_khac_dang', json.dumps({**BAN_GHI, 'luc': '2026-10-29 08:00:00'}).encode(), True),  # giờ không đúng dạng ...Z
    ('kieu_sai', json.dumps({**BAN_GHI, 'gioi_han': '100'}).encode(), True),            # số thành chuỗi khi sửa tay (RV-1)
])
def test_t7_102_dung_luong_json_la_lam_vo_ca_app(kg, ten, noi_dung, hong):
    """_he_thong/dung_luong.json (việc nền máy quản trị ghi, mọi thành viên có quyền sửa _he_thong) không đọc được theo dạng mong
    đợi → kho_ui.tom_tat chỉ bắt KhoLoi → TypeError / JSONDecodeError / ValueError nổi lên ve_thanh_ben, vẽ trong app.py trước
    nav.run() → mọi trang của mọi máy thành viên chỉ còn traceback. ĐÚNG: thanh bên vẽ tiếp, nói bản ghi không đọc được. Sau review
    (RV-1): dung_luong.doc_ban_ghi_kho bỏ trường lạ nên bản ghi thêm trường vẫn đọc được — không cảnh báo."""
    kg.kk.ghi_bytes(dung_luong.BAN_GHI_KHO, noi_dung)
    kho_ui.lam_moi()
    _xoa_cache()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, f'[{ten}] {_loi(at)}'
    assert any('dung lượng kho' in w.value and 'không đọc được' in w.value for w in at.sidebar.warning) == hong, \
        [w.value for w in at.sidebar.warning]


@pytest.mark.ngoai_goi
def test_control_t7_102_quan_tri_tom_tat_chiu_ban_ghi_la(kg, monkeypatch):
    """Đối chứng: trang Quản trị kho đọc cùng file đã bắt (KhoLoi, ValueError, TypeError) → ban_ghi None, không vỡ. (Sau review RV-1
    bản ghi thêm trường đọc được nên đối chứng dùng JSON cụt.)"""
    monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk)
    kg.kk.ghi_bytes(dung_luong.BAN_GHI_KHO, b'{"email": "kho.gtdd@gmail.com", "gioi_han": 10')
    kho_ui.lam_moi()
    tt = kho_ui.quan_tri_tom_tat()
    assert tt['ban_ghi'] is None and tt['email'] == KHO


# ---------------------------------------------------------------- T7-103: lỗi của nút Đẩy tiếp bị st.rerun() xóa ngay
THANH_BEN_DAY_TIEP = f'''
import sys
sys.path.insert(0, r"{ROOT / 'ui'}")
from core import kho_ui


class _RunnerVuaBan:
    """Lúc vẽ thanh bên runner rảnh; tới lúc bấm thì tab khác vừa chạy việc (start ném như JobRunner.start)."""
    def is_running(self):
        return False

    def start(self, label, script, args, extra_env=None):
        raise RuntimeError('Đang chạy: Bước 4 (OCR). Dừng việc đó hoặc chờ xong.')


kho_ui.ve_thanh_ben(_RunnerVuaBan())
'''


def test_t7_103_day_tiep_loi_runner_bi_rerun_xoa_thong_bao(kg):
    from kho import ke_hoach, vung_tam
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    vt.ghi_trang_thai(pha='day', dia_ban=DB)
    kho_ui.lam_moi()
    at = AppTest.from_string(THANH_BEN_DAY_TIEP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert any('chưa đẩy xong' in w.value for w in at.warning)
    at.button(key='kho_tiep_tuc').click().run()
    assert not at.exception, at.exception
    assert any('Đang chạy' in e.value for e in at.error), \
        f'Bấm ⬆ Đẩy tiếp lên kho, runner từ chối nhưng không thấy câu lỗi nào (error={[e.value for e in at.error]})'


# ---------------------------------------------------------------- T7-104: Gmail không được chia sẻ địa bàn đang làm
def test_t7_104_gmail_khong_duoc_chia_se_dia_ban_dang_lam_trang_so_bao_chua_co_so(kg, dang_nhap, monkeypatch):
    """Đổi sang Gmail chưa được chia sẻ địa bàn đang làm (hoặc quản trị vừa thu quyền): ô Địa bàn vẫn giữ t/p (app.py: hien not in
    ds → ds = [hien] + ds), thanh bên không nói gì; trang Sổ theo dõi báo 'Chưa có sổ theo dõi trên kho. Chạy Bước 2' dù sổ có.
    ĐÚNG: thanh bên báo Gmail chưa được chia sẻ địa bàn này, trang dừng ở lời nhắc đó (không nói sai nguyên nhân)."""
    _xoa_cache()
    try:
        T.chay_tren_kho(nguon(('1_1',), ('1_2',)))                                  # An tạo sổ trên t/p
        dang_nhap['dang_nhap_moi'](CHI)
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert at.sidebar.selectbox(key='dia_ban_chon').value == DB
        at.switch_page(SO_PAGE).run()
        assert not at.exception, at.exception
        bao = [w.value for w in at.sidebar.warning] + [e.value for e in at.sidebar.error]
        sai = [w.value for w in at.main.warning if 'Chưa có sổ theo dõi trên kho' in w.value]
        assert any('chia sẻ' in x for x in bao) and not sai, f'thanh bên: {bao}; trang: {sai}'
        assert any('chưa được chia sẻ địa bàn' in w.value for w in at.main.warning), [w.value for w in at.main.warning]
    finally:
        _xoa_cache()


# ---------------------------------------------------------------- T2-103 / T2-304: Giải phóng khóa lúc Drive lỗi
def test_t2_103_giai_phong_khoa_loi_kho_khong_vo_thanh_ben(kg, monkeypatch):
    """T2-103: bấm 'Giải phóng khóa của máy này' đúng lúc Drive không phản hồi (KhoMatKetNoi từ drive_rest sau 8 lần thử).
    ĐÚNG: thanh bên hiện st.error nêu lỗi kho và vẽ tiếp; KHÔNG traceback — khối thanh bên vẽ trước nav.run() nên traceback ở đây làm
    hỏng mọi trang."""
    assert khoa.gianh_khoa(kg.k, f'{DB}:theo_doi', cho=0) is not None
    kho_ui.lam_moi()

    def mat_mang(*a, **kw):
        raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ReadTimeout)')
    monkeypatch.setattr(kg.k.dr, 'vao_thung_rac', mat_mang)
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    next(b for b in at.button if b.label == 'Giải phóng khóa của máy này').click().run()
    assert not at.exception, _loi(at)
    assert any('Drive không phản hồi' in e.value for e in at.error), [e.value for e in at.error]


def _tom_tat_gia(khoa=()):
    """Số liệu thanh bên giả (kho_ui.tom_tat): Gmail đã đăng nhập, không có số liệu kho, khóa máy này đang giữ = khoa."""
    return {'email': 'an@gmail.com', 'ca_nhan': SimpleNamespace(gioi_han=0, da_dung=0, ty_le=0.0), 'kho': None, 'kho_hong': '',
            'kho_cu': False, 'cho_chuyen': 0, 'khoa': list(khoa), 'vung_tam': []}


def test_t2_304_giai_phong_khoa_mat_ket_noi_vo_thanh_ben(monkeypatch):
    """T2-304: nút 'Giải phóng khóa của máy này' gọi khoa.giai_phong_cua_may không bắt KhoLoi → mất mạng / hết hạn đăng nhập lúc bấm =
    traceback đỏ ở thanh bên. ĐÚNG: st.error tiếng Việt với câu của KhoLoi, không có ngoại lệ chưa bắt."""
    cau_loi = 'Drive không phản hồi sau 8 lần thử (mất mạng)'

    def _giai_phong(k, ten=None):
        raise KhoMatKetNoi(cau_loi)

    class _Kho:                                        # kho_ui.ve_thanh_ben chỉ còn gọi ds_dia_ban() → liet_ke_dia_ban
        def liet_ke_dia_ban(self):
            return []

    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: (_Kho(), None))
    monkeypatch.setattr(kho_ui, 'tom_tat', lambda: _tom_tat_gia([SimpleNamespace(ten='t/p:bao_cao_ngay', het_han='2026-10-29T10:00:00Z')]))
    monkeypatch.setattr(khoa, 'giai_phong_cua_may', _giai_phong)
    kho_ui.lam_moi()
    try:
        at = AppTest.from_string(THANH_BEN, default_timeout=60).run()
        assert not at.exception, _loi(at)
        at.button(key='kho_giai_phong').click().run()
        assert not at.exception, _loi(at)
        assert any(cau_loi in e.value for e in at.error), [e.value for e in at.error]
    finally:
        kho_ui.lam_moi()


# ---------------------------------------------------------------- T2-301 / T2-104: lỗi kho khi liệt kê địa bàn bị nuốt
def test_t2_301_thanh_ben_bao_chua_duoc_chia_se_khi_kho_mat_ket_noi(dia_ban_tam, monkeypatch):
    """T2-301: kho_ui.ds_dia_ban bọc @_an_toan(list) nuốt KhoLoi khi liệt kê địa bàn → app.py vẽ 'Chưa có địa bàn nào được chia sẻ cho
    Gmail này trên kho' dù nguyên nhân thật là mất kết nối / hết hạn đăng nhập. ĐÚNG: thanh bên nêu đúng lỗi kho (câu của KhoLoi), không
    khẳng định 'chưa được chia sẻ'."""
    cau_loi = 'Drive không phản hồi sau 8 lần thử (mất mạng)'

    class _Kho:
        def liet_ke_dia_ban(self):
            raise KhoMatKetNoi(cau_loi)

    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(dia_ban_tam, 'DIA_BAN', None)                       # máy chưa chọn địa bàn → nhánh 'Chưa có địa bàn nào…'
    monkeypatch.setattr(kho_ui, 'ket_noi', lambda: (_Kho(), None))
    monkeypatch.setattr(kho_ui, 'tom_tat', _tom_tat_gia)
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)
    kho_ui.lam_moi()
    try:
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert not at.exception, _loi(at)
        loi = [e.value for e in at.sidebar.error]
        assert loi, 'thanh bên phải báo lỗi kho khi không liệt kê được địa bàn'
        assert any(cau_loi in v for v in loi) and not any('chưa được chia sẻ' in v.casefold() for v in loi), loi
    finally:
        kho_ui.lam_moi()


def test_t2_104_loi_liet_ke_dia_ban_khong_thanh_cau_chua_duoc_chia_se(kg, monkeypatch):
    """T2-104: máy mới (cau_hinh.json chưa có địa bàn), đăng nhập xong, riêng truy vấn liệt kê địa bàn lỗi mạng (KhoMatKetNoi) trong
    khi about / dung lượng vẫn trả lời (tom_tat xong). ĐÚNG: thanh bên báo đúng lỗi kho (câu KhoMatKetNoi — kho_ui.loi_gan_nhat()),
    không khẳng định 'Chưa có địa bàn nào được chia sẻ cho Gmail này trên kho'."""
    monkeypatch.setattr(config, 'DIA_BAN', '')

    def mat_mang():
        raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ConnectionError)')
    monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', mat_mang)
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    loi = [e.value for e in at.error]
    assert any('Drive không phản hồi' in x for x in loi), loi
    assert not any(x.startswith('Chưa có địa bàn nào được chia sẻ') for x in loi), loi


def test_t2_104_da_co_dia_ban_loi_liet_ke_thi_bao_khong_chan_trang(kg, monkeypatch):
    """T2-301 (vế đã có địa bàn): liệt kê địa bàn lỗi mạng khi cau_hinh.json đã có t/p → thanh bên báo lỗi kho (không im lặng), nhưng
    không coi là 'chưa được chia sẻ' và không chặn trang (lỗi thoáng qua, trang tự báo lỗi kho riêng nếu đọc không được)."""
    def mat_mang():
        raise KhoMatKetNoi('Drive không phản hồi sau 8 lần thử (ConnectionError)')
    monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', mat_mang)
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    bao = [w.value for w in at.sidebar.warning] + [e.value for e in at.sidebar.error]
    assert any('Drive không phản hồi' in x for x in bao) and not any('chưa được chia sẻ' in x for x in bao), bao
    assert not any('chưa được chia sẻ' in w.value for w in at.main.warning)


def test_t2_an_toan_kho_chua_duoc_chia_se_dia_ban_nao(kg, monkeypatch):
    """Control T2 (chế độ kho; app.py _chon_dia_ban): kho trả danh sách rỗng THẬT → câu 'Chưa có địa bàn nào được chia sẻ…' đúng, thân
    trang nhắc chọn / tạo, nút Thêm địa bàn mở hộp — không traceback. (Đối chứng với T2-104: lỗi mạng cũng ra câu này.)"""
    monkeypatch.setattr(config, 'DIA_BAN', '')
    monkeypatch.setattr(kg.k, 'liet_ke_dia_ban', lambda: [])
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, _loi(at)
    assert any(e.value.startswith('Chưa có địa bàn nào được chia sẻ') for e in at.error)
    assert any('Chọn địa bàn ở thanh bên' in i.value for i in at.info)
    at.button(key='dia_ban_them').click().run()
    assert not at.exception, _loi(at)
    assert any(t.key == 'dia_ban_tinh' for t in at.text_input)


# ---------------------------------------------------------------- T2-105 / T2-311: đăng nhập không xong vì lỗi ngoài KhoLoi
class _TienTrinhGia:
    """Popen giả của kho_dang_nhap.py đã kết thúc vì lỗi Python ngoài KhoLoi (lỗi lúc import — main() chưa kịp bắt)."""
    returncode = 1

    def poll(self):
        return 1

    def communicate(self):
        return ('Traceback (most recent call last):\n  File "scripts/kho_dang_nhap.py", line 5, in <module>\n'
                '    from google_auth_oauthlib.flow import InstalledAppFlow\n'
                "ModuleNotFoundError: No module named 'google_auth_oauthlib'\n", None)


@pytest.fixture
def dang_nhap_may_chu():
    """Tiến trình kho_dang_nhap.py giữ ở mức tiến trình máy chủ (kho_ui._dang_nhap['p'], C6 T5-105 — không còn trong session_state):
    mỗi test bắt đầu và kết thúc không có lượt đăng nhập nào."""
    kho_ui._dang_nhap.clear()
    yield kho_ui._dang_nhap
    kho_ui._dang_nhap.clear()


def test_t2_105_dang_nhap_khong_xong_khong_in_dong_traceback(kg, dang_nhap_may_chu):
    """T2-105: kho_dang_nhap.py chết vì lỗi Python không phải KhoLoi (thiếu thư viện, lỗi mã) → thanh bên in 'Đăng nhập không xong:
    <dòng cuối traceback>'. ĐÚNG: câu tiếng Việt cho người vận hành, traceback gập trong expander 'Chi tiết', không phải
    'ModuleNotFoundError: …' trần (mẫu dòng lỗi Python: tien_trinh.RE_LOI_PY)."""
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    dang_nhap_may_chu['p'] = _TienTrinhGia()
    at.run()
    assert not at.exception, _loi(at)
    loi = [e.value for e in at.error if e.value.startswith('Đăng nhập không xong')]
    assert loi, [e.value for e in at.error]
    assert not any(tien_trinh.RE_LOI_PY.search(x.split(': ', 1)[1]) for x in loi), loi
    assert any(e.label == 'Chi tiết' for e in at.expander)


def test_t2_105_dong_x_cua_kho_dang_nhap_hien_nguyen_van(kg, dang_nhap_may_chu):
    """Đối chứng T2-105: tiến trình in '✗ <câu tiếng Việt>' (lỗi KhoLoi hay lỗi đã bắt) → thanh bên hiện đúng câu đó, không kèm Chi tiết."""
    class _Tt(_TienTrinhGia):
        def communicate(self):
            return ('Mở trang này để đăng nhập Google: …\n✗ Bạn đã bấm Hủy trên trang Google — bấm Đăng nhập Google lại\n', None)
    at = AppTest.from_string(THANH_BEN, default_timeout=60)
    dang_nhap_may_chu['p'] = _Tt()
    at.run()
    assert not at.exception, _loi(at)
    assert [e.value for e in at.error if e.value.startswith('Đăng nhập không xong')] == \
        ['Đăng nhập không xong: Bạn đã bấm Hủy trên trang Google — bấm Đăng nhập Google lại']
    assert not any(e.label == 'Chi tiết' for e in at.expander)


class AccessDeniedError(Exception):
    """Cùng tên lớp oauthlib ném khi người dùng bấm Hủy / không cho phép trên trang đồng ý của Google (error=access_denied)."""


@pytest.mark.parametrize('loi,cau', [
    (AccessDeniedError('(access_denied) '), 'bấm Hủy'),
    (Warning('Scope has changed from "a b" to "a".'), 'tích đủ quyền'),
    (ConnectionError("HTTPSConnectionPool(host='oauth2.googleapis.com', port=443): Max retries exceeded"), 'kiểm mạng'),
])
def test_t2_311_kho_dang_nhap_loi_ngoai_kholoi_in_dong_x(monkeypatch, capsys, loi, cau):
    """T2-311: kho_dang_nhap.main chỉ bắt KhoLoi → bấm Hủy trên trang Google (oauthlib AccessDeniedError), bỏ tích quyền (Warning
    'Scope has changed'), mất mạng lúc đổi mã (ConnectionError) ra traceback, thanh bên in dòng cuối tiếng Anh. ĐÚNG: một dòng
    '✗ <câu tiếng Việt kèm cách xử lý>', mã thoát 1."""
    dn = load_script('kho_dang_nhap.py')

    def hong(vai):
        raise loi
    monkeypatch.setattr(dn, 'dang_nhap', hong)
    assert dn.main([]) == 1
    ra = capsys.readouterr().out.strip().splitlines()
    assert len(ra) == 1 and ra[0].startswith('✗ ') and cau in ra[0], ra
    assert not tien_trinh.RE_LOI_PY.match(ra[0][2:]), ra
