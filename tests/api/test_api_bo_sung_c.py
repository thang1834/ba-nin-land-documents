"""Bổ sung tầng API thay các test AppTest/Streamlit nhóm C (đối chiếu "d_doi_chieu_apptest_C", mục CAN_TEST_API_MOI N1–N10): trang Bản đồ
(gợi ý bộ, lỗi ghi nhật ký quy chủ, hạn mức Sheets khi tự lưu trên kho, hai máy sửa cùng thửa trên kho, nhật ký hỏng, ⏹ Dừng lần đọc trên
kho, câu MicroStation đang mở), Báo cáo ngày (kiểu ngày giờ), Quản trị kho (giờ máy). Dữ liệu giả, không PII; không chạy MicroStation /
script đọc bản đồ thật (việc là script giả của kich_ban, COM giả)."""

import functools
import inspect
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import date
from types import ModuleType, SimpleNamespace

import pytest
from kho.bang_gia import SheetsGia
from kho.kho_gia import DriveGia

import config
import quy_chu as QC
from core import ban_do as BD
from core import kho_ui, tien_trinh
from test_api_ban_do import _thua, hai_bo, xep  # noqa: F401 — fixture hai_bo, xep
from test_giao_dien_kho import BINH, DB, kg  # noqa: F401 — fixture kg

URL = '/api/ban-do'
QL = '/api/quan-tri-ban-do'        # quản lý bản đồ (bộ, .dgn, đọc): mục Bộ bản đồ của trang Quản trị từ 13/11/2026


def _cho_xong(dv, giay=10):
    for _ in range(int(giay * 10)):
        if not dv.viec.dang_chay():
            return True
        time.sleep(0.1)
    return not dv.viec.dang_chay()


# ================================================================================================ N1 — gợi ý bộ kế tiếp
@pytest.mark.ngoai_goi
def test_goi_y_bo_ke_tiep_tao_hai_bo_lien_tiep(dia_ban_tam, may):
    """Thay test_rs_ban_do.py::TestC4bBanDo::test_t6_302_t6_303_tao_hai_bo_lien_tiep_mot_tab: địa bàn mới tạo bộ theo gợi ý hai lần —
    lần hai gợi ý màu thứ hai, hai bộ khác màu. 13/11/2026 (người dùng: "chúng ta không có bộ trước quy hoạch, sau quy hoạch"): địa bàn
    không khai xã cũ thì KHÔNG gợi ý tên; bộ tạo đầu tiên là bộ chính, bộ tạo sau không giành. Không truyền màu → màu theo số bộ đã có."""
    for i, ten in enumerate(('Cẩm Lý', 'Vũ Xá')):
        g = may.get(f'{URL}/tong-quan').json()['goi_y_bo']
        assert g == {'ten': '', 'mau': config.BAN_DO_BO_MAU[i]}, (i, g)
        r = may.post(f'{QL}/bo', json={**g, 'ten': ten})
        assert r.status_code == 200 and not r.json().get('loi'), r.text
    bo = config.doc_bo_ban_do()
    assert list(bo['bo']) == ['cam_ly', 'vu_xa'] and bo['chinh'] == 'cam_ly'
    assert bo['bo']['vu_xa']['mau'] == config.BAN_DO_BO_MAU[1] != bo['bo']['cam_ly']['mau']
    assert may.get(f'{URL}/tong-quan').json()['bo']['chinh'] == 'cam_ly'
    r = may.post(f'{QL}/bo', json={'ten': 'Bộ ba'})
    assert r.status_code == 200 and not r.json().get('loi')
    n = len(config.BAN_DO_BO_MAU)
    assert config.doc_bo_ban_do()['bo'][r.json()['ma']]['mau'] == config.BAN_DO_BO_MAU[2 % n]


# ================================================================================================ N2 — lỗi ghi nhật ký quy chủ
def _nem(loi):
    def nem(*a, **k):
        raise loi
    return nem


