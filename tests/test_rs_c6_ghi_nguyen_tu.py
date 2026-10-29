"""Rà soát C6 — ghi file kết quả không nguyên tử và tên sao lưu trùng (T1-304, T1-309 / T4-112, T8-202, T8-208). Chép từ hunter T1c / T8b.

Tiến trình con do test tạo (hook ghi file `tin` rồi đứng yên đúng chỗ cần) bị test kill như runner.stop → taskkill /F; vòng chờ file
`tin` chỉ là đồng bộ hóa, không phải bằng chứng. json "ngắt giữa lúc ghi" = proxy json.dump ghi nửa nội dung rồi ném OSError.

Khác bản hunter: thêm test tên sao lưu sổ theo dõi (tracker_io, cùng mẫu T4-112) bên cạnh test bảng cập nhật thửa (ban_do); đồng hồ giả
của T1-309 giữ cùng một giây nhưng micro giây tăng dần (bản hunter đứng yên cả micro giây — đồng hồ thật không vậy); thêm test bộ chuẩn
cũ hỏng ở nhánh tạo bộ chuẩn (T8-208) và control ghi manifest / tong_ket bình thường (T8-202)."""

import datetime as _dt
import importlib
import json
import os
import subprocess
import sys
import time

import pandas as pd
import pytest

from conftest import ROOT, SCRIPTS
from test_ocr_dot import _pdf_trang
from test_stage1 import make_processed, make_tdp
from test_tracker_io import _tracker

sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD, tracker_io  # noqa: E402

import danh_gia_ocr as dg  # noqa: E402
from ocr import ingest, review  # noqa: E402

# ---------------------------------------------------------------- T1-304: Bước 1 PHAN_LOAI_DAT.xlsx 0 byte khi bị Dừng
CON = '''\
import importlib, sys, time
from pathlib import Path
sys.path.insert(0, {scripts!r})
tin = Path(sys.argv[1])
{hook}
mod = importlib.import_module({module!r})
sys.argv = [{module!r} + '.py'] + sys.argv[2:]
mod.main()
'''
# Hook: Bước 1 — lần gọi export_land_sheet đầu tiên, tức ngay sau `with pd.ExcelWriter(...)` (pandas mở file 'wb' ngay trong __init__).
HOOK_BUOC1_EXPORT = '''\
S1 = importlib.import_module('1_process_land_data')
def _hook(*a, **k):
    tin.write_text('x')
    time.sleep(600)
S1.export_land_sheet = _hook
'''


def _env(tmp_path):
    return {**os.environ, 'PYTHONUTF8': '1', 'KHO_BACKEND': 'local', 'GTDD_DATA_ROOT': str(tmp_path / 'data_root'),
            'GTDD_KHO_TAM': str(tmp_path / 'kho_tam'), 'GTDD_MAY': 'MAY_T1'}


def _giet_giua_luc_ghi(tmp_path, module, hook, argv):
    """Chạy <module>.main() trong tiến trình con với hook; chờ file `tin` (hook đã tới chỗ ghi) rồi kill (TerminateProcess, như
    taskkill /F của runner.stop). → nội dung log của tiến trình con."""
    kich_ban = tmp_path / f'con_{module}.py'
    kich_ban.write_text(CON.format(scripts=str(SCRIPTS), hook=hook, module=module), encoding='utf-8')
    tin, log = tmp_path / f'dang_ghi_{module}.tin', tmp_path / f'con_{module}.log'
    with open(log, 'w', encoding='utf-8') as f:
        proc = subprocess.Popen([sys.executable, '-X', 'utf8', str(kich_ban), str(tin), *argv], env=_env(tmp_path),
                                stdout=f, stderr=subprocess.STDOUT)
        han = time.monotonic() + 180
        try:
            while not tin.exists():
                if proc.poll() is not None:
                    raise AssertionError('tiến trình con kết thúc trước khi tới chỗ ghi:\n' + log.read_text(encoding='utf-8', errors='replace'))
                assert time.monotonic() < han, 'quá 180 s chưa tới chỗ ghi'
                time.sleep(0.05)                       # đồng bộ hóa với tiến trình con, không phải bằng chứng
        finally:
            proc.kill()
            proc.wait(timeout=60)
    return log.read_text(encoding='utf-8', errors='replace')


