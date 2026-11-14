"""Chế độ kho Drive qua API (Drive + Sheets giả `kg` của tests/test_giao_dien_kho.py) — thay 13 test AppTest nhóm B (CAN_TEST_API_MOI):
Bản đồ trên kho (đọc qua bộ chạy, Hủy theo pha vùng tạm, tải .dgn khi kho ≥ 95 %, tờ + Bước 1 + bảng cập nhật đọc từ kho), OCR theo
đơn vị trên kho (tải nhiều file + thư mục, đã OCR ở phiên cũ, Ép chạy lại, Chỉ tạo lại bảng) và trần số lời gọi Drive / Sheets mỗi yêu
cầu (bộ đếm như test_hieu_nang_kho_ui: mỗi phương thức công khai của DriveGia / SheetsGia = một yêu cầu HTTP; luồng 'kho_ui_nen…' là
đọc nền, không chặn). Dữ liệu giả, không PII."""

import functools
import inspect
import json
import subprocess
import sys
import threading
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

import config
from conftest import pdf_gia
from core import ban_do as BD
from core import commands, kho_ui, tracker_io
from kho import dinh_danh as dd, dung_luong
from kho import kho as kho_mod
from kho.bang_gia import SheetsGia
from kho.kho_gia import DriveGia
from ocr import review
from test_bao_cao_ngay import THUA, _phan_loai_gia
from test_giao_dien_kho import AN, BINH, DB, KHO, kg  # noqa: F401 — fixture Drive giả
from test_ra_soat_kho import BO_QUA, SO_HS, _dong
from test_so_theo_doi_kho import nguon

BD_URL, EX, OCR = '/api/ban-do', '/api/luong-excel', '/api/luong-ocr'
QL = '/api/quan-tri-ban-do'        # quản lý bản đồ (bộ, .dgn, đọc): mục Bộ bản đồ của trang Quản trị từ 13/11/2026
BO_FILE = f'{DB}/ban_do/bo_ban_do.json'
DGN = f'{DB}/dau_vao/ban_do/sqh/DC81.dgn'
CHAN = 'KHÔNG đẩy (kho từ 95%)'


# ------------------------------------------------------------------------------------------------ trợ giúp chung
def _goi_start(dv, monkeypatch):
    """Giả runner.start: ghi (nhãn, script, args), đặt nhãn / giờ như runner thật — không chạy tiến trình con (bộ chạy kho gọi Google)."""
    goi = []
    r = dv.viec.runner

    def start(nhan, script, args, extra_env=None):
        goi.append((nhan, script, list(args)))
        r.label, r.argv, r.started_at, r.returncode = nhan, [script, *args], datetime.now(), None
    monkeypatch.setattr(r, 'start', start)
    return goi


def _cho(dk, giay=15):
    het = time.monotonic() + giay
    while time.monotonic() < het:
        if dk():
            return True
        time.sleep(0.05)
    return dk()


def _cho_viec_xong(dv, giay=20):
    assert _cho(lambda: not dv.viec.dang_chay(), giay), 'việc chưa xong'


def _thua(so, x0):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': 'ODT', 'dien_tich': 100.0, 'dien_tich_tinh': 100.0, 'chu': 'A', 'dia_chi': '',
            'ghi_chu': '', 'canh_bao': '', 'vn2000': [(x0, 0), (x0 + 10, 0), (x0 + 10, 10), (x0, 10)],
            'wgs84': [(106.1 + x0 / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.3)],
            'tam': (106.1 + (x0 + 5) / 1e4, 21.23)}


def _to(so, n=4):
    thua = [_thua(i, 10 * i) for i in range(1, n + 1)]
    return {'to': so, 'nguon': f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'level_ranh': 'Level 10', 'loi': '', 'to_ung_vien': [so],
            'thong_ke': {'so_da_giac': n, 'co_so_thua': n, 'canh_cut': 0}, 'thua': thua}


@pytest.fixture
def kho_api(kg, app_api, monkeypatch):  # noqa: F811
    """Chế độ kho trên app API: Bản đồ ghi CAP_NHAT_THUA qua kg; model OCR giả gọi được; máy đọc .dgn được (không mở MicroStation)."""
    from ban_do import doc_dgn
    monkeypatch.setattr(BD, 'ket_noi_kho', lambda: kg.mo())
    monkeypatch.setattr(commands, 'ket_noi_ocr', lambda: (True, 'giả'))
    monkeypatch.setattr(doc_dgn, 'co_the_doc', lambda: (True, ''))
    kho_ui.lam_moi()
    return kg


