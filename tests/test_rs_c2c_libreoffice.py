"""Rà soát C2c — T4-208: lệnh LibreOffice (excel_io.chay_soffice, ocr/excel_report.recalc_check) đọc stdout/stderr của soffice không
errors='replace'. Script chạy ở chế độ UTF-8 (-X utf8 / PYTHONUTF8=1 của giao diện), soffice in dòng `convert <đường dẫn có dấu>` theo
bảng mã ANSI của Windows → luồng đọc của subprocess chết (traceback '_readerthread' vào log), stdout None; soffice lỗi thì
convert_with_libreoffice ném AttributeError thay câu 'LibreOffice không chuyển được …'. soffice giả: file .cmd in đúng các byte cho trước."""

import sys

import pytest

import config

DONG_SOFFICE = ('convert C:\\Users\\x\\Bá Nin Land Documents\\data\\t\\p\\dau_vao\\excel\\TDP Bích Động.xls -> '
                'C:\\Users\\x\\Bá Nin Land Documents\\data\\t\\p\\TDP Bích Động.xlsx using filter : Calc MS Excel 2007 XML\n')


def _soffice_gia(tmp_path, bytes_ra, ma=0):
    """'soffice' giả: file .cmd in đúng các byte bytes_ra ra stdout (như soffice in dòng `convert <đường dẫn> -> …`) rồi thoát mã ma."""
    ra = tmp_path / 'ra.bin'
    ra.write_bytes(bytes_ra)
    cmd = tmp_path / 'soffice.cmd'
    cmd.write_text(f'@echo off\r\ntype "{ra}"\r\nexit /b {ma}\r\n', encoding='ascii')
    return cmd


def test_t4_208_chay_soffice_stdout_cp1252_vo_UnicodeDecodeError(dia_ban_tam, tmp_path, monkeypatch):
    """chay_soffice trả CompletedProcess có stdout là chuỗi (đọc được dòng convert), không để luồng đọc chết."""
    import excel_io
    assert sys.flags.utf8_mode == 1, 'chạy test bằng python -X utf8 như giao diện / runner'
    cmd_path = _soffice_gia(tmp_path, DONG_SOFFICE.encode('cp1252', errors='replace'))
    monkeypatch.setattr(config, 'find_libreoffice', lambda: cmd_path)
    cmd = excel_io.lenh_soffice('--convert-to', 'xlsx', '--outdir', str(tmp_path), 'x.xls')
    try:
        kq = excel_io.chay_soffice(cmd, 'chuyển TDP Bích Động.xls', timeout=60)
    except UnicodeDecodeError as e:
        pytest.fail(f'UnicodeDecodeError lọt ra ngoài chay_soffice: {e}')
    assert isinstance(kq.stdout, str) and 'convert' in kq.stdout, f'stdout soffice mất: {kq.stdout!r}'


def test_t4_208b_convert_with_libreoffice_loi_thanh_AttributeError(dia_ban_tam, tmp_path, monkeypatch):
    """soffice thất bại (mã 1, không ra file): Bước 1 phải nhận RuntimeError 'LibreOffice không chuyển được …' kèm cách xử lý
    (1_process_land_data bắt RuntimeError → ✗), không phải AttributeError 'NoneType' object has no attribute 'strip'."""
    import excel_io
    cmd_path = _soffice_gia(tmp_path, DONG_SOFFICE.encode('cp1252', errors='replace'), ma=1)
    monkeypatch.setattr(config, 'find_libreoffice', lambda: cmd_path)
    nguon = tmp_path / 'TDP x.xls'
    nguon.write_bytes(b'xls')
    with pytest.raises(RuntimeError) as e:
        excel_io.convert_with_libreoffice(nguon, tmp_path / 'ra', timeout=60)
    assert 'LibreOffice không chuyển được TDP x.xls' in str(e.value) and 'Lưu dưới dạng .xlsx' in str(e.value), str(e.value)
    assert 'convert' in str(e.value)                                           # chi tiết soffice in ra vẫn còn


def test_t4_208_control_recalc_check_khong_vo(dia_ban_tam, tmp_path, monkeypatch):
    """Control (xanh trước và sau): Bước 5 excel_report.recalc_check cùng đầu ra soffice đó không vỡ, chỉ ghi dòng lỗi LibreOffice."""
    import openpyxl
    from ocr import excel_report
    bc = tmp_path / 'bao_cao.xlsx'
    openpyxl.Workbook().save(bc)
    cmd_path = _soffice_gia(tmp_path, DONG_SOFFICE.encode('cp1252', errors='replace'))
    monkeypatch.setattr(config, 'find_libreoffice', lambda: cmd_path)
    kq = excel_report.recalc_check(bc, 0, tmp_path / 'log')
    assert kq['loi'] and kq['loi'][0].startswith('LibreOffice'), kq
