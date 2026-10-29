"""Rà soát C5a — bảng TRANG_THAI (kho/trang_thai.py, chép từ hunter T3b): hai máy thêm dòng phiên mới cùng lúc (T3-204a),
tinh_trang --dung-lai-chi-muc đè số liệu mới bằng ảnh chụp cũ (T3-204b). Drive giả + Sheets giả, không mạng.

Khác bản hunter: T3-204a tách hai phần — 'đúng MỘT dòng p1' khi hai máy append đúng cùng lúc cần khóa bảng hoặc tự xóa dòng Sheet
(chưa có quyết định: dự án không tự xóa dữ liệu) nên để xfail(strict); phần 'dòng thừa không chặn lần ghi sau, bộ chạy báo ⚠ chứ không
✓' là test xanh. T3-204b: luồng tinh_trang truyền bản đọc TRANG_THAI lúc bắt đầu chụp (truoc=) như tinh_trang.main mới làm."""

import threading

import pytest

from kho import dieu_phoi, trang_thai
from kho.bang_gia import SheetsGia
from test_dieu_phoi import DB, NGUOI, PH, _im, _tiep_nhan, b4, kg, ocr_gia  # noqa: F401 — fixture kg, b4 dùng lại


def _dong_p1(kg, ref):
    return [r for r in kg.ms.gia_tri(ref.file_id, trang_thai.TAB)[1:] if r and r[0] == 'p1']


def _hai_may_cung_them_p1(kg, monkeypatch):
    """Máy A (Bước 1 phiên p1) và máy B (bước khác cùng phiên) cùng thấy chưa có dòng p1 rồi cùng values.append. → (k_a, b_a, ref)."""
    k_a, b_a = kg.mo('MAY_A')
    k_b, b_b = kg.mo('MAY_B')
    ref = trang_thai.mo(k_a, b_a, DB)                       # bảng đã có (tạo-đua bảng đã được bảo vệ — test_kho_phien.py)
    rao = threading.Barrier(2, timeout=10)
    goc = SheetsGia.sheets_noi_dong

    def noi_dong_cho(self, *a, **kw):                       # cả hai máy đã đọc bảng (chưa có p1) rồi mới tới lượt thêm dòng
        rao.wait()
        return goc(self, *a, **kw)
    monkeypatch.setattr(SheetsGia, 'sheets_noi_dong', noi_dong_cho)
    loi = []

    def ghi(k, b, cot):
        try:
            trang_thai.ghi(k, b, DB, {'p1': cot})
        except Exception as e:  # noqa: BLE001
            loi.append(e)
    ds = [threading.Thread(target=ghi, args=(k_a, b_a, {'Bước 1': 'xong 29/10 10:00', 'TDP': 'Bích Động'})),
          threading.Thread(target=ghi, args=(k_b, b_b, {'Bước 4': 'đã tiếp nhận 29/10 10:00', 'Số hồ sơ': 3}))]
    for t in ds:
        t.start()
    for t in ds:
        t.join(20)
    monkeypatch.setattr(SheetsGia, 'sheets_noi_dong', goc)
    assert not loi, loi
    return k_a, b_a, ref


@pytest.mark.xfail(strict=True, reason='T3-204a: hai máy append dòng p1 đúng cùng lúc — giữ đúng MỘT dòng cần khóa bảng TRANG_THAI '
                                       'hoặc tự xóa dòng thừa trên Sheet (dự án không tự xóa dữ liệu); chưa có quyết định của người dùng')
def test_t3_204a_hai_may_them_dong_phien_moi_cung_luc_thanh_hai_dong(kg, monkeypatch, capsys):
    """T3-204a (bản hunter): ĐÚNG mong đợi: bảng có đúng MỘT dòng p1 và lần ghi sau vẫn cập nhật được."""
    k_a, b_a, ref = _hai_may_cung_them_p1(kg, monkeypatch)
    dong = _dong_p1(kg, ref)
    kq = trang_thai.ghi(k_a, b_a, DB, {'p1': {'Hồ sơ xong': 3}})
    assert len(dong) == 1 and not kq.xung_dot, f'{len(dong)} dòng "p1"; lần ghi sau: xung_dot={kq.xung_dot}'


def test_t3_204a_dong_thua_khong_chan_ghi_va_bo_chay_bao_canh_bao(kg, monkeypatch, capsys):
    """T3-204a: sau khi hai máy cùng thêm dòng p1 (hai dòng cùng 'Mã phiên'), lần ghi sau của bộ chạy KHÔNG bị từ chối mãi 'khóa trùng'
    — ghi vào dòng p1 đầu và cảnh báo dòng thừa; bộ chạy in ⚠ (không in ✓ khi bảng có xung đột / cảnh báo)."""
    import chay_tren_kho
    k_a, b_a, ref = _hai_may_cung_them_p1(kg, monkeypatch)
    assert len(_dong_p1(kg, ref)) == 2                       # tiền đề: tạo-đua dòng đã xảy ra
    capsys.readouterr()
    chay_tren_kho._ghi_trang_thai(k_a, kg.ms.ket_noi(NGUOI['MAY_A']), DB, 4, 'p1', 0, ())      # bộ chạy ghi tiếp sau Bước 4
    out = capsys.readouterr().out
    assert '⚠ Bảng TRANG_THAI' in out and '✓ Bảng TRANG_THAI' not in out and 'trùng' in out, out
    kq = trang_thai.ghi(k_a, b_a, DB, {'p1': {'Hồ sơ xong': 3}})
    assert not kq.xung_dot and kq.ghi and any('trùng' in c for c in kq.canh_bao), kq
    dau = _dong_p1(kg, ref)[0]
    hien = kg.ms.gia_tri(ref.file_id, trang_thai.TAB)[0]
    assert dau[hien.index('Hồ sơ xong')] == 3