# ------------------------------------------------------------------------------------------------ bộ đếm lời gọi, đồng hồ (như test_hieu_nang_kho_ui)
class Dem:
    """Mỗi lời gọi ngoài cùng của DriveGia / SheetsGia: (loại, phương thức, tên luồng)."""
    def __init__(self):
        self.nk, self._sau = [], threading.local()

    def luot(self, ham):
        """Chạy ham() rồi chờ luồng nền xong → số lời gọi của lượt: drive (chặn), sheets (chặn), nen (luồng nền)."""
        m = len(self.nk)
        kq = ham()
        kho_ui.cho_nen()
        ds = self.nk[m:]
        nen = [x for x in ds if x[2].startswith('kho_ui_nen')]
        chan = [x for x in ds if not x[2].startswith('kho_ui_nen')]
        return SimpleNamespace(drive=sum(x[0] == 'drive' for x in chan), sheets=sum(x[0] == 'sheets' for x in chan), nen=len(nen),
                               ds=ds, kq=kq)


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


def _dung(kg, tmp_path):
    """Địa bàn t/p: 2 Excel TDP; phiên p0 (Bước 1 Bích Động + OCR xong, bảng rà soát 3 dòng, ảnh HS1/HS2), p2 (Bước 1 Mỏ Thổ); sổ theo
    dõi 3 thửa; bản đồ một bộ 2 tờ + .dgn + CAP_NHAT_THUA; bản ghi dung lượng kho; địa bàn thứ hai t/q (chia cho An, một Excel)."""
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
def mt(kho_api, dem, dh, may, tmp_path):
    """Cây kho đầy đủ của _dung + bộ đếm + đồng hồ; tab `may` đã nạp ngữ cảnh."""
    _dung(kho_api, tmp_path)
    may.lay_nc()
    return SimpleNamespace(kg=kho_api, dem=dem, dh=dh)


def _o_tdp(d):
    return [t['ten'] for t in d['tep_excel']]


# ================================================================================================ A1 — Bản đồ kho: đọc qua bộ chạy + Hủy
@pytest.mark.ngoai_goi
def test_ban_do_kho_doc_qua_bo_chay(kho_api, may, dv, monkeypatch):
    """Thay test_giao_dien_kho::test_trang_ban_do_kho_doc_qua_bo_chay_va_huy_rieng_script (phần lệnh): Đọc N file cần đọc trên kho bọc
    chay_tren_kho.py --buoc ban_do với kho:<đường dẫn .dgn trong địa bàn>, --ghi-de --doc-lai."""
    kho_api.k.ghi_bytes(DGN, b'dgn')
    kho_api.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
    kho_ui.lam_moi()
    may.lay_nc()
    f = may.get(f'{QL}/bo/file', params={'ma': 'sqh'}).json()
    assert [x['ten'] for x in f['file']] == ['DC81.dgn'] and f['can_doc'] == ['DC81.dgn']
    assert f['link'] and f['link'].startswith('https://drive.google.com/drive/folders/') and f['thu_muc'] == ''
    goi = _goi_start(dv, monkeypatch)
    r = may.post(f'{QL}/doc', json={'ma': 'sqh', 'kieu': 'can_doc'})
    assert r.status_code == 202, r.json()
    assert goi == [('Đọc bản đồ', 'chay_tren_kho.py', ['--buoc', 'ban_do', '--', 'xuat_ban_do.py', '--bo', 'sqh', '--dgn',
                                                       'kho:dau_vao/ban_do/sqh/DC81.dgn', '--ghi-de', '--doc-lai'])]
    assert dv.viec.viec_hien_tai()['du_lieu']['kho'] is True


