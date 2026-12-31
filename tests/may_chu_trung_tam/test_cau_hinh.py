"""Kiểm hợp lệ cấu hình máy chủ trung tâm (trung_tam/cau_hinh.py — VH-3): một bảng biến; nhóm SAI (mã cũ cũng hỏng lúc khởi động) dừng với
một thông báo cho mọi biến; nhóm ĐÁNG NGỜ (mã cũ vẫn chạy) khởi động ĐƯỢC, giữ nguyên giá trị, ghi một khối mức ERROR; nhắc nhẹ cho tên
lạ / cặp biến / thư mục chưa có; bí mật không lọt ra; lệnh in cấu hình. Không cần CSDL."""

import dataclasses
import logging
import math
import os
import re
from pathlib import Path

import pytest

from trung_tam import cau_hinh as CH
from trung_tam.cau_hinh import Config

DB = 'postgresql+psycopg://nguoi_thu:MatKhauRatKin@127.0.0.1:5433/banin_thu'
VAN_CHAY = ' — máy chủ vẫn chạy nhưng '


@pytest.fixture
def mt(monkeypatch):
    """Môi trường sạch: không biến TRUNG_TAM_* nào của máy, không file env, có một client ID mặc định; trả hàm đặt biến."""
    for ten in [k for k in os.environ if k.startswith('TRUNG_TAM_')]:
        monkeypatch.delenv(ten)
    monkeypatch.setattr(CH, 'read_env', lambda tep=None: {})
    monkeypatch.setattr(CH, 'default_client_id', lambda: ('client-thu',))
    monkeypatch.setenv('TRUNG_TAM_DB_URL', DB)
    return lambda **bien: [monkeypatch.setenv(f'TRUNG_TAM_{k}', str(v)) for k, v in bien.items()]


def _dung(khoi_dong=False):
    """Câu của SystemExit khi cấu hình sai."""
    with pytest.raises(SystemExit) as e:
        Config.from_env(start=khoi_dong)
    cau = str(e.value)
    assert 'Traceback' not in cau and cau.startswith('Cấu hình máy chủ trung tâm sai ')
    return cau


def _khoi_dong(caplog):
    """Máy chủ khởi động ĐƯỢC → (cấu hình, [khối mức ERROR], [dòng mức WARNING])."""
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger='trung_tam.cau_hinh'):
        ch = Config.from_env(start=True)
    return (ch, [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR],
            [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING])


def test_mac_dinh_hop_le(mt):
    """Chỉ có chuỗi kết nối: không lỗi, không đáng ngờ, không nhắc, giá trị trùng mặc định của Config — cả khi kiểm như lúc khởi động."""
    for khoi_dong in (False, True):
        gia_tri, _, loi, dang_ngo, canh_bao = CH.read_table(khoi_dong)
        assert (loi, dang_ngo, canh_bao) == ([], [], [])
        assert Config(**gia_tri) == dataclasses.replace(Config(db_url=DB), google_client_ids=('client-thu',))
    assert CH.SUSPICIOUS_IS_TRUE is False              # nâng nhóm ĐÁNG NGỜ thành dừng: chỉ sau khi máy chủ thật đã sạch


def test_bang_phu_het_thuoc_tinh_va_bien_doc_rai_rac():
    """Mỗi thuộc tính của Config đúng một dòng ENV_TABLE; mọi tên TRUNG_TAM_* mã trung_tam/ nhắc tới đều có trong ENV_TABLE (biến đọc ở nơi khác
    thì khai doc_tai) — thêm biến mà quên bảng là đỏ. Biến có thể rơi vào nhóm ĐÁNG NGỜ thì phải có câu `hong`."""
    thuoc_tinh = [b.attribute for b in CH.ENV_TABLE if b.attribute]
    assert sorted(thuoc_tinh) == sorted(f.name for f in dataclasses.fields(Config))
    assert len({b.name for b in CH.ENV_TABLE}) == len(CH.ENV_TABLE)
    assert all(b.attribute or b.read_at for b in CH.ENV_TABLE) and all(b.type in CH.KINDS for b in CH.ENV_TABLE)
    ten = {b.name for b in CH.ENV_TABLE}
    la = {}
    for tep in sorted((CH.ROOT / 'trung_tam').rglob('*.py')):
        for t in set(re.findall(r'TRUNG_TAM_[A-Z0-9_]*[A-Z0-9]', tep.read_text(encoding='utf-8'))) - ten:
            la.setdefault(t, tep.relative_to(CH.ROOT).as_posix())
    assert not la, f'Biến chưa khai ở ENV_TABLE của trung_tam/cau_hinh.py: {la}'
    for b in CH.ENV_TABLE:
        assert not b.read_at or b.name in (CH.ROOT / b.read_at).read_text(encoding='utf-8'), f'{b.name}: {b.read_at} không còn đọc biến này'
        if b.attribute and (b.check_exists or b.minimum is not None or b.type in ('thuc', 'tep_json', 'dia_chi')):
            assert b.broken_hint, f'{b.name}: thiếu câu hong'


