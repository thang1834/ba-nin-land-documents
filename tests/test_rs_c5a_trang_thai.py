"""Rà soát C5a — bảng TRANG_THAI (kho/trang_thai.py, chép từ hunter T3b): hai máy thêm dòng phiên mới cùng lúc (T3-204a),
tinh_trang --dung-lai-chi-muc đè số liệu mới bằng ảnh chụp cũ (T3-204b). Drive giả + Sheets giả, không mạng.

Khác bản hunter: T3-204a — người dùng chốt 29/10 "khóa ngắn <địa bàn>:trang_thai trước khi thêm dòng phiên mới, không xóa dòng".
Trong khóa chỉ một máy tới được values.append nên rào (Barrier) đặt ở values.append có hạn chờ: trước khi sửa hai máy cùng tới
(hai dòng), sau khi sửa máy giữ khóa chờ hết hạn rồi thêm, máy kia đọc lại trong khóa và ghi vào dòng đó. Phần 'dòng thừa không chặn lần
ghi sau, bộ chạy báo ⚠ chứ không ✓' dựng dòng thừa thẳng trên Sheet (bản trước khi có khóa, người thêm tay). T3-204b: luồng tinh_trang
truyền bản đọc TRANG_THAI lúc bắt đầu chụp (truoc=) như tinh_trang.main mới làm."""

import threading

import pytest

from kho import dieu_phoi, khoa, trang_thai
from kho.loi import KhoDangGiu
from kho.bang_gia import SheetsGia
from test_dieu_phoi import DB, NGUOI, PH, _im, _tiep_nhan, b4, kg, ocr_gia  # noqa: F401 — fixture kg, b4 dùng lại


def _dong_p1(kg, ref):
    return [r for r in kg.ms.gia_tri(ref.file_id, trang_thai.TAB)[1:] if r and r[0] == 'p1']


def _hai_may_cung_them_p1(kg, monkeypatch):
    """Máy A (Bước 1 phiên p1) và máy B (bước khác cùng phiên) cùng thấy chưa có dòng p1 rồi cùng values.append. Rào ở values.append
    của tab 'Trạng thái' chờ tối đa 3 s: máy kia không tới được (đang chờ khóa ngắn '<địa bàn>:trang_thai') thì máy này thêm một mình.
    → (k_a, b_a, ref)."""
    monkeypatch.setattr(trang_thai, 'NGHI_KHOA_THEM', 0.05)
    k_a, b_a = kg.mo('MAY_A')
    k_b, b_b = kg.mo('MAY_B')
    ref = trang_thai.mo(k_a, b_a, DB)                       # bảng đã có (tạo-đua bảng đã được bảo vệ — test_kho_phien.py)
    rao = threading.Barrier(2, timeout=3)
    goc = SheetsGia.sheets_noi_dong

    def noi_dong_cho(self, sheet_id, vung, *a, **kw):       # cả hai máy đã đọc bảng (chưa có p1) rồi mới tới lượt thêm dòng
        if trang_thai.TAB in vung:
            try:
                rao.wait()
            except threading.BrokenBarrierError:
                pass
        return goc(self, sheet_id, vung, *a, **kw)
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


def test_t3_204a_hai_may_them_dong_phien_moi_cung_luc_thanh_hai_dong(kg, monkeypatch, capsys):
    """T3-204a (bản hunter): ĐÚNG mong đợi: bảng có đúng MỘT dòng p1 (mang cột của cả hai máy) và lần ghi sau vẫn cập nhật được."""
    k_a, b_a, ref = _hai_may_cung_them_p1(kg, monkeypatch)
    dong = _dong_p1(kg, ref)
    kq = trang_thai.ghi(k_a, b_a, DB, {'p1': {'Hồ sơ xong': 3}})
    assert len(dong) == 1 and not kq.xung_dot, f'{len(dong)} dòng "p1"; lần ghi sau: xung_dot={kq.xung_dot}'
    p1 = trang_thai.doc(k_a, b_a, DB)['p1']
    assert p1['Bước 1'] == 'xong 29/10 10:00' and p1['Bước 4'] == 'đã tiếp nhận 29/10 10:00' and p1['Hồ sơ xong'] == 3