@pytest.mark.ngoai_goi
def test_ban_do_kho_dang_doc_huy_theo_pha_va_ket_qua(kho_api, may, dv, kich_ban, monkeypatch):
    """Thay test_giao_dien_kho::test_trang_ban_do_kho_doc_qua_bo_chay_va_huy_rieng_script (dải pha, Hủy, câu kết quả): đang đọc → bảng
    file "Đang đọc…", dải pha của bộ chạy kho, không thanh %; ⏹ Dừng ở pha chạy script chỉ tắt script (bộ chạy còn đẩy tờ đã đọc), pha
    đẩy để bộ chạy làm nốt, pha kéo về dừng hẳn; đọc xong → câu kết quả "· đã lưu lên kho"."""
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    from ban_do import doc_dgn
    from kho import ke_hoach, vung_tam
    from test_ban_do import LOG_DOC_KHO
    tat = []
    monkeypatch.setattr(doc_dgn, 'tat_microstation_da_ghi', lambda d: tat.append(str(d)) or 0)
    kho_api.k.ghi_bytes(DGN, b'dgn')
    kho_api.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
    kho_ui.lam_moi()
    may.lay_nc()
    ngu = kich_ban('chay_tren_kho.py', 'import time\nprint("[kho] ✓ Kéo về 1 file", flush=True)\ntime.sleep(60)\n')
    du = {'bo': 'sqh', 'file': ['DC81.dgn'], 'to_du_kien': [], 'kho': True}
    dv.viec.chay(LOAI_DOC, NHAN_DOC, ngu, [], dia_ban=DB, du_lieu=du)
    p = None
    try:
        assert _cho(lambda: 'Kéo về' in dv.viec.runner.tail(50))
        d = may.get(f'{QL}/doc').json()
        assert d['tinh_trang'] == 'dang_doc' and d['bo'] == 'sqh' and d['ten_bo'] == 'Sau QH' and d['file'] == ['DC81.dgn']
        assert d['dai_pha'] == '✓ Kéo về → ● Đọc (MicroStation) → ○ Dựng thửa → ○ Lưu lên kho' and d['ti_le'] is None
        assert [x['trang_thai'] for x in may.get(f'{QL}/bo/file', params={'ma': 'sqh'}).json()['file']] == ['Đang đọc…']
        vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)                         # bộ chạy đang ở pha chạy script
        p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        vt.ghi_trang_thai(pha='chay', pid_script=p.pid, dia_ban=DB, tham_so=['--bo', 'sqh'])
        r = may.post('/api/viec/dung')
        assert r.status_code == 200 and r.json()['da_dung']
        assert p.wait(timeout=10) is not None and len(tat) == 1          # tắt script + MicroStation của vùng tạm lần này
        assert dv.viec.dang_chay()                                         # bộ chạy còn đẩy tờ đã đọc lên kho
        vt.ghi_trang_thai(pha='day')                                       # script đã xong, đang đẩy: để bộ chạy làm nốt
        may.post('/api/viec/dung')
        time.sleep(0.5)
        assert dv.viec.dang_chay()
        vt.ghi_trang_thai(pha='keo')                                       # còn đang kéo .dgn về: chưa có gì để đẩy, dừng hẳn
        may.post('/api/viec/dung')
        _cho_viec_xong(dv)
    finally:
        if p is not None:
            p.kill()
        dv.viec.runner.stop()
        _cho_viec_xong(dv)
    log = kich_ban('log_doc.txt', LOG_DOC_KHO)
    xong = kich_ban('chay_tren_kho.py', f'print(open(r"{log}", encoding="utf-8").read(), flush=True)\n')
    dv.viec.chay(LOAI_DOC, NHAN_DOC, xong, [], dia_ban=DB, du_lieu={**du, 'file': None})
    _cho_viec_xong(dv)
    d = may.get(f'{QL}/doc').json()
    assert d['tinh_trang'] == 'xong' and d['muc'] == 'success', d
    assert d['cau'].startswith('Bộ "Sau QH" — Đọc xong tờ 79: 241 thửa (232 có số), 31 cảnh báo · đã lưu lên kho · '), d['cau']


# ================================================================================================ A2 — tải .dgn lên kho
@pytest.mark.ngoai_goi
def test_ban_do_kho_tai_dgn_kho_day_507_khong_tai_khong_doc(kho_api, may, dv, monkeypatch):
    """Thay test_rs_kho::TestC5fKhoDayTaiLen::test_t3_106b_trang_ban_do_tai_dgn_bao_do_khong_tai_khong_doc: kho 96 % → 507 kho_gan_day
    "Không tải lên kho được: … KHÔNG đẩy (kho từ 95%)", .dgn không lên kho, không chạy lượt đọc."""
    kho_api.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
    dung_luong.ghi_ban_ghi_kho(kho_api.kk, dung_luong.DungLuong(email=KHO, gioi_han=100, da_dung=96, trong_drive=96, thung_rac=0))
    kho_ui.lam_moi()
    may.lay_nc()
    goi = _goi_start(dv, monkeypatch)
    r = may.post(f'{QL}/tai-len', data={'ma': 'sqh'}, files=[('tep', ('DC81.dgn', b'dgn', 'application/octet-stream'))])
    assert r.status_code == 507 and r.json()['ma'] == 'kho_gan_day', r.json()
    assert r.json()['loi'].startswith('Không tải lên kho được: Kho gần đầy') and CHAN in r.json()['loi']
    assert kho_api.k.thong_tin(DGN) is None and goi == []


