"""Tên bảng rà soát theo phiên (18/11/2026 — người dùng: "đổi tên file rà soát theo phiên đi, ví dụ "rà soát an đức", "đơn DKDD an đức"";
"các phiên này cũng đổi tên có dấu đi nhìn cho dễ"): bảng chính "Rà soát <thôn>.xlsx" / "Đơn ĐKĐĐ <thôn>.xlsx", phiên còn ra_soat.xlsx
dùng tiếp file đó, máy chủ trung tâm / kho giữ khóa ra_soat.xlsx; lệnh scripts/doi_ten_bang_ra_soat.py đổi tên bảng đã có."""

import json
import sys
from pathlib import Path

import config

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import doi_ten_bang_ra_soat as DT  # noqa: E402


def _phien(goc, ma, don_vi, bang='ra_soat.xlsx'):
    d = goc / ma
    d.mkdir(parents=True)
    (d / 'manifest.json').write_text(json.dumps({'don_vi': don_vi} if don_vi else {}, ensure_ascii=False), encoding='utf-8')
    if bang:
        (d / bang).write_bytes(b'x')
    return d


def test_ten_bang_va_ten_phien():
    assert config.review_table_name('ocr_an_duc', 'An Đức') == 'Rà soát An Đức.xlsx'
    assert config.review_table_name('ddk_an_duc', 'An Đức') == 'Đơn ĐKĐĐ An Đức.xlsx'
    assert config.review_table_name('ocr_x', ' A/B:  c ') == 'Rà soát A B c.xlsx'       # ký tự cấm trong tên file → dấu cách
    assert config.review_table_name('phien_2026', '') == 'ra_soat.xlsx'
    assert config.session_name('ddk_vu_xa', 'Vũ Xá') == 'Đơn ĐKĐĐ Vũ Xá' and config.session_name('phien_2026', None) == 'phien_2026'


def test_nhan_ra_bang_va_khoa_may_chu():
    for ten in ('ra_soat.xlsx', 'Rà soát An Đức.xlsx', 'Đơn ĐKĐĐ Chợ Sa.xlsx'):
        assert config.is_main_table(ten) and config.is_review_table(ten) and config.table_key(ten) == 'ra_soat.xlsx'
    phu = 'ra_soat_moi_20261118_101010.xlsx'
    assert not config.is_main_table(phu) and config.is_review_table(phu) and config.table_key(phu) == phu
    for ten in ('~$Rà soát An Đức.xlsx', 'Rà soát.xlsx', 'khac.xlsx', 'Rà soát An Đức.xlsx.1a2b.tmp'):
        assert not config.is_review_table(ten)


def test_bang_chinh_ten_cu_truoc_roi_ten_theo_thon(tmp_path):
    cu = _phien(tmp_path, 'ocr_an_duc', 'An Đức')
    assert config.review_table(cu) == cu / 'ra_soat.xlsx'                              # chưa đổi tên: dùng file cũ
    moi = _phien(tmp_path, 'ddk_an_duc', 'An Đức', bang='Đơn ĐKĐĐ An Đức.xlsx')
    (moi / 'ra_soat_moi_20261118_101010.xlsx').write_bytes(b'x')
    assert config.review_table(moi) == moi / 'Đơn ĐKĐĐ An Đức.xlsx'
    assert [p.name for p in config.review_tables(moi)] == ['Đơn ĐKĐĐ An Đức.xlsx', 'ra_soat_moi_20261118_101010.xlsx']
    chua = _phien(tmp_path, 'ocr_cho_sa', 'Chợ Sa', bang='')
    assert config.review_table(chua).name == 'Rà soát Chợ Sa.xlsx' and config.review_tables(chua) == []   # Bước 4 sẽ tạo tên mới
    assert config.batch_folder('ocr_cho_sa', batch_dir=tmp_path)['REVIEW'] == chua / 'Rà soát Chợ Sa.xlsx'


def test_lenh_doi_ten(tmp_path, capsys):
    dot = tmp_path / 'tinh_t' / 'xa_p' / 'dot'
    a = _phien(dot, 'ocr_an_duc', 'An Đức')
    b = _phien(dot, 'ddk_cho_sa', 'Chợ Sa')
    c = _phien(dot, 'phien_cu', '')                                                     # không theo thôn: giữ
    d = _phien(dot, 'ocr_mo', 'Mở')
    (d / '~$ra_soat.xlsx').write_bytes(b'x')                                           # đang mở trong Excel: giữ
    assert DT.main(['--data-root', str(tmp_path)]) == 0
    assert (a / 'ra_soat.xlsx').exists() and 'Sẽ đổi 2 bảng, giữ 2.' in capsys.readouterr().out    # chưa --chay: không đổi gì
    assert DT.main(['--data-root', str(tmp_path), '--chay']) == 0
    assert (a / 'Rà soát An Đức.xlsx').exists() and not (a / 'ra_soat.xlsx').exists()
    assert (b / 'Đơn ĐKĐĐ Chợ Sa.xlsx').exists() and (c / 'ra_soat.xlsx').exists() and (d / 'ra_soat.xlsx').exists()
    assert 'Đã đổi 2 bảng, giữ 2.' in capsys.readouterr().out


def test_lenh_doi_ten_mac_dinh_thu_muc_data(tmp_path, monkeypatch):
    """Không ghi --data-root: tìm trong <DATA_ROOT>/data/ (lần chạy đầu 18/11/2026 tìm nhầm ở thư mục dự án, báo 0 bảng)."""
    a = _phien(tmp_path / 'data' / 'tinh_t' / 'xa_p' / 'dot', 'ocr_an_duc', 'An Đức')
    monkeypatch.setattr(config, 'DATA_ROOT', tmp_path)
    assert DT.main(['--chay']) == 0 and (a / 'Rà soát An Đức.xlsx').exists()
