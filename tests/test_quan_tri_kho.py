"""Quản trị kho (chế độ kho, chỉ máy quản trị) trên Drive + Sheets giả — các hàm thuần của ui/core/quan_tri_kho.py và kho_ui: lượt cuối
trong log việc nền, trạng thái lịch Task Scheduler từ CSV của schtasks, nguồn chế độ kho, mọi khóa trên kho kể cả hết hạn; kho_ui thêm /
bỏ người, dọn khóa. Trang (AppTest) bỏ cùng giao diện Streamlit — tests/api/test_api_quan_tri_kho.py kiểm ở tầng API."""

import sys
from pathlib import Path

import pytest

import config
import kho
from kho import chia_se, khoa, xac_thuc
from kho.loi import KhoChuaDangNhap
from test_giao_dien_kho import AN, BINH, DB, KHO, kg  # noqa: F401 — fixture kg (Drive giả, An đăng nhập)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui, quan_tri_kho as QT  # noqa: E402

DOC_LICH = QT.doc_lich                      # bản gốc (test có thể thay QT.doc_lich bằng hàm giả)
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
