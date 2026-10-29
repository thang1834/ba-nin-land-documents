"""Rà soát C3 (29/10/2026) — chữ trên giao diện / dòng lệnh khớp hành vi, và cảnh báo bảng rà soát cũ sau --phan-tich-lai.
Dữ liệu đều bịa (địa bàn giả 't/p'), không gọi LibreOffice, Google hay 9router thật.

T2-106  ô Mã phiên mới mặc định phien_<ngày> (trang Excel); từ 29/10/2026 luồng hồ sơ quét không dùng mã này (phiên ocr_<đơn vị>
        theo ô Tổ dân phố) — help và tài liệu nói rõ hai luồng không đè nhau (trước: help "không trùng phiên đã có").
T2-107  cảnh báo Bước 4 Ép chạy lại nói "dời … _cu_ (không xóa)" (trước: "tích Ép chạy lại để xóa kết quả cũ" — trái help ô tích).
T10-112 khung "Bước này làm gì" và HUONG_DAN trỏ quy tắc cột sang câu Hỏi đáp (trước: README trong dau_vao/excel/ — không ai tạo).
T8-903  --phan-tich-lai tạo ra_soat_moi_<giờ>, bảng cũ không đổi: lệnh in nhắc chọn bảng mới; Bước 5 trên bảng cũ in ⚠.
"""
import ast
import shutil
import sys
from pathlib import Path

import pytest

import config
from conftest import load_script
from test_rs_c2c_buoc5 import _chay_b5, _dong, _phien

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import commands, huong_dan  # noqa: E402

HD = ROOT / 'HUONG_DAN_SU_DUNG.md'


def _hoi_dap(cau):
    return next(a for _, q, a in huong_dan.HOI_DAP if q == cau)


# ---------------------------------------------------------------- T2-106: mã phiên mặc định chung hai luồng
@pytest.mark.ma_nguon
def test_t2_106_help_ma_phien_moi_noi_ro_hai_luong_dung_chung():
    """Help của ô 'Mã phiên mới' (ui/trang/chay_buoc.py, chỉ trang Excel) nói mặc định phien_<ngày> và luồng hồ sơ quét dùng phiên
    riêng ocr_<đơn vị> nên hai luồng không đè nhau — không còn dặn 'không trùng phiên đã có'."""
    t = ast.parse((ROOT / 'ui' / 'trang' / 'chay_buoc.py').read_text(encoding='utf-8'))
    o = next(n for n in ast.walk(t) if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'text_input'
             and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == 'Mã phiên mới')
    h = next(k.value.value for k in o.keywords if k.arg == 'help')
    assert 'không trùng phiên đã có' not in h, h
    assert 'phien_<ngày>' in h and 'ocr_<đơn vị>' in h and 'không đè' in h, h


def test_t2_106_tai_lieu_dat_ma_phien_noi_ro_hai_luong_dung_chung():
    """Câu Hỏi đáp 'Đặt mã phiên thế nào?' (trang Hỏi đáp = HUONG_DAN mục 8) và Hướng dẫn chi tiết mục 4 nói cùng ý: luồng Excel đặt
    mã phiên, luồng hồ sơ quét không có ô mã phiên (ocr_<đơn vị> theo ô Tổ dân phố)."""
    tl = _hoi_dap('Đặt mã phiên thế nào?')
    assert 'không trùng phiên đã có' not in tl
    assert '`phien_<ngày>`' in tl and '`ocr_<đơn vị>`' in tl and 'không đè kết quả của nhau' in tl, tl
    assert tl in HD.read_text(encoding='utf-8')
    muc4 = huong_dan.noi_dung('t/p').split('\n## 4. ')[1].split('\n## ')[0]
    assert 'không có ô mã phiên' in muc4 and '`ocr_<tên dạng mã>`' in muc4


