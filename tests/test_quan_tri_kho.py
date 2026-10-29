"""Trang Quản trị kho (chế độ kho, chỉ máy quản trị) trên Drive + Sheets giả và các hàm thuần đi kèm: lượt cuối trong log việc nền, trạng thái
lịch Task Scheduler từ CSV của schtasks, nguồn chế độ kho, mọi khóa trên kho kể cả hết hạn; kho_ui thêm / bỏ người, dọn khóa; AppTest: máy
thành viên chỉ thấy lời nhắc, máy quản trị xem địa bàn + quyền, thêm người (kèm nhắc Test users), bỏ quyền cả thư mục chung, yêu cầu địa
bàn mới của thành viên (Tạo và chia sẻ / Từ chối), file chờ về kho theo người, Chạy ngay / cài lịch / lịch báo cáo ngày qua JobRunner,
dọn khóa hết hạn, chế độ kho của máy."""

import json
import sys
from pathlib import Path

import pytest

import config
import kho
from kho import chia_se, khoa, xac_thuc
from kho.loi import KhoChuaDangNhap
from test_giao_dien_kho import AN, BINH, DB, KHO, _RunnerGia, kg  # noqa: F401 — fixture kg (Drive giả, An đăng nhập)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui, quan_tri_kho as QT  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
TRANG = str(ROOT / 'ui' / 'views' / '8_quan_tri_kho.py')
DOC_LICH = QT.doc_lich                      # bản gốc: _mo_trang thay QT.doc_lich bằng hàm giả
CUONG = 'cuong@gmail.com'
DONG_CSV = (r'"THANGDZ","\GTDD kho nhan so huu","10/28/2026 8:30:00 AM","Ready","Interactive only","10/28/2026 8:23:03 AM","0","THANGDZ\ducth",'
            r'""C:\Py\pythonw.exe" -X utf8 "C:\GTDD\scripts\kho_nhan_so_huu.py" --lich","N/A","N/A","Enabled","Disabled",'
            r'"Stop On Battery Mode, No Start On Batteries","ducth","Disabled","72:00:00","Scheduling data is not available in this format.",'
            r'"One Time Only, Minute ","4:40:00 PM","10/26/2026","N/A","N/A","N/A","0 Hour(s), 10 Minute(s)","None","Disabled","Disabled"')


class _KetQua:
    def __init__(self, returncode=0, stdout='', stderr=''):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


# ---------------------------------------------------------------- hàm thuần
def test_lan_chay_cuoi_log_viec_nen(tmp_path):
    assert QT.lan_chay_cuoi(tmp_path / 'khong_co') is None and QT.lan_chay_cuoi(tmp_path) is None
    (tmp_path / '2026-10-27.log').write_text('--- 2026-10-27 08:00:00\n✓ Đã nhận sở hữu 2 file\n', encoding='utf-8')
    (tmp_path / '2026-10-28.log').write_text('--- 2026-10-28 08:00:00\n✓ Đã nhận sở hữu 0 file\n✗ abc: lỗi\n'
                                             '--- 2026-10-28 08:10:00\n✓ Đã nhận sở hữu 1 file\n✓ Dung lượng kho: 1 GB\n', encoding='utf-8')
    lc = QT.lan_chay_cuoi(tmp_path)
    assert (lc['luc'], lc['loi'], lc['tep'].name) == ('2026-10-28 08:10:00', False, '2026-10-28.log')
    assert lc['dong'] == ['✓ Đã nhận sở hữu 1 file', '✓ Dung lượng kho: 1 GB']
    (tmp_path / '2026-10-29.log').write_text('--- 2026-10-29 08:00:00\nTraceback (most recent call last):\n  x\n', encoding='utf-8')
    assert QT.lan_chay_cuoi(tmp_path)['loi'] is True
    (tmp_path / '2026-10-30.log').write_text('không có dòng mốc\n', encoding='utf-8')
    assert QT.lan_chay_cuoi(tmp_path) == {'luc': '', 'dong': ['không có dòng mốc'], 'loi': False, 'tep': tmp_path / '2026-10-30.log'}


