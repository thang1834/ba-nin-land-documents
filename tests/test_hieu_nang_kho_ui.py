"""Trần số lời gọi Drive / Sheets của giao diện chế độ kho — Đợt A hiệu năng, chuỗi giao diện (29/10/2026; docs/bao-tri.md mục 7).

Đếm ở lớp DriveGia / SheetsGia (mỗi phương thức công khai = một yêu cầu HTTP của DriveRest / SheetsRest thật, chỉ lời gọi ngoài cùng),
tách lời gọi CHẶN lượt vẽ (luồng chạy trang, cả bốn nhánh song song của tom_tat lần đầu) với lời gọi ở luồng nền đọc lại thanh bên
(tên luồng 'kho_ui_nen…' — không chặn). Đồng hồ của kho_ui._nho_tam và Kho (hạn nhớ ID thư mục) đóng băng, chỉ tiến khi test bảo.
Trần = số đo sau khi sửa + biên nhỏ; chú thích ghi số đo trước khi sửa (bộ đo của đợt khảo sát, cùng kịch bản). Kèm các test chứng
minh rào vẫn đúng: lần đọc nền dở không ghi đè bản nhớ vừa bỏ, lỗi ở nền không bị giấu, Tạo bộ không đè bộ máy khác vừa thêm, bấm
▶ Chạy Bước 1 kiểm lại thẳng kho, đổi địa bàn không xóa nhớ đệm mà vẫn đúng địa bàn."""

import functools
import inspect
import io
import json
import sys
import threading
import time
from datetime import datetime
from types import SimpleNamespace

import pytest
from PIL import Image

import config
from kho import dinh_danh as dd, dung_luong, khoa
from kho import kho as kho_mod
from kho.bang_gia import SheetsGia
from kho.kho_gia import DriveGia
from kho.loi import KhoLoi, KhoMatKetNoi
from ocr import review

from conftest import ROOT
from test_giao_dien_kho import AN, BINH, DB, KHO, kg  # noqa: F401 — fixture kg
from test_ra_soat_kho import BO_QUA, SO_HS, _dong
from test_so_theo_doi_kho import nguon

sys.path.insert(0, str(ROOT / 'ui'))
from core import commands, kho_ui, paths, tracker_io  # noqa: E402
from core import runner as R  # noqa: E402

AppTest = pytest.importorskip('streamlit.testing.v1').AppTest
BO_FILE = f'{DB}/ban_do/bo_ban_do.json'


# ---------------------------------------------------------------- bộ đếm, đồng hồ, runner giả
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


class RunnerGia:
    """JobRunner giả: không chạy tiến trình con nào (bộ chạy kho thật sẽ gọi Google)."""
    def __init__(self):
        self.chay, self.label, self.argv, self.rc, self.started_at, self.ended_at, self.n = False, None, [], None, None, None, 0

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': self.argv, 'elapsed': '0 phút 5 giây', 'returncode': self.rc,
                'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return self.n

    def tail(self, n=400):
        return '✅ HOÀN THÀNH' if not self.chay else '[kho] ✓ Kéo về 1 file'

    def start(self, label, script, args, extra_env=None):
        self.chay, self.label, self.argv, self.rc, self.started_at, self.ended_at = True, label, [script, *map(str, args)], None, datetime.now(), None

    def xong(self, rc=0):
        self.chay, self.rc, self.ended_at, self.n = False, rc, datetime.now(), self.n + 1

    def stop(self):
        self.xong(-1)