def test_quy_chu_may_loi_ghi_nhat_ky_bao_ro_khong_traceback(hai_bo, may, xep, monkeypatch):
    """Thay test_rs_ban_do.py::TestC1bCapNhatThua::test_t1_302_trang_ban_do_bat_loi_ghi_khac (T1-302 / T4-104): tự lưu ô chủ mà ghi
    nhật ký quy chủ lỗi khác PermissionError (FileNotFoundError của file tạm) → 422 khong_ghi_duoc, câu tiếng Việt "giá trị vẫn còn trong
    ô", không tên lớp lỗi / traceback, không xếp ghi nền. Control: PermissionError → 423 file_dang_mo "đang mở trong Excel"."""
    goc = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_2'}).json()['o']
    than = {'so_to': '81', 'ma': '81_2', 'gia_tri': {'chu': 'Chủ Giả'}, 'goc': goc}
    monkeypatch.setattr(QC, 'ghi_nhat_ky', _nem(FileNotFoundError(2, 'không thấy file tạm')))
    r = may.put(f'{URL}/quy-chu', json=than)
    d = r.json()
    assert r.status_code == 422 and d['ma'] == 'khong_ghi_duoc', r.text
    assert d['loi'].startswith('Không ghi được nhật ký quy chủ') and 'giá trị vẫn còn trong ô' in d['loi']
    assert 'FileNotFoundError' not in d['loi'] and 'Traceback' not in d['loi'] and 'Errno' not in d['loi'], d['loi']
    assert xep == [] and not hai_bo.BAN_DO_NHAT_KY.exists()
    monkeypatch.setattr(QC, 'ghi_nhat_ky', _nem(PermissionError(13, 'đang dùng')))
    r = may.put(f'{URL}/quy-chu', json=than)
    assert r.status_code == 423 and r.json()['ma'] == 'file_dang_mo' and 'đang mở trong Excel' in r.json()['loi']
    assert xep == [] and not hai_bo.BAN_DO_NHAT_KY.exists()


# ================================================================================================ chế độ kho: tờ 81 trên Drive giả
GT0 = {'Chủ sử dụng xác minh': '', 'Xác minh chủ': '', 'Tình trạng cấp GCN': '', 'Số điện thoại': '0900000000', 'Ghi chú': 'a'}
DA_XAC_MINH = {'Chủ sử dụng xác minh': 'NGUYEN VAN A', 'Xác minh chủ': 'Đã xác minh'}


def _kho_to_81(kg, may, monkeypatch, ban_ghi):
    """Tờ 81 (thửa 1, 2) của bộ chính sau_quy_hoach trên kho giả; thửa 81_1 đã có bản ghi CAP_NHAT_THUA = ban_ghi; tab An tải lại."""
    k, b = kg.k, kg.b
    k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/81.json',
                json.dumps({'to': 81, 'nguon': 'DC81.dgn', 'loi': '', 'thua': [_thua(1, 0), _thua(2, 20)]}).encode())
    k.ghi_bytes(f'{DB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
    BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, ban_ghi, {})
    monkeypatch.setattr(BD, 'ket_noi_kho', lambda: kg.mo())
    kho_ui.lam_moi()
    may.lay_nc()