def test_doc_lich_tu_csv_schtasks_va_mo_ta():
    """Tách cột theo thứ tự cố định của `schtasks /Query /FO CSV /V /NH` (cột lệnh có nháy kép lồng); lịch không có → None; mô tả một dòng."""
    goi = []
    lich = QT.doc_lich('GTDD kho nhan so huu', chay=lambda lenh, **kw: goi.append(lenh) or _KetQua(0, DONG_CSV + '\n'))
    assert goi[0] == ['schtasks', '/Query', '/TN', 'GTDD kho nhan so huu', '/FO', 'CSV', '/V', '/NH']
    assert lich['tiep'] == '10/28/2026 8:30:00 AM' and lich['trang_thai'] == 'Ready' and lich['lan_cuoi'] == '10/28/2026 8:23:03 AM'
    assert (lich['ket_qua'], lich['ket_qua_nghia'], lich['bat'], lich['moi']) == ('0', 'thành công', 'Enabled', '0 Hour(s), 10 Minute(s)')
    assert lich['lenh'].endswith('kho_nhan_so_huu.py" --lich') and lich['kieu'] == 'One Time Only, Minute'
    mo_ta = QT.mo_ta_lich('GTDD kho nhan so huu', lich, 'mỗi 10 phút')
    assert mo_ta.startswith('● **Đã cài lịch**') and '0 Hour(s), 10 Minute(s)' in mo_ta and 'thành công' in mo_ta
    assert QT.doc_lich('x', chay=lambda lenh, **kw: _KetQua(1, '', 'ERROR: The system cannot find the file specified.')) is None
    assert QT.doc_lich('x', chay=lambda lenh, **kw: _KetQua(0, '')) is None
    assert QT.mo_ta_lich('x', None, 'mỗi 2 giờ') == '○ **Chưa cài lịch** "x" trên máy này (cài thì chạy mỗi 2 giờ).'

    def khong_co(lenh, **kw):
        raise OSError('không có schtasks')
    assert QT.doc_lich('x', chay=khong_co) is None
    la = QT.doc_lich('x', chay=lambda lenh, **kw: _KetQua(0, '"a","b"\n'))
    assert la == {'ten': 'x', 'tho': '"a","b"'} and 'không đọc được chi tiết' in QT.mo_ta_lich('x', la, '')
    csv_loi = DONG_CSV.replace('"0","THANGDZ', '"-2147020576","THANGDZ')                              # mã lạ: ghi nguyên mã
    assert QT.doc_lich('y', chay=lambda lenh, **kw: _KetQua(0, csv_loi))['ket_qua_nghia'] == 'mã -2147020576'


def test_gom_cho_chuyen_theo_nguoi():
    ds = [{'chu': AN, 'quyen_id': 'q1'}, {'chu': AN, 'quyen_id': None}, {'chu': BINH, 'quyen_id': 'q2'}, {'chu': AN, 'quyen_id': 'q3'}]
    assert QT.gom_cho_chuyen(ds) == [{'chu': AN, 'so': 3, 'da_de_nghi': 2, 'chua_de_nghi': 1},
                                     {'chu': BINH, 'so': 1, 'da_de_nghi': 1, 'chua_de_nghi': 0}]
    assert QT.gom_cho_chuyen([]) == []


def test_nguon_che_do(dia_ban_tam, monkeypatch):
    """Chế độ kho đặt ở đâu: biến KHO_BACKEND > cau_hinh.json["kho"] > mặc định local."""
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    assert (kho.che_do(), kho.nguon_che_do()) == ('drive', 'bien')
    monkeypatch.delenv(config.KHO_BACKEND_ENV)
    assert (kho.che_do(), kho.nguon_che_do()) == ('local', 'mac_dinh')
    f = Path(config.CAU_HINH_FILE)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('{"kho": "drive"}', encoding='utf-8')
    assert (kho.che_do(), kho.nguon_che_do()) == ('drive', 'cau_hinh')
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'local')
    assert (kho.che_do(), kho.nguon_che_do()) == ('local', 'bien')


# ---------------------------------------------------------------- kho giả: khóa toàn kho, thêm / bỏ người, dọn khóa
def _quan_tri(kg, monkeypatch):
    """Máy An thành máy quản trị: token kho giả (fixture kg đã cho co_token True), mo_kho('kho') → Kho của tài khoản kho; có templates / chuan."""
    monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk if vai == 'kho' else kg.k)
    for p in ('templates', 'chuan'):
        kg.kk.dam_bao_diem_vao(p)
    kho_ui.lam_moi()