@pytest.mark.ngoai_goi
def test_ban_do_kho_tai_dgn_len_kho_roi_doc_qua_bo_chay(kho_api, may, dv, monkeypatch):
    """Thay phần nghiệp vụ của test_rs_kho::test_rv5_o_tai_dgn_ban_do_tai_len_kho_xong_bo_file_khoi_ram (phần RAM của Streamlit bỏ):
    tải .dgn 5 MB lên kho (kho 60 %) rồi đọc ngay qua bộ chạy kho; tên chỉ khác hoa / thường bị từ chối, không đè."""
    kho_api.k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sqh', 'bo': {'sqh': {'ten': 'Sau QH'}}}).encode())
    dung_luong.ghi_ban_ghi_kho(kho_api.kk, dung_luong.DungLuong(email=KHO, gioi_han=100 * 2**20, da_dung=60 * 2**20,
                                                                trong_drive=60 * 2**20, thung_rac=0))
    kho_ui.lam_moi()
    may.lay_nc()
    goi = _goi_start(dv, monkeypatch)
    nd = bytes(5 * 2**20)
    r = may.post(f'{QL}/tai-len', data={'ma': 'sqh'}, files=[('tep', ('DC81.dgn', nd, 'application/octet-stream'))])
    d = r.json()
    assert r.status_code == 200, d
    assert d['da_luu'] == ['DC81.dgn'] and d['da_chay_doc'] is True and d['khong_luu'] == []
    assert kho_api.k.doc_bytes(DGN) == nd
    assert goi[-1][1] == 'chay_tren_kho.py' and 'kho:dau_vao/ban_do/sqh/DC81.dgn' in goi[-1][2]
    r = may.post(f'{QL}/tai-len', data={'ma': 'sqh'}, files=[('tep', ('dc81.dgn', b'khac', 'application/octet-stream'))])
    d = r.json()
    assert r.status_code == 200 and d['da_luu'] == [] and 'chỉ khác hoa/thường' in d['khong_luu'][0]['ly_do'], d
    assert kho_api.k.doc_bytes(DGN) == nd and len(goi) == 1