def _tren_kho(kg):
    return BD.nap_cap_nhat_kho(kg.b, kg.k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['81_1']


DOC_SHEETS = {'sheets_lay', 'sheets_doc'}


class Dem:
    """Đếm lời gọi Drive / Sheets giả (mỗi phương thức công khai = một yêu cầu HTTP thật; chỉ lời gọi ngoài cùng) — chép từ
    test_rs_ban_do.py::Dem."""

    def __init__(self):
        self.nk, self._sau = [], threading.local()

    def moc(self):
        return len(self.nk)

    def tu(self, moc):
        ds = self.nk[moc:]
        sh = [t for l, t, _ in ds if l == 'sheets']
        return SimpleNamespace(drive=sum(l == 'drive' for l, _, _ in ds), sh_doc=sum(t in DOC_SHEETS for t in sh),
                               sh_ghi=sum(t not in DOC_SHEETS for t in sh), chi_tiet=Counter(f'{l}.{t}' for l, t, _ in ds))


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


# ================================================================================================ N3 — hạn mức Sheets khi tự lưu
def test_kho_tu_luu_moi_o_khong_doc_lai_ca_bang(kg, may, dem, monkeypatch):
    """Thay test_rs_ban_do.py::TestC5bTuLuuBanDo::test_t7_201_ban_do_tu_luu_moi_o_khong_doc_lai_ca_bang (T7-201, hạn mức Sheets 60
    đọc/phút/người): mỗi lần tự lưu một ô ở chế độ kho chỉ tốn phần upsert (≤ 2 đọc + 2 ghi Sheets) — bản vừa lưu phủ lên bảng đã nạp,
    không đọc lại cả bảng; không xung đột giả; ô giữ giá trị vừa gõ; Số điện thoại có sẵn còn nguyên."""
    _kho_to_81(kg, may, monkeypatch, GT0)
    the = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_1'}).json()
    assert the['o'] == {'chu': '', 'ghi_chu': 'a'}, the['o']
    bang = []
    for o, v in (('chu', 'NGUYEN VAN GIA'), ('ghi_chu', 'b'), ('ghi_chu', 'c')):
        m = dem.moc()
        r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_1', 'gia_tri': {o: v}, 'goc': the['o'], 'ban_ghi_goc': the['ban_ghi']})
        d = r.json()
        kq = dem.tu(m)
        bang.append((o, v, kq.sh_doc, kq.sh_ghi, dict(kq.chi_tiet)))
        assert r.status_code == 200 and d['xung_dot'] == [] and d['cau'] == 'Đã lưu thửa 81_1', (o, r.text)
        assert d['the']['o'][o] == v
        assert kq.sh_ghi == 2, f'ô {o}: {kq.sh_ghi} ghi Sheets: {kq.chi_tiet}'
        assert kq.sh_doc <= 2, f'ô {o}: {kq.sh_doc} đọc Sheets — đọc lại cả bảng cập nhật: {kq.chi_tiet}'
        the = d['the']
    r = _tren_kho(kg)
    assert (r['Số điện thoại'], r['Chủ sử dụng xác minh'], r['Ghi chú']) == ('0900000000', 'NGUYEN VAN GIA', 'c'), bang


# ================================================================================================ N4, N5 — hai máy cùng thửa trên kho
def test_kho_may_khac_luu_o_khac_cung_thua_ca_hai_con(kg, may, monkeypatch):
    """Thay test_rs_ban_do.py::TestC1Rv::test_rv_2_kho_may_khac_luu_o_khac_cung_thua_thi_o_minh_doi_van_luu (RV-2 chế độ kho): An mở thẻ
    81_1, máy Bình lưu "Ghi chú" của cùng thửa, An đổi ô chủ → trên kho có cả tên chủ của An lẫn ghi chú của Bình, "Xác minh chủ" giữ,
    không báo trùng. Như test cũ (xóa cache trang sau khi Bình lưu), thông tin bảng nhớ ở máy chủ coi như đã hết hạn (20 s)."""
    import api.routers.ban_do as R
    _kho_to_81(kg, may, monkeypatch, DA_XAC_MINH)
    the = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_1'}).json()
    assert the['o']['chu'] == 'NGUYEN VAN A'
    k2, b2 = kg.mo('MAY_B', BINH)
    t = k2.thong_tin(BD.cap_nhat_tren_kho(DB))
    cn = BD.nap_cap_nhat_kho(b2, t.id)['81_1']
    BD.luu_cap_nhat_kho(k2, b2, DB, '81_1', 81, 1, {**{c: cn[c] for c in BD.CAP_NHAT_SUA}, 'Ghi chú': 'Bình ghi'}, cn)
    kg.mc.files[t.id]['version'] += 1                    # Sheets giả không tăng phiên bản Drive khi sửa ô; Drive thật có
    monkeypatch.setattr(R, 'NHO_CN_KHO_GIAY', -1)        # quá 20 s: máy chủ hỏi lại thông tin bảng
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_1', 'gia_tri': {'chu': 'NGUYEN VAN B'}, 'goc': the['o'],
                                        'ban_ghi_goc': the['ban_ghi']})
    d = r.json()
    assert r.status_code == 200 and d['xung_dot'] == [] and d['cau'] == 'Đã lưu thửa 81_1', r.text
    x = _tren_kho(kg)
    assert (x['Chủ sử dụng xác minh'], x['Ghi chú'], x['Xác minh chủ']) == ('NGUYEN VAN B', 'Bình ghi', 'Đã xác minh'), x


