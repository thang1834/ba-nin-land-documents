"""Rà soát C5a — việc nền máy quản trị (scripts/kho_nhan_so_huu.py + scripts/kho/yeu_cau.py) trên Drive giả, không mạng (chép từ
hunter T3c): hai lượt chồng một yêu cầu (T3-301), một lỗi Drive không chặn cả lượt (T3-302, T3-303), file yêu cầu mang gk=yeu_cau
ngay lúc tạo (T3-304). Docstring ghi ID và hành vi ĐÚNG mong đợi."""

import threading
from datetime import datetime

import pytest

import config
from kho import dung_luong, khoa, kiem_tra, so_huu, yeu_cau
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia
from kho.loi import KhoMatKetNoi

KHO, AN = 'kho.gtdd@gmail.com', 'an@gmail.com'
DB = 't/p'


def kho_cua(mc, email, may='MAY01'):
    return Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may=may, email=email), cho_chi_muc=0)


@pytest.fixture
def mc(tmp_path, monkeypatch):
    """Drive giả: địa bàn t/p và _he_thong của kho, chia sẻ (writer) cho An."""
    monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
    monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = kho_cua(m, KHO, 'MAYQT')
    for p in (DB, '_he_thong'):
        m.chia_se(k.dam_bao_diem_vao(p).id, AN, 'writer')
    return m


def gui_yeu_cau(mc, ten='cu.json'):
    """Kho có file đầu ra cũ t/p/dot/p1/<ten>; An gửi yêu cầu 'thung_rac' bỏ nó → (TepKho yêu cầu, đường dẫn file cần bỏ)."""
    ra = kho_cua(mc, KHO, 'MAYQT').ghi_bytes(f'{DB}/dot/p1/{ten}', b'{}')
    t = yeu_cau.gui(kho_cua(mc, AN), 'thung_rac', [{'id': ra.id, 'duong_dan': ra.duong_dan}], 'rà soát T3c')
    return t, ra.duong_dan


# ---------------------------------------------------------------- (1) hai lượt chồng lên một yêu cầu
@pytest.mark.ngoai_goi
def test_T3_301_hai_luot_viec_nen_chong_lan_mot_yeu_cau_khong_lam_ket_moi_luot_sau(mc, monkeypatch, capsys):
    """A.xung_dot_luong#4 / A.trang_thai_chung#14 (kho_nhan_so_huu.py:65-106, kho/yeu_cau.py:44-51,97-111 @6e7ed15):
    lượt lịch Task Scheduler và lượt tay (▶ Chạy ngay trang Quản trị / CLI) cùng liệt kê MỘT yêu cầu đang chờ; lượt A làm xong và dời
    sang da_xu_ly/; lượt B làm tiếp theo danh sách đã liệt kê: thấy người sửa cuối là kho nên từ chối, ghi_bytes TẠO LẠI file ở
    _he_thong/yeu_cau/, rồi di_chuyen sang da_xu_ly/ đã có cùng tên.
    ĐÚNG mong đợi: lượt B không ném lỗi ra ngoài (yêu cầu đã dời thì bỏ qua), _he_thong/yeu_cau/ không còn file lạ, và lượt C
    10 phút sau chạy trọn (mã 0)."""
    import kho_nhan_so_huu
    gui_yeu_cau(mc)
    kA, kB = kho_cua(mc, KHO, 'MAYQT'), kho_cua(mc, KHO, 'MAYQT')
    rao = threading.Barrier(2, timeout=30)
    a_xong = threading.Event()
    goc = yeu_cau.cho_xu_ly

    def cho_xu_ly_chong(kho):
        ds = goc(kho)
        rao.wait()                                       # cả hai lượt đã liệt kê cùng một yêu cầu
        if kho is kB:
            assert a_xong.wait(30)                       # B làm tiếp sau khi A đã dời yêu cầu sang da_xu_ly/
        return ds
    monkeypatch.setattr(yeu_cau, 'cho_xu_ly', cho_xu_ly_chong)
    kq = {}

    def luot(ten, k):
        try:
            kq[ten] = kho_nhan_so_huu.main([], kho=k)
        except BaseException as e:                       # noqa: BLE001 — lỗi nào nổi ra cũng là bằng chứng
            kq[ten] = repr(e)
        finally:
            if ten == 'A':
                a_xong.set()
    tA, tB = threading.Thread(target=luot, args=('A', kA)), threading.Thread(target=luot, args=('B', kB))
    tA.start()
    tB.start()
    tA.join(60)
    tB.join(60)
    monkeypatch.setattr(yeu_cau, 'cho_xu_ly', goc)
    out_ab = capsys.readouterr().out
    assert not tA.is_alive() and not tB.is_alive() and kq['A'] == 0, (kq, out_ab)
    mc.tien_gio(600)                                     # lượt C theo lịch, 10 phút sau
    ma_c = kho_nhan_so_huu.main([], kho=kho_cua(mc, KHO, 'MAYQT'))
    out_c = capsys.readouterr().out
    con_cho = [t.duong_dan for t, _ in yeu_cau.cho_xu_ly(kho_cua(mc, KHO, 'MAYQT'))]
    assert (kq['B'], ma_c, con_cho) == (0, 0, []), \
        f'lượt B mã {kq["B"]!r}; lượt C mã {ma_c}; yêu cầu còn chờ {con_cho}\n--- A+B ---\n{out_ab}\n--- C ---\n{out_c}'