# ------------------------------------------------------------------------------------------------ nhóm SAI: mã cũ cũng hỏng lúc khởi động
def test_so_khong_doc_duoc_thi_dung(mt):
    """Mã trước 28/11/2026: int() / float() của đúng các chuỗi này ném ValueError ngay trong tu_moi_truong — nay dừng với câu báo."""
    for ham, sai in ((float, '20GB'), (int, 'ba mươi'), (int, '2.0')):
        with pytest.raises(ValueError):
            ham(sai)
    mt(KHO_TEP_TRAN_GB='20GB', HAN_PHIEN_NGAY='ba mươi')
    cau = _dung()
    assert '  - TRUNG_TAM_KHO_TEP_TRAN_GB=20GB: phải là số, không kèm chữ hay đơn vị. Ví dụ: TRUNG_TAM_KHO_TEP_TRAN_GB=20' in cau
    assert '  - TRUNG_TAM_HAN_PHIEN_NGAY=ba mươi: phải là số nguyên, không kèm chữ hay đơn vị. Ví dụ: TRUNG_TAM_HAN_PHIEN_NGAY=30' in cau


def test_thieu_chuoi_ket_noi_thi_dung(mt, monkeypatch):
    monkeypatch.delenv('TRUNG_TAM_DB_URL')
    cau = _dung()
    assert '  - TRUNG_TAM_DB_URL: chưa đặt — trên máy dev chạy trung_tam/tao_csdl_dev.ps1 một lần. Ví dụ: TRUNG_TAM_DB_URL=postgresql' in cau
    assert cau.endswith('Xem cả cấu hình đang hiệu lực: python -X utf8 -m trung_tam.cau_hinh')


def test_chuoi_ket_noi_hong_thi_dung_nhu_ma_cu(mt):
    """Chuỗi kết nối mà SQLAlchemy không đọc được: mã cũ nổ ArgumentError (cổng không phải số: ValueError) lúc dựng engine (csdl.tao_engine — không đổi trong PR này);
    nay dừng với câu báo, không in giá trị. Chuỗi SQLAlchemy đọc được (kể cả qua socket, tên loại lạ) thì không bị chặn."""
    from sqlalchemy.exc import ArgumentError

    from trung_tam import csdl
    for sai in ('MatKhauRatKin khong phai url', 'banin', '://banin', 'postgresql+psycopg:/banin',
                'postgresql+psycopg://nguoi:MatKhauRatKin@may:cong/banin'):
        with pytest.raises((ArgumentError, ValueError)):
            csdl.create_db_engine(sai)
        mt(DB_URL=sai)
        cau = _dung()
        assert '  - TRUNG_TAM_DB_URL=(ẩn): không phải chuỗi kết nối (dạng `loại://…`). Ví dụ: ' in cau and 'MatKhauRatKin' not in cau
    for dung in ('postgresql+psycopg:///banin?host=/var/run/postgresql', 'postgresql+psycopg://x/y', 'loai_la://may/csdl'):
        mt(DB_URL=dung)
        assert Config.from_env().db_url == dung