def test_kho_xoa_chu_thua_da_xac_minh_bo_xac_minh(kg, may, monkeypatch):
    """Thay test_rs_ban_do.py::TestC1Rv::test_kho_xoa_chu_cua_thua_da_xac_minh_thi_bo_xac_minh: thẻ không có ô Xác minh chủ — thửa "Đã xác
    minh" mà xóa tên chủ thì vẫn lưu (không 422 "Đã xác minh nhưng trống chủ sử dụng"), "Xác minh chủ" về trống trên kho."""
    _kho_to_81(kg, may, monkeypatch, DA_XAC_MINH)
    the = may.get(f'{URL}/thua', params={'so_to': '81', 'ma': '81_1'}).json()
    r = may.put(f'{URL}/quy-chu', json={'so_to': '81', 'ma': '81_1', 'gia_tri': {'chu': ''}, 'goc': the['o'], 'ban_ghi_goc': the['ban_ghi']})
    d = r.json()
    assert r.status_code == 200 and not d.get('loi') and d['xung_dot'] == [], r.text
    x = _tren_kho(kg)
    assert (x['Chủ sử dụng xác minh'], x['Xác minh chủ']) == ('', ''), x


# ================================================================================================ N6 — nhật ký quy chủ không phải Excel
@pytest.mark.ngoai_goi
def test_nhat_ky_khong_phai_excel_bao_ro_tab_quan_ly_van_dung(hai_bo, may):
    """Thay phần "file hỏng" của test_rs_ban_do.py::TestC2cBanDoBaoCaoNgay::test_t2_205_ban_do_nhat_ky_quy_chu_hong_traceback (T2-205):
    nhat_ky_quy_chu.xlsx không phải Excel → tab Bản đồ báo câu nêu file (không BadZipFile / traceback), tab Quản lý bản đồ vẫn dùng."""
    hai_bo.BAN_DO_NHAT_KY.parent.mkdir(parents=True, exist_ok=True)
    hai_bo.BAN_DO_NHAT_KY.write_bytes(b'khong phai excel')
    r = may.get(f'{URL}/to', params={'so_to': '81'})
    assert r.status_code == 422, r.text
    loi = r.json()['loi']
    assert loi.startswith('Không đọc được nhật ký quy chủ') and 'nhat_ky_quy_chu.xlsx hỏng' in loi, loi
    assert 'Traceback' not in loi and 'zipfile' not in loi and 'BadZipFile:' not in loi, loi     # câu lõi (quy_chu.doc_nhat_ky), không traceback
    assert may.get(f'{QL}/bo/file', params={'ma': 'sau_quy_hoach'}).status_code == 200


