"""Ghi sổ theo dõi ở nền trong lúc rà soát (09/11/2026, người dùng chốt: không chờ Bước 5): ui/core/so_nen.TrackerUpdateScheduler gom nhịp, chạy lại
khi có lần lưu mới, hoãn khi Bước 4/5 đang chạy; câu trạng thái; Bước 5 --chi-cap-nhat-so chỉ ghi sổ cho hồ sơ đã rà soát hết dòng,
không xuất báo cáo, ghi tóm tắt update_number.json. Chỉ dữ liệu giả."""

import json
import sys
import threading
import time
from pathlib import Path

import pytest

import config
from conftest import load_script
from ocr import review

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import so_nen  # noqa: E402
from test_ocr_theo_don_vi import P, _bang, _chay, _chuan_bi  # noqa: E402
from test_thon import _o, _so  # noqa: E402


def _cho(dk, giay=3):
    t0 = time.time()
    while not dk() and time.time() - t0 < giay:
        time.sleep(0.01)
    assert dk(), 'chờ quá lâu'


# ---------------------------------------------------------------- TrackerUpdateScheduler
DB = 't/p'


def _chot(phien, dia_ban=DB):
    return {'dia_ban': dia_ban, 'root': '', 'log': ''}


def _bo(chay, gom_giay):
    """Bộ ghi với chốt giả (địa bàn DB): test không phụ thuộc địa bàn đang chọn của tiến trình."""
    return so_nen.TrackerUpdateScheduler(runner=chay, debounce_seconds=gom_giay, snapshot_fn=_chot)


def test_gom_nhip_nhieu_lan_luu_mot_lan_chay():
    goi = []
    bo = _bo(lambda phien, rs, ch: goi.append((phien, rs)) or 0, 0.1)
    bo.schedule('p1', 'bang_a')
    bo.schedule('p1', 'bang_b')                         # lần lưu thứ hai trong nhịp: dời giờ, không chạy hai lần
    assert bo.status('p1', DB)['cho'] and not goi
    _cho(lambda: bo.status('p1', DB)['xong_luc'] is not None)
    tt = bo.status('p1', DB)
    assert goi == [('p1', 'bang_b')] and tt['ma_thoat'] == 0 and not tt['cho'] and not tt['dang_chay'] and tt['loi'] == ''
    assert bo.status('khac', DB) == {'cho': False, 'dang_chay': False, 'hen_luc': None, 'xong_luc': None, 'ma_thoat': None, 'loi': ''}


def test_luu_trong_luc_dang_chay_thi_chay_lai_sau():
    goi, mo = [], threading.Event()

    def chay(phien, rs, ch):
        goi.append(rs)
        mo.wait(3)
        return 0
    bo = _bo(chay, 0.05)
    bo.schedule('p1', 'a')
    _cho(lambda: bo.status('p1', DB)['dang_chay'])
    bo.schedule('p1', 'b')                              # đang chạy: ghi nhớ, không hẹn giờ mới
    assert not bo.status('p1', DB)['cho']
    mo.set()
    _cho(lambda: goi == ['a', 'b'])
    _cho(lambda: not bo.status('p1', DB)['dang_chay'] and not bo.status('p1', DB)['cho'])


def test_hoan_khi_buoc_4_5_dang_chay_tren_phien():
    goi, ban = [], [True, False]
    bo = _bo(lambda p, rs, ch: goi.append(p) or 0, 0.05)
    bo.schedule('p1', 'a', busy=lambda: ban.pop(0) if ban else False)
    _cho(lambda: goi == ['p1'])                    # lần tới giờ đầu bị hoãn một nhịp rồi mới chạy
    assert ban == []


def test_loi_tao_tien_trinh_ghi_vao_trang_thai():
    def chay(p, rs, ch):
        raise OSError('không có python')
    bo = _bo(chay, 0.05)
    bo.schedule('p1')
    _cho(lambda: bo.status('p1', DB)['xong_luc'] is not None)
    tt = bo.status('p1', DB)
    assert tt['ma_thoat'] is None and tt['loi'].startswith('OSError')
    assert so_nen.status_message(tt, None) == 'Sổ theo dõi: lần ghi nền không chạy được — xem log/cap_nhat_so.log của phiên'
    bo.stop()