def test_nhieu_bien_sai_liet_ke_du_trong_mot_thong_bao(mt, tmp_path, monkeypatch):
    """Mọi biến SAI vào một thông báo; biến ĐÁNG NGỜ đặt cùng lúc không làm dừng nên không có trong thông báo đó."""
    mt(KHO_TEP_TRAN_GB='20GB', HAN_PHIEN_WEB_GIO='0', WEB_GOC='banin.id.vn', BAN_TOI_THIEU='2.0', KHO_DRIVE_TOKEN=tmp_path / 'khong_co.json',
       YEU_CAU_CUNG_LUC='tám')
    monkeypatch.setattr(CH, 'env_file', lambda: tmp_path / 'khong_co.env')      # máy chủ thật: không có .secrets/trung_tam.env
    assert _dung().startswith('Cấu hình máy chủ trung tâm sai 3 biến — sửa (biến môi trường của dịch vụ — máy chủ thật: '
                              '/etc/banin/trung_tam.env) rồi chạy lại:\n')
    (tmp_path / 'trung_tam.env').write_text('', encoding='utf-8')
    monkeypatch.setattr(CH, 'env_file', lambda: tmp_path / 'trung_tam.env')
    cau = _dung(khoi_dong=True)
    assert cau.startswith(f'Cấu hình máy chủ trung tâm sai 3 biến — sửa (biến môi trường hoặc {tmp_path / "trung_tam.env"}) rồi chạy lại:\n')
    assert [d.split('=')[0] for d in cau.splitlines() if d.startswith('  - ')] == [
        '  - TRUNG_TAM_BAN_TOI_THIEU', '  - TRUNG_TAM_KHO_TEP_TRAN_GB', '  - TRUNG_TAM_YEU_CAU_CUNG_LUC']


# ------------------------------------------------------------------- nhóm ĐÁNG NGỜ: mã cũ vẫn chạy → khởi động ĐƯỢC, giữ nguyên giá trị
@pytest.mark.parametrize('bien, dat, thuoc_tinh, vi_sao', [
    ('HAN_PHIEN_NGAY', '0', 'session_days', 'ngoài khoảng từ 1 đến 36500'),                # phiên hết hạn ngay lúc tạo
    ('HAN_PHIEN_NGAY', '-3', 'session_days', 'ngoài khoảng từ 1 đến 36500'),
    ('HAN_PHIEN_NGAY', '99999999999', 'session_days', 'ngoài khoảng từ 1 đến 36500'),      # timedelta tràn lúc đăng nhập
    ('HAN_PHIEN_WEB_GIO', '0', 'web_session_hours', 'ngoài khoảng từ 1 đến 876000'),
    ('CHO_CONG_GIAY', 'inf', 'gate_wait_seconds', 'không phải số hữu hạn'),
    ('KHO_TEP_TRAN_GB', 'nan', 'file_store_cap_gb', 'không phải số hữu hạn'),
])
def test_so_ngoai_khoang_va_nan_inf_van_khoi_dong_giu_nguyen_gia_tri(mt, caplog, bien, dat, thuoc_tinh, vi_sao):
    mt(**{bien: dat})
    ch, loi, nhac = _khoi_dong(caplog)
    gt = getattr(ch, thuoc_tinh)
    assert (math.isnan(gt) if dat == 'nan' else gt == float(dat)) and type(gt) is type(CH._DEFAULTS[thuoc_tinh])    # không kẹp, không về mặc định
    assert len(loi) == 1 and loi[0].startswith('Cấu hình máy chủ trung tâm ĐÁNG NGỜ 1 biến — máy chủ vẫn chạy; sửa (')
    assert f'\n  - TRUNG_TAM_{bien}={dat}: {vi_sao}{VAN_CHAY}' in loi[0] and f'. Ví dụ: TRUNG_TAM_{bien}=' in loi[0]
    assert repr(Config.from_env()) == repr(ch)             # lệnh dòng lệnh: cùng giá trị, không dừng (repr: nan khác chính nó)


def test_web_goc_sai_dang_van_khoi_dong(mt, caplog):
    for sai in ('banin.id.vn', 'https://banin.id.vn/lam-viec', 'ftp://banin.id.vn', 'https://', 'https://banin.id.vn:tam'):
        mt(WEB_GOC=sai + '/', GOOGLE_WEB_CLIENT_ID='web-thu')
        ch, loi, _ = _khoi_dong(caplog)
        assert ch.web_origin == sai.rstrip('/')                     # như mã cũ: chỉ bỏ khoảng trắng và dấu / cuối
        assert (f'  - TRUNG_TAM_WEB_GOC={sai}/: không phải địa chỉ gốc dạng https://tên-miền[:cổng] (có http:// hay https://, không có '
                f'đường dẫn){VAN_CHAY}mở trang đầu và /lam-viec/ bị chuyển hướng tới địa chỉ sai. Ví dụ: TRUNG_TAM_WEB_GOC=https://banin.id.vn'
                ) in loi[0]
    for dung, ra in (('https://banin.id.vn/', 'https://banin.id.vn'), (' http://127.0.0.1:8600 ', 'http://127.0.0.1:8600')):
        mt(WEB_GOC=dung)
        ch, loi, _ = _khoi_dong(caplog)
        assert ch.web_origin == ra and not loi