def test_buoc1_bi_dung_khi_bat_dau_xuat_phan_loai_cu_cua_phien_con_0_byte(tmp_path):
    """T1-304: `with pd.ExcelWriter(output_file)` mở file đích 'wb' NGAY KHI TẠO và chỉ ghi nội dung lúc đóng: suốt pha xuất,
    PHAN_LOAI_DAT.xlsx trên đĩa là 0 byte. Chạy lại Bước 1 cùng phiên rồi Dừng → kết quả cũ của phiên mất (trang Bản đồ / Bước 2 /
    báo cáo ngày đọc file 0 byte). ĐÚNG mong đợi: bị ngắt thì kết quả cũ của phiên vẫn đọc được, không để lại file tạm mới ở đích."""
    moi, cu, dxl, out = tmp_path / 'moi.xlsx', tmp_path / 'cu.xlsx', tmp_path / 'dxl.xlsx', tmp_path / 'out'
    make_tdp(moi, [('47_1', 1, 47, 1, 'Chủ Giả A', 'Thôn X', 100.5, 'LUC', None), ('47_2', 2, 47, 2, '', 'Thôn X', 50, 'ODT', None)])
    make_tdp(cu, [('48_1', 1, 48, 1, 'Chủ Giả B', 'Thôn Y', 70, 'CLN', None)], thu_hoi_col=True)
    make_processed(dxl, [(99, 1)])
    argv = ['--moi', str(moi), '--cu', str(cu), '--da-xu-ly', str(dxl), '--run-id', 'test', '--out-dir', str(out),
            '--log-dir', str(out / 'logs')]
    proc = subprocess.run([sys.executable, '-X', 'utf8', str(SCRIPTS / '1_process_land_data.py'), *argv], env=_env(tmp_path),
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert proc.returncode == 0, proc.stdout + proc.stderr
    pl = out / 'PHAN_LOAI_DAT.xlsx'
    assert pl.stat().st_size > 0
    assert sorted(p.name for p in out.iterdir() if p.is_file()) == ['PHAN_LOAI_DAT.xlsx']       # chạy xong không sót file tạm

    _giet_giua_luc_ghi(tmp_path, '1_process_land_data', HOOK_BUOC1_EXPORT, argv)     # chạy lại cùng phiên, ngắt ngay khi bắt đầu xuất

    assert pl.stat().st_size > 0, 'PHAN_LOAI_DAT.xlsx bị cắt về 0 byte ngay khi mở ExcelWriter, trước khi ghi sheet nào; không có sao lưu'
    pd.read_excel(pl, sheet_name='TỔNG HỢP', header=1)


# ---------------------------------------------------------------- T1-309 / T4-112: tên sao lưu chỉ tới giây
class _CoDinh(_dt.datetime):
    """Đồng hồ giả: mọi lần hỏi đều trong cùng MỘT giây (08:00:00), micro giây tăng dần như đồng hồ thật. Bản hunter đứng yên cả micro
    giây — điều đồng hồ thật không làm — nên không phân biệt được tên sao lưu tới micro giây."""
    _dem = [0]

    @classmethod
    def now(cls, tz=None):
        cls._dem[0] += 1
        return cls(2026, 10, 29, 8, 0, 0, cls._dem[0] * 1000)


def test_hai_lan_luu_trong_cung_giay_mat_mot_ban_sao_luu(tmp_path, monkeypatch):
    """T1-309: tên sao lưu CAP_NHAT_THUA_<%Y%m%d_%H%M%S>.xlsx (ui/core/ban_do.py) chỉ tới GIÂY; tự lưu đổi hai ô liên tiếp trong cùng
    giây → shutil.copy2 đè bản sao lưu trước. ĐÚNG mong đợi: mỗi lần ghi một bản sao lưu riêng (3 lần lưu → 2 bản)."""
    monkeypatch.setattr(BD, 'datetime', _CoDinh)
    p, sl = tmp_path / 'CAP_NHAT_THUA.xlsx', tmp_path / 'sl'
    BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'v1'}, backup_dir=sl)        # tạo file, chưa có gì để sao lưu
    BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'v2'}, backup_dir=sl)        # sao lưu bản v1
    BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'v3'}, backup_dir=sl)        # sao lưu bản v2 — cùng tên → đè bản v1
    assert len(list(sl.glob('*.xlsx'))) == 2, 'bản sao lưu trước bị đè vì tên chỉ tới giây'