def test_stop_cancels_schedule():
    goi = []
    bo = _bo(lambda p, rs, ch: goi.append(p) or 0, 0.1)
    bo.schedule('p1')
    bo.stop()
    time.sleep(0.2)
    assert not goi and not bo.status('p1', DB)['cho']


def test_snapshot_taken_at_schedule_not_at_run(dia_ban_tam, tmp_path):
    """Lỗi 10/11/2026: địa bàn / thư mục log tính lúc CHẠY (60 s sau) — đổi địa bàn trong lúc chờ thì lệnh nền ghi sổ địa bàn mới với
    bảng của địa bàn cũ. Nay chốt lúc hẹn; trạng thái khóa theo (địa bàn, phiên)."""
    goi, mo = [], threading.Event()

    def chay(phien, rs, ch):
        mo.wait(3)
        goi.append((phien, rs, ch))
        return 0
    bo = so_nen.TrackerUpdateScheduler(runner=chay, debounce_seconds=0.05)
    bo.schedule('p1', 'bang_t_p')
    log_tp = config.batch_folder('p1')['LOG']
    config.create_locality('t', 'q', root=tmp_path)
    config.set_locality('t/q', root=tmp_path, root_template=config.PROJECT_ROOT)       # đổi địa bàn trong lúc chờ
    mo.set()
    _cho(lambda: goi)
    assert goi == [('p1', 'bang_t_p', {'dia_ban': 't/p', 'root': str(tmp_path), 'log': str(log_tp)})]
    _cho(lambda: bo.status('p1', 't/p')['xong_luc'] is not None)
    assert bo.status('p1')['xong_luc'] is None                                # địa bàn đang chọn (t/q): phiên p1 chưa hẹn gì


def test_hai_dia_ban_cung_ma_phien_khong_lan_nhau():
    goi, db = [], ['t/a']
    bo = so_nen.TrackerUpdateScheduler(runner=lambda p, rs, ch: goi.append((ch['dia_ban'], rs)) or 0, debounce_seconds=0.05,
                         snapshot_fn=lambda p: _chot(p, db[0]))
    bo.schedule('p1', 'bang_a')
    db[0] = 't/b'
    bo.schedule('p1', 'bang_b')                         # khác địa bàn: không dời / đè lần hẹn của t/a
    _cho(lambda: len(goi) == 2)
    assert sorted(goi) == [('t/a', 'bang_a'), ('t/b', 'bang_b')]


def test_chua_chon_dia_ban_khong_hen():
    bo = so_nen.TrackerUpdateScheduler(runner=lambda *a: 0, debounce_seconds=0.05, snapshot_fn=lambda p: None)
    bo.schedule('p1')
    assert not bo.status('p1', DB)['cho']


def test_capture_snapshot_uses_current_config_after_reload(monkeypatch, tmp_path):
    """Lỗi 10/11/2026: so_nen ở BO_QUA của core/nap_lai nên `paths.config` của nó là bản config TRƯỚC lần nạp lại — đổi địa bàn sau đó
    thì ghi sổ nền vẫn theo địa bàn cũ. Nay đọc config hiện hành trong sys.modules."""
    from types import SimpleNamespace
    moi = SimpleNamespace(LOCALITY='x/moi', DATA_ROOT=tmp_path, batch_folder=lambda ma: {'LOG': tmp_path / ma / 'log'})
    monkeypatch.setitem(sys.modules, 'config', moi)
    assert so_nen.capture_snapshot('p1') == {'dia_ban': 'x/moi', 'root': str(tmp_path), 'log': str(tmp_path / 'p1' / 'log')}
    moi.LOCALITY = ''
    assert so_nen.capture_snapshot('p1') is None


def test_tien_trinh_con_treo_bi_dung_co_dang_chay_tat(monkeypatch, tmp_path):
    """Lỗi 10/11/2026: subprocess.run không timeout — tiến trình con treo thì cờ dang_chay bật mãi, sổ không bao giờ được ghi nền nữa."""
    import subprocess
    nhan = {}

    def run_gia(cmd, **kw):
        nhan.update(kw)
        raise subprocess.TimeoutExpired(cmd, kw.get('timeout'))
    monkeypatch.setattr(so_nen.subprocess, 'run', run_gia)
    bo = so_nen.TrackerUpdateScheduler(debounce_seconds=0.05, snapshot_fn=lambda p: {'dia_ban': DB, 'root': str(config.DATA_ROOT), 'log': str(tmp_path)})
    bo.schedule('p1')
    _cho(lambda: bo.status('p1', DB)['xong_luc'] is not None)
    tt = bo.status('p1', DB)
    assert nhan['timeout'] == so_nen.RUN_TIMEOUT_SECONDS and not tt['dang_chay'] and 'quá' in tt['loi'] and tt['ma_thoat'] is None
    assert '--- đã dừng: chạy quá' in (tmp_path / so_nen.LOG_FILE).read_text(encoding='utf-8')
    assert so_nen.status_message(tt, None).startswith('Sổ theo dõi: lần ghi nền không chạy được')