def test_token_va_thu_muc_khong_dung_duoc_van_khoi_dong(mt, tmp_path, caplog):
    """Token Drive không có / không phải JSON, kho tệp / bản dựng web / bản app / gói mã trỏ vào một tệp: máy chủ VẪN khởi động (lựa
    chọn cũ ghi ở kho_drive.tao_drive: token hỏng không làm API không chạy được), nhật ký có một khối ERROR gom đủ. Lệnh dòng lệnh
    (khoi_dong=False) không kiểm tệp / thư mục."""
    (tmp_path / 'la_tep').write_text('x', encoding='utf-8')
    (tmp_path / 'hong.json').write_text('{không phải json', encoding='utf-8')
    (tmp_path / 'mang.json').write_text('[1]', encoding='utf-8')
    mt(KHO_DRIVE_TOKEN=tmp_path / 'khong_co.json', KHO_TEP=tmp_path / 'la_tep', WEB_DIST=tmp_path / 'la_tep', BAN_APP=tmp_path / 'la_tep',
       GOI_MA=tmp_path / 'la_tep')
    # chỉ xét cảnh báo/khối nhật ký của chính test này (đường tmp_path): chạy cả bộ -n 2 trên windows-latest, luồng nền của
    # test trước trong cùng tiến trình có thể ghi khối cấu hình của nó vào caplog giữa chừng (Kiểm tổng #737/#738/#739)
    loi_bang, dang_ngo_bang, canh_bao_bang = CH.read_table()[2:]
    assert loi_bang == [] and dang_ngo_bang == [] and not [c for c in canh_bao_bang if str(tmp_path) in c]
    ch, loi, nhac = _khoi_dong(caplog)
    loi = [x for x in loi if str(tmp_path) in x]
    nhac = [x for x in nhac if str(tmp_path) in x]
    assert (ch.drive_token, ch.file_store, ch.web_dist) == (str(tmp_path / 'khong_co.json'), str(tmp_path / 'la_tep'), str(tmp_path / 'la_tep'))
    assert len(loi) == 1 and not nhac and loi[0].startswith('Cấu hình máy chủ trung tâm ĐÁNG NGỜ 5 biến — máy chủ vẫn chạy; sửa (')
    hien = lambda duong: str(duong) if len(str(duong)) <= 120 else str(duong)[:120] + '…'  # cau_hinh._hien cắt 120 ký tự; tmp_path hosted dài hơn máy dev
    assert loi[0].splitlines()[1:] == [
        f'  - TRUNG_TAM_WEB_DIST={hien(tmp_path / "la_tep")}: không phải thư mục{VAN_CHAY}bản web không mở được (404). Ví dụ: '
        'TRUNG_TAM_WEB_DIST=/opt/banin/app/ui/web/dist',
        f'  - TRUNG_TAM_KHO_TEP={hien(tmp_path / "la_tep")}: không phải thư mục{VAN_CHAY}không nhận, không mở được tệp hồ sơ. Ví dụ: '
        'TRUNG_TAM_KHO_TEP=/var/lib/banin/kho_tep',
        f'  - TRUNG_TAM_KHO_DRIVE_TOKEN={hien(tmp_path / "khong_co.json")}: không có tệp này{VAN_CHAY}không dùng được Drive: tệp đã dọn khỏi '
        'đĩa không tải lại được, Google Sheet không mở được. Ví dụ: TRUNG_TAM_KHO_DRIVE_TOKEN=/etc/banin/sao_luu_drive.json',
        f'  - TRUNG_TAM_BAN_APP={hien(tmp_path / "la_tep")}: không phải thư mục{VAN_CHAY}app không tự cập nhật được. Ví dụ: '
        'TRUNG_TAM_BAN_APP=/var/lib/banin/ban_app',
        f'  - TRUNG_TAM_GOI_MA={hien(tmp_path / "la_tep")}: không phải thư mục{VAN_CHAY}app không cập nhật được gói mã. Ví dụ: '
        'TRUNG_TAM_GOI_MA=/var/lib/banin/goi_ma']
    for ten, vi_sao in (('hong.json', 'tệp không phải JSON'), ('mang.json', 'tệp không phải JSON của token')):
        mt(KHO_DRIVE_TOKEN=tmp_path / ten, KHO_TEP=tmp_path, WEB_DIST=tmp_path, BAN_APP=tmp_path, GOI_MA=tmp_path)
        ch, loi, _ = _khoi_dong(caplog)
        loi = [x for x in loi if str(tmp_path) in x]
        assert ch.drive_token == str(tmp_path / ten) and len(loi) == 1 and loi[0].count('\n') == 1
        assert f'{hien(tmp_path / ten)}: {vi_sao}{VAN_CHAY}không dùng được Drive' in loi[0]   # _hien cắt 120 ký tự: tmp_path hosted dài, tên tệp bị cắt mất