def test_liet_ke_khoa_ca_het_han_va_don(kg, monkeypatch):
    _quan_tri(kg, monkeypatch)
    assert khoa.liet_ke_khoa(kg.kk) == []
    assert khoa.gianh_khoa(kg.k, f'{DB}:cua_an', cho=0) and khoa.gianh_khoa(kg.kk, f'{DB}:cua_kho', cho=0)
    kg.mc.tien_gio(khoa.TTL + 1)
    assert khoa.gianh_khoa(kg.k, f'{DB}:moi', cho=0)
    ds = khoa.liet_ke_khoa(kg.kk)
    assert [(k.ten, k.email, con) for k, con in ds] == [(f'{DB}:cua_an', AN, False), (f'{DB}:cua_kho', KHO, False), (f'{DB}:moi', AN, True)]
    assert [k.ten for k in khoa.xem_khoa_tien_to(kg.kk, f'{DB}:')] == [f'{DB}:moi']               # chỉ khóa còn hạn
    assert all(k.may for k, _ in ds) and all(k.het_han.endswith('Z') for k, _ in ds)
    assert kho_ui.don_khoa_het_han() == 2                      # khóa hết hạn của kho (tài khoản kho) và của An (Gmail đang đăng nhập)
    assert [(k.ten, con) for k, con in khoa.liet_ke_khoa(kg.kk)] == [(f'{DB}:moi', True)]


def test_kho_ui_them_va_bo_nguoi(kg, monkeypatch):
    _quan_tri(kg, monkeypatch)
    assert kho_ui.ket_noi_quan_tri() is kg.kk
    with pytest.raises(ValueError):
        kho_ui.them_nguoi(DB, 'khong-phai-gmail')
    assert kho_ui.them_nguoi(DB, CUONG) == [(DB, 'writer'), ('_he_thong', 'writer'), ('templates', 'reader'), ('chuan', 'reader')]
    assert {q['email']: q['vai'] for q in kho_ui.quan_tri_quyen(DB)}[CUONG] == 'writer'
    assert {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'chuan')}[CUONG] == 'reader'
    assert kho_ui.thu_quyen(DB, CUONG) == [(DB, True)]                                              # chỉ địa bàn: còn thư mục chung
    assert CUONG in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, '_he_thong')}
    assert kho_ui.thu_quyen(DB, CUONG, ca_chung=True) == [(DB, False), ('_he_thong', True), ('templates', True), ('chuan', True)]
    assert CUONG not in {q['email'] for q in kho_ui.quan_tri_quyen(DB)} | {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, '_he_thong')}
    kg.kk.vao_thung_rac('chuan')
    kho_ui.lam_moi()
    assert kho_ui.thu_quyen(DB, BINH, ca_chung=True)[-1] == ('chuan', False)                        # thư mục chung không còn: False
    tt = kho_ui.quan_tri_tom_tat()
    assert tt['email'] == KHO and [t.duong_dan for t in tt['dia_ban']] == [DB] and tt['ban_ghi'] is None and tt['siet_khoa_den'] is None


def test_ket_noi_quan_tri_may_thanh_vien_khong_mo_duoc(kg, monkeypatch):
    def khong(vai='nguoi', viec=None):
        raise KhoChuaDangNhap('Máy này chưa đăng nhập tài khoản kho')
    monkeypatch.setattr(kho, 'mo_kho', khong)
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'nguoi')
    assert not kho_ui.la_quan_tri()
    with pytest.raises(KhoChuaDangNhap):
        kho_ui.ket_noi_quan_tri()


