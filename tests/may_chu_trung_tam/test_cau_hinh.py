"""Kiểm hợp lệ cấu hình máy chủ trung tâm (trung_tam/cau_hinh.py — VH-3): một bảng biến, một thông báo cho mọi biến sai, cảnh báo cho
tên lạ / giá trị đáng ngờ, bí mật không lọt ra, lệnh in cấu hình. Không cần CSDL."""

import dataclasses
import logging
import os
import re
from pathlib import Path

import pytest

from trung_tam import cau_hinh as CH
from trung_tam.cau_hinh import CauHinh

DB = 'postgresql+psycopg://nguoi_thu:MatKhauRatKin@127.0.0.1:5433/banin_thu'


@pytest.fixture
def mt(monkeypatch):
    """Môi trường sạch: không biến TRUNG_TAM_* nào của máy, không file env, có một client ID mặc định; trả hàm đặt biến."""
    for ten in [k for k in os.environ if k.startswith('TRUNG_TAM_')]:
        monkeypatch.delenv(ten)
    monkeypatch.setattr(CH, 'doc_env', lambda tep=None: {})
    monkeypatch.setattr(CH, 'client_id_mac_dinh', lambda: ('client-thu',))
    monkeypatch.setenv('TRUNG_TAM_DB_URL', DB)
    return lambda **bien: [monkeypatch.setenv(f'TRUNG_TAM_{k}', str(v)) for k, v in bien.items()]


def _dung(khoi_dong=False):
    """Câu của SystemExit khi cấu hình sai."""
    with pytest.raises(SystemExit) as e:
        CauHinh.tu_moi_truong(khoi_dong=khoi_dong)
    cau = str(e.value)
    assert 'Traceback' not in cau and cau.startswith('Cấu hình máy chủ trung tâm sai ')
    return cau


def test_mac_dinh_hop_le(mt):
    """Chỉ có chuỗi kết nối: không lỗi, không cảnh báo, giá trị trùng mặc định của CauHinh — cả khi kiểm như lúc khởi động."""
    for khoi_dong in (False, True):
        gia_tri, _, loi, canh_bao = CH.doc_bang(khoi_dong)
        assert (loi, canh_bao) == ([], [])
        assert CauHinh(**gia_tri) == dataclasses.replace(CauHinh(db_url=DB), google_client_ids=('client-thu',))


def test_bang_phu_het_thuoc_tinh_va_bien_doc_rai_rac():
    """Mỗi thuộc tính của CauHinh đúng một dòng BANG; mọi tên TRUNG_TAM_* mã trung_tam/ nhắc tới đều có trong BANG (biến đọc ở nơi khác
    thì khai doc_tai) — thêm biến mà quên bảng là đỏ."""
    thuoc_tinh = [b.thuoc_tinh for b in CH.BANG if b.thuoc_tinh]
    assert sorted(thuoc_tinh) == sorted(f.name for f in dataclasses.fields(CauHinh))
    assert len({b.ten for b in CH.BANG}) == len(CH.BANG)
    assert all(b.thuoc_tinh or b.doc_tai for b in CH.BANG) and all(b.kieu in CH.KIEU for b in CH.BANG)
    ten = {b.ten for b in CH.BANG}
    la = {}
    for tep in sorted((CH.GOC / 'trung_tam').rglob('*.py')):
        for t in set(re.findall(r'TRUNG_TAM_[A-Z0-9_]*[A-Z0-9]', tep.read_text(encoding='utf-8'))) - ten:
            la.setdefault(t, tep.relative_to(CH.GOC).as_posix())
    assert not la, f'Biến chưa khai ở BANG của trung_tam/cau_hinh.py: {la}'
    for b in CH.BANG:
        assert not b.doc_tai or b.ten in (CH.GOC / b.doc_tai).read_text(encoding='utf-8'), f'{b.ten}: {b.doc_tai} không còn đọc biến này'


def test_so_sai(mt):
    mt(KHO_TEP_TRAN_GB='20GB', HAN_PHIEN_NGAY='ba mươi')
    cau = _dung()
    assert '  - TRUNG_TAM_KHO_TEP_TRAN_GB=20GB: phải là số, không kèm chữ hay đơn vị. Ví dụ: TRUNG_TAM_KHO_TEP_TRAN_GB=20' in cau
    assert '  - TRUNG_TAM_HAN_PHIEN_NGAY=ba mươi: phải là số nguyên, không kèm chữ hay đơn vị. Ví dụ: TRUNG_TAM_HAN_PHIEN_NGAY=30' in cau