def test_thieu_quyen_o_thu_muc_cha_khong_bao_la_chua_co(mt, tmp_path, caplog, monkeypatch):
    """stat hỏng vì thiếu quyền (người dùng dịch vụ không đi qua được thư mục cha) là ĐÁNG NGỜ "không truy cập được", không phải câu
    nhắc "chưa có thư mục này" (Path.exists() trả False cho cả hai) — và vẫn không dừng (rà soát PR #801)."""
    cam, that = str(tmp_path / 'cam'), os.stat

    def stat_gia(duong, *a, **k):
        if str(duong).startswith(cam):
            raise PermissionError(13, 'Permission denied', str(duong))
        return that(duong, *a, **k)
    monkeypatch.setattr(os, 'stat', stat_gia)
    mt(KHO_TEP=tmp_path / 'cam' / 'kho', KHO_DRIVE_TOKEN=tmp_path / 'cam' / 'token.json', WEB_DIST=tmp_path / 'cam' / 'dist')
    ch, loi, nhac = _khoi_dong(caplog)
    assert ch.file_store == str(tmp_path / 'cam' / 'kho') and not nhac
    assert loi[0].startswith('Cấu hình máy chủ trung tâm ĐÁNG NGỜ 3 biến') and 'chưa có' not in loi[0] and 'không có tệp' not in loi[0]
    assert loi[0].count(f': không truy cập được đường dẫn này (thiếu quyền ở thư mục cha?){VAN_CHAY}') == 3
    mt(KHO_TEP=tmp_path / 'chua_co', KHO_DRIVE_TOKEN='', WEB_DIST='')                # không có thật: vẫn chỉ là câu nhắc
    assert _khoi_dong(caplog)[1:] == ([], [f'cấu hình: TRUNG_TAM_KHO_TEP={tmp_path / "chua_co"}: chưa có thư mục này'])


def test_co_noi_bo_nang_dang_ngo_thanh_dung(mt, tmp_path, monkeypatch):
    """DANG_NGO_LA_DUNG = True (bật sau khi lệnh in cấu hình trên máy chủ thật sạch): nhóm ĐÁNG NGỜ dừng như nhóm SAI; câu nhắc nhẹ
    (thư mục chưa có, tên lạ) vẫn không dừng."""
    mt(HAN_PHIEN_NGAY='0', WEB_GOC='banin.id.vn', GOOGLE_WEB_CLIENT_ID='web-thu', KHO_DRIVE_TOKEN=tmp_path / 'khong_co.json',
       KHO_TEP=tmp_path / 'chua_co', XYZ='1')
    assert Config.from_env(start=True).session_days == 0
    monkeypatch.setattr(CH, 'SUSPICIOUS_IS_TRUE', True)
    assert _dung().startswith('Cấu hình máy chủ trung tâm sai 2 biến')
    cau = _dung(khoi_dong=True)
    assert cau.startswith('Cấu hình máy chủ trung tâm sai 3 biến') and 'TRUNG_TAM_KHO_DRIVE_TOKEN' in cau and 'KHO_TEP=' not in cau
    mt(HAN_PHIEN_NGAY='30', WEB_GOC='https://banin.id.vn', KHO_DRIVE_TOKEN='')
    assert Config.from_env(start=True).file_store == str(tmp_path / 'chua_co')