def test_t4_112_so_theo_doi_hai_lan_luu_cung_giay_giu_hai_ban_sao_luu(tmp_path, monkeypatch):
    """T4-112 (cùng mẫu tên ở ui/core/tracker_io.py): hai lượt lưu sổ theo dõi trong cùng giây → hai bản sao lưu, không đè nhau."""
    p = _tracker(tmp_path)
    monkeypatch.setattr(tracker_io, 'datetime', _CoDinh)
    bk = tmp_path / 'bk'
    tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'lần 1'}}, backup_dir=bk)
    tracker_io.apply_changes(p, {'1_1': {'Ghi chú': 'lần 2'}}, backup_dir=bk)
    assert len(list(bk.glob('THEO_DOI_GCN_*.xlsx'))) == 2, 'bản sao lưu trước bị đè vì tên chỉ tới giây'


# ---------------------------------------------------------------- T8-202: manifest / tong_ket ghi không nguyên tử
@pytest.fixture(scope='module')
def b4():
    return importlib.import_module('4_ocr_processor')


def _nguon(tmp_path, mas):
    src = tmp_path / 'nguon'
    for ma in mas:
        (src / ma).mkdir(parents=True, exist_ok=True)
        _pdf_trang(src / ma / f'{ma}-GCN.pdf')
    return src


def _dong(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN', '_so_trang': '1 / 0',
              '_phan_loai': 'Thiếu D', '_issues': ['Cột D trống'], '_fields_src': {}, 'H': 'A'})
    return r