@pytest.mark.parametrize('bien, gia_tri, vi_sao', [
    ('HAN_PHIEN_NGAY', '0', 'phải từ 1 đến 36500'),              # phiên hết hạn ngay lúc tạo: không ai dùng app được
    ('HAN_PHIEN_NGAY', '-3', 'phải từ 1 đến 36500'),
    ('HAN_PHIEN_NGAY', '99999999999', 'phải từ 1 đến 36500'),    # timedelta tràn lúc đăng nhập
    ('HAN_PHIEN_WEB_GIO', '0', 'phải từ 1 đến 876000'),
    ('CHO_CONG_GIAY', 'nan', 'phải là số hữu hạn'),
    ('KHO_TEP_TRAN_GB', 'inf', 'phải là số hữu hạn'),
])
def test_khoang_sai(mt, bien, gia_tri, vi_sao):
    mt(**{bien: gia_tri})
    assert f'  - TRUNG_TAM_{bien}={gia_tri}: {vi_sao}.' in _dung()


def test_tep_va_thu_muc_chi_kiem_luc_khoi_dong(mt, tmp_path):
    """Token Drive không có / không phải JSON, kho tệp / bản dựng web / bản app trỏ vào một tệp: máy chủ không khởi động. Lệnh dòng lệnh
    (khoi_dong=False) không kiểm — token đọc lúc dùng."""
    (tmp_path / 'la_tep').write_text('x', encoding='utf-8')
    (tmp_path / 'hong.json').write_text('{không phải json', encoding='utf-8')
    (tmp_path / 'mang.json').write_text('[1]', encoding='utf-8')
    mt(KHO_DRIVE_TOKEN=tmp_path / 'khong_co.json', KHO_TEP=tmp_path / 'la_tep', WEB_DIST=tmp_path / 'la_tep', BAN_APP=tmp_path / 'la_tep')
    assert CauHinh.tu_moi_truong().kho_drive_token == str(tmp_path / 'khong_co.json')
    cau = _dung(khoi_dong=True)
    assert cau.startswith('Cấu hình máy chủ trung tâm sai 4 biến')
    assert f'TRUNG_TAM_KHO_DRIVE_TOKEN={tmp_path / "khong_co.json"}: không có tệp này. Ví dụ: TRUNG_TAM_KHO_DRIVE_TOKEN=/etc/banin/' in cau
    assert f'TRUNG_TAM_KHO_TEP={tmp_path / "la_tep"}: không phải thư mục.' in cau
    assert f'TRUNG_TAM_WEB_DIST={tmp_path / "la_tep"}: không phải thư mục.' in cau
    assert f'TRUNG_TAM_BAN_APP={tmp_path / "la_tep"}: không phải thư mục.' in cau
    for ten, vi_sao in (('hong.json', 'tệp không phải JSON'), ('mang.json', 'tệp không phải JSON của token')):
        mt(KHO_DRIVE_TOKEN=tmp_path / ten, KHO_TEP=tmp_path, WEB_DIST=tmp_path, BAN_APP=tmp_path)
        cau = _dung(khoi_dong=True)
        assert cau.startswith('Cấu hình máy chủ trung tâm sai 1 biến') and f'{ten}: {vi_sao}.' in cau


def test_thu_muc_chua_co_va_ban_dung_thieu_chi_canh_bao(mt, tmp_path, caplog):
    """Kho tệp / bản app / gói mã chưa có thư mục (được tạo khi ghi lần đầu, máy dev), bản dựng chưa có thư mục hay chưa có index.html
    (bản web trả 404 khong_co — test_web.py), bản dựng của bản trước chưa có: máy chủ vẫn chạy như trước, nhật ký có cảnh báo."""
    (tmp_path / 'token.json').write_text('{"refresh_token": "x"}', encoding='utf-8')
    (tmp_path / 'dist').mkdir()
    mt(KHO_DRIVE_TOKEN=tmp_path / 'token.json', KHO_TEP=tmp_path / 'kho', BAN_APP=tmp_path / 'ban_app', GOI_MA=tmp_path / 'goi_ma',
       WEB_DIST=tmp_path / 'dist', WEB_DIST_CU=tmp_path / 'cu')
    with caplog.at_level(logging.WARNING, logger='trung_tam.cau_hinh'):
        ch = CauHinh.tu_moi_truong(khoi_dong=True)
    assert (ch.kho_tep, ch.web_dist_cu) == (str(tmp_path / 'kho'), str(tmp_path / 'cu'))
    bao = [r.getMessage() for r in caplog.records]
    assert bao == [f'cấu hình: TRUNG_TAM_KHO_TEP={tmp_path / "kho"}: chưa có thư mục này',
                   f'cấu hình: TRUNG_TAM_BAN_APP={tmp_path / "ban_app"}: chưa có thư mục này',
                   f'cấu hình: TRUNG_TAM_GOI_MA={tmp_path / "goi_ma"}: chưa có thư mục này',
                   f'cấu hình: TRUNG_TAM_WEB_DIST={tmp_path / "dist"}: thư mục chưa có index.html — bản web báo chưa có bản dựng']
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger='trung_tam.cau_hinh'):
        CauHinh.tu_moi_truong()                                  # lệnh dòng lệnh: không ghi cảnh báo
    assert not caplog.records
    mt(WEB_DIST=tmp_path / 'chua_dung')
    _, _, loi, canh_bao = CH.doc_bang(khoi_dong=True)
    assert not loi and len(canh_bao) == 4 and canh_bao[0] == f'TRUNG_TAM_WEB_DIST={tmp_path / "chua_dung"}: chưa có thư mục này'