# ---------------------------------------------------------------------------------------------------------------- nhắc nhẹ (mức WARNING)
def test_thu_muc_chua_co_va_ban_dung_thieu_chi_nhac(mt, tmp_path, caplog):
    """Kho tệp / bản app / gói mã chưa có thư mục (được tạo khi ghi lần đầu, máy dev), bản dựng chưa có thư mục hay chưa có index.html
    (bản web trả 404 khong_co — test_web.py), bản dựng của bản trước chưa có: máy chủ vẫn chạy như trước, nhật ký có dòng nhắc."""
    (tmp_path / 'token.json').write_text('{"refresh_token": "x"}', encoding='utf-8')
    (tmp_path / 'dist').mkdir()
    mt(KHO_DRIVE_TOKEN=tmp_path / 'token.json', KHO_TEP=tmp_path / 'kho', BAN_APP=tmp_path / 'app_version_dir', GOI_MA=tmp_path / 'package_dir',
       WEB_DIST=tmp_path / 'dist', WEB_DIST_CU=tmp_path / 'cu')
    ch, loi, nhac = _khoi_dong(caplog)
    assert (ch.file_store, ch.old_web_dist) == (str(tmp_path / 'kho'), str(tmp_path / 'cu')) and not loi
    assert nhac == [f'cấu hình: TRUNG_TAM_KHO_TEP={tmp_path / "kho"}: chưa có thư mục này',
                    f'cấu hình: TRUNG_TAM_BAN_APP={tmp_path / "app_version_dir"}: chưa có thư mục này',
                    f'cấu hình: TRUNG_TAM_GOI_MA={tmp_path / "package_dir"}: chưa có thư mục này',
                    f'cấu hình: TRUNG_TAM_WEB_DIST={tmp_path / "dist"}: thư mục chưa có index.html — bản web báo chưa có bản dựng']
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger='trung_tam.cau_hinh'):
        Config.from_env()                                  # lệnh dòng lệnh: không ghi gì vào nhật ký
    assert not caplog.records
    mt(WEB_DIST=tmp_path / 'chua_dung')
    _, _, loi, dang_ngo, canh_bao = CH.read_table(start=True)
    assert not loi and not dang_ngo and len(canh_bao) == 4 and canh_bao[0] == f'TRUNG_TAM_WEB_DIST={tmp_path / "chua_dung"}: chưa có thư mục này'


def test_cap_thieu_chi_nhac(mt, tmp_path):
    """Biến đi theo cặp mà thiếu một bên: trước đây chạy được (Drive chỉ cho Google Sheet…) nên chỉ nhắc."""
    mt(KHO_DRIVE_TOKEN=tmp_path / 't.json')
    assert 'Đặt TRUNG_TAM_KHO_DRIVE_TOKEN mà thiếu TRUNG_TAM_KHO_TEP' in CH.read_table()[4][0]
    mt(KHO_DRIVE_TOKEN='', KHO_TEP_TRAN_GB='5', WEB_GOC='https://banin.id.vn')
    _, _, loi, dang_ngo, canh_bao = CH.read_table()
    assert not loi and not dang_ngo
    assert [c.split(':')[0] for c in canh_bao] == ['Đặt TRUNG_TAM_KHO_TEP_TRAN_GB mà thiếu TRUNG_TAM_KHO_DRIVE_TOKEN',
                                                   'Đặt TRUNG_TAM_WEB_GOC mà thiếu TRUNG_TAM_GOOGLE_WEB_CLIENT_ID']


def test_bien_la_chi_nhac(mt, caplog):
    mt(KHO_TEPP='/var/lib/banin/kho_tep', XYZ='1', PHU_RUST='0', SO_NEN_CU='1', PHIEN='chuoi-phien-kin', KHOA_THO='khoa-kin', DB_THU=DB)
    ch, loi, nhac = _khoi_dong(caplog)
    assert ch.file_store == '' and not loi
    assert nhac == ['cấu hình: TRUNG_TAM_KHO_TEPP: không có biến nào tên này — máy chủ bỏ qua (có phải TRUNG_TAM_KHO_TEP?)',
                    'cấu hình: TRUNG_TAM_XYZ: không có biến nào tên này — máy chủ bỏ qua']


