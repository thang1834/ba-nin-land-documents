"""Rà soát C6 — các phát hiện của reviewer độc lập sau bản sửa C6 (RV-1 … RV-8).

- RV-1: chế độ kho mỗi lượt đọc bản đồ một vùng tạm mới → MicroStation mồ côi của lượt bị giết (file PID ở vùng tạm cũ) không được lượt
  sau tắt. Mong đợi: lượt sau quét cả vùng tạm sót của bước Đọc bản đồ.
- RV-2: _tat_mo_coi tắt PID ghi trong file chỉ vì PID đó đang là ustation.exe — PID tái cấp (mất điện, người dùng tự mở MicroStation)
  bị tắt nhầm. Mong đợi: ustation ra đời sau lúc ghi file thì chỉ xóa file.
- RV-3: mỗi tiến trình một hồ sơ LibreOffice mới → ở thư mục sâu lần soffice đầu của MỌI tiến trình tự dừng 0xC0000409. Mong đợi: chạy
  lại một lần; câu "đường dẫn quá dài" chỉ khi đường dẫn hồ sơ thật sự dài.
- RV-4 / RV-5 / RV-6: đúng nhưng file nằm ngoài phạm vi C6 → xfail(strict) chờ chuỗi khác (4_so_theo_doi max_entries, tên sao lưu
  ra_soat tới micro giây, JSON hồ sơ OCR ghi nguyên tử).
- RV-7: kết quả đăng nhập lỗi giữ ở biến module → câu lỗi hiện ở mọi tab, F5 không bỏ được. Mong đợi: theo phiên đọc kết quả.
- RV-8: load_values: TemporaryDirectory ném PermissionError khi dọn (file còn bị giữ) làm hỏng lần đọc đã xong. Mong đợi: bỏ qua lỗi dọn.

Không giết tiến trình thật nào (taskkill bị chặn — ChanTaskkill), không mở MicroStation (máy giả), không gọi Drive thật (kg)."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import openpyxl
import pytest

import config
import excel_io
from conftest import ROOT
from test_giao_dien_kho import kg  # noqa: F401 — fixture kg (Drive + Sheets giả, chế độ kho)
from test_rs_c5b_microstation import may  # noqa: F401 — MicroStation giả (COM đơn thể hiện)
from test_rs_c6_ghi_nguyen_tu import _JsonNgat
from test_rs_c6_giao_dien import _cac_muc, _thanh_ben_kho, dang_nhap_sach  # noqa: F401
from test_rs_c6_libreoffice import LO_THAT, _xlsx_nho
from test_rs_c6_tien_trinh import ChanTaskkill, _pid_da_chet

sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest


# ---------------------------------------------------------------- RV-1: MicroStation mồ côi ở vùng tạm cũ (chế độ kho)
def _vung_tam_ban_do(vung_tam):
    """Một vùng tạm của bước Đọc bản đồ (như chay_tren_kho tạo) → (vùng tạm, thư mục JSON của bộ bo1 trong đó = pid_dir)."""
    from kho import ke_hoach
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay')
    d = vt.data / 't' / 'p' / 'ban_do' / 'bo1' / 'json'
    d.mkdir(parents=True)
    return vt, d


def test_rv_1_che_do_kho_luot_doc_sau_tat_microstation_mo_coi_o_vung_tam_cu(may, tmp_path, monkeypatch):
    """RV-1. Chế độ kho: lượt đọc trước (job A) bị giết khi đóng giao diện, ustation.exe do DCOM sinh còn sống, file PID nằm trong vùng
    tạm A. Người dùng mở lại giao diện, bấm Đọc: job B có vùng tạm mới. Trước khi sửa _tat_mo_coi chỉ quét pid_dir của B → DispatchEx
    bám vào MicroStation mồ côi → 'MicroStation đang mở' mãi. MONG ĐỢI: lượt B tắt nó rồi tự mở phiên mới."""
    from ban_do import doc_dgn
    from kho import vung_tam
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(doc_dgn, '_tao_luc', lambda pid: time.time() - 3600, raising=False)    # ustation ra đời trước lúc ghi file
    _, cu = _vung_tam_ban_do(vung_tam)
    mo_coi = may.mo_tay('lượt đọc trước (đã bị giết)')
    (cu / f'microstation_{mo_coi.pid}.pid').write_text(f'{mo_coi.pid}\t{_pid_da_chet()}\n', encoding='utf-8')
    _, moi = _vung_tam_ban_do(vung_tam)
    chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
    with doc_dgn.PhienMicroStation(pid_dir=moi, log=lambda *_: None) as ms:
        assert ms.moi and ms.pid != mo_coi.pid, 'lượt đọc bám vào MicroStation mồ côi của vùng tạm cũ'
    assert chan.nham(mo_coi.pid) == [['taskkill', '/PID', str(mo_coi.pid), '/F']]
    assert not list(cu.glob('microstation*.pid'))


def test_control_rv_1_che_do_may_khong_quet_vung_tam(may, tmp_path, monkeypatch):
    """CONTROL: pid_dir ngoài vùng tạm (chế độ máy, data/<địa bàn>/ban_do/<bộ>/json) thì không quét vùng tạm của máy — như trước."""
    from ban_do import doc_dgn
    from kho import vung_tam
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(doc_dgn, '_tao_luc', lambda pid: time.time() - 3600, raising=False)
    _, cu = _vung_tam_ban_do(vung_tam)
    mo_coi = may.mo_tay('lượt đọc trên kho trước')
    (cu / f'microstation_{mo_coi.pid}.pid').write_text(f'{mo_coi.pid}\t{_pid_da_chet()}\n', encoding='utf-8')
    chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
    may_dir = tmp_path / 'data' / 't' / 'p' / 'ban_do' / 'bo1' / 'json'
    may_dir.mkdir(parents=True)
    with pytest.raises(doc_dgn.MicroStationDangMo):
        with doc_dgn.PhienMicroStation(pid_dir=may_dir, log=lambda *_: None):
            pass
    assert not chan.goi and mo_coi.pid in may.song


# ---------------------------------------------------------------- RV-2: PID tái cấp cho MicroStation của người dùng
def test_rv_2_pid_tai_cap_cho_microstation_nguoi_dung_khong_bi_tat(may, tmp_path, monkeypatch):
    """RV-2. Mất điện lúc đang đọc: microstation_<pid>.pid nằm lại (tiến trình mở phiên đã chết). Khởi động lại, người dùng tự mở
    MicroStation và Windows cấp đúng PID cũ. Bấm Đọc: trước khi sửa _tat_mo_coi taskkill /F MicroStation của người dùng (mất bản vẽ chưa
    lưu). MONG ĐỢI: ustation ra đời SAU lúc ghi file → chỉ xóa file, không tắt; lượt đọc báo 'MicroStation đang mở' như T9-901."""
    from ban_do import doc_dgn
    cua_toi = may.mo_tay('người dùng (PID tái cấp)')
    f = tmp_path / f'microstation_{cua_toi.pid}.pid'
    f.write_text(f'{cua_toi.pid}\t{_pid_da_chet()}\n', encoding='utf-8')
    t = time.time() - 10 * 24 * 3600                                 # file của lần đọc 10 ngày trước
    os.utime(f, (t, t))
    monkeypatch.setattr(doc_dgn, '_tao_luc', lambda pid: time.time() - 60, raising=False)     # ustation mới mở 1 phút trước
    chan = ChanTaskkill(monkeypatch, tat=lambda pid: may.song.pop(pid, None))
    with pytest.raises(doc_dgn.MicroStationDangMo):
        with doc_dgn.PhienMicroStation(pid_dir=tmp_path, log=lambda *_: None):
            pass
    assert not chan.goi, f'đã taskkill MicroStation người dùng mở (PID tái cấp): {chan.goi}'
    assert cua_toi.pid in may.song and not cua_toi.thoat
    assert not f.exists(), 'file PID cũ còn nằm lại'


# ---------------------------------------------------------------- RV-3: soffice dừng ở lần đầu của hồ sơ mới
def _soffice_lan_dau_dung(lenh):
    """subprocess.run giả: lần đầu thoát 0xC0000409 không ra file (hồ sơ mới ở thư mục sâu), các lần sau tạo file như --convert-to."""
    def run(cmd, **kw):
        lenh.append(list(cmd))
        if len(lenh) == 1:
            return subprocess.CompletedProcess(cmd, 0xC0000409, '', '')
        out_dir, src = Path(cmd[cmd.index('--outdir') + 1]), Path(cmd[-1])
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, out_dir / (src.stem + '.xlsx'))
        return subprocess.CompletedProcess(cmd, 0, '', '')
    return run


def test_rv_3_soffice_dung_lan_dau_ho_so_moi_chay_lai_mot_lan(tmp_path, monkeypatch, capsys):
    """RV-3. Mỗi tiến trình (Bước 1 .xls, Bước 5, báo cáo ngày) một hồ sơ mới → ở thư mục dữ liệu sâu lần soffice đầu luôn 0xC0000409.
    Trước khi sửa: Bước 1 ✗ / Bước 5 chưa đạt lần nào cũng vậy. MONG ĐỢI: convert_with_libreoffice và recalc_check chạy lại đúng một lần."""
    from ocr import excel_report
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    lenh = []
    monkeypatch.setattr(excel_io.subprocess, 'run', _soffice_lan_dau_dung(lenh))
    src = tmp_path / 'TDP A.xls'
    src.write_bytes(b'x')
    ra = excel_io.convert_with_libreoffice(src, tmp_path / 'ra')
    assert ra.exists() and len(lenh) == 2, lenh
    assert 'chạy lại một lần' in capsys.readouterr().out

    lenh.clear()
    bc = tmp_path / 'bao_cao.xlsx'
    wb = openpyxl.Workbook()
    for ten in (excel_report.SHEET_DATA, excel_report.SHEET_FULL, excel_report.SHEET_REVIEW):
        wb.create_sheet(ten)
    wb.save(bc)
    kq = excel_report.recalc_check(bc, 0, tmp_path / 'log')
    assert len(lenh) == 2 and not any('LibreOffice không tạo file' in x for x in kq['loi']), kq['loi']


def test_rv_3_loi_that_chi_chay_lai_mot_lan_roi_bao(tmp_path, monkeypatch):
    """RV-3: soffice lần nào cũng thoát không ra file → chạy lại đúng một lần rồi báo lỗi như T8-211 (không lặp mãi)."""
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    lenh = []
    monkeypatch.setattr(excel_io.subprocess, 'run', lambda cmd, **kw: lenh.append(cmd) or subprocess.CompletedProcess(cmd, 1, '', ''))
    src = tmp_path / 'TDP A.xls'
    src.write_bytes(b'x')
    with pytest.raises(RuntimeError, match='mã thoát 1'):
        excel_io.convert_with_libreoffice(src, tmp_path / 'ra')
    assert len(lenh) == 2


def test_rv_3_ma_0xc0000409_chi_noi_duong_dan_dai_khi_ho_so_nam_sau(tmp_path, monkeypatch):
    """RV-3. 0xC0000409 là mã fast-fail chung: dữ liệu đã ở thư mục ngắn mà soffice tự dừng vì lý do khác thì câu lỗi không được bảo
    chuyển về thư mục ngắn. MONG ĐỢI: 'đường dẫn quá dài' chỉ khi đường dẫn hồ sơ dài hơn excel_io.HO_SO_DAI."""
    p = subprocess.CompletedProcess([], 0xC0000409, '', '')
    ngan = Path(tempfile.gettempdir()) / 'ho_so'
    monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ngan)
    assert len(str(ngan.resolve())) <= getattr(excel_io, 'HO_SO_DAI', 140)
    assert 'mã thoát 0xC0000409' in excel_io.ly_do_soffice(p) and 'quá dài' not in excel_io.ly_do_soffice(p)
    dai = Path(tempfile.gettempdir()) / ('x' * 200)
    monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: dai)
    assert 'đường dẫn quá dài' in excel_io.ly_do_soffice(p)


@pytest.mark.skipif(not LO_THAT, reason='cần LibreOffice trên Windows')
def test_rv_3_libreoffice_that_ho_so_moi_o_thu_muc_sau_van_chuyen_duoc(tmp_path, monkeypatch, capsys):
    """RV-3 với LibreOffice thật: hồ sơ MỚI có đường dẫn 170 ký tự (đo 29/10/2026: lần đầu tự dừng 0xC0000409, lần sau chạy). Trước khi
    sửa: RuntimeError. MONG ĐỢI: ra file nhờ chạy lại một lần — LibreOffice bản khác dừng cả lần chạy lại thì ít nhất đã chạy lại."""
    goc = Path(tempfile.mkdtemp(prefix='gtdd_lo_rv3_'))
    try:
        ho_so = goc / ('x' * (170 - len(str(goc)) - 1))
        ho_so.mkdir()
        assert len(str(ho_so)) == 170
        monkeypatch.setattr(excel_io, 'thu_muc_ho_so_lo', lambda: ho_so)
        try:
            ra = excel_io.convert_with_libreoffice(_xlsx_nho(tmp_path / 'in.xlsx'), tmp_path / 'ra')
        except RuntimeError as e:
            ra = e
        if isinstance(ra, RuntimeError):
            assert 'chạy lại một lần' in capsys.readouterr().out, f'không chạy lại: {ra}'
        else:
            assert openpyxl.load_workbook(ra, data_only=True).active['A3'].value == 6
    finally:
        shutil.rmtree(goc, ignore_errors=True)


# ---------------------------------------------------------------- RV-4 / RV-5 / RV-6: ngoài phạm vi C6
@pytest.mark.xfail(strict=True, reason='RV-4: ui/views/4_so_theo_doi.py chỉ được sửa cho T6-301 trong C6 — thêm max_entries=2 cho '
                                       '_load / _load_kho ở chuỗi khác', raises=AssertionError)
def test_rv_4_so_theo_doi_may_moi_lan_so_doi_ngoai_them_mot_ban_cache(dia_ban_tam):
    """RV-4 (cùng T5-103, trang Sổ theo dõi): sổ THEO_DOI_GCN.xlsx bị ghi ngoài trang N lần (Bước 2 chạy lại, tiến trình khác) →
    _load(path, mtime) giữ N+1 bản đầy đủ (rows + khóa tìm), chỉ mất khi chính trang Lưu. MONG ĐỢI: tối đa 2 bản."""
    from test_rs_c1a_so_theo_doi import PAGE, _so_may
    p = _so_may(dia_ban_tam, '1_1', '1_2', '1_3')
    at = AppTest.from_file(str(PAGE), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    for i in range(1, 6):
        t = p.stat().st_mtime + 10 * i
        os.utime(p, (t, t))
        at.run()
        assert not at.exception, at.exception
    muc = _cac_muc('_load')
    assert len(muc) <= 2, f'_load giữ {len(muc)} bản của cùng một sổ'


@pytest.mark.xfail(strict=True, reason='RV-5: scripts/ocr/review.py (và 2_gcn_tracker.py) ngoài phạm vi C6 — thêm _%f vào tên sao lưu '
                                       'ở chuỗi khác', raises=AssertionError)
def test_rv_5_ten_sao_luu_ra_soat_toi_micro_giay(dia_ban_tam, tmp_path, monkeypatch):
    """RV-5 (cùng T1-309): review.update_review sao lưu ra_soat.xlsx thành <phiên>_ra_soat_<%Y%m%d_%H%M%S>.xlsx — hai lần Lưu (hai tab,
    hay Lưu rồi Thêm dòng) trong cùng giây thì bản sao lưu thứ hai đè bản trước lần lưu thứ nhất. MONG ĐỢI: tên tới micro giây."""
    from ocr import review
    from test_rs_c6_ghi_nguyen_tu import _dong
    p = tmp_path / 'p1' / 'ra_soat.xlsx'
    p.parent.mkdir()
    review.write_review(p, [_dong('HS1')], [], {'HS1': (1, 0)})
    ten, that = [], shutil.copy2
    monkeypatch.setattr(shutil, 'copy2', lambda a, b, **kw: ten.append(Path(b).name) or that(a, b, **kw))
    review.update_review(p, {'HS1#1': {'_ghi_chu': 'lần 1'}}, backup_dir=tmp_path / 'bk')
    assert len(ten) == 1 and re.search(r'_\d{8}_\d{6}_\d{6}\.xlsx$', ten[0]), ten


@pytest.mark.xfail(strict=True, reason='RV-6: JSON hồ sơ (reparse_batch / process_ho_so) ngoài phạm vi C6 — 4_ocr_processor.py chỉ được '
                                       'sửa phần manifest / tong_ket (T8-202); dùng ghi_json ở chuỗi khác', raises=AssertionError)
def test_rv_6_tao_lai_ra_soat_ngat_giua_luc_ghi_json_ho_so_mat_ket_qua_ocr(dia_ban_tam, monkeypatch):
    """RV-6 (cùng T8-202): 'Chỉ tạo lại bảng rà soát' (reparse_batch) ghi đè thẳng ho_so/<Mã>/<Mã>.json — Dừng / đĩa đầy giữa lúc
    json.dump thì file cụt, văn bản OCR (đã trả tiền LLM) mất, lần sau json.load vỡ. MONG ĐỢI: bản cũ còn nguyên."""
    import importlib
    b4 = importlib.import_module('4_ocr_processor')
    td = dia_ban_tam.thu_muc_dot('p1')
    d = td['DOT'] / 'ho_so' / 'HS12'
    d.mkdir(parents=True)
    goc = {'ma_ho_so': 'HS12', 'documents': [], 'rows': [], 'issues': []}
    (d / 'HS12.json').write_text(json.dumps(goc, ensure_ascii=False), encoding='utf-8')
    monkeypatch.setattr(b4, 'json', _JsonNgat('ma_ho_so'))
    with pytest.raises(OSError, match='ngắt giữa lúc ghi'):
        b4.reparse_batch(td['DOT'])
    try:
        con = json.loads((d / 'HS12.json').read_text(encoding='utf-8'))
    except ValueError as e:
        raise AssertionError(f'HS12.json cụt sau khi ngắt (ghi thẳng file đích): {e}') from None
    assert con == goc


# ---------------------------------------------------------------- RV-7: câu lỗi đăng nhập ở mọi tab, F5 không bỏ được
class _PopenXong:
    """kho_dang_nhap.py đã thoát: lưu token xong nhưng kiem_dia_ban gặp KhoLoi (mất mạng thoáng qua) → in '✗ …', mã 1."""
    returncode = 1

    def poll(self):
        return self.returncode

    def kill(self):
        pass

    def communicate(self):
        return ('✓ Đã đăng nhập an@gmail.com (người làm trên máy này)\n✗ Mất kết nối Drive (giả)\n', None)


def _loi_dang_nhap(at):
    return [e.value for e in at.sidebar.error if 'Đăng nhập không xong' in e.value]


def test_rv_7_dang_nhap_loi_f5_va_tab_khac_khong_con_cau_loi(kg, monkeypatch, dang_nhap_sach):
    """RV-7. Tiến trình đăng nhập (mức máy chủ, T5-105) thoát mã 1 sau khi đã lưu token. Tab đọc kết quả báo 'Đăng nhập không xong: …' (dòng ✗ của script, C2 T2-105).
    Trước khi sửa kết quả cũng ở biến module: F5 / tab mới đều báo đỏ mãi (token đã có nên không có nút nào bỏ được câu lỗi) tới khi
    khởi động lại máy chủ. MONG ĐỢI: chỉ tab đọc kết quả báo; F5 là hết; Gmail vẫn hiện bình thường."""
    kho_ui._dang_nhap['p'] = _PopenXong()
    tab = AppTest.from_function(_thanh_ben_kho, default_timeout=60)
    tab.run()
    assert not tab.exception, tab.exception
    assert _loi_dang_nhap(tab) == ['Đăng nhập không xong: Mất kết nối Drive (giả)'], [e.value for e in tab.sidebar.error]
    f5 = AppTest.from_function(_thanh_ben_kho, default_timeout=60)     # F5: phiên mới, cùng tiến trình máy chủ
    f5.run()
    assert not f5.exception, f5.exception
    assert not _loi_dang_nhap(f5), f'F5 vẫn báo: {_loi_dang_nhap(f5)}'
    assert any('Gmail:' in c.value for c in f5.sidebar.caption)


# ---------------------------------------------------------------- RV-8: dọn thư mục tạm làm hỏng lần đọc đã xong
@pytest.mark.skipif(sys.platform != 'win32', reason='file đang mở chỉ chặn xóa trên Windows')
def test_rv_8_load_values_file_tam_con_bi_giu_van_tra_workbook(tmp_path, monkeypatch, dia_ban_tam):
    """RV-8. Bước 1 đọc Excel TDP .xls: LibreOffice chuyển xong, openpyxl đã nạp; lúc dọn thư mục tạm phần mềm diệt virus / lập chỉ mục
    còn mở file .xlsx vừa chuyển → TemporaryDirectory.__exit__ ném PermissionError [WinError 32], Bước 1 dừng traceback dù đã đọc đủ.
    MONG ĐỢI: load_values trả workbook (bỏ qua lỗi dọn)."""
    temp = tmp_path / 'TEMP'
    temp.mkdir()
    monkeypatch.setattr(tempfile, 'tempdir', str(temp))              # %TEMP% giả
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    giu = []

    def run(cmd, **kw):
        out_dir, src = Path(cmd[cmd.index('--outdir') + 1]), Path(cmd[-1])
        wb = openpyxl.Workbook()
        wb.active['A1'] = 'Tên chủ bịa'
        wb.save(out_dir / (src.stem + '.xlsx'))
        giu.append(open(out_dir / (src.stem + '.xlsx'), 'rb'))         # "phần mềm diệt virus" mở file vừa ghi
        return subprocess.CompletedProcess(cmd, 0, '', '')
    monkeypatch.setattr(excel_io.subprocess, 'run', run)
    src = tmp_path / 'TDP Bịa 2026.xls'
    src.write_bytes(b'x')
    try:
        wb = excel_io.load_values(src)
        assert wb.active['A1'].value == 'Tên chủ bịa'
    finally:
        for f in giu:
            f.close()
