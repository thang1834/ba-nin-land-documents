"""Rà soát C2 (sửa sau review, RV-2 của T3-206 / T8-201): Bước 4 tat-ca --workers > 1, một tiến trình con bị ngắt (Windows ngắt vì
thiếu RAM, pdfium sập bản địa) → pool vỡ, MỌI hồ sơ còn chờ / đang chạy cùng ném BrokenProcessPool. Đó không phải lỗi file của các hồ
sơ đó: dòng 'Chưa OCR xong' và câu ✗ cuối không được bảo "sửa / xin lại file PDF" cho chúng mà khuyên giảm "Hồ sơ xử lý song song"
rồi chạy lại với mã phiên mới. Hàm OCR giả chạy trong luồng (không gọi 9router), dữ liệu bịa."""

import json
from concurrent.futures.process import BrokenProcessPool

import pytest

from test_rs_c2c_buoc4_ocr import _chay, _chuan_bi, _dong_bang, _nguon, _ocr_gia, b4  # noqa: F401 — b4 là fixture dùng lại

VO = 'A process in the process pool was terminated abruptly while the future was running or pending.'


def _ocr_vo_pool(b4, vo=(), hong=()):
    """Như _ocr_gia; hồ sơ trong `vo` ném BrokenProcessPool như future của pool đã vỡ."""
    goc = _ocr_gia(b4, hong)

    def ocr(ma, *a, **k):
        if ma in vo:
            raise BrokenProcessPool(VO)
        return goc(ma, *a, **k)
    return ocr


def _chay_bat(b4, monkeypatch, src):
    try:
        _chay(b4, monkeypatch, '--source', str(src), '--khong-sap-xep', '--workers', '2')
    except SystemExit as e:
        return e
    return None


def test_rv2_pool_vo_khong_bao_sua_file_pdf(b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
    """HS1 xong; HS2, HS3 rơi vì pool vỡ. ĐÚNG: ✗ nêu tiến trình con bị ngắt; dòng Chưa OCR xong và câu cuối khuyên giảm "Hồ sơ xử lý
    song song" rồi chạy lại với mã phiên mới, không bảo sửa / xin lại file PDF; tong_ket.ho_so_loi vẫn ghi hai hồ sơ (để dựng lại bảng)."""
    _chuan_bi(b4, monkeypatch, workers=2)
    monkeypatch.setattr(b4, 'process_ho_so', _ocr_vo_pool(b4, vo={'HS2', 'HS3'}))
    td = dia_ban_tam.thu_muc_dot('p1')
    loi = _chay_bat(b4, monkeypatch, _nguon(tmp_path, ['HS1', 'HS2', 'HS3']))
    out = capsys.readouterr().out
    assert loi is not None and loi.code not in (0, None), 'phải thoát mã 1 sau khi ghi đủ'
    assert 'tiến trình con bị ngắt' in out, out
    assert 'xin lại file PDF' not in str(loi.code) and 'Hồ sơ xử lý song song' in str(loi.code), loi.code
    dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
    for ma in ('HS2', 'HS3'):
        van_de = dong[f'{ma}#1']['Vấn đề tự phát hiện']
        assert dong[f'{ma}#1']['Phân loại C,D,I,J (OCR)'] == 'Chưa OCR xong' and 'xin lại file PDF' not in van_de, van_de
        assert 'tiến trình con bị ngắt' in van_de and 'song song' in van_de, van_de
    tk = json.loads(td['TONG_KET'].read_text(encoding='utf-8'))
    assert sorted(tk['ho_so_loi']) == ['HS2', 'HS3'], tk.get('ho_so_loi')
    capsys.readouterr()
    _chay(b4, monkeypatch, '--chi-tao-ra-soat')                     # dựng lại bảng từ tong_ket: câu khuyên vẫn đúng nguyên nhân
    moi = next(td['DOT'].glob('ra_soat_moi_*.xlsx'))
    van_de = {d['ID dòng']: d for d in _dong_bang(moi)}['HS2#1']['Vấn đề tự phát hiện']
    assert 'xin lại file PDF' not in van_de and 'song song' in van_de, van_de


def test_rv2_pool_vo_cung_ho_so_loi_file(b4, dia_ban_tam, tmp_path, monkeypatch, capsys):
    """HS2 lỗi file thật (RuntimeError), HS3 rơi vì pool vỡ: câu cuối nêu cả hai cách — giảm song song cho hồ sơ rơi, sửa / xin lại PDF
    cho hồ sơ lỗi file; dòng của HS2 vẫn bảo sửa / xin lại file PDF."""
    _chuan_bi(b4, monkeypatch, workers=2)
    monkeypatch.setattr(b4, 'process_ho_so', _ocr_vo_pool(b4, vo={'HS3'}, hong={'HS2'}))
    td = dia_ban_tam.thu_muc_dot('p1')
    loi = _chay_bat(b4, monkeypatch, _nguon(tmp_path, ['HS1', 'HS2', 'HS3']))
    assert loi is not None
    cau = str(loi.code)
    assert 'Hồ sơ xử lý song song' in cau and 'xin lại file PDF' in cau and 'HS3' in cau, cau
    dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
    assert 'xin lại file PDF' in dong['HS2#1']['Vấn đề tự phát hiện'] and 'pdfium' in dong['HS2#1']['Vấn đề tự phát hiện']
    assert 'xin lại file PDF' not in dong['HS3#1']['Vấn đề tự phát hiện']


@pytest.mark.parametrize('workers', [1, 2])
def test_control_rv2_loi_file_van_bao_sua_pdf(b4, dia_ban_tam, tmp_path, monkeypatch, capsys, workers):
    """Đối chứng: chỉ có lỗi file (không pool vỡ) → câu cuối và dòng Chưa OCR xong giữ nguyên lời khuyên sửa / xin lại file PDF."""
    _chuan_bi(b4, monkeypatch, {'HS2'}, workers)
    td = dia_ban_tam.thu_muc_dot('p1')
    try:
        _chay(b4, monkeypatch, '--source', str(_nguon(tmp_path, ['HS1', 'HS2'])), '--khong-sap-xep', '--workers', str(workers))
    except SystemExit as e:
        loi = e
    assert 'Sửa / xin lại file PDF rồi chạy Bước 4 riêng các hồ sơ đó' in str(loi.code) and 'song song' not in str(loi.code)
    dong = {d['ID dòng']: d for d in _dong_bang(td['RA_SOAT'])}
    assert 'xin lại file PDF' in dong['HS2#1']['Vấn đề tự phát hiện']