# ---------------------------------------------------------------- trang
def _mo_trang(monkeypatch, lich=None):
    """AppTest trang Quản trị kho với JobRunner giả và schtasks giả (lich: {tên lịch: dict} đã cài)."""
    from core import runner as R
    r = _RunnerGia()
    r.chay = False
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    monkeypatch.setattr(QT, 'doc_lich', lambda ten, chay=None: (lich or {}).get(ten))
    at = AppTest.from_file(TRANG, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at, r


def test_trang_quan_tri_may_thanh_vien_chi_nhac(kg, monkeypatch):
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': vai == 'nguoi')
    at, _ = _mo_trang(monkeypatch)
    assert any('chỉ dùng được ở **máy quản trị**' in i.value for i in at.info) and not at.tabs and not at.dataframe


def test_trang_quan_tri_che_do_may_chi_nhac(dia_ban_tam, monkeypatch):
    """Chế độ máy (KHO_BACKEND=local — app.py không thêm trang này vào thanh bên): mở thẳng file trang chỉ thấy một dòng nhắc."""
    at, _ = _mo_trang(monkeypatch)
    assert any('chỉ dùng ở chế độ kho Drive' in i.value for i in at.info) and not at.tabs


def test_trang_quan_tri_dia_ban_thanh_vien_them_bo_nguoi(kg, monkeypatch):
    _quan_tri(kg, monkeypatch)
    at, _ = _mo_trang(monkeypatch)
    assert [t.label for t in at.tabs] == ['👥 Địa bàn & thành viên', '⚙️ Việc nền', '🔒 Khóa', '📈 Lịch báo cáo ngày', '💽 Chế độ kho']
    assert any(KHO in c.value and 'Máy quản trị' in c.value for c in at.caption)
    assert at.selectbox(key='qt_dia_ban').options == [DB] and at.selectbox(key='qt_dia_ban').value == DB
    bang = str(at.dataframe[1].value)
    assert KHO in bang and AN in bang and BINH in bang and 'chủ sở hữu' in bang and 'sửa' in bang
    assert at.selectbox(key='qt_bo_email').options == [AN, BINH]                                      # chủ sở hữu không bỏ được
    # thêm người: xác nhận → quyền trọn gói, nhắc Test users; Gmail sai → lỗi, không cấp gì
    at.text_input(key='qt_email').set_value('khong-phai-gmail')
    at.button(key='qt_them_xac_nhan').click().run()
    assert not at.exception, at.exception
    assert any('Không thêm được khong-phai-gmail' in e.value for e in at.error)
    at.text_input(key='qt_email').set_value(CUONG)
    at.button(key='qt_them_xac_nhan').click().run()
    assert not at.exception, at.exception
    assert any(f'Đã cấp cho **{CUONG}**' in s.value and '`_he_thong`' in s.value for s in at.success)
    assert any('Test users' in w.value and CUONG in w.value for w in at.warning)
    quyen = {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, DB)}
    assert quyen[CUONG] == 'writer' and {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'templates')}[CUONG] == 'reader'
    assert CUONG in at.selectbox(key='qt_bo_email').options and CUONG in str(at.dataframe[1].value)
    # bỏ quyền cả thư mục chung: nhắc chạy việc nền trước
    assert any('Trước khi bỏ quyền người nghỉ' in w.value for w in at.warning)
    at.selectbox(key='qt_bo_email').select(CUONG)
    at.checkbox(key='qt_bo_chung').check()
    at.button(key='qt_bo_xac_nhan').click().run()
    assert not at.exception, at.exception
    assert any(f'Đã bỏ quyền của **{CUONG}**' in s.value and '`_he_thong`' in s.value for s in at.success)
    assert CUONG not in {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, DB)} | {q['email'] for q in chia_se.liet_ke_quyen(kg.kk, 'templates')}
    assert at.selectbox(key='qt_bo_email').options == [AN, BINH]