def test_gia_tri_la_chi_nhac(mt, monkeypatch):
    """Cổng bằng / lớn hơn số kết nối của bể (PR #790), số âm, không có client ID, nguồn gốc viết sai: chạy như trước + dòng nhắc."""
    from trung_tam import csdl
    be = csdl.create_db_engine('postgresql+psycopg://x/y').pool
    assert CH.POOL_CONNECTION_COUNT == be.size() + be._max_overflow
    mt(YEU_CAU_CUNG_LUC=CH.POOL_CONNECTION_COUNT, BAN_TOI_THIEU='-1', CHO_CONG_GIAY='-2', NGUON_GOC='https://a.example/, tauri.localhost, *, https://[')
    monkeypatch.setattr(CH, 'default_client_id', lambda: ())
    gia_tri, _, loi, dang_ngo, canh_bao = CH.read_table()
    assert not loi and not dang_ngo and (gia_tri['max_concurrent_requests'], gia_tri['min_app_version'], gia_tri['gate_wait_seconds']) == (10, -1, -2)
    assert gia_tri['origins'] == CH.APP_ORIGINS      # #1034: các nguồn lạ bị lọc, về mặc định
    assert [c.split(':')[0] for c in canh_bao] == [
        'TRUNG_TAM_YEU_CAU_CUNG_LUC=10', 'TRUNG_TAM_BAN_TOI_THIEU=-1', 'TRUNG_TAM_CHO_CONG_GIAY=-2',
        'TRUNG_TAM_NGUON_GOC có "https', 'TRUNG_TAM_NGUON_GOC có "tauri.localhost"', 'TRUNG_TAM_NGUON_GOC có "*"', 'TRUNG_TAM_NGUON_GOC có "https', 'Không có client ID Google nào (TRUNG_TAM_GOOGLE_CLIENT_IDS, '
        'TRUNG_TAM_GOOGLE_WEB_CLIENT_ID trống và không có .secrets/google_client.json) — không ai đăng nhập mới được']
    mt(YEU_CAU_CUNG_LUC='0')
    gia_tri, _, loi, dang_ngo, canh_bao = CH.read_table()
    assert not loi and gia_tri['max_concurrent_requests'] == 1 and canh_bao[0] == 'TRUNG_TAM_YEU_CAU_CUNG_LUC=0: nhỏ hơn 1, tính là 1'   # như mã cũ


# ------------------------------------------------------------------------------------------------------------------ bí mật, lệnh in
def test_tom_tat_ket_noi_khong_lo_mat_khau():
    assert CH.connection_summary(DB) == 'postgresql+psycopg · máy 127.0.0.1:5433 · CSDL banin_thu'
    assert CH.connection_summary('postgresql+psycopg:///banin?host=/var/run/postgresql') == 'postgresql+psycopg · máy /var/run/postgresql · CSDL banin'
    for kho in ('postgresql://u:Mat/Khau@may/csdl', 'postgresql://u:Mat#Khau@may/csdl', 'postgresql://u:Mat?Khau@may/csdl',
                'postgresql://u:12/Khau@may/csdl', 'Mat Khau', 'postgresql://u:Khau@may:cong/csdl'):
        assert 'Khau' not in CH.connection_summary(kho), kho


