"""Phòng thủ chiều sâu #1029/#1033/#1034: trần giải nén gói máy thợ, header tệp inline/lỗi 500, cảnh báo CORS *, .gitignore."""
import zipfile
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parent.parent


def test_goi_tho_vuot_tran_bi_tu_choi(tmp_path, monkeypatch):
    from trung_tam import tho
    goi = tmp_path / 'goi.zip'
    with zipfile.ZipFile(goi, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('a.txt', 'x' * 10000)
    monkeypatch.setattr(tho, 'TRAN_GOI_GIAI_NEN', 100)
    with pytest.raises(tho.GoiLa):
        tho.giai_nen(goi, tmp_path / 'dich')
    # gói thường vẫn giải nén được
    monkeypatch.setattr(tho, 'TRAN_GOI_GIAI_NEN', 2 * 1024 ** 3)
    tho.giai_nen(goi, tmp_path / 'dich2')
    assert (tmp_path / 'dich2' / 'a.txt').read_text() == 'x' * 10000


def test_header_inline_va_loi_500():
    don = (GOC / 'trung_tam/routers/don_dkdd.py').read_text(encoding='utf-8')
    assert don.count("'Content-Security-Policy': 'sandbox'") >= 2
    assert don.count("'X-Content-Type-Options': 'nosniff'") >= 2
    loi = (GOC / 'trung_tam/loi.py').read_text(encoding='utf-8')
    for dau in ("'X-Content-Type-Options': 'nosniff'", "'Cache-Control': 'no-store'",
                "'Cross-Origin-Resource-Policy': 'same-origin'"):
        assert dau in loi


def test_cors_sao_canh_bao_va_gitignore_bi_mat():
    cau_hinh = (GOC / 'trung_tam/cau_hinh.py').read_text(encoding='utf-8')
    assert 'TRUNG_TAM_NGUON_GOC chứa "*"' in cau_hinh
    mau = (GOC / '.gitignore').read_text(encoding='utf-8').splitlines()
    for dong in ('*.env', '!*.env.example', '*.pem', '*.key', 'id_rsa*', 'google_client.json'):
        assert dong in mau