def test_trang_quan_tri_yeu_cau_dia_ban_tao_chia_se_tu_choi(kg, monkeypatch):
    """Thành viên gửi yêu cầu địa bàn mới (hộp Thêm địa bàn → kho_ui.gui_yeu_cau_dia_ban, gửi lại không thêm file) → đầu tab Địa bàn &
    thành viên liệt kê; Tạo và chia sẻ → thư mục trên kho tên có dấu, người gửi (xác thực bằng chủ file) có quyền trọn gói, yêu cầu sang
    da_xu_ly/ với 'xong'; Từ chối → 'tu_choi', không tạo; yêu cầu khai tên người khác (chủ file ≠ 'tu') không có nút Tạo, chỉ từ chối."""
    from kho import yeu_cau
    _quan_tri(kg, monkeypatch)
    assert kho_ui.gui_yeu_cau_dia_ban('Bắc Ninh/Cẩm Lý')['ma'] == 'bac_ninh/cam_ly'                 # An gửi
    assert kho_ui.gui_yeu_cau_dia_ban('Bắc Ninh/Cẩm Lý')['ma'] == 'bac_ninh/cam_ly'                 # gửi lại: không thêm file
    kb = kg.mo('MAY_B', BINH)[0]
    yeu_cau.gui(kb, 'dia_ban', [], dia_ban='Bắc Ninh/Quế Võ')
    gia = yeu_cau.gui(kb, 'dia_ban', [], dia_ban='Bắc Ninh/Tiên Du')
    d = json.loads(kb.doc_bytes(gia.duong_dan))
    d['tu'] = AN                                                                                    # Bình khai là An
    kb.ghi_bytes(gia.duong_dan, json.dumps(d).encode('utf-8'))
    kho_ui.lam_moi()
    assert len(yeu_cau.dang_cho(kg.kk, 'dia_ban')) == 3
    at, _ = _mo_trang(monkeypatch)
    assert any(m.value.startswith('**3 yêu cầu địa bàn mới**') for m in at.markdown)
    van = ' '.join(m.value for m in at.markdown)
    assert '`bac_ninh/cam_ly`' in van and f'**{AN}**' in van and 'không xác thực được người gửi' in van
    yc = {x['ma']: (t, ng) for t, x, ng in kho_ui.yeu_cau_dia_ban_cho_quan_tri()}
    assert yc['bac_ninh/cam_ly'][1] == AN and yc['bac_ninh/que_vo'][1] == BINH and yc['bac_ninh/tien_du'][1] is None
    assert not any(b.key == f'qt_yc_tao_{yc["bac_ninh/tien_du"][0].id}' for b in at.button)       # chỉ từ chối được
    at.button(key=f'qt_yc_tao_{yc["bac_ninh/cam_ly"][0].id}').click().run()
    assert not at.exception, at.exception
    assert any('Đã tạo `bac_ninh/cam_ly`' in s.value and f'**{AN}**' in s.value for s in at.success)
    t = kg.kk.thong_tin('bac_ninh/cam_ly')
    assert t is not None and t.ten_drive == 'Cẩm Lý'
    assert {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'bac_ninh/cam_ly')}[AN] == 'writer'
    assert {q['email']: q['vai'] for q in chia_se.liet_ke_quyen(kg.kk, 'templates')}[AN] == 'reader'
    at.button(key=f'qt_yc_tu_choi_{yc["bac_ninh/que_vo"][0].id}').click().run()
    assert not at.exception, at.exception
    assert any('Đã từ chối yêu cầu `bac_ninh/que_vo`' in s.value for s in at.success) and kg.kk.thong_tin('bac_ninh/que_vo') is None
    assert [x['ma'] for _, x in yeu_cau.dang_cho(kg.kk, 'dia_ban')] == ['bac_ninh/tien_du']
    xong = {}
    for x in kg.kk.liet_ke(yeu_cau.DA_XU_LY):
        kq = json.loads(kg.kk.doc_bytes(x.duong_dan))
        xong[kq['ma']] = kq['ket_qua']
    assert xong['bac_ninh/cam_ly'] == 'xong' and xong['bac_ninh/que_vo'].startswith('tu_choi')
    assert any(m.value.startswith('**1 yêu cầu địa bàn mới**') for m in at.markdown)
    assert 'bac_ninh/cam_ly' in at.selectbox(key='qt_dia_ban').options