# ---------------------------------------------------------------- T2-107: Ép chạy lại dời, không xóa
def test_t2_107_canh_bao_ep_chay_lai_noi_doi_khong_xoa(dia_ban_tam):
    _, a, w = commands.build_argv(4, {'don_vi': 'Bích Động', 'ghi_de': True})
    canh_bao = next(x for x in w if x.startswith('Ép chạy lại'))
    assert '--ghi-de' in a
    assert 'để xóa kết quả cũ' not in canh_bao and '_cu_<thời gian>/ (không xóa)' in canh_bao, canh_bao
    assert not [x for x in commands.build_argv(4, {'don_vi': 'Bích Động'})[2] if 'script sẽ từ chối' in x]   # theo đơn vị: không từ chối


# ---------------------------------------------------------------- T10-112: không trỏ README trong dau_vao/
def test_t10_112_bay_buoc_nay_lam_gi_tro_cau_hoi_dap():
    """Khung 'Bước này làm gì' (commands.STAGE_INFO / KIEM_TRA_INFO) không trỏ README trong thư mục dữ liệu (config.tao_dia_ban chỉ ghi
    README cấp địa bàn — người dùng chốt không tạo thêm); câu Hỏi đáp được trỏ tới phải có thật."""
    chuan_bi = [x for d in (*commands.STAGE_INFO.values(), *commands.KIEM_TRA_INFO.values()) for x in d.get('chuan_bi', [])]
    assert not [x for x in chuan_bi if 'README' in x], chuan_bi
    cau_hoi = {q for _, q, _ in huong_dan.HOI_DAP}
    tro = [x for x in chuan_bi if 'Hỏi đáp' in x]
    assert tro and all('Excel của tổ cần những gì?' in x for x in tro) and 'Excel của tổ cần những gì?' in cau_hoi


def test_t10_112_huong_dan_khong_tro_readme_dau_vao():
    md = HD.read_text(encoding='utf-8')
    assert 'dau_vao/excel/README' not in md and 'README của thư mục đó' not in md
    assert '*Quét và đặt tên file thế nào?*' in md and '*Excel của tổ cần những gì?*' in md
    for p in (ROOT / 'docs' / 'loi-thuong-gap.md', ROOT / 'docs' / 'kien-truc.md'):
        t = p.read_text(encoding='utf-8')
        assert 'dau_vao/excel/README.md`' not in t.replace('`dau_vao/excel/` không có README', ''), p.name
    assert 'Mỗi thư mục dữ liệu có `README.md`' not in (ROOT / 'docs' / 'kien-truc.md').read_text(encoding='utf-8')


# ---------------------------------------------------------------- T8-903: bảng rà soát cũ sau --phan-tich-lai
def test_t8_903_bang_tao_sau_theo_gio_trong_ten():
    b5 = load_script('5_export_ocr_report.py')
    ten = ['ra_soat.xlsx', 'ra_soat_moi_20261029_090000.xlsx', 'ra_soat_moi_20261029_120000', 'ra_soat_cu_tay.xlsx']
    assert b5.bang_tao_sau('ra_soat.xlsx', ten) == ['ra_soat_moi_20261029_120000', 'ra_soat_moi_20261029_090000.xlsx']
    assert b5.bang_tao_sau(Path('x') / 'ra_soat_moi_20261029_090000.xlsx', ten) == ['ra_soat_moi_20261029_120000']
    assert b5.bang_tao_sau('ra_soat_moi_20261029_120000.xlsx', ten) == []
    assert b5.bang_tao_sau('ra_soat', ['ra_soat.xlsx']) == []
    assert b5.bang_tao_sau('bang_tu_dat.xlsx', ten) == []                 # bảng người dùng tự đặt tên: không biết thứ tự


