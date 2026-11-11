"""Trần số lời gọi Drive / Sheets của lõi giao diện chế độ kho (core/kho_ui) — Đợt A hiệu năng (29/10/2026; docs/bao-tri.md mục 7).

Đếm ở lớp DriveGia / SheetsGia (mỗi phương thức công khai = một yêu cầu HTTP của DriveRest / SheetsRest thật, chỉ lời gọi ngoài cùng),
tách lời gọi CHẶN (luồng gọi, cả bốn nhánh song song của tom_tat lần đầu) với lời gọi ở luồng nền đọc lại thanh bên (tên luồng
'kho_ui_nen…' — không chặn). Đồng hồ của kho_ui._nho_tam và Kho (hạn nhớ ID thư mục) đóng băng, chỉ tiến khi test bảo. Trần = số đo
sau khi sửa + biên nhỏ; chú thích ghi số đo trước khi sửa (bộ đo của đợt khảo sát, cùng kịch bản). Kèm các test chứng minh rào vẫn
đúng: lần đọc nền dở không ghi đè bản nhớ vừa bỏ, lỗi ở nền không bị giấu. Các trần đo qua trang Streamlit (AppTest) bỏ cùng giao diện
cũ — đo lại trên API ở tests/api/."""

import functools
import inspect
import json
import sys
import threading
import time
from types import SimpleNamespace

import pytest

import config
from kho import dinh_danh as dd, dung_luong, khoa
from kho import kho as kho_mod
from kho.bang_gia import SheetsGia
from kho.kho_gia import DriveGia
from kho.loi import KhoLoi, KhoMatKetNoi
from ocr import review

from conftest import ROOT, pdf_gia
from test_giao_dien_kho import AN, DB, KHO, kg  # noqa: F401 — fixture kg
from test_ra_soat_kho import BO_QUA, SO_HS, _dong
from test_so_theo_doi_kho import nguon

sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui, paths, tracker_io  # noqa: E402

BO_FILE = f'{DB}/ban_do/bo_ban_do.json'


# ---------------------------------------------------------------- bộ đếm, đồng hồ
class Dem:
    """Mỗi lời gọi ngoài cùng của DriveGia / SheetsGia: (loại, phương thức, tên luồng)."""
    def __init__(self):
        self.nk, self._sau = [], threading.local()

    def luot(self, ham):
        """Chạy ham() rồi chờ luồng nền xong → số lời gọi của lượt: drive (chặn), sheets (chặn), nen (luồng nền)."""
        m = len(self.nk)
        ham()
        kho_ui.cho_nen()
        ds = self.nk[m:]
        nen = [x for x in ds if x[2].startswith('kho_ui_nen')]
        chan = [x for x in ds if not x[2].startswith('kho_ui_nen')]
        return SimpleNamespace(drive=sum(x[0] == 'drive' for x in chan), sheets=sum(x[0] == 'sheets' for x in chan), nen=len(nen),
                               ds=ds)


@pytest.fixture
def dem(monkeypatch):
    d = Dem()
    for lop, loai in ((DriveGia, 'drive'), (SheetsGia, 'sheets')):
        for ten, ham in list(vars(lop).items()):
            if ten.startswith('_') or not inspect.isfunction(ham):
                continue

            def boc(self, *a, _h=ham, _t=ten, _l=loai, **kw):
                sau = getattr(d._sau, 'n', 0)
                if sau == 0:
                    d.nk.append((_l, _t, threading.current_thread().name))
                d._sau.n = sau + 1
                try:
                    return _h(self, *a, **kw)
                finally:
                    d._sau.n = sau
            monkeypatch.setattr(lop, ten, functools.wraps(ham)(boc))
    return d


@pytest.fixture
def dh(monkeypatch):
    """Đồng hồ đóng băng cho kho_ui._nho_tam và Kho._dong_ho; dh(giây) cho thời gian trôi."""
    g = {'luc': time.monotonic()}
    monkeypatch.setattr(kho_ui, 'time', SimpleNamespace(monotonic=lambda: g['luc']))
    monkeypatch.setattr(kho_mod, '_dong_ho', lambda: g['luc'])

    def tien(giay):
        g['luc'] += giay
    return tien


def _thua(so, x0):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': 'ODT', 'dien_tich': 100.0, 'dien_tich_tinh': 100.0, 'chu': 'A', 'dia_chi': '',
            'ghi_chu': '', 'canh_bao': '', 'vn2000': [(x0, 0), (x0 + 10, 0), (x0 + 10, 10), (x0, 10)],
            'wgs84': [(106.1 + x0 / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.3)],
            'tam': (106.1 + (x0 + 5) / 1e4, 21.23)}


def _to(so):
    thua = [_thua(i, 10 * i) for i in range(1, 5)]
    return {'to': so, 'nguon': f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'level_ranh': 'Level 10', 'loi': '', 'to_ung_vien': [so],
            'thong_ke': {'so_da_giac': 4, 'co_so_thua': 4, 'canh_cut': 0}, 'thua': thua}