# ================================================================================================ N7 — ⏹ Dừng lần đọc trên kho (T4-203)
def _chan_taskkill(monkeypatch, dv):
    """subprocess.run giả: ghi lại mọi taskkill (không chạy), trừ taskkill PID tiến trình con của chính bộ chạy (script giả của test, để
    runner.stop() dừng được); lệnh khác chạy thật."""
    goi, that = [], subprocess.run

    def gia(argv, *a, **kw):
        if argv and str(argv[0]).lower().startswith('taskkill'):
            argv = [str(x) for x in argv]
            p = dv.viec.runner._proc
            if p is not None and str(p.pid) in argv:
                return that(argv, *a, **kw)
            goi.append(argv)
            return subprocess.CompletedProcess(argv, 0, '', '')
        return that(argv, *a, **kw)
    monkeypatch.setattr(subprocess, 'run', gia)
    return goi


def _vung_tam_doc(pid_script):
    from kho import ke_hoach, vung_tam
    vt = vung_tam.tao(ke_hoach.BAN_DO, han_che_quyen=False)
    vt.ghi_trang_thai(pha='chay', pid_script=pid_script, tham_so=['--bo', 'sau_quy_hoach'])
    return vt


def _viec_doc_kho(dv, kich_ban):
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    return dv.viec.chay(LOAI_DOC, NHAN_DOC, kich_ban('doc.py', 'import time\ntime.sleep(20)\n'), [], dia_ban=DB,
                        du_lieu={'bo': 'sau_quy_hoach', 'file': None, 'to_du_kien': [], 'kho': True})


@pytest.fixture
def dung_kho(kg, dv, monkeypatch):
    from ban_do import doc_dgn
    tat = []
    monkeypatch.setattr(doc_dgn, 'tat_microstation_da_ghi', lambda d: tat.append(str(d)) or 0)
    return SimpleNamespace(goi=_chan_taskkill(monkeypatch, dv), tat=tat)


def test_dung_doc_kho_khong_taskkill_pid_cua_vung_tam_cu(kg, may, dv, kich_ban, dung_kho):
    """Thay test_rs_microstation.py::TestC5bMicrostation::test_t4_203_huy_doc_kho_khong_taskkill_pid_script_cua_vung_tam_cu (T4-203):
    vùng tạm ban_do của lần đọc TRƯỚC treo ở pha 'chay' với pid_script đã cấp lại cho tiến trình khác (ở đây: chính tiến trình test); lần
    đọc này chưa có vùng tạm → ⏹ Dừng không taskkill PID đó, dừng cả bộ chạy."""
    _vung_tam_doc(os.getpid())
    time.sleep(1.1)                                      # so x.job >= giờ bắt đầu của runner theo giây
    _viec_doc_kho(dv, kich_ban)
    try:
        r = may.post('/api/viec/dung')
        assert r.status_code == 200 and r.json()['da_dung'], r.text
        assert _cho_xong(dv), 'bộ chạy chưa dừng'
        assert not [g for g in dung_kho.goi if str(os.getpid()) in g], dung_kho.goi
        assert dung_kho.tat == []
    finally:
        dv.viec.runner.stop()


@pytest.mark.ngoai_goi
def test_dung_doc_kho_tat_script_cua_lan_doc_dang_chay(kg, may, dv, kich_ban, dung_kho):
    """Thay test_rs_microstation.py::TestC5bMicrostation::test_control_t4_203_huy_doc_kho_tat_script_cua_lan_doc_dang_chay (control):
    vùng tạm của chính lần đọc đang chạy (tạo sau lúc runner bắt đầu), pha 'chay' → ⏹ Dừng tắt riêng script đọc (taskkill pid_script) và
    MicroStation của vùng tạm đó; bộ chạy chạy tiếp để đẩy các tờ đã đọc."""
    _viec_doc_kho(dv, kich_ban)
    try:
        time.sleep(1.1)
        _vung_tam_doc(424243)
        r = may.post('/api/viec/dung')
        assert r.status_code == 200 and r.json()['da_dung'], r.text
        assert ['taskkill', '/PID', '424243', '/T', '/F'] in dung_kho.goi, dung_kho.goi
        assert len(dung_kho.tat) == 1 and dv.viec.runner.is_running()
    finally:
        dv.viec.runner.stop()