def _png():
    buf = io.BytesIO()
    Image.new('RGB', (40, 60), 'white').save(buf, format='PNG')
    return buf.getvalue()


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
    dõi 3 thửa; bản đồ một bộ 2 tờ + .dgn + CAP_NHAT_THUA; mẫu báo cáo ngày; bản ghi dung lượng kho; địa bàn thứ hai t/q."""
    import streamlit as st
    from core import ban_do as BD
    from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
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
    png = _png()
    for ma in ('HS1', 'HS2'):
        for ten in (f'{ma}-GCN_p1.png', f'{ma}-GT_p1.png'):
            k.ghi_bytes(f'{g}/ho_so/{ma}/{ten}', png)
        k.ghi_bytes(f'{g}/ho_so/{ma}/{ma}.json', json.dumps({'documents': [{'file': f'{ma}-GCN.pdf', 'pages': [
            {'page': 1, 'rotation': 0, 'text': 'chữ'}]}]}).encode('utf-8'))
    tracker_io.T.chay_tren_kho(nguon(('1_1', 'Bích Động'), ('1_2', 'Bích Động'), ('1_3', 'Bích Động')))
    mau = tmp_path / 'mau.xlsx'
    _mau_gia(mau, ['Bích Động', 'Mỏ Thổ'])
    assert kho_ui.tai_len_bao_cao_ngay(mau.read_bytes()) == ''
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
    st.cache_data.clear()
    st.cache_resource.clear()


@pytest.fixture
def mt(kg, dem, dh, monkeypatch, tmp_path):
    from ocr import llm_ocr
    from trang import chay_buoc
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    monkeypatch.setattr(llm_ocr, 'available_providers', lambda: [{'name': 'giả', 'model': 'm', 'base_url': 'local'}])
    r = RunnerGia()
    monkeypatch.setattr(R, 'get_runner', lambda: r)
    monkeypatch.setattr(chay_buoc, 'get_runner', lambda: r)
    _dung(kg, tmp_path)
    return SimpleNamespace(kg=kg, dem=dem, dh=dh, r=r)


@pytest.fixture
def nhe(kg, dem, dh):
    """Như mt nhưng kho trống (chỉ thanh bên / tom_tat)."""
    return SimpleNamespace(kg=kg, dem=dem, dh=dh)


def _app(*trang):
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    for t in trang:
        at.switch_page(t).run()
    assert not at.exception, at.exception
    return at


def _chay(at):
    def f():
        at.run()
        assert not at.exception, at.exception
    return f


def _khoa_thanh_ben(at):
    return any(e.label.startswith('Khóa máy này đang giữ') for e in at.sidebar.expander)


# ---------------------------------------------------------------- A6: thanh bên không chặn
def test_thanh_ben_qua_han_tra_ban_cu_doc_lai_o_nen(mt):
    """Thanh bên quá 30 s: lượt vẽ không gọi Drive (trước: 9 lời gọi tuần tự chặn mọi trang, ≈3,6 s), lượt đó vẽ bản cũ, luồng nền đọc
    lại; lượt sau đã thấy số liệu mới — chậm tối đa một chu kỳ."""
    at = _app('views/6_huong_dan.py')
    assert not _khoa_thanh_ben(at)
    assert khoa.gianh_khoa(mt.kg.k, f'{DB}:theo_doi', cho=0) is not None      # máy này vừa giữ khóa — thanh bên chưa biết
    mt.dh(31)
    r = mt.dem.luot(_chay(at))
    assert r.drive == 0 and r.nen >= 1, r.ds
    assert not _khoa_thanh_ben(at)                                              # lượt chạm hạn: bản cũ
    r = mt.dem.luot(_chay(at))
    assert r.drive == 0 and r.nen == 0 and _khoa_thanh_ben(at)                  # lượt sau: bản vừa đọc ở nền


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


def test_tao_bo_ban_do_toi_da_8_loi_goi_khong_de_bo_may_khac(mt):
    """Tạo bộ trên trang Bản đồ (người dùng báo "lag"): trước 40 lời gọi (≈16 s: xóa sạch nhớ, thanh bên đọc hai lần, đọc lại cả cây),
    sau 5 (đọc + ghi bo_ban_do.json kèm kiểm phiên bản, bản vừa ghi đặt thẳng vào nhớ). Máy khác vừa thêm bộ (bản nhớ của máy này chưa
    có) thì không bị đè: sua_bo_ban_do đọc bản mới nhất trên kho."""
    at = _app('views/5_ban_do.py')
    cfg = json.loads(mt.kg.k.doc_bytes(BO_FILE))
    cfg['bo']['hien_trang'] = {'ten': 'Hiện trạng', 'mau': '#00aa00'}
    mt.kg.mo('MAY_B', BINH)[0].ghi_bytes(BO_FILE, json.dumps(cfg).encode())

    def tao():
        at.text_input(key='bo_moi_ten').input('Bộ thử')
        at.button(key='btn_tao_bo').click().run()
        assert not at.exception, at.exception
    r = mt.dem.luot(tao)
    assert r.drive <= 8 and r.sheets == 0, r.ds
    tren_kho = json.loads(mt.kg.k.doc_bytes(BO_FILE))['bo']
    assert {'sau_quy_hoach', 'hien_trang', 'bo_thu'} <= set(tren_kho)
    assert {'sau_quy_hoach', 'hien_trang', 'bo_thu'} <= set(kho_ui.ban_do_kho()[0]['bo'])        # nhớ = bản vừa ghi
    assert at.selectbox(key='bo_dgn').value == 'bo_thu'
    r = mt.dem.luot(_chay(at))
    assert r.drive == 0 and r.sheets == 0, r.ds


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
    at = _app()
    tt = kho_ui._nho[('tom_tat', AN)]
    r = mt.dem.luot(lambda: (kho_ui.tai_len_excel([('TDP Mới.xlsx', b'm')]), _chay(at)()))
    assert r.drive <= 14 and r.nen == 0, r.ds
    assert any(p.name == 'TDP Mới.xlsx' for p in paths.list_raw_excel())
    assert kho_ui._nho[('tom_tat', AN)] is tt


def test_viec_xong_bo_nho_truoc_thanh_ben_mot_lan(mt, tmp_path):
    """Bước 1 vừa xong: app.py bỏ nhớ phần Bước 1 đổi TRƯỚC khi vẽ thanh bên — ô TDP ở thanh bên thấy TDP của phiên vừa chạy ngay lượt
    đó; thanh bên chỉ hết hạn (đọc lại ở nền, một lần). Trước: 33 lời gọi chặn (tom_tat đọc hai lần = 18), sau 6."""
    from test_bao_cao_ngay import THUA, _phan_loai_gia
    at = _app()
    at.segmented_control(key='excel_stage_sel').set_value(1).run()
    link = kho_ui.link(f'{DB}/dot')
    mt.r.start('Bước 1', 'chay_tren_kho.py', ['--buoc', '1', '--', '1_process_land_data.py', '--dot', 'p5', '--tdp', 'Tự'])
    at.run()
    f = _phan_loai_gia(tmp_path / 'p5' / 'phan_loai', 'Tự', THUA)
    mt.kg.k.tai_len(f, f'{DB}/dot/p5/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)    # bộ chạy đẩy kết quả lên kho
    mt.kg.k.tai_len(f.parent / 'phan_loai.json', f'{DB}/dot/p5/phan_loai/phan_loai.json')
    mt.r.xong(0)
    r = mt.dem.luot(_chay(at))
    assert r.drive <= 8 and 1 <= r.nen <= 10, r.ds              # nen ≥ 1: thanh bên hết hạn, đọc lại ở nền (rà soát RV-4)
    assert 'Tự' in at.selectbox(key='tdp_chon').options
    assert ('link', f'{DB}/dot') not in kho_ui._nho and link                    # link nhớ 10 phút, việc xong bỏ nhớ
    r = mt.dem.luot(_chay(at))
    assert r.drive == 0 and r.nen == 0, r.ds


# ---------------------------------------------------------------- A8: không gọi Drive mỗi lượt vẽ
def test_moi_luot_ve_khong_goi_kho(mt):
    """Báo cáo ngày (trước 7–8 lời gọi mỗi lượt: co_bao_cao, 2 × link, doc_tom_tat), Bản đồ (trước 1 — link ban_do/), Chạy bước Bước 1
    sau 6 s (trước 2 — co_ket_qua_buoc1 chỉ nhớ 5 s): 0."""
    at = _app('views/7_bao_cao_ngay.py')
    for giay in (0, 15):
        mt.dh(giay)
        r = mt.dem.luot(_chay(at))
        assert r.drive == 0 and r.sheets == 0, r.ds
    at.switch_page('views/5_ban_do.py').run()
    r = mt.dem.luot(_chay(at))
    assert r.drive == 0 and r.sheets == 0, r.ds
    at.switch_page('views/1_luong_excel.py').run()
    at.segmented_control(key='excel_stage_sel').set_value(1).run()
    mt.dh(6)
    r = mt.dem.luot(_chay(at))
    assert r.drive == 0, r.ds


def test_so_theo_doi_sua_o_khong_goi_kho_luu_doc_lai(mt):
    """Sổ theo dõi: mỗi ô sửa trước 1–2 lời gọi (so_kho mỗi lượt), sau 0 trong 15 s; Lưu bỏ nhớ — lượt sau thấy phiên bản mới."""
    at = _app('views/4_so_theo_doi.py')

    def sua(rows):
        def f():
            ws = at._tree.get_widget_states()
            eid = at.dataframe[0].proto.id
            w = next((x for x in ws.widgets if x.id == eid), None) or ws.widgets.add()
            w.id = eid
            w.string_value = json.dumps({'edited_rows': rows, 'added_rows': [], 'deleted_rows': []})
            at._run(ws)
            assert not at.exception, at.exception
        return f
    for rows in ({'0': {'Ghi chú': 'a'}}, {'0': {'Ghi chú': 'a'}, '1': {'Ghi chú': 'b'}}):
        mt.dh(5)
        r = mt.dem.luot(sua(rows))
        assert r.drive == 0 and r.sheets == 0, r.ds
    r = mt.dem.luot(lambda: next(b for b in at.button if b.label == 'Lưu vào sổ theo dõi').click().run())
    assert not at.exception, at.exception
    assert any(x[:2] == ('drive', 'files_get') for x in r.ds), r.ds        # Lưu bỏ nhớ phiên bản sổ: lượt sau hỏi lại kho
    assert [r['Ghi chú'] for r in tracker_io.load_kho(mt.kg.b, tracker_io.so_kho(mt.kg.k, DB))][:2] == ['a', 'b']


def test_ra_soat_luu_khong_liet_ke_lai_phien(mt):
    """Rà soát OCR, Lưu và sang dòng kế: trước 7 Drive (liệt kê lại mọi phiên để lấy phiên bản một bảng) + 5 Sheets, sau 1 Drive (kiểm
    bảng còn đúng chỗ trước khi ghi — rào RV-1) + 5 Sheets: 4 của lần ghi và ĐÚNG MỘT lần đọc lại bảng sau lần ghi cuối (rà soát RV-5:
    xóa nhớ sai khóa thì không đọc lại). Bảng trên kho có giá trị vừa lưu, và Lưu (ở lại dòng) thì form nạp lại hiện giá trị vừa lưu."""
    at = _app('views/3_ra_soat_ocr.py')
    next(s for s in at.selectbox if s.label == 'Phiên').set_value('p0').run()
    at.run()
    assert not at.exception, at.exception

    def luu(gc, nut):
        def f():
            next(t for t in at.text_input if t.label == 'Ghi chú người kiểm').input(gc)
            at.button(key=nut).click().run()
            assert not at.exception, at.exception
        return f
    r = mt.dem.luot(luu('đã xem', 'rs_luu_ke'))                  # nút biểu tượng → Lưu và sang dòng kế
    assert r.drive == 1 and r.sheets <= 5, r.ds
    ghi = [i for i, x in enumerate(r.ds) if x[0] == 'sheets' and x[1] != 'sheets_doc']
    assert ghi and [x[1] for x in r.ds[ghi[-1] + 1:]] == ['sheets_doc'], r.ds
    from kho.bang import BangRef
    ref = next(x for x in mt.kg.k.liet_ke(f'{DB}/dot/p0') if dd.ten(x.duong_dan) == 'ra_soat.xlsx')
    rows = review.doc_ra_soat_sheets(mt.kg.b, BangRef(ref.id, review.SHEET), full=True)
    assert any('đã xem' in str(v) for x in rows for v in x.values()), rows
    luu('xem lại', 'rs_luu')()
    assert next(t for t in at.text_input if t.label == 'Ghi chú người kiểm').value == 'xem lại'


def test_ra_soat_bang_bi_doi_khong_ghi_vao_bang_cu(mt):
    """Rào (rà soát RV-1 của Đợt A): Lưu không liệt kê lại phiên (danh sách nhớ 60 s) — máy khác chạy lại Bước 4 (Ép chạy lại) dời bảng
    vào _cu_ (Google Sheet giữ ID) giữa hai lần Lưu thì lần Lưu sau KHÔNG ghi vào bảng đã dời mà báo rõ; lượt sau liệt kê lại phiên.
    Trước khi sửa: cả lần Lưu thứ hai vào bảng ở _cu_, trang vẫn báo "Đã lưu"."""
    from kho import dieu_phoi
    from kho.bang import BangRef
    at = _app('views/3_ra_soat_ocr.py')
    next(s for s in at.selectbox if s.label == 'Phiên').set_value('p0').run()

    def luu(gc):
        next(t for t in at.text_input if t.label == 'Ghi chú người kiểm').input(gc)
        at.button(key='rs_luu').click().run()
        assert not at.exception, at.exception
    luu('lần một')
    cu_dir, da = dieu_phoi.chuyen_ket_qua_cu(mt.kg.mo('MAY_B', BINH)[0], dieu_phoi.Phien(DB, 'p0'), luc='20261029_120000')
    assert 'ra_soat.xlsx' in da
    luu('lần hai')
    assert any('không còn ở phiên p0' in e.value for e in at.error), [e.value for e in at.error]
    ref = next(x for x in mt.kg.k.liet_ke(cu_dir) if x.kieu == dd.SHEET)
    gt = [str(v) for x in review.doc_ra_soat_sheets(mt.kg.b, BangRef(ref.id, review.SHEET), full=True) for v in x.values()]
    assert any('lần một' in v for v in gt) and not any('lần hai' in v for v in gt)
    at.run()
    assert not at.exception, at.exception
    assert any('có bảng rà soát trên kho' in w.value for w in at.warning), [w.value for w in at.warning]


def test_ban_do_tu_luu_thua_khong_hoi_lai_bang(mt):
    """Bản đồ, tự lưu thửa: trước 3 Drive (thong_tin bảng cập nhật trong luu_cap_nhat_kho + link) + 5 Sheets, sau 0 Drive."""
    at = _app('views/5_ban_do.py')
    at.session_state['thua_truoc'] = {'to': 1, 'ma_to_thua': '1_3'}
    at.run()
    r = mt.dem.luot(lambda: next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh').set_value('Chủ Giả').run())
    assert not at.exception, at.exception
    assert r.drive == 0 and r.sheets <= 6, r.ds


# ---------------------------------------------------------------- A9: đổi TDP / địa bàn không xóa nhớ đệm
def test_doi_tdp_khong_tai_lai_ket_qua_buoc1(mt):
    """Đổi TDP ở thanh bên khi đang ở Bản đồ: trước 7 Drive (tải lại mọi PHAN_LOAI_DAT xuất xlsx, tờ, bảng cập nhật) + 1 Sheets — kể cả
    tab khác mất đệm (st.cache_data.clear() toàn cục); sau 0, bản đồ lọc đúng TDP mới; sang Sổ theo dõi không đọc lại sổ."""
    at = _app('views/4_so_theo_doi.py', 'views/5_ban_do.py')
    tdp = next(o for o in at.selectbox(key='tdp_chon').options if o != '(cả xã)')
    r = mt.dem.luot(lambda: at.selectbox(key='tdp_chon').set_value(tdp).run())
    assert not at.exception, at.exception
    assert r.drive == 0 and r.sheets == 0, r.ds
    assert at.selectbox(key='tdp_chon').value == tdp and any(m.value.startswith('**Cần quy chủ**') for m in at.markdown)   # dòng **TDP …** bỏ 03/11/2026
    r = mt.dem.luot(lambda: at.selectbox(key='tdp_chon').set_value('(cả xã)').run())
    assert r.drive == 0 and r.sheets == 0, r.ds
    r = mt.dem.luot(lambda: at.switch_page('views/4_so_theo_doi.py').run())
    assert r.drive == 0 and r.sheets == 0, r.ds


def test_doi_dia_ban_khong_xoa_dem_van_dung_dia_ban(mt):
    """Đổi địa bàn không xóa nhớ đệm (khóa đã có đường dẫn / ID của địa bàn) mà trang vẫn hiện đúng dữ liệu địa bàn mới, và quay lại
    địa bàn cũ không đọc lại Excel đã nhớ."""
    def excel(at):                                              # ô File TDP mới (dưới ô không còn ghi đường dẫn kho: — 03/11/2026)
        sb = at.selectbox(key='excel_moi')
        return str(sb.value).replace('\\', '/').rsplit('/', 1)[-1], list(sb.options)

    at = _app()
    assert excel(at)[0] == 'TDP Bích Động.xlsx'
    at.selectbox(key='dia_ban_chon').set_value('t/q').run()
    assert not at.exception, at.exception
    ten, ds = excel(at)
    assert ten == 'TDP Q.xlsx' and not any('Bích Động' in x for x in ds), ds
    r = mt.dem.luot(lambda: at.selectbox(key='dia_ban_chon').set_value('t/p').run())
    assert not at.exception, at.exception
    assert excel(at)[0] == 'TDP Bích Động.xlsx'
    assert r.drive <= 6, r.ds                                   # trước 5 (cùng số: danh sách Excel đã nhớ, thêm kiểm ID thư mục)


# ---------------------------------------------------------------- rào: cảnh báo ghi đè Bước 1 khi nhớ 60 s
@pytest.mark.parametrize('qua_han', [False, True])
def test_bam_chay_buoc1_kiem_lai_ket_qua_tren_kho(mt, qua_han):
    """co_ket_qua_buoc1 nhớ 60 s (trước 5 s). Máy khác chạy Bước 1 cùng mã phiên sau lúc trang đã nhớ "chưa có": bấm ▶ Chạy thì trang kiểm
    lại thẳng kho, báo sẽ ghi đè và KHÔNG chạy; bấm lần nữa (cảnh báo đã hiện) thì chạy như trước. qua_han (rà soát RV-2 của Đợt A): nhớ
    hết hạn giữa lúc vẽ và lúc bấm nên chính lượt bấm đọc kho và có cảnh báo — "đã cảnh báo" xét theo lượt vẽ người dùng đã thấy
    (session_state), vẫn chặn; trước khi sửa cảnh báo hiện cùng lúc Bước 1 đã chạy ghi đè."""
    at = _app()
    at.segmented_control(key='excel_stage_sel').set_value(1).run()
    ma = at.text_input(key='excel_ma_dot_moi').value
    assert not any('đã có kết quả Bước 1' in w.value for w in at.warning)
    mt.kg.mo('MAY_B', BINH)[0].ghi_bytes(f'{DB}/dot/{ma}/phan_loai/{config.PHAN_LOAI_FILE}', b'x')
    if qua_han:
        mt.dh(kho_ui.NHO_NGAN_GIAY + 5)
    at.button(key='excel_chay').click().run()
    assert not at.exception, at.exception
    assert not mt.r.chay
    assert any('đã có kết quả Bước 1' in w.value and 'chưa chạy' in w.value for w in at.warning)
    at.button(key='excel_chay').click().run()
    assert not at.exception, at.exception
    assert mt.r.chay