def _dung(kg, tmp_path):
    """Địa bàn t/p: 2 Excel TDP; phiên p0 (Bước 1 Bích Động + OCR xong, bảng rà soát 3 dòng, ảnh HS1/HS2), p2 (Bước 1 Mỏ Thổ); sổ theo
    dõi 3 thửa; bản đồ một bộ 2 tờ + .dgn + CAP_NHAT_THUA; bản ghi dung lượng kho; địa bàn thứ hai t/q."""
    from core import ban_do as BD
    from test_bao_cao_ngay import THUA, _phan_loai_gia
    k, kk = kg.k, kg.kk
    kg.mc.xuat_sheet = kg.ms.xuat_xlsx
    kho_ui.tai_len_excel([('TDP Bích Động.xlsx', b'x'), ('TDP Mỏ Thổ.xlsx', b'y')])
    for ma, tdp in (('p0', 'Bích Động'), ('p2', 'Mỏ Thổ')):
        f = _phan_loai_gia(tmp_path / ma / 'phan_loai', tdp, THUA)
        k.tai_len(f, f'{DB}/dot/{ma}/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
        k.tai_len(f.parent / 'phan_loai.json', f'{DB}/dot/{ma}/phan_loai/phan_loai.json')
    g = f'{DB}/dot/p0'
    k.ghi_bytes(f'{g}/manifest.json', b'{}')
    k.ghi_bytes(f'{g}/tong_ket.json', b'{}')
    review.tao_ra_soat_sheets(kg.b, k.tao_sheet(f'{g}/ra_soat.xlsx').id, _dong(), BO_QUA, SO_HS)
    pdf = pdf_gia(tmp_path / 'hs.pdf', size=(40, 60)).read_bytes()
    for ma in ('HS1', 'HS2'):
        for ten in (f'{ma}-GCN.pdf', f'{ma}-GT.pdf'):
            k.ghi_bytes(f'{g}/ho_so/{ma}/{ten}', pdf)
        k.ghi_bytes(f'{g}/ho_so/{ma}/{ma}.json', json.dumps({'documents': [{'file': f'{ma}-GCN.pdf', 'pages': [
            {'page': 1, 'rotation': 0, 'text': 'chữ'}]}]}).encode('utf-8'))
    tracker_io.T.chay_tren_kho(nguon(('1_1', 'Bích Động'), ('1_2', 'Bích Động'), ('1_3', 'Bích Động')))
    k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau quy hoạch', 'mau': '#ff0000'}}}).encode())
    for so in (1, 2):
        k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/{so}.json', json.dumps(_to(so)).encode())
    k.ghi_bytes(f'{DB}/dau_vao/ban_do/sau_quy_hoach/DC1.dgn', b'dgn')
    BD.luu_cap_nhat_kho(k, kg.b, DB, '1_2', 1, 2, {'Chủ sử dụng xác minh': 'X', 'Xác minh chủ': '', 'Tình trạng cấp GCN': '',
                                                    'Số điện thoại': '', 'Ghi chú': ''}, {})
    dung_luong.ghi_ban_ghi_kho(kk, dung_luong.DungLuong(email=KHO, gioi_han=15 * 10**9, da_dung=3 * 10**9, trong_drive=3 * 10**9,
                                                        thung_rac=0))
    kg.mc.chia_se(kk.dam_bao_diem_vao('t/q').id, AN, 'writer')
    kk.ghi_bytes('t/q/dau_vao/excel/TDP Q.xlsx', b'q')
    kho_ui.lam_moi()


@pytest.fixture
def mt(kg, dem, dh, tmp_path):
    """Kho có dữ liệu của một địa bàn đang làm (_dung)."""
    _dung(kg, tmp_path)
    return SimpleNamespace(kg=kg, dem=dem, dh=dh)


@pytest.fixture
def nhe(kg, dem, dh):
    """Như mt nhưng kho trống (chỉ thanh bên / tom_tat)."""
    return SimpleNamespace(kg=kg, dem=dem, dh=dh)


# ---------------------------------------------------------------- A6: thanh bên không chặn
def test_thanh_ben_qua_han_tra_ban_cu_doc_lai_o_nen(nhe):
    """Thanh bên quá 30 s (khối kho — kho_ui.tom_tat, GET /api/kho/tom-tat): lượt hỏi không gọi Drive (trước: 9 lời gọi tuần tự chặn mọi
    trang, ≈3,6 s), lượt đó trả bản cũ, luồng nền đọc lại; lượt sau đã thấy số liệu mới — chậm tối đa một chu kỳ."""
    assert kho_ui.tom_tat()['khoa'] == []                                       # lần đầu: đọc ngay
    assert khoa.gianh_khoa(nhe.kg.k, f'{DB}:theo_doi', cho=0) is not None      # máy này vừa giữ khóa — thanh bên chưa biết
    nhe.dh(31)
    kq = {}
    r = nhe.dem.luot(lambda: kq.update(tt=kho_ui.tom_tat()))
    assert r.drive == 0 and r.nen >= 1, r.ds
    assert kq['tt']['khoa'] == []                                               # lượt chạm hạn: bản cũ
    r = nhe.dem.luot(lambda: kq.update(tt=kho_ui.tom_tat()))
    assert r.drive == 0 and r.nen == 0 and [x.ten for x in kq['tt']['khoa']] == [f'{DB}:theo_doi']   # lượt sau: bản vừa đọc ở nền


def test_thanh_ben_lan_dau_doc_ngay_bon_nhanh_song_song(nhe):
    """Chưa có bản nhớ: đọc ngay (không trả rỗng), bốn nhánh độc lập trên các luồng song song."""
    r = nhe.dem.luot(kho_ui.tom_tat)
    luong = {x[2] for x in r.ds}
    assert r.nen == 0 and r.ds and all(t.startswith('kho_ui_song_song') for t in luong), luong     # nhóm luồng của ThreadPoolExecutor


def test_rao_bo_nho_trong_luc_doc_nen_khong_ghi_ban_cu(nhe, monkeypatch):
    """Rào: luồng nền đang đọc khóa (chưa có) thì máy này giữ khóa và bỏ nhớ thanh bên (như nút Giải phóng khóa) — bản đọc dở trước lúc
    bỏ nhớ không được ghi vào nhớ: lượt sau đọc lại, thấy đúng khóa."""
    kho_ui.tom_tat()
    nhe.dh(31)
    vao, tha, goc = threading.Event(), threading.Event(), khoa.khoa_cua_may

    def cham(k):
        kq = goc(k)
        vao.set()
        tha.wait(10)
        return kq
    monkeypatch.setattr(khoa, 'khoa_cua_may', cham)
    assert kho_ui.tom_tat()['khoa'] == []                     # bản cũ ngay; luồng nền bắt đầu đọc
    assert vao.wait(10)
    monkeypatch.setattr(khoa, 'khoa_cua_may', goc)
    assert khoa.gianh_khoa(nhe.kg.k, f'{DB}:theo_doi', cho=0) is not None
    kho_ui.lam_moi(kho_ui.TOM_TAT)
    tha.set()
    kho_ui.cho_nen()
    assert [x.ten for x in kho_ui.tom_tat()['khoa']] == [f'{DB}:theo_doi']


def test_loi_doc_nen_khong_bi_giau(nhe, monkeypatch):
    """Lỗi kho ở luồng nền (mất mạng, hết hạn đăng nhập) bỏ bản cũ: lượt sau đọc ngay và báo lỗi như khi chưa nhớ."""
    kho_ui.tom_tat()
    nhe.dh(31)

    def hong(*a, **kw):
        raise KhoMatKetNoi('Drive không phản hồi')
    monkeypatch.setattr(dung_luong, 'doc', hong)
    kho_ui.tom_tat()
    kho_ui.cho_nen()
    with pytest.raises(KhoLoi):
        kho_ui.tom_tat()


# ---------------------------------------------------------------- A7: ghi gì bỏ nhớ phần đó
def test_lam_moi_theo_tien_to_chi_bo_phan_khop(dh):
    kho_ui.lam_moi()
    for k in (('con', 't/p/a'), ('con', 't/p/b'), ('phien', 't/p/dot'), ('tom_tat', AN)):
        kho_ui._nho_tam(k, lambda: 1)
    kho_ui.lam_moi(('con', 't/p/a'), ('phien',))
    assert set(kho_ui._nho) == {('con', 't/p/b'), ('tom_tat', AN)}
    kho_ui.doc_lai()                                            # ↻ Đọc lại kho: mọi danh sách; thanh bên chỉ hết hạn
    assert set(kho_ui._nho) == {('tom_tat', AN)} and kho_ui._nho[('tom_tat', AN)][0] == 0.0
    kho_ui.lam_moi()


def test_tao_bo_dau_tien_link_ban_do_hien_ngay(nhe):
    """Rào (rà soát RV-3 của Đợt A): link() nhớ cả "chưa có" NHO_GIAY giây — địa bàn mới chưa có ban_do/, Tạo bộ đầu tiên làm thư mục ra
    đời thì bỏ mục "chưa có" đó: nút "Mở ban_do/ trên Drive" hiện ngay lượt sau, không chờ 60 s."""
    from core import ban_do as BD
    lg = kho_ui.logic(config.BAN_DO_DIR)
    assert kho_ui.link(lg) is None
    BD.tao_bo('Trước quy hoạch')
    assert kho_ui.link(lg) == f'https://drive.google.com/drive/folders/{nhe.kg.k.thong_tin(lg).id}'


def test_tai_len_excel_chi_bo_nho_excel(mt):
    """Tải 1 Excel: trước 29 lời gọi (16 là thanh bên đọc lại), sau 12 (phần ghi của Kho.tai_len); danh sách Excel thấy file mới ngay,
    số liệu thanh bên không bị xóa."""
    kho_ui.tom_tat()
    tt = kho_ui._nho[('tom_tat', AN)]
    r = mt.dem.luot(lambda: (kho_ui.tai_len_excel([('TDP Mới.xlsx', b'm')]), kho_ui.tom_tat()))
    assert r.drive <= 14 and r.nen == 0, r.ds
    assert any(p.name == 'TDP Mới.xlsx' for p in paths.list_raw_excel())
    assert kho_ui._nho[('tom_tat', AN)] is tt
