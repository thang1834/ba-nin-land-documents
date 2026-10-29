"""Rà soát C5f (T3-106b — người dùng chốt 29/10/2026 "chặn ≥ 95 % cả nút tải lên giao diện và Bước 4 --tham-gia"): kho đã dùng ≥ 95 %
(bản ghi _he_thong/dung_luong.json của máy quản trị còn mới) thì các nút tải file lên kho báo đỏ, không tải file nào — cùng câu với bộ
chạy ('… KHÔNG đẩy (kho từ 95%) …'). Drive + Sheets giả (fixture kg của test_giao_dien_kho), AppTest, không mạng."""

import json

import pytest

import config
from conftest import ROOT
from kho import dung_luong
from kho.loi import KhoLoi
from test_giao_dien_kho import BO_FILE, DB, KHO, _RunnerGia, kg  # noqa: F401 — fixture kg

from core import kho_ui  # noqa: E402  (test_giao_dien_kho đã thêm ui/ vào sys.path)

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
CHAN = 'KHÔNG đẩy (kho từ 95%)'


def _ban_ghi(kg, da_dung, gioi_han=100):
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email=KHO, gioi_han=gioi_han, da_dung=da_dung, trong_drive=da_dung,
                                                           thung_rac=0))
    kho_ui.lam_moi()


def test_t3_106b_kho_96_phan_tram_cac_ham_tai_len_khong_tai(kg):
    """Kho 96 %: tai_len_excel / tai_len_ho_so / tai_len_dgn → KhoLoi 'Kho gần đầy … KHÔNG đẩy (kho từ 95%); chưa tải file nào lên';
    tai_len_bao_cao_ngay trả câu đó (trang Báo cáo ngày st.error); không file nào lên kho."""
    _ban_ghi(kg, 96)
    for ham in (lambda: kho_ui.tai_len_excel([('TDP A.xlsx', b'x')]),
                lambda: kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF')]),
                lambda: kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'dgn')])):
        with pytest.raises(KhoLoi, match=r'Kho gần đầy \(\d+%\).*KHÔNG đẩy \(kho từ 95%\); chưa tải file nào lên'):   # gói giả 100 byte
            ham()
    cau = kho_ui.tai_len_bao_cao_ngay(b'xlsx')
    assert 'Kho gần đầy' in cau and CHAN in cau
    for p in ('dau_vao/excel/TDP A.xlsx', 'dau_vao/ho_so_quet/bo1/HS1/HS1-GCN.pdf', 'dau_vao/ban_do/sqh/DC81.dgn',
              f'bao_cao_ngay/{config.BAO_CAO_NGAY_FILE}'):
        assert kg.k.thong_tin(f'{DB}/{p}') is None, p


def test_t3_106b_tinh_ca_phan_sap_tai(kg):
    """Kho 90 % (gói 100 byte giả): tải 6 byte → 96 % sau khi tải → chặn; tải 1 byte → 91 % → tải được (cùng cách tính với bộ chạy)."""
    _ban_ghi(kg, 90)
    with pytest.raises(KhoLoi, match='KHÔNG đẩy'):
        kho_ui.tai_len_excel([('TDP A.xlsx', b'x' * 6)])
    assert kho_ui.tai_len_excel([('TDP B.xlsx', b'x')])[0][2] == ''


def test_control_t3_106b_kho_con_cho_hoac_ban_ghi_cu_van_tai(kg, monkeypatch):
    """CONTROL: chưa có bản ghi, kho 60 %, hay bản ghi cũ quá 1 giờ (việc nền máy quản trị dừng — thanh bên đã báo) → tải bình thường."""
    assert kho_ui.tai_len_excel([('TDP A.xlsx', b'a')])[0][2] == ''
    _ban_ghi(kg, 60)
    assert kho_ui.tai_len_ho_so('bo1', [('HS1-GCN.pdf', b'%PDF')])[0][2] == ''
    _ban_ghi(kg, 96)
    monkeypatch.setattr(dung_luong, 'ban_ghi_cu', lambda dl, bay_gio=None: True)
    assert kho_ui.tai_len_dgn('sqh', [('DC81.dgn', b'dgn')])[0][2] == ''
    assert kho_ui.tai_len_bao_cao_ngay(b'xlsx') == ''


def test_t3_106b_trang_chay_buoc_nut_tai_len_bao_do_khong_tai(kg):
    """Trang Chạy bước Excel chế độ kho, kho 96 %: chọn file → '⬆ Tải lên kho' → st.error 'Không tải lên kho được: Kho gần đầy … KHÔNG
    đẩy (kho từ 95%)…', không có dòng ✓ đã tải, file không lên kho."""
    _ban_ghi(kg, 96)
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '1_luong_excel.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    at.get('file_uploader')[0].set_value(('TDP A.xlsx', b'x', 'application/octet-stream')).run()
    at.button(key='excel_tai_len_nut').click().run()
    assert not at.exception, at.exception
    loi = [e.value for e in at.error if 'Không tải lên kho được' in e.value]
    assert loi and 'Kho gần đầy' in loi[0] and CHAN in loi[0], [e.value for e in at.error]
    assert not [s.value for s in at.success if 'TDP A.xlsx' in s.value]
    assert kg.k.thong_tin(f'{DB}/dau_vao/excel/TDP A.xlsx') is None


def test_t3_106b_trang_ban_do_tai_dgn_bao_do_khong_tai_khong_doc(kg, monkeypatch):
    """Trang Bản đồ chế độ kho, kho 96 %: chọn file .dgn (tự tải lên rồi đọc) → st.error 'Không tải lên kho được: … KHÔNG đẩy (kho từ
    95%)…', .dgn không lên kho, không chạy lượt đọc."""
    from core import runner as R
    kg.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
    r = _RunnerGia()
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    _ban_ghi(kg, 96)
    at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    next(f for f in at.get('file_uploader') if f.key == 'up_dgn').set_value(('DC81.dgn', b'dgn', 'application/octet-stream')).run()
    assert not at.exception, at.exception
    loi = [e.value for e in at.error if 'Không tải lên kho được' in e.value]
    assert loi and CHAN in loi[0], [e.value for e in at.error]
    assert kg.k.thong_tin(f'{DB}/dau_vao/ban_do/sqh/DC81.dgn') is None and not r.goi, r.goi
