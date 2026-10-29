"""Rà soát C5a — bảng Google Sheets (scripts/kho/bang.py) khi hai bên cùng ghi (chép từ hunter T3c): Bước 2 ghi Sheet trực tiếp sau
khi khóa hết hạn (nhân dòng, T3-305), thêm dòng song song khác khóa (control F-09, T3-306). Drive giả + Sheets giả, không mạng."""

import threading
from types import SimpleNamespace

import pytest

import kho
from conftest import load_script
from kho import bang as B, chia_se, khoa
from kho.bang_gia import MayChuSheets
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.kieu import CONG_THUC, NGUOI, Cot
from test_so_theo_doi_kho import SO, nguon

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 't/p'


@pytest.fixture
def kg(dia_ban_tam, monkeypatch):
    """Kho giả có địa bàn t/p chia cho An và Bình; Sheets giả dựng bảng từ nội dung Drive giả."""
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    mc = MayChuGia(KHO)
    mc.goc = mc.tao_goc()
    kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):                                  # _he_thong: thư mục khóa thuê _he_thong/khoa
        kk.dam_bao_diem_vao(p)
        for email in (AN, BINH):
            chia_se.cap_quyen(kk, p, email)
    ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))

    def mo(email=AN, may='MAY_A'):
        k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email, viec=f'job_{may}'), cho_chi_muc=0)
        return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo())
    return SimpleNamespace(mc=mc, ms=ms, mo=mo, kk=kk)


# ---------------------------------------------------------------- (3) hai Bước 2 sau khi khóa hết hạn
def test_T3_305_hai_buoc2_sau_khoa_het_han_nhan_dong_so(kg, monkeypatch):
    """A.xung_dot_luong#2 / A.khoa#3 (2_gcn_tracker.py:308-341 ghi Sheet trực tiếp; chay_tren_kho.py:104-110 chỉ kiểm con_giu trước
    khi ĐẨY file): bộ chạy máy A giữ khóa <db>:theo_doi; máy A ngủ / mất mạng quá TTL (600 s) giữa lần đọc sổ và lần thêm dòng → khóa hết
    hạn, máy B giành được khóa và chạy Bước 2 trọn với cùng nguồn; máy A tỉnh, thêm dòng theo danh sách đã đọc.
    ĐÚNG mong đợi: sổ không có 'Mã tờ-thửa' trùng (Bước 2 kiểm còn giữ khóa trước khi ghi Sheet, hoặc them_dong đọc lại khóa ngay
    trước values.append)."""
    T = load_script('2_gcn_tracker.py')
    kA, _ = kg.mo(AN, 'MAY_A')
    kB, _ = kg.mo(BINH, 'MAY_B')
    kh_a = khoa.gianh_khoa(kA, f'{DB}:theo_doi', cho=0)
    assert kh_a is not None
    kg.mc.tien_gio(khoa.TTL + 1)                                 # máy A ngủ quá hạn khóa, nhịp tim không gia hạn
    kh_b = khoa.gianh_khoa(kB, f'{DB}:theo_doi', cho=0)
    assert kh_b is not None and not khoa.con_giu(kA, kh_a)      # B giành được; A đã mất khóa nhưng script của A không biết
    goc = B.Bang._them
    da_xen = []

    def them_xen(self, ref, cd, dong, tieu_de, kq, khoa_=None):
        if not da_xen:                                           # A vừa đọc sổ, chưa thêm dòng: B chạy trọn Bước 2 cùng nguồn
            da_xen.append(1)
            monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: kg.mo(BINH, 'MAY_B'))
            T.chay_tren_kho(nguon(('1_1',), ('1_2',)))
        return goc(self, ref, cd, dong, tieu_de, kq, khoa_)
    monkeypatch.setattr(B.Bang, '_them', them_xen)
    monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: kg.mo(AN, 'MAY_A'))
    T.chay_tren_kho(nguon(('1_1',), ('1_2',)))                  # máy A tỉnh, tiếp tục với danh sách đã đọc
    monkeypatch.setattr(B.Bang, '_them', goc)
    k, b = kg.mo()
    t = k.thong_tin(SO)
    ma = [r[1] for r in kg.ms.gia_tri(t.id, T.TRACKER_SHEET)[1:]]
    # hiện tượng tiếp theo: trang Sổ theo dõi / Bước 2 lần sau upsert theo khóa bị từ chối vì khóa trùng
    kq = b.upsert_theo_khoa(B.BangRef(t.id, T.TRACKER_SHEET), T.cot_sheets(), 'Mã tờ-thửa', [{'Mã tờ-thửa': '1_1', 'TDP': 'X'}], cot_ghi=['TDP'])
    assert ma == sorted(set(ma)), f'Mã tờ-thửa trong sổ: {ma}; upsert sau đó: {kq.xung_dot}'


# ---------------------------------------------------------------- (8) control: thêm dòng song song khác khóa
def test_T3_306_control_them_dong_song_song_hai_nguoi_khac_khoa_khong_mat_dong(kg):
    """A.xung_dot_luong#19 (bang.py:292-323 them_dong INSERT_ROWS + batchUpdate đặt lại định dạng, control F-09): hai người cùng
    them_dong các khóa KHÁC nhau, cả hai đọc bảng xong rồi mới cùng values.append.
    ĐÚNG mong đợi (control, xanh): không mất dòng, không nhân dòng, công thức có ở đúng các dòng vừa thêm."""
    COT = [Cot('Mã'), Cot('Ghi chú', chu=NGUOI), Cot('Kiểm tra', CONG_THUC, cong_thuc='=IF({Ghi chú}="","thiếu","")')]
    sid = kg.ms.tao('S1')
    ref = B.BangRef(sid, 'THEO DÕI')
    bk = B.Bang(kg.ms.ket_noi(KHO), NguoiLam(may='MAYQT', email=KHO), KHO)
    assert bk.dam_bao_cau_truc(ref, COT, 1)
    rao = threading.Barrier(2, timeout=30)
    goc = B.Bang._them

    def them_cho(self, *a, **kw):
        rao.wait()                                               # cả hai đã đọc bảng, chưa ai append
        return goc(self, *a, **kw)
    B.Bang._them = them_cho
    kq, loi = {}, []
    try:
        def them(email):
            try:
                _, b = kg.mo(email, f'MAY_{email[0].upper()}')
                kq[email] = b.them_dong(ref, COT, [{'Mã': f'{email[0]}_1'}, {'Mã': f'{email[0]}_2'}], khoa='Mã')
            except BaseException as e:                           # noqa: BLE001
                loi.append(repr(e))
        ts = [threading.Thread(target=them, args=(e,)) for e in (AN, BINH)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(60)
    finally:
        B.Bang._them = goc
    assert not loi, loi
    g = kg.ms.gia_tri(sid, 'THEO DÕI')
    assert sorted(r[0] for r in g[1:]) == ['a_1', 'a_2', 'b_1', 'b_2'] and len(g) == 5
    for so in range(2, 6):
        assert kg.ms.o(sid, f"'THEO DÕI'!C{so}").get('f', '').startswith('=IF('), (so, kg.ms.o(sid, f"'THEO DÕI'!C{so}"))
    assert sorted(x for k in kq.values() for x in k.them) == ['a_1', 'a_2', 'b_1', 'b_2']