def test_url_sai(mt):
    for sai in ('banin.id.vn', 'https://banin.id.vn/lam-viec', 'ftp://banin.id.vn', 'https://', 'https://banin.id.vn:tam'):
        mt(WEB_GOC=sai)
        assert (f'  - TRUNG_TAM_WEB_GOC={sai}: phải là địa chỉ gốc dạng https://tên-miền[:cổng] — có http:// hay https://, không có đường '
                'dẫn. Ví dụ: TRUNG_TAM_WEB_GOC=https://banin.id.vn') in _dung()
    for dung, ra in (('https://banin.id.vn/', 'https://banin.id.vn'), (' http://127.0.0.1:8600 ', 'http://127.0.0.1:8600')):
        mt(WEB_GOC=dung)
        assert CauHinh.tu_moi_truong().web_goc == ra             # dấu / cuối vẫn được bỏ như trước
    mt(DB_URL='MatKhauRatKin khong phai url')
    cau = _dung()
    assert '  - TRUNG_TAM_DB_URL=(ẩn): không phải chuỗi kết nối' in cau and 'MatKhauRatKin' not in cau


def test_thieu_chuoi_ket_noi(mt, monkeypatch):
    monkeypatch.delenv('TRUNG_TAM_DB_URL')
    cau = _dung()
    assert '  - TRUNG_TAM_DB_URL: chưa đặt — trên máy dev chạy trung_tam/tao_csdl_dev.ps1 một lần. Ví dụ: TRUNG_TAM_DB_URL=postgresql' in cau
    assert cau.endswith('Xem cả cấu hình đang hiệu lực: python -X utf8 -m trung_tam.cau_hinh')


def test_nhieu_loi_liet_ke_du_trong_mot_thong_bao(mt, tmp_path, monkeypatch):
    mt(KHO_TEP_TRAN_GB='20GB', HAN_PHIEN_WEB_GIO='0', WEB_GOC='banin.id.vn', BAN_TOI_THIEU='2.0', KHO_DRIVE_TOKEN=tmp_path / 'khong_co.json')
    monkeypatch.setattr(CH, 'tep_env', lambda: tmp_path / 'khong_co.env')      # máy chủ thật: không có .secrets/trung_tam.env
    assert _dung().startswith('Cấu hình máy chủ trung tâm sai 4 biến — sửa (biến môi trường của dịch vụ — máy chủ thật: '
                              '/etc/banin/trung_tam.env) rồi chạy lại:\n')
    (tmp_path / 'trung_tam.env').write_text('', encoding='utf-8')
    monkeypatch.setattr(CH, 'tep_env', lambda: tmp_path / 'trung_tam.env')
    cau = _dung(khoi_dong=True)
    assert cau.startswith(f'Cấu hình máy chủ trung tâm sai 5 biến — sửa (biến môi trường hoặc {tmp_path / "trung_tam.env"}) rồi chạy lại:\n')
    assert [d.split('=')[0] for d in cau.splitlines() if d.startswith('  - ')] == [
        '  - TRUNG_TAM_BAN_TOI_THIEU', '  - TRUNG_TAM_HAN_PHIEN_WEB_GIO', '  - TRUNG_TAM_WEB_GOC', '  - TRUNG_TAM_KHO_DRIVE_TOKEN',
        '  - TRUNG_TAM_KHO_TEP_TRAN_GB']