# ---------------------------------------------------------------- (2) một lỗi ở xu_ly chặn cả lượt
@pytest.mark.ngoai_goi
def test_T3_302_loi_di_chuyen_mot_yeu_cau_khong_chan_phan_con_lai_cua_luot(mc, monkeypatch, capsys):
    """A.mau_rui_ro#13 (kho_nhan_so_huu.py:76; kho/yeu_cau.py:106-111 chỉ bắt KhoLoi trong _bo_mot, không bắt ở ghi_bytes /
    di_chuyen): một lỗi Drive lúc ghi kết quả hay dời MỘT yêu cầu nổi lên mot_luot → _chay in ✗ và thoát 1 ngay.
    ĐÚNG mong đợi: yêu cầu lỗi được báo ✗ (mã thoát 1) nhưng yêu cầu còn lại vẫn được làm, lượt vẫn siết khóa, dọn khóa và ghi
    dung_luong.json (mọi máy đọc để biết việc nền còn sống)."""
    import kho_nhan_so_huu
    t1, p1 = gui_yeu_cau(mc, 'cu1.json')
    t2, p2 = gui_yeu_cau(mc, 'cu2.json')
    dau, sau = sorted([(t1, p1), (t2, p2)], key=lambda x: x[0].duong_dan)     # xu_ly làm theo tên: yêu cầu đầu lỗi
    k = kho_cua(mc, KHO, 'MAYQT')
    goc = k.di_chuyen

    def di_chuyen_loi(cu, moi, **kw):
        if cu == dau[0].duong_dan:
            raise KhoMatKetNoi('Drive giả: mất kết nối lúc dời yêu cầu thứ nhất')
        return goc(cu, moi, **kw)
    monkeypatch.setattr(k, 'di_chuyen', di_chuyen_loi)
    ma = kho_nhan_so_huu.main([], kho=k)
    out = capsys.readouterr().out
    assert ma == 1 and '✗' in out, out
    kk = kho_cua(mc, KHO, 'MAYQT')
    ban_ghi = dung_luong.doc_ban_ghi_kho(kk)
    da_bo_sau = kk.thong_tin(sau[1]) is None
    assert ban_ghi is not None and da_bo_sau, \
        f'yêu cầu thứ hai {"đã làm" if da_bo_sau else "CHƯA làm"}; dung_luong.json {"có" if ban_ghi else "KHÔNG được ghi"}\n{out}'


# ---------------------------------------------------------------- (7) lượt kẹt → mọi máy báo việc nền không cập nhật
class _GioDrive:
    """datetime giả cho kho/dung_luong: now() lấy theo giờ Drive giả để tiến giờ được trong test."""
    mc = None

    @classmethod
    def now(cls, tz=None):
        return cls.mc.gio

    strptime = staticmethod(datetime.strptime)