# ================================================================================================ A3 — Bản đồ đọc từ kho
def test_ban_do_kho_to_buoc1_cap_nhat_doc_tu_kho(kho_api, may, dia_ban_tam, tmp_path):
    """Thay test_bang_kho_loai_b::test_trang_ban_do_che_do_kho_doc_tu_kho: bộ (bo_ban_do.json + thư mục có tờ), tờ, kết quả Bước 1
    (Google Sheet PHAN_LOAI_DAT) và bảng cập nhật thửa đọc từ kho — data/ trên máy không có gì sau mọi lần đọc."""
    k, b = kho_api.mo()
    k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/81.json', json.dumps(_to(81, 3)).encode())
    k.ghi_bytes(f'{DB}/ban_do/truoc_quy_hoach/81.json', json.dumps(_to(81, 1)).encode())
    k.ghi_bytes(BO_FILE, json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
    f = _phan_loai_gia(tmp_path / 'p1' / 'phan_loai', 'A', [('81_1', 'Đất ở - Có chủ', 'NGUYEN VAN A'), ('81_2', 'Đất ở - Chưa có chủ', ''),
                                                            ('82_1', 'NN - Chưa có chủ', '')])
    k.tai_len(f, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
    k.tai_len(f.parent / 'phan_loai.json', f'{DB}/dot/p1/phan_loai/phan_loai.json')
    BD.luu_cap_nhat_kho(k, b, DB, '81_2', 81, 2, {'Chủ sử dụng xác minh': 'Chủ Giả', 'Xác minh chủ': 'Đã xác minh'}, {})
    kho_ui.lam_moi()
    may.lay_nc()
    d = may.get(f'{BD_URL}/tong-quan').json()
    assert d['che_do'] == 'kho' and d['loi_kho'] == '' and d['co_buoc_1']
    assert {x['ma'] for x in d['bo']['ds']} == {'sau_quy_hoach', 'truoc_quy_hoach'}       # bộ chỉ có thư mục tờ vẫn hiện
    assert [t['to'] for t in d['to']] == ['81']
    p = {f['properties']['ma_to_thua']: f['properties'] for f in may.get(f'{BD_URL}/to', params={'so_to': '81'}).json()['chinh']['features']}
    assert set(p) == {'81_1', '81_2', '81_3'}
    assert p['81_2']['da_cap_nhat'] and not p['81_1']['da_cap_nhat'] and not p['81_3']['da_cap_nhat']
    assert {m: x['trang_thai'] for m, x in p.items()} == {'81_1': 'Có chủ', '81_2': 'Đã xác minh',           # Bước 1 + cập nhật từ kho
                                                          '81_3': 'Không có trong danh sách phân loại'}
    q = may.get(f'{BD_URL}/can-quy-chu').json()
    assert q['co_buoc_1'] and not q['loi'] and [(x['ma'], x['da_quy_chu'], x['chu']) for x in q['ds']] == [
        ('81_2', True, 'Chủ Giả'), ('82_1', False, '')]
    assert (q['con'], q['tong']) == (1, 2)
    assert not list(dia_ban_tam.BAN_DO_DIR.glob('**/*.json')) and not list(dia_ban_tam.DOT_DIR.glob('*'))   # dữ liệu chỉ ở kho


# ================================================================================================ A5 — OCR theo đơn vị trên kho
def test_ocr_kho_tai_nhieu_file_thu_muc_phien_cu_ep_va_tao_lai(kho_api, may, dv, monkeypatch):
    """Thay test_giao_dien_kho::test_trang_chay_buoc_ocr_che_do_kho_theo_don_vi (phần kho chưa phủ): tải nhiều file + thư mục tương đối
    vào thẳng <đơn vị>/<Mã>/ trên kho, file sai cú pháp bị bỏ kèm lý do; hồ sơ đã OCR ở phiên cũ theo ngày vẫn tính "đã OCR"; Ép chạy
    lại; phiên "Chỉ tạo lại bảng" lấy từ kho."""
    config.luu_tdp(DB, 'Bích Động')
    may.lay_nc()
    nguon_dv = f'{DB}/dau_vao/ho_so_quet/Bích Động'
    pdf = 'application/pdf'
    r = may.post(f'{OCR}/tai-len-ho-so', files=[('tep', ('HS1 - GCN.pdf', b'%PDF 1g', pdf)), ('tep', ('HS1 - GT.pdf', b'%PDF 1t', pdf)),
                                                ('tep', ('ghi chu.pdf', b'%PDF x', pdf)), ('tep', ('GCN.pdf', b'%PDF 2g', pdf)),
                                                ('tep', ('GT 2.pdf', b'%PDF 2t', pdf))],
                 data={'duong_dan': ['HS1 - GCN.pdf', 'HS1 - GT.pdf', 'ghi chu.pdf', 'Đợt 1/HS2/GCN.pdf', 'Đợt 1/HS2/GT 2.pdf']})
    d = r.json()
    assert r.status_code == 200, d
    assert d['ho_so'] == ['HS1', 'HS2'] and d['so_file'] == 4
    assert [x['ten'] for x in d['bo']] == ['ghi chu.pdf'] and 'tên file không đúng cú pháp' in d['bo'][0]['ly_do']
    k = kho_api.k
    assert k.thong_tin(f'{nguon_dv}/HS2/HS2 - GCN.pdf') and k.thong_tin(f'{nguon_dv}/HS2/HS2 - GT 2.pdf')
    assert k.thong_tin(f'{nguon_dv}/HS1/HS1 - GT.pdf') and k.thong_tin(f'{nguon_dv}/ghi chu.pdf') is None
    h = may.get(f'{OCR}/ho-so-don-vi').json()
    assert h['cau'].startswith('Đơn vị có 2 hồ sơ, 0 đã OCR — lần này OCR 2 hồ sơ chưa OCR'), h
    k.ghi_bytes(f'{DB}/dot/phien_2026-10-28/ho_so/HS1/HS1.json', b'{}')                   # HS1 đã OCR ở phiên cũ theo ngày
    kho_ui.lam_moi()
    h = may.get(f'{OCR}/ho-so-don-vi').json()
    assert [(o['nhan'], o['gia_tri']) for o in h['o_so']] == [('Hồ sơ', 2), ('Đã OCR', 1), ('Chờ OCR', 1)]
    assert h['cau'].startswith('Đơn vị có 2 hồ sơ, 1 đã OCR — lần này OCR 1 hồ sơ chưa OCR · 2 PDF'), h['cau']
    h = may.get(f'{OCR}/ho-so-don-vi', params={'ghi_de': True}).json()
    assert h['co_the_ep'] is True and h['cau'].startswith('Đơn vị có 2 hồ sơ — Ép chạy lại'), h['cau']
    assert 'phien_2026-10-28' in may.get(f'{OCR}/ngu-canh').json()['phien_tao_lai']
    goi = _goi_start(dv, monkeypatch)
    r = may.post(f'{OCR}/chay', json={'buoc': 4, 'tham_so': {}})
    assert r.status_code == 202 and '--ghi-de' not in goi[-1][2], r.json()
    r = may.post(f'{OCR}/chay', json={'buoc': 4, 'tham_so': {'ghi_de': True}})
    assert r.status_code == 202 and '--ghi-de' in goi[-1][2], r.json()
    r = may.post(f'{OCR}/chay', json={'buoc': 4, 'tham_so': {'che_do4': 'tao_lai', 'phien_tao_lai': 'phien_2026-10-28'}})
    assert r.status_code == 202, r.json()
    assert goi[-1][2] == ['--buoc', '4', '--dot', 'phien_2026-10-28', '--', '4_ocr_processor.py', '--dot', 'phien_2026-10-28',
                          '--chi-tao-ra-soat']


# ================================================================================================ B — trần số lời gọi Drive / Sheets
@pytest.mark.ngoai_goi
def test_tao_bo_ban_do_toi_da_8_loi_goi_khong_de_bo_may_khac(mt, may):
    """Thay test_hieu_nang_kho_ui::test_tao_bo_ban_do_toi_da_8_loi_goi_khong_de_bo_may_khac: POST /bo ≤ 8 lời gọi Drive, 0 Sheets; bộ máy
    khác vừa thêm (bản nhớ máy này chưa có) không bị đè; lượt đọc kế tiếp không gọi kho."""
    may.get(f'{BD_URL}/tong-quan')
    cfg = json.loads(mt.kg.k.doc_bytes(BO_FILE))
    cfg['bo']['hien_trang'] = {'ten': 'Hiện trạng', 'mau': '#00aa00'}
    mt.kg.mo('MAY_B', BINH)[0].ghi_bytes(BO_FILE, json.dumps(cfg).encode())
    r = mt.dem.luot(lambda: may.post(f'{QL}/bo', json={'ten': 'Bộ thử'}))
    assert r.kq.status_code == 200 and r.kq.json()['ma'] == 'bo_thu', r.kq.json()
    assert r.drive <= 8 and r.sheets == 0, r.ds
    assert {'sau_quy_hoach', 'hien_trang', 'bo_thu'} <= set(json.loads(mt.kg.k.doc_bytes(BO_FILE))['bo'])
    r = mt.dem.luot(lambda: may.get(f'{BD_URL}/tong-quan'))
    assert {'sau_quy_hoach', 'hien_trang', 'bo_thu'} <= {x['ma'] for x in r.kq.json()['bo']['ds']}
    assert r.drive == 0 and r.sheets == 0, r.ds


def test_viec_xong_bo_nho_mot_lan(mt, may, dv, kich_ban, tmp_path):
    """Thay test_hieu_nang_kho_ui::test_viec_xong_bo_nho_truoc_thanh_ben_mot_lan: Bước 1 trên kho vừa xong → lượt đọc kế tiếp bỏ nhớ
    phần Bước 1 (thấy phiên + TDP mới ngay), link dot/ bỏ nhớ, khối Kho Drive (/api/kho/tom-tat — thay thanh bên) chỉ hết hạn (đọc lại ở
    nền); lượt sau 0 lời gọi."""
    may.get(f'{EX}/ngu-canh')
    may.get('/api/kho/tom-tat')
    assert kho_ui.link(f'{DB}/dot')
    ngu = kich_ban('chay_tren_kho.py', 'import time\ntime.sleep(1)\n')
    dv.viec.chay('chay_buoc', 'Bước 1', ngu, ['--buoc', '1', '--', '1_process_land_data.py', '--dot', 'p5', '--tdp', 'Tự'],
                 du_lieu={'qua_kho': True}, dia_ban=DB)
    f = _phan_loai_gia(tmp_path / 'p5' / 'phan_loai', 'Tự', THUA)
    mt.kg.k.tai_len(f, f'{DB}/dot/p5/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)      # bộ chạy đẩy kết quả lên kho
    mt.kg.k.tai_len(f.parent / 'phan_loai.json', f'{DB}/dot/p5/phan_loai/phan_loai.json')
    _cho_viec_xong(dv)

    def mo_trang():
        d = may.get(f'{EX}/ngu-canh').json()
        may.get('/api/kho/tom-tat')
        return d
    r = mt.dem.luot(mo_trang)
    assert r.drive <= 8 and 1 <= r.nen <= 10, r.ds
    assert 'p5' in [p['ma'] for p in r.kq['phien']]
    assert 'Tự' in may.get('/api/thon/danh-sach').json()['lua_chon']
    assert ('link', f'{DB}/dot') not in kho_ui._nho
    r = mt.dem.luot(mo_trang)
    assert r.drive == 0 and r.nen == 0, r.ds


def test_moi_luot_doc_khong_goi_kho(mt, may):
    """Thay test_hieu_nang_kho_ui::test_moi_luot_ve_khong_goi_kho (Báo cáo ngày đã phủ ở test_api_bao_cao_ngay): Bản đồ đọc lại sau 15 s
    không gọi kho; Chạy bước Excel (danh sách + trạng thái phiên Bước 1) sau 6 s không gọi Drive."""
    may.get(f'{BD_URL}/tong-quan')
    may.get(f'{BD_URL}/to', params={'so_to': '1'})
    may.get(f'{EX}/ngu-canh')
    may.get(f'{EX}/trang-thai-phien', params={'ma': 'p0'})
    mt.dh(15)
    r = mt.dem.luot(lambda: (may.get(f'{BD_URL}/tong-quan'), may.get(f'{BD_URL}/to', params={'so_to': '1'})))
    assert all(x.status_code == 200 for x in r.kq)
    assert r.drive == 0 and r.sheets == 0, r.ds
    mt.dh(6)
    r = mt.dem.luot(lambda: (may.get(f'{EX}/ngu-canh'), may.get(f'{EX}/trang-thai-phien', params={'ma': 'p0'})))
    assert all(x.status_code == 200 for x in r.kq)
    assert r.drive == 0, r.ds


def test_so_theo_doi_doc_lai_khong_goi_kho_luu_bo_nho(mt, may):
    """Thay test_hieu_nang_kho_ui::test_so_theo_doi_sua_o_khong_goi_kho_luu_doc_lai (phần "mỗi ô sửa một lượt vẽ" là của Streamlit, bỏ):
    đọc sổ lặp lại trong 15 s không gọi kho; Lưu bỏ nhớ phiên bản sổ — lượt đọc sau hỏi lại kho và thấy giá trị vừa lưu."""
    d = may.get('/api/so-theo-doi/dong').json()
    assert [x['Mã tờ-thửa'] for x in d['dong']] == ['1_1', '1_2', '1_3']
    for _ in range(2):                                                      # 5 s, 10 s sau lần nạp (sổ nhớ 15 s)
        mt.dh(5)
        r = mt.dem.luot(lambda: may.get('/api/so-theo-doi/dong'))
        assert r.kq.status_code == 200 and r.drive == 0 and r.sheets == 0, r.ds
    td = {'1_1': {'Ghi chú': {'goc': '', 'moi': 'a'}}, '1_2': {'Ghi chú': {'goc': '', 'moi': 'b'}}}
    r = may.post('/api/so-theo-doi/luu', json={'sheet': '', 'thay_doi': td})
    assert r.status_code == 200 and r.json()['ghi'] == [['1_1', 'Ghi chú'], ['1_2', 'Ghi chú']], r.json()
    r = mt.dem.luot(lambda: may.get('/api/so-theo-doi/dong'))
    assert any(x[:2] == ('drive', 'files_get') for x in r.ds), r.ds          # Lưu bỏ nhớ phiên bản sổ: lượt sau hỏi lại kho
    assert [x['Ghi chú'] for x in r.kq.json()['dong']][:2] == ['a', 'b']
    assert [x['Ghi chú'] for x in tracker_io.load_kho(mt.kg.b, tracker_io.so_kho(mt.kg.k, DB))][:2] == ['a', 'b']


def test_ra_soat_luu_khong_liet_ke_lai_phien(mt, may):
    """Thay test_hieu_nang_kho_ui::test_ra_soat_luu_khong_liet_ke_lai_phien: Lưu một dòng + form nạp lại bảng (GET /bang ngay sau, như
    lượt vẽ lại của Streamlit) = 1 Drive (kiểm bảng còn đúng chỗ, không liệt kê lại phiên) + ≤ 5 Sheets, sau lần ghi cuối ĐÚNG MỘT lần
    đọc lại bảng (Lưu bỏ nhớ đúng khóa); bảng trên kho có giá trị vừa lưu; lưu lần hai rồi đọc lại thấy giá trị mới."""
    from kho.bang import BangRef
    from test_api_ra_soat_ocr import _form

    def bang():
        r = may.get('/api/ra-soat/bang', params={'phien': 'p0', 'bang': 'ra_soat.xlsx'})
        assert r.status_code == 200, r.json()
        return r.json()
    d = bang()
    r = mt.dem.luot(lambda: (may.post('/api/ra-soat/luu', json=_form(d, 'HS1#1', ghi_chu='đã xem')), bang()))
    assert r.kq[0].status_code == 200, r.kq[0].json()
    assert next(x for x in r.kq[1]['dong'] if x['_id'] == 'HS1#1')['_ghi_chu_kiem'] == 'đã xem'
    assert r.drive == 1 and r.sheets <= 5, r.ds
    ghi = [i for i, x in enumerate(r.ds) if x[0] == 'sheets' and x[1] != 'sheets_doc']
    assert ghi and [x[1] for x in r.ds[ghi[-1] + 1:]] == ['sheets_doc'], r.ds
    ref = next(x for x in mt.kg.k.liet_ke(f'{DB}/dot/p0') if dd.ten(x.duong_dan) == 'ra_soat.xlsx')
    rows = review.doc_ra_soat_sheets(mt.kg.b, BangRef(ref.id, review.SHEET), full=True)
    assert any('đã xem' in str(v) for x in rows for v in x.values()), rows
    d = bang()
    assert may.post('/api/ra-soat/luu', json=_form(d, 'HS1#1', ghi_chu='xem lại')).status_code == 200
    assert next(x for x in bang()['dong'] if x['_id'] == 'HS1#1')['_ghi_chu_kiem'] == 'xem lại'


def test_ban_do_tu_luu_thua_khong_hoi_lai_bang(mt, may):
    """Thay test_hieu_nang_kho_ui::test_ban_do_tu_luu_thua_khong_hoi_lai_bang: tự lưu một ô quy chủ trên kho 0 lời gọi Drive (không hỏi
    lại bảng cập nhật / link), ≤ 6 Sheets."""
    may.get(f'{BD_URL}/tong-quan')
    may.get(f'{BD_URL}/to', params={'so_to': '1'})
    the = may.get(f'{BD_URL}/thua', params={'so_to': '1', 'ma': '1_3'}).json()
    r = mt.dem.luot(lambda: may.put(f'{BD_URL}/quy-chu', json={'so_to': '1', 'ma': '1_3', 'gia_tri': {'chu': 'Chủ Giả'}, 'goc': the['o'],
                                                               'ban_ghi_goc': the['ban_ghi']}))
    assert r.kq.status_code == 200 and r.kq.json()['cau'] == 'Đã lưu thửa 1_3', r.kq.json()
    assert r.drive == 0 and r.sheets <= 6, r.ds


def test_doi_tdp_khong_tai_lai_ket_qua_buoc1(mt, may):
    """Thay test_hieu_nang_kho_ui::test_doi_tdp_khong_tai_lai_ket_qua_buoc1: đổi thôn (PUT /api/thon/dang-chon) không xóa nhớ đệm kho —
    Bản đồ (tổng quan, tờ, Cần quy chủ) lọc theo thôn mới mà 0 lời gọi; về cả xã và sang Sổ theo dõi cũng 0."""
    may.get('/api/so-theo-doi/dong')
    may.get(f'{BD_URL}/tong-quan')
    may.get(f'{BD_URL}/to', params={'so_to': '1'})
    may.get(f'{BD_URL}/can-quy-chu')
    tdp = next(t for t in may.get('/api/thon/danh-sach').json()['lua_chon'] if t)

    def doi_va_xem(t):
        def f():
            r = may.put('/api/thon/dang-chon', json={'tdp': t})
            assert r.status_code == 200, r.json()
            may.lay_nc()
            return may.get(f'{BD_URL}/tong-quan').json(), may.get(f'{BD_URL}/to', params={'so_to': '1'}), \
                may.get(f'{BD_URL}/can-quy-chu').json()
        return f
    r = mt.dem.luot(doi_va_xem(tdp))
    assert r.drive == 0 and r.sheets == 0, r.ds
    tq, to, q = r.kq
    assert tq['tdp'] == tdp and to.status_code == 200 and not q['loi'] and q['tong'] > 0
    r = mt.dem.luot(doi_va_xem(''))
    assert r.drive == 0 and r.sheets == 0, r.ds
    assert r.kq[0]['tdp'] == ''
    r = mt.dem.luot(lambda: may.get('/api/so-theo-doi/dong'))
    assert r.kq.status_code == 200 and r.drive == 0 and r.sheets == 0, r.ds


def test_doi_dia_ban_khong_xoa_dem_van_dung_dia_ban(mt, may):
    """Thay test_hieu_nang_kho_ui::test_doi_dia_ban_khong_xoa_dem_van_dung_dia_ban: đổi địa bàn không xóa nhớ đệm (khóa đã có đường dẫn /
    ID của địa bàn) mà vẫn trả đúng dữ liệu địa bàn mới; quay lại địa bàn cũ không đọc lại Excel đã nhớ (≤ 6 lời gọi Drive)."""
    assert _o_tdp(may.get(f'{EX}/ngu-canh').json()) == ['TDP Bích Động.xlsx', 'TDP Mỏ Thổ.xlsx']
    r = may.put('/api/dia-ban/dang-chon', json={'dia_ban': 't/q'})
    assert r.status_code == 200, r.json()
    may.lay_nc()
    d = may.get(f'{EX}/ngu-canh').json()
    assert d['dia_ban'] == 't/q' and _o_tdp(d) == ['TDP Q.xlsx'], d

    def ve_lai():
        assert may.put('/api/dia-ban/dang-chon', json={'dia_ban': DB}).status_code == 200
        may.lay_nc()
        return may.get(f'{EX}/ngu-canh').json()
    r = mt.dem.luot(ve_lai)
    assert r.kq['dia_ban'] == DB and _o_tdp(r.kq) == ['TDP Bích Động.xlsx', 'TDP Mỏ Thổ.xlsx']
    assert r.drive <= 6, r.ds