def test_system_exit_trong_luong_hen_khong_de_co_dang_chay():
    def chay(p, rs, ch):
        raise SystemExit('✗ Chưa chọn địa bàn')
    bo = _bo(chay, 0.05)
    bo.schedule('p1')
    _cho(lambda: bo.status('p1', DB)['xong_luc'] is not None)
    tt = bo.status('p1', DB)
    assert not tt['dang_chay'] and tt['loi'].startswith('SystemExit')


def test_status_message():
    nghi = {'cho': False, 'dang_chay': False, 'hen_luc': None, 'xong_luc': None, 'ma_thoat': 0, 'loi': ''}
    assert so_nen.status_message({**nghi, 'dang_chay': True}, None) == 'Sổ theo dõi: đang ghi…'
    assert so_nen.status_message({**nghi, 'cho': True}, None, debounce_seconds=45) == 'Sổ theo dõi: ghi sau 45 giây kể từ lần lưu cuối'
    assert so_nen.status_message({**nghi, 'ma_thoat': 1}, None).startswith('Sổ theo dõi: lần ghi nền không chạy được')
    assert so_nen.status_message(nghi, None) is None
    tt = {'thoi_gian': '2026-11-09T08:05:00', 'ho_so_cho': ['HS2'],
          'cap_nhat_so': {'danh_dau': 2, 'da_co': 1, 'khong_co': 0, 'xung_dot': 0, 'khong_ap_dung': 0, 'them': 1, 'ghi_chu': 0, 'thieu_vw': 1}}
    assert so_nen.status_message(nghi, tt) == ('Sổ theo dõi 08:05: 2 thửa đánh dấu, 1 đã có từ trước, 1 thêm vào HỒ SƠ OCR, 1 dòng thiếu V/W'
                                               ' · 1 hồ sơ chờ kiểm hết dòng')
    assert so_nen.status_message(nghi, {**tt, 'cap_nhat_so': {'loi': 'PermissionError'}}) == \
        'Sổ theo dõi 08:05: không ghi được, sổ đang mở trong Excel — đóng Excel, lần lưu sau sẽ ghi · 1 hồ sơ chờ kiểm hết dòng'
    assert so_nen.status_message(nghi, {**tt, 'cap_nhat_so': {'loi': 'OldRegisterStructure'}}).endswith(
        'sổ còn cấu trúc cũ — chạy Bước 1 (Phân loại) một lần · 1 hồ sơ chờ kiểm hết dòng')
    assert so_nen.status_message(nghi, {**tt, 'ho_so_cho': [], 'cap_nhat_so': {'bo_qua': 'khong_co_dong'}}) == \
        'Sổ theo dõi 08:05: chưa có hồ sơ nào kiểm hết dòng'
    assert so_nen.status_message(nghi, {**tt, 'cap_nhat_so': {'bo_qua': 'chua_co_so'}}) == 'Sổ theo dõi 08:05: chưa có sổ theo dõi (Bước 1 phân loại tạo sổ)'


def test_read_summary_missing(dia_ban_tam):
    assert so_nen.read_summary('khong_co_phien') is None
    assert so_nen.scheduler() is so_nen.scheduler()


# ---------------------------------------------------------------- Bước 5 --chi-cap-nhat-so
@pytest.fixture
def b4():
    return load_script('4_ocr_processor.py')


def _b5(monkeypatch, capsys, *tham_so):
    b5 = load_script('5_export_ocr_report.py')
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    monkeypatch.setattr(sys, 'argv', ['5_export_ocr_report.py', '--dia-ban', 't/p', *tham_so])
    capsys.readouterr()
    b5.main()
    return capsys.readouterr().out


