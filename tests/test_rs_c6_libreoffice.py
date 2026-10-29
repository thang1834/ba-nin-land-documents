"""Rà soát C6 — LibreOffice headless và thư mục tạm của excel_io (T11-101, T4-110, T8-211, T4-111). Chép từ hunter T4a / T11 / T8b.

- T4-110 / T11-101: mọi lệnh soffice dùng chung một hồ sơ data/_he_thong/libreoffice/ — hai tiến trình (Bước 1 chuyển .xls, báo cáo
  ngày tính lại theo lịch, Bước 5 kiểm công thức, hay pytest chạy cùng app trên một cây) chồng nhau thì lệnh sau thoát mã 1, không ra
  file, không lời nào. Mong đợi: mỗi tiến trình một hồ sơ (p<pid>), dọn khi tiến trình thoát; bộ test một hồ sơ riêng của lần chạy.
- T8-211: soffice thoát không ra file (hồ sơ mới ở đường dẫn dài → 0xC0000409) thì thông báo trống. Mong đợi: có mã thoát + cách xử lý.
- T4-111: load_values để lại %TEMP%\\gtdd_xlsx_* (bản chuyển đổi Excel TDP: tên chủ, CCCD, địa chỉ). Mong đợi: dọn ngay sau khi nạp.

Khác bản hunter:
- test_T4_110: bản hunter dùng hai LUỒNG trong cùng tiến trình (giả lập hai tiến trình) và đòi hai hồ sơ khác nhau; mọi lệnh soffice
  của sản phẩm chạy trong tiến trình script bước riêng (runner / lịch / bộ chạy kho), mỗi script gọi soffice tuần tự — nên ở đây là hai
  TIẾN TRÌNH con thật, sống cùng lúc, hỏi excel_io.thu_muc_ho_so_lo().
- test_hai_lenh_soffice_cung_ho_so…: hunter chấp nhận "lệnh sau ra file HOẶC báo rõ lý do" (docstring) nhưng chỉ assert ra file; hai
  lệnh chồng nhau trên CÙNG hồ sơ (test tự ép) vẫn có thể thoát mã 1 — giờ chấp nhận khi câu lỗi có mã thoát.
- test_recalc_check_ho_so_lo_moi_duong_dan_dai: cùng mong đợi của hunter ("nếu vẫn lỗi thì thông báo phải có mã thoát").
- test_ho_so_libreoffice_cua_bo_test…: hồ sơ của lần pytest nằm trong --basetemp, hoặc dưới %TEMP%\\gtdd_lo_test_* khi basetemp dài
  (hồ sơ mới ở đường dẫn dài làm soffice tự dừng — T8-211); điều cốt lõi là không dùng chung với app trên cùng cây.
- test_chung_cu_lan_hai_cung_ho_so_chay_duoc (chứng cứ cơ chế của hunter) không chép: nó khẳng định đúng câu lỗi trống cũ."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import openpyxl
import pytest

from conftest import SCRIPTS

import config
import excel_io

LO_THAT = bool(config.find_libreoffice()) and sys.platform == 'win32'


# ---------------------------------------------------------------- tiện ích (chép từ hunter T4a)
def _soffice_gia(lenh):
    """subprocess.run giả: ghi lại lệnh, tạo file .xlsx đầu ra như soffice --convert-to."""
    def run(cmd, **kw):
        lenh.append(list(cmd))
        out_dir, src = Path(cmd[cmd.index('--outdir') + 1]), Path(cmd[-1])
        wb = openpyxl.Workbook()
        wb.active.append(['Tên chủ bịa', '000000000000'])
        wb.save(out_dir / (src.stem + '.xlsx'))
        return subprocess.CompletedProcess(cmd, 0, '', '')
    return run


# ---------------------------------------------------------------- T4-111: thư mục tạm gtdd_xlsx_* không dọn
def test_T4_111_excel_io_thu_muc_tam_gtdd_xlsx_khong_duoc_don(tmp_path, monkeypatch, dia_ban_tam):
    """T4-111 (excel_io.py load_values): chuyển .xls/.ods hoặc file công thức chưa lưu qua tempfile.mkdtemp('gtdd_xlsx_') rồi KHÔNG
    xóa → bản chuyển đổi của Excel TDP nằm lại %TEMP%. MONG ĐỢI: sau load_values (workbook đã nạp vào bộ nhớ) thư mục tạm được dọn."""
    temp = tmp_path / 'TEMP'
    temp.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temp))              # %TEMP% giả, không đụng máy thật
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    monkeypatch.setattr(excel_io.subprocess, 'run', _soffice_gia([]))
    src = tmp_path / 'TDP Bịa 2026.xls'
    src.write_bytes(b'x')
    truoc = set(temp.glob('gtdd_xlsx_*'))
    wb = excel_io.load_values(src)
    assert wb.active['A1'].value == 'Tên chủ bịa'                     # đọc đúng bản đã chuyển
    wb.close()
    con = set(temp.glob('gtdd_xlsx_*')) - truoc
    assert not con, ('thư mục tạm còn lại sau load_values: ' + ', '.join(f'{p.name}/{[q.name for q in p.iterdir()]}' for p in con))


def test_T4_111_loi_libreoffice_cung_don_thu_muc_tam(tmp_path, monkeypatch, dia_ban_tam):
    """Cùng T4-111, nhánh lỗi: LibreOffice không chuyển được → RuntimeError như cũ, thư mục tạm vẫn được dọn."""
    temp = tmp_path / 'TEMP'
    temp.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temp))
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    monkeypatch.setattr(excel_io.subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, '', ''))
    src = tmp_path / 'TDP Bịa 2026.xls'
    src.write_bytes(b'x')
    with pytest.raises(RuntimeError, match='LibreOffice không chuyển được'):
        excel_io.load_values(src)
    assert not list(temp.glob('gtdd_xlsx_*'))


# ---------------------------------------------------------------- T4-110: mỗi tiến trình một hồ sơ LibreOffice
CON_HO_SO = '''\
import sys, time, pathlib
sys.path.insert(0, {scripts!r})
import excel_io
print(excel_io.thu_muc_ho_so_lo(), flush=True)
co = pathlib.Path(sys.argv[1])
han = time.monotonic() + 60
while not co.exists() and time.monotonic() < han:
    time.sleep(0.05)
'''


@pytest.mark.ho_so_lo_that
def test_T4_110_hai_tien_trinh_cung_ho_so_libreoffice_chung(tmp_path):
    """T4-110 (excel_io.thu_muc_ho_so_lo / lenh_soffice): ở chế độ máy mọi lệnh soffice headless dùng chung -env:UserInstallation =
    data/_he_thong/libreoffice. Bước 1 (.xls) chạy cùng lúc báo cáo ngày theo lịch / Bước 5 → hai soffice cùng hồ sơ, bản thứ hai thoát
    mã 1 không ra file. MONG ĐỢI: hai tiến trình sống cùng lúc có hai hồ sơ khác nhau dưới data/_he_thong/libreoffice/, mỗi hồ sơ
    được dọn khi tiến trình của nó thoát."""
    goc = tmp_path / 'root'
    (goc / 'data').mkdir(parents=True)
    env = {**os.environ, config.DATA_ROOT_ENV: str(goc), config.KHO_BACKEND_ENV: 'local', 'PYTHONUTF8': '1'}
    kb = tmp_path / 'con.py'
    kb.write_text(CON_HO_SO.format(scripts=str(SCRIPTS)), encoding='utf-8')
    co = tmp_path / 'xong.co'
    ps = [subprocess.Popen([sys.executable, '-X', 'utf8', str(kb), str(co)], env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace') for _ in range(2)]
    try:
        ho_so = [Path(p.stdout.readline().strip()) for p in ps]          # cả hai còn sống (chờ file cờ)
        assert all(h.is_dir() for h in ho_so), ho_so
        assert ho_so[0] != ho_so[1], f'hai tiến trình chạy đồng thời cùng một hồ sơ LibreOffice: {ho_so[0]}'
        assert all((goc / 'data' / '_he_thong' / 'libreoffice').resolve() in h.resolve().parents for h in ho_so), ho_so
    finally:
        co.write_text('x')
        for p in ps:
            p.wait(timeout=60)
    assert not any(h.exists() for h in ho_so), f'hồ sơ LibreOffice của tiến trình đã thoát chưa được dọn: {ho_so}'


@pytest.mark.ho_so_lo_that
def test_T4_110_ho_so_cua_tien_trinh_da_chet_duoc_don(dia_ban_tam):
    """Hồ sơ sót của tiến trình đã chết (bị giết trước atexit) được dọn ở lần tạo hồ sơ kế tiếp; hồ sơ của chính tiến trình giữ nguyên."""
    goc = Path(dia_ban_tam.HE_THONG_DIR) / 'libreoffice'
    p = subprocess.Popen([sys.executable, '-c', 'pass'])
    p.wait(timeout=60)
    sot = goc / f'p{p.pid}' / 'user'
    sot.mkdir(parents=True)
    (sot / 'registrymodifications.xcu').write_text('x', encoding='utf-8')
    excel_io._ho_so_da_tao.discard(goc / f'p{os.getpid()}')            # lần đầu tiến trình này tạo hồ sơ dưới cây tạm
    d = excel_io.thu_muc_ho_so_lo()
    assert d == goc / f'p{os.getpid()}' and d.is_dir()
    assert not sot.parent.exists(), 'hồ sơ của tiến trình đã chết còn nằm lại'


# ---------------------------------------------------------------- T11-101: hồ sơ LibreOffice của bộ test
def test_ho_so_libreoffice_cua_bo_test_nam_trong_basetemp(tmp_path_factory):
    """Hồ sơ LibreOffice mà mọi test write_report / recalc dùng phải riêng của lần pytest này (trong --basetemp, hoặc %TEMP%\\gtdd_lo_test_*
    khi basetemp dài), không phải hồ sơ của app trên cùng cây (chay_giao_dien.bat: data/_he_thong/libreoffice)."""
    ho_so = Path(excel_io.thu_muc_ho_so_lo()).resolve()
    cua_app = (Path(config.PROJECT_ROOT) / 'data' / '_he_thong' / 'libreoffice').resolve()
    assert ho_so != cua_app and cua_app not in ho_so.parents, f'bộ test dùng chung hồ sơ LibreOffice với app trên cây này: {ho_so}'
    rieng = tmp_path_factory.getbasetemp().resolve() in ho_so.parents or ho_so.name.startswith('gtdd_lo_test_')
    assert rieng and len(str(ho_so)) <= 100, ho_so


def _xlsx_nho(f):
    wb = openpyxl.Workbook()
    wb.active['A1'], wb.active['A2'], wb.active['A3'] = 2, 3, '=A1*A2'
    wb.save(f)
    return f


def _xlsx_lon(f, n=60000):
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in range(1, n + 1):
        ws.cell(r, 1, r)
        ws.cell(r, 2, f'=A{r}*2+SUM(A$1:A{r})')
    wb.save(f)
    return f


def _so_bin():
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq soffice.bin', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
    return sum(1 for ln in out.splitlines() if ln.startswith('"soffice.bin"'))


def _hai_lenh_chong_nhau(tmp_path, monkeypatch, ho_so_1, ho_so_2):
    """Lệnh 1 (excel_io.lenh_soffice, hồ sơ 1) đang tính file lớn thì lệnh 2 (convert_with_libreoffice, hồ sơ 2) bắt đầu.
    → (kết quả lệnh 2: đường dẫn hoặc RuntimeError, lệnh 1 còn chạy khi lệnh 2 xong?)."""
    for h in {ho_so_1, ho_so_2}:                                  # khởi tạo hồ sơ trước: lần đầu của hồ sơ mới ở đường dẫn dài
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda h=h: h)      # có thể thoát 0xC0000409 (T8-211) → thử tới 3 lần
        for lan in range(3):
            try:
                excel_io.convert_with_libreoffice(_xlsx_nho(tmp_path / 'am.xlsx'), tmp_path / f'am_{h.name}')
                break
            except RuntimeError:
                if lan == 2:
                    raise
    lon, nho = _xlsx_lon(tmp_path / 'lon.xlsx'), _xlsx_nho(tmp_path / 'nho.xlsx')
    monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ho_so_1)
    truoc = _so_bin()
    p1 = subprocess.Popen(excel_io.lenh_soffice('--convert-to', 'xlsx', '--outdir', str(tmp_path / 'out1'), str(lon)),
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        het = time.time() + 30
        while time.time() < het and p1.poll() is None and _so_bin() <= truoc:
            time.sleep(0.2)
        time.sleep(1.0)                                           # đồng bộ: lệnh 1 đã nạp hồ sơ, đang tính (không phải bằng chứng)
        if p1.poll() is not None:
            pytest.skip('lệnh 1 xong trước khi lệnh 2 bắt đầu — không tạo được chồng lấn')
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ho_so_2)
        try:
            kq = excel_io.convert_with_libreoffice(nho, tmp_path / 'out2', timeout=120)
        except RuntimeError as e:
            kq = e
        return kq, p1.poll() is None
    finally:
        p1.wait(timeout=300)


@pytest.mark.skipif(not LO_THAT, reason='cần LibreOffice trên Windows')
def test_hai_lenh_soffice_cung_ho_so_chong_nhau_deu_chay_duoc(tmp_path, monkeypatch):
    """Hai soffice CÙNG hồ sơ chồng nhau (trước 29/10/2026: Bước 1 .xls đúng lúc báo cáo ngày / Bước 5, hay pytest cùng app trên một
    cây). Mong đợi: lệnh sau vẫn ra file, hoặc báo rõ lý do (mã thoát + cách xử lý) thay vì câu lỗi trống."""
    h = tmp_path / 'ho_so_chung'
    kq, _ = _hai_lenh_chong_nhau(tmp_path, monkeypatch, h, h)
    assert not isinstance(kq, RuntimeError) or ('mã thoát' in str(kq) and 'Task Manager' in str(kq)), str(kq)


@pytest.mark.skipif(not LO_THAT, reason='cần LibreOffice trên Windows')
def test_control_hai_lenh_soffice_khac_ho_so_chong_nhau_deu_chay_duoc(tmp_path, monkeypatch):
    kq, _ = _hai_lenh_chong_nhau(tmp_path, monkeypatch, tmp_path / 'ho_so_1', tmp_path / 'ho_so_2')
    assert not isinstance(kq, RuntimeError), str(kq)
    assert openpyxl.load_workbook(kq, data_only=True).active['A3'].value == 6


# ---------------------------------------------------------------- T8-211: soffice không ra file → câu lỗi có mã thoát
def test_t8_211_soffice_khong_ra_file_bao_ma_thoat_va_cach_xu_ly(tmp_path, monkeypatch, dia_ban_tam):
    """soffice thoát không tạo file, không in gì (hồ sơ mới ở đường dẫn dài: 0xC0000409; soffice khác giữ hồ sơ: mã 1). Mong đợi: câu
    lỗi của Bước 5 (recalc_check) và của Bước 1 / báo cáo ngày (convert_with_libreoffice) có mã thoát và cách xử lý — trước chỉ có
    'LibreOffice không tạo file: ' trống."""
    from ocr import excel_report
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    monkeypatch.setattr(excel_io.subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, '', ''))
    src = tmp_path / 'TDP A.xls'
    src.write_bytes(b'x')
    with pytest.raises(RuntimeError) as e:
        excel_io.convert_with_libreoffice(src, tmp_path / 'ra')
    assert 'TDP A.xls' in str(e.value) and 'mã thoát 1' in str(e.value) and 'Task Manager' in str(e.value), str(e.value)

    bc = tmp_path / 'bao_cao.xlsx'
    openpyxl.Workbook().save(bc)
    monkeypatch.setattr(excel_report.subprocess, 'run', lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0xC0000409, '', ''))
    dai = Path(tempfile.gettempdir()) / ('x' * 200)              # câu "đường dẫn quá dài" chỉ khi hồ sơ thật sự nằm sâu (RV-3)
    monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: dai)
    kq = excel_report.recalc_check(bc, 0, tmp_path / 'log')
    assert not kq['dat'] and len(kq['loi']) == 1, kq
    assert 'mã thoát 0xC0000409' in kq['loi'][0] and 'đường dẫn' in kq['loi'][0] and 'chạy lại' in kq['loi'][0], kq['loi']


@pytest.mark.skipif(not LO_THAT, reason='máy không có LibreOffice')
def test_recalc_check_ho_so_lo_moi_duong_dan_dai(tmp_path, monkeypatch):
    """T8-211 (excel_report.recalc_check): hồ sơ LibreOffice MỚI dưới tmp_path (đường dẫn dài) — lần khởi động đầu soffice có thể thoát
    0xC0000409 không stderr. ĐÚNG mong đợi: báo cáo đạt kiểm công thức, hoặc nếu vẫn lỗi thì thông báo phải có mã thoát."""
    from datetime import date
    from ocr import excel_report
    dong = {'C': 'AB 000001', 'D': date(2025, 1, 14), 'E': 'CN 1', 'H': 'Nguyễn Văn Giả', 'I': '012345678901', 'J': date(1990, 5, 30),
            'K': 'Nam', 'L': 'Thôn C', 'T': '84', 'U': '15', 'X': 'TDP X', 'B': '07777', 'Z': 'ODT', 'AA': 300.0, 'AY': 'Loại 4',
            '_ma_ho_so': 'AB 000001', '_file_gcn': 'AB 000001-GCN.pdf', '_file_gt': 'AB 000001-GT.pdf', '_rel': 'Chủ trên GCN',
            '_so_trang': '2 / 2', '_thoi_han': 'Lâu dài', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_ly_do_chua_dat': ''}
    prof = tmp_path / 'ho_so_libreoffice_moi'
    prof.mkdir()
    monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: prof)
    path, _ = excel_report.write_report(config.EXCEL_OCR_TEMPLATE, [dong], tmp_path / 'bc' / 'BaoCao.xlsx', 'test',
                                        {'pdf_hop_le': 1, 'pdf_bo_qua': 0, 'pdf_loi': 0, 'ho_so': 1, 'bo_qua': []})
    check = excel_report.recalc_check(path, 1, tmp_path / 'logs')
    assert check['dat'] or (check['loi'] and 'mã thoát' in check['loi'][0]), \
        f'{check["loi"]} (mã thoát soffice không được ghi lại — người vận hành không biết vì sao)'