def test_t3_204a_control_hai_may_gianh_khoa_them_dung_cung_luc_mot_dong(kg, monkeypatch):
    """T3-204a control (sau khi sửa): hai máy cùng thấy chưa có dòng p1 và cùng giành khóa '<địa bàn>:trang_thai' đúng một lúc (rào
    ở gianh_khoa) → một máy thêm dòng, máy kia thử lại, đọc lại bảng trong khóa và ghi vào dòng đó: đúng MỘT dòng p1, đủ cột của hai
    máy, không lỗi, khóa đã trả."""
    monkeypatch.setattr(trang_thai, 'NGHI_KHOA_THEM', 0.05)
    k_a, b_a = kg.mo('MAY_A')
    k_b, b_b = kg.mo('MAY_B')
    ref = trang_thai.mo(k_a, b_a, DB)
    rao, goc, lan_dau = threading.Barrier(2, timeout=10), khoa.gianh_khoa, threading.local()

    def gianh_cung_luc(kho, ten, *a, **kw):
        if ten == f'{DB}:trang_thai' and not getattr(lan_dau, 'da', False):
            lan_dau.da = True
            rao.wait()
        return goc(kho, ten, *a, **kw)
    monkeypatch.setattr(khoa, 'gianh_khoa', gianh_cung_luc)
    loi = []

    def ghi(k, b, cot):
        try:
            trang_thai.ghi(k, b, DB, {'p1': cot})
        except Exception as e:  # noqa: BLE001
            loi.append(e)
    ds = [threading.Thread(target=ghi, args=(k_a, b_a, {'Bước 1': 'xong 29/10 10:00'})),
          threading.Thread(target=ghi, args=(k_b, b_b, {'Bước 4': 'OCR 1/3 29/10 10:01', 'Số hồ sơ': 3}))]
    for t in ds:
        t.start()
    for t in ds:
        t.join(30)
    assert not loi, loi
    assert len(_dong_p1(kg, ref)) == 1, f'{len(_dong_p1(kg, ref))} dòng "p1"'
    p1 = trang_thai.doc(k_a, b_a, DB)['p1']
    assert p1['Bước 1'] == 'xong 29/10 10:00' and p1['Bước 4'] == 'OCR 1/3 29/10 10:01' and p1['Số hồ sơ'] == 3
    assert khoa.xem_khoa(k_a, f'{DB}:trang_thai') == []


def test_t3_204a_cho_khoa_them_co_han_roi_bao_ro(kg, monkeypatch):
    """T3-204a: máy khác giữ khóa thêm dòng quá CHO_KHOA_THEM giây → KhoDangGiu nêu ai giữ và phiên chưa thêm (bộ chạy chỉ in ⚠, không
    hỏng bước); dòng của phiên đã có vẫn ghi không cần khóa."""
    monkeypatch.setattr(trang_thai, 'CHO_KHOA_THEM', 0.2)
    monkeypatch.setattr(trang_thai, 'NGHI_KHOA_THEM', 0.05)
    k_a, b_a = kg.mo('MAY_A')
    trang_thai.ghi(k_a, b_a, DB, {'p0': {'Bước 1': 'xong 28/10 09:00'}})
    k_b, _ = kg.mo('MAY_B')
    assert khoa.gianh_khoa(k_b, f'{DB}:trang_thai', cho=0) is not None          # máy B đang thêm dòng (treo)
    kq = trang_thai.ghi(k_a, b_a, DB, {'p0': {'Bước 3': 'xong 29/10 09:00'}})
    assert kq.ghi and not kq.xung_dot
    with pytest.raises(KhoDangGiu, match=r'binh@gmail\.com \(MAY_B\) đang thêm dòng vào bảng TRANG_THAI .* phiên p1'):
        trang_thai.ghi(k_a, b_a, DB, {'p1': {'Bước 1': 'xong 29/10 10:00'}})
    assert 'p1' not in trang_thai.doc(k_a, b_a, DB)


def test_t3_204a_dong_thua_khong_chan_ghi_va_bo_chay_bao_canh_bao(kg, monkeypatch, capsys):
    """T3-204a: bảng đã có hai dòng cùng 'Mã phiên' p1 (bản trước khi có khóa thêm dòng, hoặc người thêm tay trên web), lần ghi sau của
    bộ chạy KHÔNG bị từ chối mãi 'khóa trùng' — ghi vào dòng p1 đầu và cảnh báo dòng thừa; bộ chạy in ⚠ (không in ✓ khi bảng có xung
    đột / cảnh báo)."""
    import chay_tren_kho
    k_a, b_a = kg.mo('MAY_A')
    ref = trang_thai.mo(k_a, b_a, DB)
    for cot in ({'Bước 1': 'xong 29/10 10:00', 'TDP': 'Bích Động'}, {'Bước 4': 'đã tiếp nhận 29/10 10:00', 'Số hồ sơ': 3}):
        b_a.them_dong(ref, trang_thai.COT, [{'Mã phiên': 'p1', **cot}])             # không theo khóa: dòng thừa thật trên Sheet
    assert len(_dong_p1(kg, ref)) == 2                       # tiền đề: bảng có dòng thừa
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