@pytest.mark.ngoai_goi
def test_T3_303_luot_ket_lam_buoc0_moi_may_bao_viec_nen_khong_cap_nhat(mc, monkeypatch, capsys):
    """A.trang_thai_chung#15 (kho_nhan_so_huu.py:102-105; kho/dung_luong.py:73-91): dung_luong.json chỉ được ghi ở CUỐI lượt; lượt
    kẹt ở bước yêu cầu (xem T3_302) thì mốc 'luc' đứng lại dù việc nền vẫn chạy 10 phút một lần.
    ĐÚNG mong đợi: sau các lượt có một yêu cầu hỏng, Bước 0 ở máy người làm vẫn thấy việc nền còn sống (không có dòng
    'Máy quản trị không cập nhật từ …')."""
    import kho_nhan_so_huu
    _GioDrive.mc = mc
    monkeypatch.setattr(dung_luong, 'datetime', _GioDrive)
    assert kho_nhan_so_huu.main([], kho=kho_cua(mc, KHO, 'MAYQT')) == 0           # lượt lành: có bản ghi dung lượng
    luc_0 = dung_luong.doc_ban_ghi_kho(kho_cua(mc, KHO, 'MAYQT')).luc
    t, _ = gui_yeu_cau(mc, 'hong.json')
    for _ in range(3):                                                               # ba lượt sau, mỗi lượt 40 phút
        mc.tien_gio(40 * 60)
        k = kho_cua(mc, KHO, 'MAYQT')
        goc = k.di_chuyen

        def di_chuyen_loi(cu, moi, goc=goc, **kw):
            if cu.startswith(yeu_cau.THU_MUC + '/') and '/da_xu_ly/' not in cu:
                raise KhoMatKetNoi('Drive giả: dời yêu cầu thất bại')
            return goc(cu, moi, **kw)
        monkeypatch.setattr(k, 'di_chuyen', di_chuyen_loi)
        kho_nhan_so_huu.main([], kho=k)
    capsys.readouterr()
    dong = []
    kiem_tra._dung_luong_kho(lambda lv, msg: dong.append(f'{lv} {msg}'), kho_cua(mc, AN), mc.gio)
    canh_bao = [d for d in dong if 'không cập nhật' in d]
    luc_cuoi = dung_luong.doc_ban_ghi_kho(kho_cua(mc, KHO, 'MAYQT')).luc
    assert not canh_bao and luc_cuoi != luc_0, f'Bước 0 máy người làm in: {dong}; mốc dung lượng {luc_0} → {luc_cuoi}'


# ---------------------------------------------------------------- (6) khe gk=nhi_phan trước khi đổi gk=yeu_cau
def test_T3_304_de_nghi_so_huu_xen_giua_tao_file_yeu_cau_va_doi_gk(mc, monkeypatch):
    """A.mau_rui_ro#33 (kho/yeu_cau.py:39-40 @6e7ed15): file yêu cầu sinh ra với gk=nhi_phan (kho.ghi_bytes) rồi mới sửa gk=yeu_cau
    bằng lời gọi thứ hai. Nếu de_nghi_cua_toi của một job khác cùng Gmail (chay_tren_kho._ket_thuc) chạy xen và lượt việc nền nhận sở
    hữu ngay sau đó, file yêu cầu đổi chủ sang kho → nguoi_gui_that trả None → yêu cầu bị từ chối.
    ĐÚNG mong đợi (docstring kho/yeu_cau.py): file yêu cầu KHÔNG BAO GIỜ được đề nghị / nhận sở hữu; chủ file vẫn là An; yêu cầu 'xong'."""
    kk = kho_cua(mc, KHO, 'MAYQT')
    ra = kk.ghi_bytes(f'{DB}/dot/p1/cu.json', b'{}')
    an = kho_cua(mc, AN)
    goc = an.ghi_bytes

    def ghi_bytes_xen(p, b, **kw):
        t = goc(p, b, **kw)
        so_huu.de_nghi_cua_toi(an)                       # job khác của An kết thúc đúng khe này: đề nghị mọi file gk của mình
        so_huu.nhan_so_huu(kk.dr, KHO)                   # lượt việc nền nhận sở hữu ngay sau
        return t
    monkeypatch.setattr(an, 'ghi_bytes', ghi_bytes_xen)
    t = yeu_cau.gui(an, 'thung_rac', [{'id': ra.id, 'duong_dan': ra.duong_dan}])
    chu = mc.files[t.id]['owner']
    ket = yeu_cau.xu_ly(kk)[0]['ket_qua'][0][1]
    assert (chu, ket) == (AN, 'xong'), f'chủ file yêu cầu: {chu}; kết quả xử lý: {ket}'
