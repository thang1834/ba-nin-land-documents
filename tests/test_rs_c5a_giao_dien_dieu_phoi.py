"""Rà soát C5a (T3-203, chép từ hunter T3b): bảng điều phối của giao diện (ui/core/kho_ui.dieu_phoi) sau khi phiên bị Ép chạy lại
(--ghi-de + tiếp nhận lại) từ bộ chạy — kết nối kho_ui.ket_noi sống suốt tiến trình Streamlit. Drive giả + Sheets giả, không AppTest.

Khác bản hunter: đồng hồ của Kho chạy quá hạn nhớ ID thư mục (kho.NHO_THU_MUC) trước lần vẽ lại — bước Ép chạy lại (kéo, tiếp nhận,
đẩy) chạy lâu hơn hạn đó. Làm mới tức thì (kho_ui.lam_moi gọi Kho.quen_thu_muc) thuộc ui/core/kho_ui.py — ngoài phạm vi nhóm này."""

import sys
from pathlib import Path

from kho import dieu_phoi
from test_dieu_phoi import PH, _im, _tiep_nhan, ocr_gia
from test_giao_dien_kho import kg  # noqa: F401 — fixture chế độ kho của giao diện: kho_ui.ket_noi → một Kho cố định (MAY_A)
from test_rs_c5a_dieu_phoi import _tiep_nhan_lai, qua_han_nho_thu_muc

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui  # noqa: E402


def test_t3_203_bang_dieu_phoi_dem_dau_cu_sau_ghi_de(kg, tmp_path, monkeypatch):
    """T3-203: giao diện đã vẽ bảng điều phối của phiên p1 (2/2 xong); bộ chạy (kết nối khác) Ép chạy lại: --ghi-de dời ho_so/ vào _cu_/
    rồi tiếp nhận lại; giao diện Làm mới. ĐÚNG mong đợi: bảng điều phối hiện mọi hồ sơ ○ chưa — phiên mới chưa có dấu nào."""
    mas = ['HS01', 'HS02']
    k_a, b_a = _tiep_nhan(kg, mas)                                              # bộ chạy máy A tiếp nhận
    _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
    noi_lam = tmp_path / 'A'
    assert dieu_phoi.vong_nhan_viec([(k_a, b_a)], PH, groups, ocr_gia(noi_lam), noi_lam, in_ra=_im)['xong'] == 2
    assert [r['trang_thai'] for r in kho_ui.dieu_phoi('p1')] == ['xong', 'xong']     # giao diện đã vẽ: kết nối kho_ui nhớ ID ho_so/<Mã>
    _tiep_nhan_lai(kg, mas)                                                     # Ép chạy lại (tiếp nhận lại) từ bộ chạy — kết nối khác
    qua_han_nho_thu_muc(monkeypatch)
    kho_ui.lam_moi()                                                            # giao diện làm mới sau khi bước xong
    tt = [(r['ma'], r['trang_thai'], r['may']) for r in kho_ui.dieu_phoi('p1')]
    assert [x[1] for x in tt] == ['chua', 'chua'], f'bảng điều phối sau Ép chạy lại + Làm mới: {tt} — dấu của kết quả CŨ trong _cu_/'