def test_cap_thieu_chi_canh_bao(mt, tmp_path):
    """Biến đi theo cặp mà thiếu một bên: trước đây chạy được (Drive chỉ cho Google Sheet…) nên chỉ cảnh báo."""
    mt(KHO_DRIVE_TOKEN=tmp_path / 't.json')
    assert 'Đặt TRUNG_TAM_KHO_DRIVE_TOKEN mà thiếu TRUNG_TAM_KHO_TEP' in CH.doc_bang()[3][0]
    mt(KHO_DRIVE_TOKEN='', KHO_TEP_TRAN_GB='5', WEB_GOC='https://banin.id.vn')
    _, _, loi, canh_bao = CH.doc_bang()
    assert not loi and [c.split(':')[0] for c in canh_bao] == ['Đặt TRUNG_TAM_KHO_TEP_TRAN_GB mà thiếu TRUNG_TAM_KHO_DRIVE_TOKEN',
                                                               'Đặt TRUNG_TAM_WEB_GOC mà thiếu TRUNG_TAM_GOOGLE_WEB_CLIENT_ID']


def test_bien_la_chi_canh_bao(mt, caplog):
    mt(KHO_TEPP='/var/lib/banin/kho_tep', XYZ='1', PHU_RUST='0', SO_NEN_CU='1', PHIEN='chuoi-phien-kin', KHOA_THO='khoa-kin', DB_THU=DB)
    with caplog.at_level(logging.WARNING, logger='trung_tam.cau_hinh'):
        assert CauHinh.tu_moi_truong(khoi_dong=True).kho_tep == ''
    assert [r.getMessage() for r in caplog.records] == [
        'cấu hình: TRUNG_TAM_KHO_TEPP: không có biến nào tên này — máy chủ bỏ qua (có phải TRUNG_TAM_KHO_TEP?)',
        'cấu hình: TRUNG_TAM_XYZ: không có biến nào tên này — máy chủ bỏ qua']


def test_gia_tri_dang_ngo_chi_canh_bao(mt, monkeypatch):
    """Cổng bằng / lớn hơn số kết nối của bể (PR #790), số âm, không có client ID, nguồn gốc viết sai: chạy như trước + cảnh báo."""
    from trung_tam import csdl
    be = csdl.tao_engine('postgresql+psycopg://x/y').pool
    assert CH.SO_KET_NOI_BE == be.size() + be._max_overflow
    mt(YEU_CAU_CUNG_LUC=CH.SO_KET_NOI_BE, BAN_TOI_THIEU='-1', CHO_CONG_GIAY='-2', NGUON_GOC='https://a.example/, tauri.localhost, *')
    monkeypatch.setattr(CH, 'client_id_mac_dinh', lambda: ())
    gia_tri, _, loi, canh_bao = CH.doc_bang()
    assert not loi and (gia_tri['yeu_cau_cung_luc'], gia_tri['ban_toi_thieu'], gia_tri['cho_cong_giay']) == (10, -1, -2)
    assert [c.split(':')[0] for c in canh_bao] == [
        'TRUNG_TAM_YEU_CAU_CUNG_LUC=10', 'TRUNG_TAM_BAN_TOI_THIEU=-1', 'TRUNG_TAM_CHO_CONG_GIAY=-2',
        'TRUNG_TAM_NGUON_GOC có "https', 'TRUNG_TAM_NGUON_GOC có "tauri.localhost"', 'Không có client ID Google nào (TRUNG_TAM_GOOGLE_CLIENT_IDS, '
        'TRUNG_TAM_GOOGLE_WEB_CLIENT_ID trống và không có .secrets/google_client.json) — không ai đăng nhập mới được']
    mt(YEU_CAU_CUNG_LUC='0')
    gia_tri, _, loi, canh_bao = CH.doc_bang()
    assert not loi and gia_tri['yeu_cau_cung_luc'] == 1 and canh_bao[0] == 'TRUNG_TAM_YEU_CAU_CUNG_LUC=0: nhỏ hơn 1, tính là 1'


def test_tom_tat_ket_noi_khong_lo_mat_khau():
    assert CH.tom_tat_ket_noi(DB) == 'postgresql+psycopg · máy 127.0.0.1:5433 · CSDL banin_thu'
    assert CH.tom_tat_ket_noi('postgresql+psycopg:///banin?host=/var/run/postgresql') == 'postgresql+psycopg · máy /var/run/postgresql · CSDL banin'
    for kho in ('postgresql://u:Mat/Khau@may/csdl', 'postgresql://u:Mat#Khau@may/csdl', 'postgresql://u:Mat?Khau@may/csdl',
                'postgresql://u:12/Khau@may/csdl', 'Mat Khau', 'postgresql://u:Khau@may:cong/csdl'):
        assert 'Khau' not in CH.tom_tat_ket_noi(kho), kho