def test_t3_204b_dung_lai_chi_muc_de_so_lieu_moi_bang_anh_chup_cu(kg, b4, tmp_path):
    """T3-204b: tinh_trang --dung-lai-chi-muc tính dòng từ ảnh chụp kho (build, ~66 s thật) rồi trang_thai.ghi. Bộ chạy máy khác ghi
    Bước 4 'xong' SAU ảnh chụp nhưng TRƯỚC lần ghi của tinh_trang. ĐÚNG mong đợi: cột Bước 4 / Hồ sơ xong giữ giá trị mới hơn ('xong', 3),
    không lùi về 'OCR 1/3'. (Luồng tinh_trang đọc TRANG_THAI lúc bắt đầu chụp và truyền truoc= như tinh_trang.main.)"""
    import functools
    k, b = _tiep_nhan(kg, ['HS01', 'HS02', 'HS03'])
    _, _, groups = dieu_phoi.doc_manifest(k, PH)
    ref = dieu_phoi.bang_ra_soat(k, PH)
    assert dieu_phoi.lam_mot_ho_so(k, b, PH, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im) == 'xong'
    trang_thai.sau_buoc(k, b, DB, 'p1', 4, 0)
    assert trang_thai.doc(k, b, DB)['p1']['Bước 4'].startswith('OCR 1/3 ')
    k_tt, b_tt = kg.mo('MAY_B')                                                 # máy B: tinh_trang --dung-lai-chi-muc
    da_xong, da_ghi = threading.Event(), threading.Event()
    anh_chup, ket = {}, []

    def tinh_trang():
        truoc = trang_thai.doc(k_tt, b_tt, DB)                                  # bảng lúc bắt đầu chụp
        chu, so = trang_thai.buoc4(dieu_phoi.tom_tat(k_tt, PH))                 # ảnh chụp lúc build (chi_muc): 'OCR 1/3'
        anh_chup.update(so, **{trang_thai.COT_BUOC[4]: f'{chu} 29/10 10:00'})
        da_xong.wait(10)                                                        # … build còn đọc các phiên khác (~66 s thật)
        ket.append(trang_thai.ghi(k_tt, b_tt, DB, {'p1': dict(anh_chup)}, truoc=truoc))
        da_ghi.set()

    def bo_chay():
        dieu_phoi.vong_nhan_viec([(k, b)], PH, groups, ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im)
        dieu_phoi.tong_hop(k, b, PH, functools.partial(b4.tong_ket, 'p1'), in_ra=_im)
        trang_thai.sau_buoc(k, b, DB, 'p1', 4, 0)                               # Bước 4: 'xong', 3/3
        da_xong.set()
    t1 = threading.Thread(target=tinh_trang)
    t1.start()
    while not anh_chup:                                                         # bộ chạy chỉ ghi sau khi tinh_trang đã chụp
        threading.Event().wait(0.01)
    bo_chay()
    t1.join(20)
    assert da_ghi.is_set() and ket and anh_chup[trang_thai.COT_BUOC[4]].startswith('OCR 1/3')
    dong = trang_thai.doc(k, b, DB)['p1']
    assert dong['Bước 4'].startswith('xong ') and dong['Hồ sơ xong'] == 3, (
        f'--dung-lai-chi-muc đè số liệu mới bằng ảnh chụp cũ: Bước 4 = {dong["Bước 4"]!r}, Hồ sơ xong = {dong["Hồ sơ xong"]!r}')


def test_t3_204b_dung_lai_chi_muc_van_ghi_phien_khong_ai_doi(kg, b4, tmp_path):
    """T3-204b control: không ai ghi xen giữa lúc chụp và lúc ghi → --dung-lai-chi-muc vẫn ghi đè dòng (sửa chỉ mục lệch) và thêm phiên
    chưa có dòng."""
    k, b = _tiep_nhan(kg, ['HS01'])
    trang_thai.ghi(k, b, DB, {'p1': {'Bước 4': 'sai tay 01/01 00:00'}})
    truoc = trang_thai.doc(k, b, DB)
    kq = trang_thai.ghi(k, b, DB, {'p1': {'Bước 4': 'đã tiếp nhận 29/10 10:00', 'Số hồ sơ': 1}, 'p2': {'Bước 1': 'xong 29/10 09:00'}},
                        truoc=truoc)
    dong = trang_thai.doc(k, b, DB)
    assert not kq.xung_dot and dong['p1']['Bước 4'] == 'đã tiếp nhận 29/10 10:00' and dong['p2']['Bước 1'] == 'xong 29/10 09:00'