# ================================================================================================ N8 — câu MicroStation đang mở
def _cau_microstation_dang_mo(monkeypatch):
    """Câu thật của doc_dgn.MicroStationDangMo: COM giả bám vào ustation.exe đang chạy (không sinh tiến trình mới)."""
    from ban_do import doc_dgn
    goi = ModuleType('win32com')
    goi.client = ModuleType('win32com.client')
    goi.client.DispatchEx = lambda ten: object()
    monkeypatch.setitem(sys.modules, 'win32com', goi)
    monkeypatch.setitem(sys.modules, 'win32com.client', goi.client)
    monkeypatch.setattr(doc_dgn, 'co_the_doc', lambda: (True, ''))
    monkeypatch.setattr(doc_dgn, '_pid_ustation', lambda: {7004})
    with pytest.raises(doc_dgn.MicroStationDangMo) as e:
        with doc_dgn.PhienMicroStation(log=lambda *a: None):
            pass
    return str(e.value)


def _doc_xong_voi_loi(dv, kich_ban, may, dong_loi):
    from api.routers.ban_do import LOAI_DOC, NHAN_DOC
    ma = (f'print("GIAI ĐOẠN 1: đọc 1 file")\nprint("[1/1] [DC82.dgn] tờ 82")\nprint({dong_loi!r})\n'
          'print("XONG: 0 tờ, 1 lỗi")\nraise SystemExit(1)\n')
    dv.viec.chay(LOAI_DOC, NHAN_DOC, kich_ban('doc.py', ma), [], dia_ban='t/p',
                 du_lieu={'bo': 'sau_quy_hoach', 'file': None, 'to_du_kien': [], 'kho': False})
    assert _cho_xong(dv)
    d = may.get(f'{QL}/doc').json()
    assert d['tinh_trang'] == 'xong' and len(d['loi']) == 1, d
    return d['loi'][0]


@pytest.mark.ngoai_goi
def test_ket_qua_doc_hien_du_cau_microstation_dang_mo(hai_bo, may, dv, kich_ban, monkeypatch):
    """Thay test_rs_microstation.py::TestC5fMicrostation::test_t9_901b_trang_ban_do_hien_du_cau_microstation và
    test_control_t9_901b_luot_doc_loi_khac_khong_hien_cau_microstation (T9-901b): lượt đọc bị từ chối vì MicroStation đang mở → kết quả
    đọc có trọn câu (cách đóng, ⏹ Dừng, Task Manager), không kèm gợi ý chung "kiểm MicroStation V8i…"; control: lỗi MicroStation khác →
    gợi ý chung, không có câu MicroStation đang mở."""
    cau = _cau_microstation_dang_mo(monkeypatch)
    assert cau.startswith('MicroStation đang mở trên máy này') and 'bấm ⏹ Dừng ở trang Quản trị, mục Bộ bản đồ' in cau
    assert 'tắt ustation.exe trong Task Manager' in cau
    loi = _doc_xong_voi_loi(dv, kich_ban, may, f'  ✗ {cau}')
    assert loi['ly_do'] == cau and loi['goi_y'] == '' and loi['ten'].startswith('DC82.dgn'), loi
    loi = _doc_xong_voi_loi(dv, kich_ban, may, '  ✗ MicroStation không mở được DC82.dgn: lỗi giả')
    assert loi['goi_y'].startswith('kiểm MicroStation V8i trên máy này') and 'MicroStation đang mở' not in loi['ly_do'], loi