def test_bi_mat_khong_lot_vao_thong_bao_nhat_ky_va_lenh_in(mt, tmp_path, capsys, caplog):
    """Mật khẩu / người dùng của chuỗi kết nối, chuỗi phiên, khóa thợ không có trong câu lỗi, khối nhật ký hay kết quả lệnh in; token
    Drive chỉ hiện đường dẫn + đọc được hay không."""
    (tmp_path / 'token.json').write_text('{"refresh_token": "TokenRatKin"}', encoding='utf-8')
    mt(DB_THU=DB.replace('banin_thu', 'banin_thu2'), PHIEN='ChuoiPhienKin', KHOA_THO='KhoaThoKin', KHO_DRIVE_TOKEN=tmp_path / 'token.json',
       KHO_TEP=tmp_path, HAN_PHIEN_NGAY='0')
    _, loi, _ = _khoi_dong(caplog)
    assert CH.main([]) == 2                                      # chỉ có dòng ĐÁNG NGỜ
    ra = capsys.readouterr().out
    mt(BAN_TOI_THIEU='hai trăm')
    cau = _dung(khoi_dong=True)
    assert CH.main([]) == 1                                      # có biến SAI
    ra_sai = capsys.readouterr().out
    for kin in ('MatKhauRatKin', 'nguoi_thu', 'ChuoiPhienKin', 'KhoaThoKin', 'TokenRatKin'):
        assert kin not in cau and kin not in ra and kin not in ra_sai and kin not in loi[0]
    assert '  TRUNG_TAM_DB_URL = postgresql+psycopg · máy 127.0.0.1:5433 · CSDL banin_thu   [biến môi trường]' in ra
    assert '  TRUNG_TAM_DB_THU = postgresql+psycopg · máy 127.0.0.1:5433 · CSDL banin_thu2   [biến môi trường] — đọc tại tests/' in ra
    assert '  TRUNG_TAM_PHIEN = (đã đặt — ẩn)   [biến môi trường] — đọc tại trung_tam/day_len.py' in ra
    assert f'  TRUNG_TAM_KHO_DRIVE_TOKEN = {tmp_path / "token.json"} (đọc được)   [biến môi trường]' in ra
    assert f'  TRUNG_TAM_KHO_TEP = {tmp_path} (có, ghi được)   [biến môi trường]' in ra
    assert '  TRUNG_TAM_HAN_PHIEN_NGAY = 0   [biến môi trường]' in ra and '  TRUNG_TAM_HAN_PHIEN_WEB_GIO = 168   [mặc định]' in ra
    assert 'SAI (' not in ra and ra.rstrip().splitlines()[-3:] == [
        'ĐÁNG NGỜ (máy chủ vẫn chạy nhưng có chức năng hỏng hoặc chạy khác ý) — 1 dòng:',
        f'  - TRUNG_TAM_HAN_PHIEN_NGAY=0: ngoài khoảng từ 1 đến 36500{VAN_CHAY}phiên đăng nhập của app hết hạn ngay lúc tạo hoặc đăng nhập '
        'lỗi. Ví dụ: TRUNG_TAM_HAN_PHIEN_NGAY=30',
        'Cấu hình dùng được, còn dòng ĐÁNG NGỜ — sửa trước khi đưa bản lên / khởi động lại.']
    assert '  TRUNG_TAM_BAN_TOI_THIEU = (sai — xem cuối)   [biến môi trường]' in ra_sai
    assert ('SAI (máy chủ sẽ không khởi động) — 1 biến:\n  - TRUNG_TAM_BAN_TOI_THIEU=hai trăm: phải là số nguyên, không kèm chữ hay đơn vị. '
            'Ví dụ: TRUNG_TAM_BAN_TOI_THIEU=200\nĐÁNG NGỜ (') in ra_sai
    assert ra_sai.rstrip().endswith('Cấu hình SAI — sửa các dòng SAI rồi chạy lại.')


def test_lenh_in_ma_thoat_va_bang_tai_lieu(mt, capsys):
    assert CH.main([]) == 0
    ra = capsys.readouterr().out
    assert ra.startswith('Cấu hình máy chủ trung tâm đang hiệu lực — biến môi trường trước, rồi ')
    assert 'SAI (' not in ra and 'ĐÁNG NGỜ (' not in ra and ra.rstrip().endswith('Cấu hình hợp lệ.')
    mt(YEU_CAU_CUNG_LUC='12')
    assert CH.main([]) == 2                                      # dòng nhắc cũng thuộc nhóm ĐÁNG NGỜ của lệnh in
    assert ('ĐÁNG NGỜ (máy chủ vẫn chạy nhưng có chức năng hỏng hoặc chạy khác ý) — 1 dòng:\n  - TRUNG_TAM_YEU_CAU_CUNG_LUC=12: bằng / lớn '
            'hơn 10 kết nối của bể CSDL') in capsys.readouterr().out
    assert CH.main(['--bang-tai-lieu']) == 0
    assert capsys.readouterr().out.rstrip('\n') == CH.markdown_table()


def test_tao_ung_dung_kiem_nhu_luc_khoi_dong(mt, tmp_path, caplog):
    """Nơi dựng app từ môi trường (python -m trung_tam, máy chủ thử của test): biến SAI thì dừng trước khi nối CSDL; token Drive không có
    thì app vẫn dựng được (như mã cũ) kèm khối ERROR."""
    from trung_tam.ung_dung import create_app
    mt(KHO_DRIVE_TOKEN=tmp_path / 'khong_co.json', KHO_TEP=tmp_path)
    with caplog.at_level(logging.WARNING, logger='trung_tam.cau_hinh'):
        app = create_app()
    assert Path(app.state.config.drive_token).name == 'khong_co.json' and app.state.drive_store is not None
    bao = [r for r in caplog.records if r.name == 'trung_tam.cau_hinh']
    assert [r.levelno for r in bao] == [logging.ERROR] and 'TRUNG_TAM_KHO_DRIVE_TOKEN' in bao[0].getMessage()
    mt(CHO_CONG_GIAY='mười lăm')
    with pytest.raises(SystemExit) as e:
        create_app()
    assert 'TRUNG_TAM_CHO_CONG_GIAY=mười lăm: phải là số, không kèm chữ hay đơn vị' in str(e.value)