def _ocr_gia(b4):
    """Như process_ho_so: ghi <Mã>.json vào ho_so/<Mã>/, trả (dòng, số vấn đề, thống kê)."""
    def ocr(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract'):
        d = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
        d.mkdir(parents=True, exist_ok=True)
        r = _dong(ma)
        (d / f'{ingest.safe_stem(ma)}.json').write_text(
            json.dumps({'ma_ho_so': ma, 'documents': [], 'rows': [r], 'issues': []}, ensure_ascii=False), encoding='utf-8')
        st = {k: 0 for k in b4.TRANG_KEYS}
        st.update({'trang_ok': 1, 'trang_llm': 1, 'giay': 0.1})
        return [r], len(r['_issues']), st
    return ocr


def _chuan_bi(b4, monkeypatch):
    monkeypatch.setattr(b4, 'process_ho_so', _ocr_gia(b4))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng


def _chay(b4, monkeypatch, *tham_so):
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', 'p1', '--dia-ban', 't/p', '--engine', 'llm', *tham_so])
    b4.main()


class _JsonNgat:
    """json với dump ghi nửa nội dung rồi ngắt (đĩa đầy / mất điện / taskkill giữa lúc ghi) đúng một lần, cho dict có khóa `khoa`."""

    def __init__(self, khoa=None):
        self.khoa, self.da_ngat = khoa, False

    def __getattr__(self, ten):
        return getattr(json, ten)

    def dump(self, obj, fp, **kw):
        s = json.dumps(obj, **kw)
        if isinstance(obj, dict) and (self.khoa is None or self.khoa in obj) and not self.da_ngat:
            self.da_ngat = True
            fp.write(s[: len(s) // 2])
            fp.flush()
            raise OSError('đĩa đầy / ngắt giữa lúc ghi (giả)')
        fp.write(s)


@pytest.mark.parametrize('ten, khoa', [('tong_ket.json', 'ocr_bat_dau'), ('manifest.json', 'nguon')])
def test_json_phien_ghi_khong_nguyen_tu(b4, dia_ban_tam, tmp_path, monkeypatch, ten, khoa):
    """T8-202: ngắt giữa lúc ghi manifest.json / tong_ket.json. ĐÚNG mong đợi: ghi file tạm rồi os.replace → file hoặc không có, hoặc
    là JSON hợp lệ (không còn file tạm). Trước khi sửa: file tồn tại nhưng cụt → paths.list_batches coi phiên 'xong' (tong_ket),
    Bước 5 / --chi-tao-ra-soat json.load vỡ, chạy lại bị 'Đã có kết quả OCR'."""
    _chuan_bi(b4, monkeypatch)
    src = _nguon(tmp_path, ['HS1'])
    td = dia_ban_tam.thu_muc_dot('p1')
    monkeypatch.setattr(b4, 'json', _JsonNgat(khoa))
    with pytest.raises(OSError, match='ngắt giữa lúc ghi'):
        _chay(b4, monkeypatch, '--source', str(src))
    f = td['DOT'] / ten
    if f.exists():
        try:
            json.loads(f.read_text(encoding='utf-8'))
        except ValueError as e:
            pytest.fail(f'{ten} tồn tại nhưng cụt (ghi thẳng file đích, không qua file tạm): {e}')
    assert not list(td['DOT'].glob('*.json.tmp'))


def test_control_t8_202_ocr_xong_ghi_du_manifest_tong_ket(b4, dia_ban_tam, tmp_path, monkeypatch):
    """CONTROL: không ngắt → manifest.json và tong_ket.json đọc được, không sót file tạm."""
    _chuan_bi(b4, monkeypatch)
    _chay(b4, monkeypatch, '--source', str(_nguon(tmp_path, ['HS1'])))
    td = dia_ban_tam.thu_muc_dot('p1')
    assert json.loads(td['MANIFEST'].read_text(encoding='utf-8'))['nguon'] and json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert not list(td['DOT'].glob('*.json.tmp'))


# ---------------------------------------------------------------- T8-208: bộ chuẩn chấm OCR
def _dong_kiem(ma):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': f'{ma}#1', '_ma_ho_so': ma, '_file_gcn': f'{ma}-GCN.pdf', '_file_gt': f'{ma}-GT.pdf', '_rel': 'Chủ trên GCN',
              '_so_trang': '2 / 2', '_phan_loai': 'Đủ C, D, I, J', '_issues': [], '_fields_src': {},
              'C': f'AB {ma}', 'D': _dt.date(2020, 1, 1), 'H': f'NGUYEN VAN {ma}', 'I': '012345678901', 'J': _dt.date(1980, 2, 2),
              'T': '5', 'U': '12'})
    return r


def _ra_soat_da_kiem(path, mas):
    import openpyxl
    review.write_review(path, [_dong_kiem(ma) for ma in mas], [], {ma: (1, 1) for ma in mas})
    wb = openpyxl.load_workbook(path)
    ws = wb[review.SHEET]
    for r in range(2, ws.max_row + 1):
        ws.cell(r, 3).value = review.STATUS_DA
    wb.save(path)
    return path


def test_tao_chuan_ngat_giua_chung_khong_mat_bo_chuan_cu(tmp_path, monkeypatch):
    """T8-208a: --tao-chuan-tu-ra-soat đè lên bộ chuẩn đang có; ghi bị ngắt. ĐÚNG mong đợi: ghi file tạm rồi os.replace → bộ chuẩn cũ
    (tài sản dựng từ dòng người kiểm đã đối chiếu) còn nguyên. Trước khi sửa: bo_chuan.json cụt — mất cả cũ lẫn mới."""
    chuan = tmp_path / 'chuan' / 'bo_chuan.json'
    chuan.parent.mkdir()
    cu = {'_nguon': 'cũ', 'HS9': {'gcn': {'C': 'AB HS9'}, 'nguoi': [{'I': '000000000009', 'H': 'LE VAN HS9', 'J': '', 'K': '', 'L': ''}]}}
    chuan.write_text(json.dumps(cu, ensure_ascii=False), encoding='utf-8')
    xlsx = _ra_soat_da_kiem(tmp_path / 'ra_soat.xlsx', ['HS1'])
    monkeypatch.setattr(dg, 'json', _JsonNgat())
    monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--tao-chuan-tu-ra-soat', str(xlsx), '--chuan', str(chuan)])
    with pytest.raises(OSError, match='ngắt giữa lúc ghi'):
        dg.main()
    try:
        moi = json.loads(chuan.read_text(encoding='utf-8'))
    except ValueError as e:
        pytest.fail(f'bo_chuan.json cụt sau khi ghi bị ngắt — mất bộ chuẩn cũ: {e}')
    assert 'HS9' in moi and not list(chuan.parent.glob('*.tmp'))


def test_bo_chuan_hong_bao_ro_khong_traceback(dia_ban_tam, tmp_path, monkeypatch):
    """T8-208b: bộ chuẩn hỏng (hệ quả 208a, hoặc sửa tay sai). ĐÚNG mong đợi: SystemExit '✗ Bộ chuẩn … không đọc được: … — tạo lại bằng
    --tao-chuan-tu-ra-soat'. Trước khi sửa: traceback json.JSONDecodeError."""
    td = dia_ban_tam.thu_muc_dot('p1')
    (td['HO_SO'] / 'HS1').mkdir(parents=True)
    (td['HO_SO'] / 'HS1' / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'rows': [_dong_kiem('HS1')]}, default=str), encoding='utf-8')
    chuan = tmp_path / 'bo_chuan.json'
    chuan.write_text('{"_nguon": "cũ", "HS1": {"gcn": {"C": "AB HS1"', encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--dot', 'p1', '--dia-ban', 't/p', '--chuan', str(chuan)])
    with pytest.raises(SystemExit, match='Bộ chuẩn .*không đọc được.*--tao-chuan-tu-ra-soat'):
        dg.main()


def test_t8_208_tao_chuan_khi_bo_cu_hong_bao_ro(tmp_path, monkeypatch):
    """Cùng T8-208b ở nhánh tạo bộ chuẩn: bộ chuẩn cũ hỏng → ✗ nói rõ file nào và cách xử lý (không traceback, không ghi đè lặng lẽ)."""
    chuan = tmp_path / 'bo_chuan.json'
    chuan.write_text('{"_nguon": "cũ", "HS9": ', encoding='utf-8')
    xlsx = _ra_soat_da_kiem(tmp_path / 'ra_soat.xlsx', ['HS1'])
    monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--tao-chuan-tu-ra-soat', str(xlsx), '--chuan', str(chuan)])
    with pytest.raises(SystemExit, match='Bộ chuẩn cũ .*không đọc được.*đổi tên hoặc xóa'):
        dg.main()
    assert chuan.read_text(encoding='utf-8') == '{"_nguon": "cũ", "HS9": '


def test_control_thieu_bo_chuan_bao_ro_cli_va_giao_dien(dia_ban_tam, tmp_path, monkeypatch):
    """Rào chắn hiện có: CLI --dot không có bộ chuẩn → ✗ gợi cách tạo; giao diện chế độ Chấm điểm → commands.build_argv ValueError
    (nút Chạy khóa); --tao-chuan-tu-ra-soat không có dòng Đã kiểm → ✗ giữ bộ chuẩn cũ."""
    from core import commands
    td = dia_ban_tam.thu_muc_dot('p1')
    (td['HO_SO'] / 'HS1').mkdir(parents=True)
    (td['HO_SO'] / 'HS1' / 'HS1.json').write_text(json.dumps({'ma_ho_so': 'HS1', 'rows': [_dong_kiem('HS1')]}, default=str), encoding='utf-8')
    chuan = tmp_path / 'bo_chuan.json'
    monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--dot', 'p1', '--dia-ban', 't/p', '--chuan', str(chuan)])
    with pytest.raises(SystemExit, match='Chưa có bộ chuẩn .*--tao-chuan-tu-ra-soat hoặc --tao-chuan-tu-dot'):
        dg.main()
    assert not dia_ban_tam.BO_CHUAN_JSON.exists()
    with pytest.raises(ValueError, match='Chưa có bộ chuẩn data/chuan/bo_chuan.json'):
        commands.build_argv(4, {'batch_id': 'p1', 'cham_diem': True})
    xlsx = review.write_review(tmp_path / 'chua_kiem.xlsx', [_dong_kiem('HS1')], [], {'HS1': (1, 1)}) or tmp_path / 'chua_kiem.xlsx'
    chuan.write_text('{"_nguon": "cũ", "HS9": {"gcn": {}, "nguoi": []}}', encoding='utf-8')
    monkeypatch.setattr(sys, 'argv', ['danh_gia_ocr.py', '--tao-chuan-tu-ra-soat', str(xlsx), '--chuan', str(chuan)])
    with pytest.raises(SystemExit, match='Không có dòng nào để làm bộ chuẩn .*giữ nguyên bộ chuẩn cũ'):
        dg.main()
    assert 'HS9' in json.loads(chuan.read_text(encoding='utf-8'))
