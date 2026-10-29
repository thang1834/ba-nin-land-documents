"""Rà soát C5f (T3-106b — người dùng chốt 29/10/2026 "chặn ≥ 95 % cả nút tải lên giao diện và Bước 4 --tham-gia"): Bước 4 --tham-gia
tự đẩy từng hồ sơ (bộ chạy không đẩy gì cho chế độ này nên không chặn hộ). Kho đã dùng ≥ 95 % (bản ghi _he_thong/dung_luong.json của
máy quản trị còn mới) → dừng trước khi nhận hồ sơ mới, cùng câu với bộ chạy ('… KHÔNG đẩy (kho từ 95%) …'); hồ sơ đã xong giữ trên
kho. Drive + Sheets giả (fixture kg của test_dieu_phoi), OCR giả, không mạng."""

import sys

import pytest

import kho
from kho import dieu_phoi, dung_luong
from kho.kho import Kho, NguoiLam
from kho.loi import KhoLoi
from test_dieu_phoi import DB, KHO, P, PH, _im, _tiep_nhan, b4, kg, ocr_gia  # noqa: F401 — fixture kg, b4 dùng lại

CHAN = 'KHÔNG đẩy (kho từ 95%)'


def _ban_ghi(kg, phan_tram):
    kk = Kho(kg.mc.ket_noi(KHO), kg.mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    dung_luong.ghi_ban_ghi_kho(kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=phan_tram, trong_drive=phan_tram, thung_rac=0))


def test_t3_106b_tham_gia_kho_96_phan_tram_khong_nhan_ho_so(kg, tmp_path):
    """Kho 96 %: vong_nhan_viec (--tham-gia, cho_xong) → KhoLoi 'Kho gần đầy … KHÔNG đẩy (kho từ 95%); máy này dừng, không nhận hồ sơ
    mới…'; không OCR, không giữ khóa hồ sơ, không dấu hoàn tất nào."""
    k, _ = _tiep_nhan(kg, ['HS01', 'HS02'])
    _, _, groups = dieu_phoi.doc_manifest(k, PH)
    _ban_ghi(kg, 96)
    da_ocr = []

    def ocr(ma):
        da_ocr.append(ma)
        return ocr_gia(tmp_path / 'A')(ma)
    with pytest.raises(KhoLoi, match=r'Kho gần đầy \(96%\).*KHÔNG đẩy \(kho từ 95%\); máy này dừng, không nhận hồ sơ mới'):
        dieu_phoi.vong_nhan_viec([kg.mo('MAY_A')], PH, groups, ocr, tmp_path / 'A', cho_xong=True, in_ra=_im)
    assert da_ocr == [] and dieu_phoi.cac_dau(k, PH, groups) == {}


def test_t3_106b_kho_day_giua_chung_dung_truoc_ho_so_ke_tiep(kg, tmp_path):
    """Kho chạm 96 % sau khi máy xong hồ sơ đầu (máy quản trị vừa ghi bản ghi mới) → hồ sơ đó đã lên kho (dấu hoàn tất), máy dừng trước
    hồ sơ kế tiếp — không nhận thêm."""
    k, _ = _tiep_nhan(kg, ['HS01', 'HS02', 'HS03'])
    _, _, groups = dieu_phoi.doc_manifest(k, PH)
    goc = ocr_gia(tmp_path / 'A')
    da_ocr = []

    def ocr(ma):
        da_ocr.append(ma)
        _ban_ghi(kg, 96)
        return goc(ma)
    with pytest.raises(KhoLoi, match=CHAN.replace('(', r'\(').replace(')', r'\)')):
        dieu_phoi.vong_nhan_viec([kg.mo('MAY_A')], PH, groups, ocr, tmp_path / 'A', cho_xong=True, in_ra=_im)
    assert len(da_ocr) == 1 and sorted(dieu_phoi.cac_dau(k, PH, groups)) == da_ocr


def test_control_t3_106b_tham_gia_kho_con_cho_van_lam_het(kg, tmp_path):
    """CONTROL: kho 60 % (hoặc chưa có bản ghi) → --tham-gia nhận và xong mọi hồ sơ như trước."""
    k, _ = _tiep_nhan(kg, ['HS01', 'HS02'])
    _, _, groups = dieu_phoi.doc_manifest(k, PH)
    _ban_ghi(kg, 60)
    dem = dieu_phoi.vong_nhan_viec([kg.mo('MAY_A')], PH, groups, ocr_gia(tmp_path / 'A'), tmp_path / 'A', cho_xong=True, in_ra=_im)
    assert dem['xong'] == 2 and sorted(dieu_phoi.cac_dau(k, PH, groups)) == ['HS01', 'HS02']


def test_t3_106b_script_buoc4_tham_gia_dung_voi_cau_ro(kg, b4, dia_ban_tam, tmp_path, monkeypatch):
    """Đường script (4_ocr_processor.py --dot p1 --tham-gia qua bộ chạy): kho 96 % → SystemExit '✗ Kho gần đầy … KHÔNG đẩy (kho từ 95%);
    máy này dừng…' (bộ chạy in mã thoát 1, TRANG_THAI 'lần chạy cuối lỗi'); không gọi OCR."""
    _tiep_nhan(kg, ['HS01'])
    _ban_ghi(kg, 96)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: kg.mo('MAY_A'))
    monkeypatch.setenv(kho.VIEC_ENV, 'job1')
    goi = []
    monkeypatch.setattr(b4, 'process_ho_so', lambda *a, **kw: goi.append(a) or ocr_gia(tmp_path)(a[0]))
    monkeypatch.setattr(b4.llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    monkeypatch.setattr(b4.llm_ocr, 'kiem_ket_noi', lambda provs=None, timeout=3: (True, 'giả'))   # không gọi mạng
    monkeypatch.setattr(sys, 'argv', ['4_ocr_processor.py', '--dot', P, '--dia-ban', DB, '--tham-gia', '--engine', 'llm'])
    with pytest.raises(SystemExit, match=r'✗ Kho gần đầy \(96%\).*KHÔNG đẩy \(kho từ 95%\); máy này dừng, không nhận hồ sơ mới'):
        b4.main()
    assert goi == []