def test_bi_mat_khong_lot_vao_thong_bao_va_lenh_in(mt, tmp_path, capsys):
    """Mật khẩu / người dùng của chuỗi kết nối, chuỗi phiên, khóa thợ không có trong câu lỗi hay kết quả lệnh in; token Drive chỉ hiện
    đường dẫn + đọc được hay không."""
    (tmp_path / 'token.json').write_text('{"refresh_token": "TokenRatKin"}', encoding='utf-8')
    mt(DB_THU=DB.replace('banin_thu', 'banin_thu2'), PHIEN='ChuoiPhienKin', KHOA_THO='KhoaThoKin', KHO_DRIVE_TOKEN=tmp_path / 'token.json',
       KHO_TEP=tmp_path, HAN_PHIEN_NGAY='0')
    cau = _dung(khoi_dong=True)
    assert CH.main([]) == 1
    ra = capsys.readouterr().out
    for kin in ('MatKhauRatKin', 'nguoi_thu', 'ChuoiPhienKin', 'KhoaThoKin', 'TokenRatKin'):
        assert kin not in cau and kin not in ra
    assert '  TRUNG_TAM_DB_URL = postgresql+psycopg · máy 127.0.0.1:5433 · CSDL banin_thu   [biến môi trường]' in ra
    assert '  TRUNG_TAM_DB_THU = postgresql+psycopg · máy 127.0.0.1:5433 · CSDL banin_thu2   [biến môi trường] — đọc tại tests/' in ra
    assert '  TRUNG_TAM_PHIEN = (đã đặt — ẩn)   [biến môi trường] — đọc tại trung_tam/day_len.py' in ra
    assert f'  TRUNG_TAM_KHO_DRIVE_TOKEN = {tmp_path / "token.json"} (đọc được)   [biến môi trường]' in ra
    assert f'  TRUNG_TAM_KHO_TEP = {tmp_path} (có, ghi được)   [biến môi trường]' in ra
    assert '  TRUNG_TAM_HAN_PHIEN_NGAY = (sai — xem cuối)   [biến môi trường]' in ra
    assert '  TRUNG_TAM_HAN_PHIEN_WEB_GIO = 168   [mặc định]' in ra
    assert ra.rstrip().endswith('  - TRUNG_TAM_HAN_PHIEN_NGAY=0: phải từ 1 đến 36500. Ví dụ: TRUNG_TAM_HAN_PHIEN_NGAY=30')


def test_lenh_in_cau_hinh_hop_le_va_bang_tai_lieu(mt, capsys):
    mt(YEU_CAU_CUNG_LUC='12')
    assert CH.main([]) == 0
    ra = capsys.readouterr().out
    assert ra.startswith('Cấu hình máy chủ trung tâm đang hiệu lực — biến môi trường trước, rồi ')
    assert 'Cảnh báo (máy chủ vẫn chạy):\n  - TRUNG_TAM_YEU_CAU_CUNG_LUC=12: bằng / lớn hơn 10 kết nối của bể CSDL' in ra
    assert ra.rstrip().endswith('Cấu hình hợp lệ.')
    assert CH.main(['--bang-tai-lieu']) == 0
    assert capsys.readouterr().out.rstrip('\n') == CH.bang_markdown()


def test_tao_ung_dung_dung_khi_cau_hinh_sai(mt, tmp_path):
    """Nơi dựng app từ môi trường (python -m trung_tam, máy chủ thử của test) kiểm như lúc khởi động — dừng trước khi nối CSDL."""
    from trung_tam.ung_dung import tao_ung_dung
    mt(KHO_DRIVE_TOKEN=tmp_path / 'khong_co.json', KHO_TEP=tmp_path)
    with pytest.raises(SystemExit) as e:
        tao_ung_dung()
    assert 'TRUNG_TAM_KHO_DRIVE_TOKEN' in str(e.value) and 'không có tệp này' in str(e.value)
    assert Path(tao_ung_dung(CauHinh(db_url=DB, kho_drive_token=str(tmp_path / 'khong_co.json'))).state.cau_hinh.kho_drive_token).name \
        == 'khong_co.json'                                       # cấu hình truyền sẵn (test): không kiểm