def test_ho_so_chua_kiem_het():
    b5 = load_script('5_export_ocr_report.py')
    rows = [{'_ma_ho_so': 'A', '_ly_do_chua_dat': ''}, {'_ma_ho_so': 'A', '_ly_do_chua_dat': 'Chưa kiểm; Thiếu C'},
            {'_ma_ho_so': 'B', '_ly_do_chua_dat': 'Thiếu D'},                      # đã kiểm nhưng thiếu: không chặn hồ sơ
            {'_ma_ho_so': 'C', '_ly_do_chua_dat': 'Trạng thái "Da kiem" không hợp lệ (chỉ nhận …)'}]
    assert b5.dossier_pending_check_exhausted(rows) == {'A', 'C'}


def test_buoc5_chi_cap_nhat_so(b4, dia_ban_tam, monkeypatch, capsys):
    """Hai hồ sơ: HS1 một dòng Đã kiểm → ghi sổ; HS2 dòng máy Đã kiểm + dòng tay Chưa kiểm → chờ. Không tạo báo cáo, không cần mẫu.
    Kiểm dòng tay xong chạy lại → HS2 vào sổ; tóm tắt ghi đè."""
    from ocr import ingest
    _chuan_bi(b4, monkeypatch, [])
    ingest.save_upload([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t')), ('HS2 - GCN.pdf', P('2g')), ('HS2 - GT.pdf', P('2t'))],
                       config.ocr_source_folder('An Đức'))
    _chay(b4, monkeypatch, capsys, '--don-vi', 'An Đức')
    td = config.batch_folder('ocr_an_duc')
    review.update_review(td['REVIEW'], {'HS1#1': {'_trang_thai': review.STATUS_DONE, 'V': '5', 'W': '12'},
                                         'HS2#1': {'_trang_thai': review.STATUS_DONE, 'V': '5', 'W': '13'}},
                         new_rows=[{'_ma_ho_so': 'HS2', 'H': 'NGUYEN THI B', '_trang_thai': review.STATUS_PENDING}])
    so = _so(dia_ban_tam, '5_12', '5_13')
    monkeypatch.setattr(config, 'EXCEL_OCR_TEMPLATE', td['BATCH'] / 'khong_co_mau.xlsx')     # không cần mẫu báo cáo

    out = _b5(monkeypatch, capsys, '--dot', 'ocr_an_duc', '--chi-cap-nhat-so')
    assert 'không kiểm mẫu, không xuất báo cáo' in out and 'Ghi sổ cho 1 dòng đạt chuẩn của 1 hồ sơ' in out, out[-2000:]
    assert '1 hồ sơ còn dòng chưa kiểm — chờ lần sau: HS2' in out and 'Đánh dấu 1 thửa "Đã thu GCN"' in out, out[-2000:]
    assert not list(td['REPORT'].glob('*.xlsx')) if td['REPORT'].exists() else True
    assert not list(td['LOG'].glob('*_kiem.json'))
    tt = json.loads((td['LOG'] / 'cap_nhat_so.json').read_text(encoding='utf-8'))
    assert tt['batch_id'] == 'ocr_an_duc' and tt['dong'] == 1 and tt['ho_so'] == ['HS1'] and tt['ho_so_cho'] == ['HS2']
    assert tt['cap_nhat_so']['danh_dau'] == 1 and tt['cap_nhat_so']['thieu_vw'] == 0
    assert so_nen.read_summary('ocr_an_duc') == tt
    assert _o(so, '5_12', 'Hồ sơ GCN/GT') == 'HS1' and _o(so, '5_13', 'Đã thu GCN') == 'Chưa'

    tay = next(i for i in _bang(td['REVIEW']) if i.startswith('HS2#tay'))
    review.update_review(td['REVIEW'], {tay: {'_trang_thai': review.STATUS_REJECTED}})         # Loại bỏ cũng là đã rà soát xong
    out = _b5(monkeypatch, capsys, '--dot', 'ocr_an_duc', '--chi-cap-nhat-so')
    assert 'Ghi sổ cho 2 dòng đạt chuẩn của 2 hồ sơ' in out and 'chờ lần sau' not in out, out[-2000:]
    tt = json.loads((td['LOG'] / 'cap_nhat_so.json').read_text(encoding='utf-8'))
    assert tt['ho_so'] == ['HS1', 'HS2'] and tt['ho_so_cho'] == [] and tt['cap_nhat_so']['danh_dau'] == 1 and tt['cap_nhat_so']['da_co'] == 1
    assert _o(so, '5_13', 'Hồ sơ GCN/GT') == 'HS2' and _o(so, '5_13', 'Phiên GCN/GT') == 'ocr_an_duc'


def test_buoc5_chi_cap_nhat_so_khong_co_dong_va_so_mo_excel(b4, dia_ban_tam, monkeypatch, capsys):
    """Chưa hồ sơ nào kiểm hết → không mở sổ, tóm tắt bo_qua; sổ không ghi được (PermissionError) → tóm tắt ghi lỗi, mã thoát vẫn 0."""
    from ocr import ingest
    _chuan_bi(b4, monkeypatch, [])
    ingest.save_upload([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t'))], config.ocr_source_folder('An Đức'))
    _chay(b4, monkeypatch, capsys, '--don-vi', 'An Đức')
    td = config.batch_folder('ocr_an_duc')
    so = _so(dia_ban_tam, '5_12')
    out = _b5(monkeypatch, capsys, '--dot', 'ocr_an_duc', '--chi-cap-nhat-so')
    tt = json.loads((td['LOG'] / 'cap_nhat_so.json').read_text(encoding='utf-8'))
    assert 'Không có dòng để ghi sổ' in out and tt['cap_nhat_so'] == {'bo_qua': 'khong_co_dong'} and tt['ho_so_cho'] == ['HS1']
    assert so_nen.status_message({'cho': False, 'dang_chay': False, 'ma_thoat': 0, 'loi': ''}, tt).endswith(
        'chưa có hồ sơ nào kiểm hết dòng · 1 hồ sơ chờ kiểm hết dòng')

    review.update_review(td['REVIEW'], {'HS1#1': {'_trang_thai': review.STATUS_DONE, 'V': '5', 'W': '12'}})
    T = load_script('2_gcn_tracker.py')

    def khoa(*a, **k):
        raise PermissionError('đang mở trong Excel')
    monkeypatch.setattr(T, 'mark_collected', khoa)
    out = _b5(monkeypatch, capsys, '--dot', 'ocr_an_duc', '--chi-cap-nhat-so')
    tt = json.loads((td['LOG'] / 'cap_nhat_so.json').read_text(encoding='utf-8'))
    assert 'Không ghi được sổ' in out and tt['cap_nhat_so'] == {'loi': 'PermissionError'} and tt['dong'] == 1
    assert _o(so, '5_12', 'Đã thu GCN') == 'Chưa'


@pytest.mark.ma_nguon
def test_run_export_script_real_subprocess(b4, dia_ban_tam, monkeypatch, capsys, tmp_path):
    """Đường thật của so_nen._run_export_script: tiến trình con python chạy Bước 5 --chi-cap-nhat-so trên địa bàn tạm (gốc data qua
    GTDD_DATA_ROOT như bộ chạy kho), log ghi dot/<phiên>/log/update_number.log, tóm tắt json, sổ được đánh dấu, mã thoát 0."""
    from ocr import ingest
    _chuan_bi(b4, monkeypatch, [])
    ingest.save_upload([('HS1 - GCN.pdf', P('1g')), ('HS1 - GT.pdf', P('1t'))], config.ocr_source_folder('An Đức'))
    _chay(b4, monkeypatch, capsys, '--don-vi', 'An Đức')
    td = config.batch_folder('ocr_an_duc')
    review.update_review(td['REVIEW'], {'HS1#1': {'_trang_thai': review.STATUS_DONE, 'V': '5', 'W': '12'}})
    so = _so(dia_ban_tam, '5_12')
    monkeypatch.setenv(config.DATA_ROOT_ENV, str(tmp_path))          # tiến trình con trỏ gốc data/ vào cây tạm
    ma = so_nen._run_export_script('ocr_an_duc', td['REVIEW'])
    log = (td['LOG'] / so_nen.LOG_FILE).read_text(encoding='utf-8')
    assert ma == 0, log
    assert log.startswith('# ') and '--chi-cap-nhat-so' in log.splitlines()[0] and 'Đánh dấu 1 thửa "Đã thu GCN"' in log, log
    assert so_nen.read_summary('ocr_an_duc')['cap_nhat_so']['danh_dau'] == 1
    assert _o(so, '5_12', 'Hồ sơ GCN/GT') == 'HS1'