def test_trang_quan_tri_viec_nen_khoa_lich_che_do(kg, monkeypatch):
    """Tab Việc nền: lịch chưa cài / đã cài (schtasks giả), lượt cuối từ log trên máy, dung lượng kho, file chờ về kho theo người; Chạy ngay,
    Cài lịch (việc nền, báo cáo ngày) qua JobRunner với nhãn riêng; tab Khóa liệt kê cả khóa hết hạn và dọn khóa của kho; tab Chế độ kho."""
    from kho import dung_luong
    _quan_tri(kg, monkeypatch)
    kg.k.ghi_bytes(f'{DB}/x.json', b'{}')                                                            # file của An chưa đề nghị
    kg.k.ghi_bytes(f'{DB}/y.json', b'{}')
    kb = kg.mo('MAY_B', BINH)[0]
    t = kb.ghi_bytes(f'{DB}/z.json', b'{}')
    from kho import so_huu
    so_huu.de_nghi_chuyen(kb.dr, [t.id], KHO)                                                        # Bình đã đề nghị
    khoa.gianh_khoa(kg.kk, f'{DB}:cua_kho', cho=0)
    kg.mc.tien_gio(khoa.TTL + 1)
    khoa.gianh_khoa(kb, f'{DB}:theo_doi', cho=0)
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=50, trong_drive=40, thung_rac=0))
    log = Path(config.HE_THONG_DIR) / 'kho_nhan_so_huu'
    log.mkdir(parents=True)
    (log / '2026-10-28.log').write_text('--- 2026-10-28 08:10:00\n✓ Đã nhận sở hữu 1 file\n✗ abc: lỗi\n', encoding='utf-8')
    kho_ui.lam_moi()
    at, r = _mo_trang(monkeypatch)
    van = [m.value for m in at.markdown]
    assert any(m.startswith('○ **Chưa cài lịch** "GTDD kho nhan so huu"') for m in van)
    assert any(m.startswith('○ **Chưa cài lịch** "GTDD bao cao ngay"') and 'mỗi 2 giờ' in m for m in van)
    assert any('Lần chạy theo lịch gần nhất trên máy này: **2026-10-28 08:10:00** — có lỗi' in e.value for e in at.error)
    assert any(c.value.startswith('Dung lượng kho ghi lần cuối') for c in at.caption)
    assert any('**3 file app tạo chưa thuộc kho**' in m for m in van)
    cho = str(at.dataframe[2].value)
    assert AN in cho and BINH in cho
    assert any('**1 khóa đang giữ, 1 khóa hết hạn chưa dọn**' in m for m in van)
    khoa_bang = str(at.dataframe[4].value)
    assert 'MAY_B' in khoa_bang and 'hết hạn' in khoa_bang and 'còn hạn' in khoa_bang
    assert any(m.startswith('Máy này đang ở chế độ **drive** — đặt bằng biến môi trường `KHO_BACKEND`') for m in van)
    assert any('setx KHO_BACKEND drive' in c.value for c in at.code)
    # Chạy ngay / Cài lịch qua JobRunner (nhãn riêng của trang); đang chạy thì khối đầu trang theo dõi
    at.button(key='qt_chay_xac_nhan').click().run()
    assert not at.exception, at.exception
    assert r.goi == [(QT.NHAN['chay'], 'kho_nhan_so_huu.py', [])]
    assert any(w.value.startswith(f'Đang chạy: {QT.NHAN["chay"]}') for w in at.warning)
    r.chay = False
    at.run()
    at.button(key='qt_cai_lich_vn_xac_nhan').click().run()
    r.chay = False
    at.run()
    at.button(key='qt_cai_lich_bc_xac_nhan').click().run()
    assert not at.exception, at.exception
    assert r.goi[1:] == [(QT.NHAN['cai_lich_vn'], 'kho_nhan_so_huu.py', ['--cai-lich']),
                         (QT.NHAN['cai_lich_bc'], 'bao_cao_ngay.py', ['--cai-lich', '--vai', 'kho'])]
    assert any(w.value.startswith(f'Đang chạy: {QT.NHAN["cai_lich_bc"]}') for w in at.warning)
    r.chay = False
    at.run()                                                                                         # xong: kết quả + log ở đầu trang
    assert any(w.value.startswith(f'{QT.NHAN["cai_lich_bc"]}: dừng / có lỗi') for w in at.warning)   # runner giả không có mã thoát
    assert any(e.label == 'Log lệnh vừa chạy' for e in at.expander)
    # dọn khóa hết hạn của kho: khóa còn hạn của Bình giữ nguyên
    at.button(key='qt_don_khoa_xac_nhan').click().run()
    assert not at.exception, at.exception
    assert any('Đã bỏ 1 khóa hết hạn' in s.value for s in at.success)
    assert [(k.ten, con) for k, con in khoa.liet_ke_khoa(kg.kk)] == [(f'{DB}:theo_doi', True)]
    # lịch đã cài: mô tả từ CSV schtasks, nút Gỡ lịch
    lich = DOC_LICH('GTDD kho nhan so huu', chay=lambda lenh, **kw: _KetQua(0, DONG_CSV))
    at, r = _mo_trang(monkeypatch, lich={'GTDD kho nhan so huu': lich})
    assert any(m.value.startswith('● **Đã cài lịch** "GTDD kho nhan so huu"') and 'chạy tiếp 10/28/2026 8:30:00 AM' in m.value
               for m in at.markdown)
    at.button(key='qt_go_lich_vn_xac_nhan').click().run()
    assert r.goi == [(QT.NHAN['go_lich_vn'], 'kho_nhan_so_huu.py', ['--go-lich'])]
