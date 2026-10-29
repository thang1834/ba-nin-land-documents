"""Rà soát C5a (T3-203, chép từ hunter T3b): bảng điều phối (kho/dieu_phoi.bang_dieu_phoi) đọc bằng một kết nối kho sống lâu — trước
29/10/2026 là kết nối của giao diện (kho_ui.ket_noi, sống suốt tiến trình Streamlit); trang Chạy bước OCR đã bỏ chế độ nhiều máy và bảng
điều phối (người dùng chốt 29/10/2026), hàm vẫn giữ ở kho/dieu_phoi.py nên test giữ với kết nối sống lâu của fixture kg — sau khi phiên
bị Ép chạy lại (--ghi-de + tiếp nhận lại) từ bộ chạy (kết nối khác). Drive giả + Sheets giả, không AppTest.

Khác bản hunter: đồng hồ của Kho chạy quá hạn nhớ ID thư mục (kho.NHO_THU_MUC) trước lần đọc lại — bước Ép chạy lại (kéo, tiếp nhận,
đẩy) chạy lâu hơn hạn đó."""

from kho import dieu_phoi
from test_dieu_phoi import PH, _im, _tiep_nhan, ocr_gia
from test_giao_dien_kho import kg  # noqa: F401 — fixture: một Kho cố định (MAY_A) sống suốt test, như kết nối giao diện trước đây
from test_rs_c5a_dieu_phoi import _tiep_nhan_lai, qua_han_nho_thu_muc


def test_t3_203_bang_dieu_phoi_dem_dau_cu_sau_ghi_de(kg, tmp_path, monkeypatch):
    """T3-203: kết nối sống lâu đã đọc bảng điều phối của phiên p1 (2/2 xong); bộ chạy (kết nối khác) Ép chạy lại: --ghi-de dời ho_so/
    vào _cu_/ rồi tiếp nhận lại. ĐÚNG mong đợi: đọc lại bằng kết nối cũ, bảng hiện mọi hồ sơ ○ chưa — phiên mới chưa có dấu nào."""
    mas = ['HS01', 'HS02']
    k_a, b_a = _tiep_nhan(kg, mas)                                              # bộ chạy máy A tiếp nhận
    _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
    noi_lam = tmp_path / 'A'
    assert dieu_phoi.vong_nhan_viec([(k_a, b_a)], PH, groups, ocr_gia(noi_lam), noi_lam, in_ra=_im)['xong'] == 2
    assert [r['trang_thai'] for r in dieu_phoi.bang_dieu_phoi(kg.k, PH, groups)] == ['xong', 'xong']   # kết nối cũ nhớ ID ho_so/<Mã>
    _tiep_nhan_lai(kg, mas)                                                     # Ép chạy lại (tiếp nhận lại) từ bộ chạy — kết nối khác
    qua_han_nho_thu_muc(monkeypatch)
    tt = [(r['ma'], r['trang_thai'], r['may']) for r in dieu_phoi.bang_dieu_phoi(kg.k, PH, dieu_phoi.doc_manifest(kg.k, PH)[2])]
    assert [x[1] for x in tt] == ['chua', 'chua'], f'bảng điều phối sau Ép chạy lại: {tt} — dấu của kết quả CŨ trong _cu_/'