# ================================================================================================ N9 — Báo cáo ngày: một kiểu ngày
def test_bao_cao_ngay_lan_cap_nhat_kieu_ngay_dd_mm_yyyy(dia_ban_tam, may, monkeypatch):
    """Thay test_rs_cac_buoc.py::TestC4aBaoCaoGio::test_t6_201_bao_cao_ngay_mot_kieu_ngay_tren_trang (T6-201): "File báo cáo … sửa
    <giờ>" và "Lần cập nhật gần nhất: <lúc> — ngày <ngày>" cùng kiểu dd/mm/yyyy (HH:MM), không ISO."""
    import bao_cao_ngay as BCN
    from test_bao_cao_ngay import THUA, _phan_loai_gia, _so_gia, _thon_gia
    cfg = dia_ban_tam
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', THUA)
    _thon_gia(cfg, ['Bích Động', 'Tự'])
    may.post('/api/bao-cao-ngay/tao-file')
    _so_gia(cfg.THEO_DOI_PATH, [('1_1', 'HS1', 'Đã nộp')])
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    assert BCN.main(['--dia-ban', 't/p', '--khong-tinh-lai']) == 0
    d = may.get('/api/bao-cao-ngay/trang-thai').json()
    gio = r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}'
    assert re.fullmatch(gio, d['sua_luc']), d['sua_luc']
    tt = d['tom_tat']
    assert re.fullmatch(gio, tt['luc']) and not re.search(r'\d{4}-\d{2}-\d{2}', tt['luc']), tt['luc']
    assert tt['ngay'] == date.today().strftime('%d/%m/%Y')


# ================================================================================================ N10 — Quản trị kho: giờ máy
@pytest.mark.ngoai_goi                   # phần quản trị không có trong gói phát hành
def test_quan_tri_kho_gio_may_khong_utc(kg, may, monkeypatch):
    """Thay test_rs_cac_buoc.py::TestC4aBaoCaoGio::test_t6_105_quan_tri_gio_may_va_dung_co_xac_nhan (T6-105, phần giờ): "Dung lượng kho
    ghi lần cuối", "Tạo lúc" của file chờ chuyển sở hữu và "Hết hạn" của khóa theo giờ máy, không chữ UTC / 'Z'. (Phần ⏹ Dừng có xác nhận
    là ConfirmPopover dùng chung của giao diện mới; 423 khi đang chạy đã có ở test_api_quan_tri_kho.)"""
    import kho
    from core import quan_tri_kho as QT
    from kho import dung_luong, khoa
    monkeypatch.setattr(kho, 'mo_kho', lambda vai='nguoi', viec=None: kg.kk if vai == 'kho' else kg.k)
    for p in ('templates', 'chuan'):
        kg.kk.dam_bao_diem_vao(p)
    monkeypatch.setattr(QT, 'doc_lich', lambda ten, chay=None: None)
    kg.k.ghi_bytes(f'{DB}/x.json', b'{}')                                          # file của An chưa thuộc kho
    assert khoa.gianh_khoa(kg.kk, f'{DB}:cua_kho', cho=0)
    dung_luong.ghi_ban_ghi_kho(kg.kk, dung_luong.DungLuong(email='kho', gioi_han=100, da_dung=50, trong_drive=40, thung_rac=0))
    kho_ui.lam_moi()
    tt = kho_ui.quan_tri_tom_tat()
    t = may.get('/api/quan-tri-kho/tom-tat').json()
    gm = tien_trinh.gio_may
    assert tt['ban_ghi'] is not None and 'UTC' not in t['ghi_lan_cuoi'] and gm(tt['ban_ghi'].luc) in t['ghi_lan_cuoi'], t['ghi_lan_cuoi']
    assert tt['cho_chuyen'] and [f['tao_luc'] for f in t['cho_chuyen']['tung_file']] == [gm(f['tao_luc']) for f in tt['cho_chuyen']]
    assert tt['khoa'] and [k['het_han'] for k in t['khoa']] == [gm(k.het_han) for k, _ in tt['khoa']]
    for x in [t['ghi_lan_cuoi'], *[f['tao_luc'] for f in t['cho_chuyen']['tung_file']], *[k['het_han'] for k in t['khoa']]]:
        assert 'UTC' not in x and 'Z' not in x and 'T' not in x.split()[-1], x