def test_t8_903_buoc5_tren_bang_cu_canh_bao_chon_bang_moi(dia_ban_tam, monkeypatch, capsys):
    """Phiên có ra_soat_moi_<giờ> (sau --phan-tich-lai) mà Bước 5 vẫn dùng ra_soat.xlsx mặc định → dòng ⚠ nêu bảng mới và cách chọn;
    chọn đúng bảng mới (--ra-soat) thì không cảnh báo."""
    td = _phien(dia_ban_tam, [_dong('HS1')])
    moi = td['DOT'] / 'ra_soat_moi_20261029_120000.xlsx'
    shutil.copy(td['RA_SOAT'], moi)
    _chay_b5(monkeypatch)
    out = capsys.readouterr().out
    assert '⚠ Phiên có bảng rà soát tạo sau bảng đang dùng (ra_soat_moi_20261029_120000.xlsx)' in out, out[-800:]
    assert f'--ra-soat "{moi}"' in out and 'Người kiểm sửa' in out
    # ra_soat.xlsx tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng) thì mới hơn ra_soat_moi_* mà tên không cho biết: câu dặn bỏ qua
    assert 'ra_soat.xlsx vừa tạo lại (đổi tên bảng hỏng rồi Chỉ tạo lại bảng rà soát) thì nó mới hơn các bảng trên: bỏ qua' in out
    _chay_b5(monkeypatch, '--ra-soat', str(moi), '--out-dir', str(td['DOT'] / 'bao_cao_2'))   # cùng phút: thư mục báo cáo khác
    assert 'tạo sau bảng đang dùng' not in capsys.readouterr().out


def test_t8_903_phan_tich_lai_in_nhac_chon_bang_moi(dia_ban_tam, monkeypatch, capsys):
    b4 = load_script('4_ocr_processor.py')
    monkeypatch.setattr(b4, 'reparse_batch', lambda d: (d / 'ra_soat_moi_20261029_120000.xlsx', 3))
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', 'p1', '--dia-ban', 't/p', '--phan-tich-lai'])
    b4.main()
    out = capsys.readouterr().out
    assert 'Bước 5 chọn bảng ra_soat_moi_20261029_120000.xlsx' in out and '--ra-soat "' in out, out[-600:]
    monkeypatch.setattr(b4, 'reparse_batch', lambda d: (d / 'ra_soat.xlsx', 3))      # phiên chưa có bảng: bảng đầu, không nhắc
    b4.main()
    assert 'Bước 5 chọn bảng' not in capsys.readouterr().out


def test_t8_903_ten_bang_kho_liet_ke_bang_cua_phien(dia_ban_tam, monkeypatch):
    """Chạy trên kho: tên các bảng ra_soat* của phiên lấy bằng một lượt liệt kê; lỗi kho → [] (cảnh báo bỏ qua, Bước 5 chạy tiếp)."""
    import kho
    from kho.loi import KhoLoi
    b5 = load_script('5_export_ocr_report.py')

    class _Tep:
        def __init__(self, p):
            self.duong_dan = p

    class _Kho:
        def liet_ke(self, p):
            assert p == f'{config.DIA_BAN}/dot/p1'
            return [_Tep(f'{p}/{t}') for t in ('ho_so', 'manifest.json', 'ra_soat.xlsx', 'ra_soat_moi_20261029_120000.xlsx')]
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda *a, **kw: (_Kho(), None))
    assert b5.ten_bang_kho('p1') == ['ra_soat.xlsx', 'ra_soat_moi_20261029_120000.xlsx']

    def hong(*a, **kw):
        raise KhoLoi('Drive không phản hồi')
    monkeypatch.setattr(kho, 'mo_kho_bang', hong)
    assert b5.ten_bang_kho('p1') == []


@pytest.mark.parametrize('tep', ['HUONG_DAN_SU_DUNG.md', 'docs/cac-buoc.md', 'docs/bao-tri.md', 'docs/loi-thuong-gap.md'])
def test_t8_903_tai_lieu_nhac_chon_bang_moi_sau_phan_tich_lai(tep):
    assert 'Phiên có bảng rà soát tạo sau bảng đang dùng' in (ROOT / tep).read_text(encoding='utf-8'), tep
