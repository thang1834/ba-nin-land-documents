"""scripts/don_anh_trang.py: xóa ảnh trang PNG của phiên OCR cũ — chỉ ảnh dựng lại được từ PDF cùng tên trong ho_so/<Mã>/."""

import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

from conftest import pdf_gia  # noqa: E402

import don_anh_trang as D  # noqa: E402


def _png(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (20, 10), 'white').save(p)
    return p


def _phien(cfg, ma):
    """Phiên có HS1 (PDF 2 trang + 2 PNG đúng), HS2 (PNG thừa trang 3, PNG không có PDF), HS3 (PDF hỏng + PNG)."""
    hs = cfg.thu_muc_dot(ma)['HO_SO']
    pdf_gia(hs / 'HS1' / 'HS1-GCN.pdf', pages=2)
    dung = [_png(hs / 'HS1' / f'HS1-GCN_p{n}.png') for n in (1, 2)]
    pdf_gia(hs / 'HS2' / 'HS2-GT.pdf', pages=2)
    thua = _png(hs / 'HS2' / 'HS2-GT_p3.png')
    khong_pdf = _png(hs / 'HS2' / 'HS2-GCN_p1.png')
    (hs / 'HS3').mkdir()
    (hs / 'HS3' / 'HS3-GCN.pdf').write_bytes(b'khong phai pdf')
    hong = _png(hs / 'HS3' / 'HS3-GCN_p1.png')
    (hs / 'HS1' / 'HS1.json').write_text('{}', encoding='utf-8')
    (hs / 'HS1' / 'anh_khac.png').write_bytes(b'x')          # không theo mẫu _p<n> → không đụng
    return dung, [thua, khong_pdf, hong]


def test_quet_chi_lay_anh_dung_lai_duoc(dia_ban_tam):
    dung, giu = _phien(dia_ban_tam, 'p1')
    xoa, con = D.quet(dia_ban_tam.thu_muc_dot('p1')['DOT'])
    assert sorted(p for p, _ in xoa) == sorted(dung) and all(b > 0 for _, b in xoa)
    assert sorted(p for p, _ in con) == sorted(giu)
    ly_do = dict(con)
    assert 'ít trang' in ly_do[giu[0]] and ly_do[giu[1]] == 'không có PDF cùng tên' and ly_do[giu[2]] == 'PDF không mở được'
    assert D.quet(dia_ban_tam.thu_muc_dot('khong_co')['DOT']) == ([], [])


def test_thu_khong_xoa_roi_xoa_that(dia_ban_tam, capsys):
    dung, giu = _phien(dia_ban_tam, 'p1')
    assert D.main(['--dot', 'p1', '--thu']) == 0
    o = capsys.readouterr().out
    assert all(p.exists() for p in dung + giu) and '[thử] p1: 2 ảnh xóa được' in o and 'Sẽ xóa 2 ảnh trang' in o and 'không --thu' in o
    assert D.main(['--dot', 'p1']) == 0
    o = capsys.readouterr().out
    assert not any(p.exists() for p in dung) and all(p.exists() for p in giu)
    assert '✅ Đã xóa 2 ảnh trang' in o and o.count('⚠ giữ') == 3 and 'HS2/HS2-GCN_p1.png: không có PDF cùng tên' in o.replace('\\', '/')
    hs = dia_ban_tam.thu_muc_dot('p1')['HO_SO']
    assert (hs / 'HS1' / 'HS1-GCN.pdf').is_file() and (hs / 'HS1' / 'HS1.json').is_file() and (hs / 'HS1' / 'anh_khac.png').is_file()


def test_tat_ca_moi_phien_bo_thu_muc_gach_duoi(dia_ban_tam, capsys):
    a, _ = _phien(dia_ban_tam, 'p1')
    b, _ = _phien(dia_ban_tam, 'ocr_x')
    c, _ = _phien(dia_ban_tam, '_tam')
    assert D.main(['--tat-ca']) == 0
    assert not any(p.exists() for p in a + b) and all(p.exists() for p in c)
    assert 'Đã xóa 4 ảnh trang' in capsys.readouterr().out


def test_can_dung_mot_trong_hai_tham_so(dia_ban_tam):
    with pytest.raises(SystemExit):
        D.main([])
    with pytest.raises(SystemExit):
        D.main(['--dot', 'p1', '--tat-ca'])
    with pytest.raises(SystemExit, match='Không có phiên'):
        D.main(['--dot', 'khong_co'])
