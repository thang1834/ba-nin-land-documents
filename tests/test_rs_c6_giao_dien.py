"""Rà soát C6 — giao diện: cache, đăng nhập Google, API Streamlit, kho dùng chung, cô lập AppTest, mã chết
(T5-103, T5-105 / T5-204, T6-301, T7-204, T7-205, T8-210, T9-104). Chép từ hunter T5 / T6 / T7 / T8b / T9.

Hai tab = hai AppTest cùng tiến trình; F5 = AppTest mới (phiên mới, session_state rỗng; st.cache_* và biến module còn nguyên).
Drive / Sheets giả (fixture kg của test_giao_dien_kho), không mạng; Popen đăng nhập giả, không mở trình duyệt.

Khác bản hunter:
- T9-104: hunter đếm bốn tên mã chết phải có nơi gọi (> 1 lần); bản sửa xóa chúng, nên test kiểm "tên nào còn định nghĩa thì phải có
  nơi dùng" — chặn tái phát, không đòi tên phải tồn tại.
- T7-204: hunter gọi là test_t7_203 (ID nhóm của nó); giữ tên hàm, ID đề bài là T7-204. T7-205 tương tự (hàm test_t7_204…)."""

import ast
import json
import os
import re
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
import streamlit

import config
from conftest import ROOT
from kho import xac_thuc
from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
from test_giao_dien_kho import DB, kg  # noqa: F401 — fixture kg (Drive + Sheets giả, chế độ kho)

sys.path.insert(0, str(ROOT / 'ui'))
from core import kho_ui  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest
VIEWS = ROOT / 'ui' / 'views'
ST = Path(streamlit.__file__).resolve().parent
THANH_BEN = f'''
import sys
sys.path.insert(0, r"{ROOT / 'ui'}")
from core import kho_ui


class _Runner:
    def is_running(self):
        return False


kho_ui.ve_thanh_ben(_Runner())
'''


# ---------------------------------------------------------------- T5-103: cache_data không max_entries
def _cac_muc(ten):
    from streamlit.runtime.caching.cache_data_api import _data_caches
    out = []
    for caches in _data_caches._function_caches.values():
        for c in caches.values():
            if c.display_name.endswith(ten):
                for ds in c.get_stats().values():
                    out.extend(ds)
    return out


def test_ra_soat_may_moi_lan_bang_doi_ngoai_them_mot_ban_cache_khong_gioi_han(dia_ban_tam):
    """T5-103. Chế độ máy, trang Rà soát OCR mở; bảng ra_soat.xlsx bị ghi ngoài trang N lần → _rows(path, mtime) giữ N+1 bản đầy đủ của
    bảng (không ttl, không max_entries), chỉ mất khi chính trang Lưu. MONG ĐỢI: tối đa 2 bản."""
    from ocr import review
    td = dia_ban_tam.thu_muc_dot('dot1')
    b = td['DOT']
    (b / 'ho_so' / 'HS1').mkdir(parents=True)
    (b / 'tong_ket.json').write_text('{}', encoding='utf-8')
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'AY': 'Loại 4', '_id': 'HS1#1', '_ma_ho_so': 'HS1', '_file_gcn': 'HS1-GCN.pdf', '_file_gt': '', '_rel': 'Chủ trên GCN',
              '_so_trang': '1 / 0', '_phan_loai': '', '_issues': [], '_fields_src': {}, 'C': 'AB 1', 'H': 'A'})
    review.write_review(b / 'ra_soat.xlsx', [dict(r, _id=f'HS1#{i}') for i in range(1, 201)], [], {'HS1': (200, 0)})
    at = AppTest.from_file(str(VIEWS / '3_ra_soat_ocr.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    p = b / 'ra_soat.xlsx'
    for i in range(1, 6):                                       # 5 lần bảng đổi ngoài trang (mtime mới), trang vẽ lại mỗi lần
        t = p.stat().st_mtime + 10 * i
        os.utime(p, (t, t))
        at.run()
        assert not at.exception, at.exception
    muc = _cac_muc('_rows')
    assert len(muc) <= 2, f'_rows giữ {len(muc)} bản của cùng một bảng ({sum(m.byte_length for m in muc)} byte)'


# ---------------------------------------------------------------- T5-105 / T5-204: F5 lúc đang chờ đăng nhập Google
class _PopenCho:
    """kho_dang_nhap.py đang chờ người dùng đăng nhập trong trình duyệt (run_local_server port=0, không timeout)."""
    returncode = None

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = 1

    def communicate(self):
        return ('', None)


@pytest.fixture
def dang_nhap_sach():
    """Tiến trình đăng nhập giữ ở mức tiến trình máy chủ (kho_ui) — mỗi test bắt đầu và kết thúc không có lượt đăng nhập nào."""
    getattr(kho_ui, '_dang_nhap', {}).clear()
    yield
    getattr(kho_ui, '_dang_nhap', {}).clear()


def test_f5_luc_cho_dang_nhap_mo_them_tien_trinh_dang_nhap_moi(monkeypatch, dang_nhap_sach):
    """T5-105. Bấm «Đăng nhập Google» rồi F5 (tưởng treo): phiên mới lại hiện nút, bấm → tiến trình thứ hai + tab Google thứ hai; tiến
    trình cũ mồ côi chờ mãi. MONG ĐỢI: sau F5 vẫn thấy «Đang chờ…» (Hủy được), không có tiến trình đăng nhập thứ hai."""
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
    tao = []
    monkeypatch.setattr(kho_ui, '_mo_dang_nhap', lambda: tao.append(_PopenCho()) or tao[-1])
    tab = AppTest.from_string(THANH_BEN, default_timeout=30)
    tab.run()
    tab.button(key='kho_dang_nhap_nut').click().run()
    assert not tab.exception, tab.exception
    assert any('Đang chờ bạn đăng nhập Google' in i.value for i in tab.info)
    f5 = AppTest.from_string(THANH_BEN, default_timeout=30)    # F5: phiên mới, session_state mất
    f5.run()
    assert not f5.exception, f5.exception
    if any(b.key == 'kho_dang_nhap_nut' for b in f5.button):
        f5.button(key='kho_dang_nhap_nut').click().run()
    song = [p for p in tao if p.poll() is None]
    assert len(song) <= 1, f'{len(song)} tiến trình kho_dang_nhap.py cùng chờ (tiến trình của phiên trước mồ côi, không ai Hủy được)'
    assert any('Đang chờ bạn đăng nhập Google' in i.value for i in f5.info), [i.value for i in f5.info]
    f5.button(key='kho_huy_dang_nhap').click().run()           # phiên mới Hủy được tiến trình do phiên cũ mở
    assert not f5.exception, f5.exception
    assert len(tao) == 1 and tao[0].poll() == 1


def _thanh_ben_kho():
    import streamlit as st
    from core import kho_ui
    from core.runner import get_runner
    with st.sidebar:
        kho_ui.ve_thanh_ben(get_runner())


def test_t5_204_f5_khi_dang_cho_dang_nhap_mat_dau_tien_trinh(dia_ban_tam, monkeypatch, dang_nhap_sach):
    """T5-204. Thanh bên kho: bấm Đăng nhập Google → Popen kho_dang_nhap.py chỉ giữ trong st.session_state. F5 = phiên mới: thanh bên lại
    'Máy này chưa đăng nhập Gmail của bạn.' + nút mở được; bấm lại → tiến trình đăng nhập thứ hai, tiến trình cũ mồ côi."""
    mo = []

    class PopenGia:
        returncode = None

        def poll(self):
            return None                                       # người dùng chưa xong trên trang Google

        def kill(self):
            pass
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(kho_ui, '_mo_dang_nhap', lambda: mo.append(PopenGia()) or mo[-1])
    at = AppTest.from_function(_thanh_ben_kho, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    at.button(key='kho_dang_nhap_nut').click().run()
    assert len(mo) == 1 and any('Đang chờ bạn đăng nhập Google' in i.value for i in at.sidebar.info)
    f5 = AppTest.from_function(_thanh_ben_kho, default_timeout=60)     # F5: phiên Streamlit mới, cùng tiến trình
    f5.run()
    assert not f5.exception, f5.exception
    co_nut = [b for b in f5.button if b.key == 'kho_dang_nhap_nut' and not b.disabled]
    if co_nut:
        co_nut[0].click().run()
    assert len(mo) == 1, f'F5 xong bấm lại mở tiến trình đăng nhập thứ {len(mo)} (tiến trình cũ vẫn chờ, không ai theo dõi)'


def test_control_huy_dang_nhap_cung_phien_giet_tien_trinh(monkeypatch, dang_nhap_sach):
    monkeypatch.setenv('KHO_BACKEND', 'drive')
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': False)
    tao = []
    monkeypatch.setattr(kho_ui, '_mo_dang_nhap', lambda: tao.append(_PopenCho()) or tao[-1])
    tab = AppTest.from_string(THANH_BEN, default_timeout=30)
    tab.run()
    tab.button(key='kho_dang_nhap_nut').click().run()
    tab.button(key='kho_huy_dang_nhap').click().run()
    assert not tab.exception, tab.exception
    assert len(tao) == 1 and tao[0].poll() == 1
    assert any(b.key == 'kho_dang_nhap_nut' for b in tab.button)              # hủy xong: bấm đăng nhập lại được


# ---------------------------------------------------------------- T6-301: use_container_width quá hạn gỡ
def _goi_st_co_kwarg(kwarg, bo_qua=('st_folium',)):
    """[file:dòng hàm] các lời gọi trong ui/ có keyword `kwarg` (trừ hàm của thư viện ngoài trong bo_qua)."""
    out = []
    for p in sorted((ROOT / 'ui').rglob('*.py')):
        for node in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and any(k.arg == kwarg for k in node.keywords):
                ten = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '?')
                if ten not in bo_qua:
                    out.append(f'{p.relative_to(ROOT).as_posix()}:{node.lineno} {ten}')
    return out


def test_t6_301_ui_con_dung_use_container_width_da_qua_han_go():
    """T6-301. Streamlit 1.66.1 đánh dấu use_container_width 'will be removed after 2025-12-31' (đã qua) cho data_editor/dataframe.
    Mã ui/ không được dùng tham số đã quá hạn gỡ (st_folium là tham số riêng của streamlit_folium — bỏ qua)."""
    for f in ('elements/widgets/data_editor.py', 'elements/arrow.py'):
        nd = (ST / f).read_text(encoding='utf-8')
        assert '"use_container_width",' in nd and '"2025-12-31"' in nd, f     # điều kiện: 1.66.1 coi là khấu hao, hạn đã qua
    cho = _goi_st_co_kwarg('use_container_width')
    assert not cho, f'ui/ còn dùng use_container_width (quá hạn 2025-12-31): {cho}'


# ---------------------------------------------------------------- T7-204 / T7-205: kho dùng chung cho mọi phiên
@pytest.fixture
def dong_ho(monkeypatch):
    """Đồng hồ giả cho kho_ui._nho_tam (chỉ dùng time.monotonic): tiến được để thử 'hết 60 s nhớ'."""
    import time as _time
    lech = [0.0]
    monkeypatch.setattr(kho_ui, 'time', SimpleNamespace(monotonic=lambda: _time.monotonic() + lech[0]))
    return lech


def test_t7_203_nho_tam_giu_moi_phien_ban_toi_lam_moi(kg, dong_ho):
    """T7-204. kho_ui._nho_tam không bỏ mục hết hạn và khóa ('tdp', id, phiên bản) / ('bo_ban_do', id, phiên bản) đổi theo phiên bản
    Drive → mỗi phiên bản mới của phan_loai.json để lại một mục 24 h trong _nho tới khi lam_moi(). MONG ĐỢI: ≤ 2 mục 'tdp'."""
    p = f'{DB}/dot/p1/phan_loai/phan_loai.json'
    kg.k.ghi_bytes(f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', b'x')
    kg.k.ghi_bytes(p, json.dumps({'tdp': 'Bích Động'}).encode())
    kho_ui.lam_moi()
    for _ in range(30):
        kg.mc.files[kg.k.thong_tin(p).id]['version'] += 1                    # người khác ghi lại phan_loai.json (Drive tăng version)
        dong_ho[0] += 61                                                      # hết 60 s nhớ danh sách phiên
        assert dict(kho_ui.ds_phien())['p1']['tdp'] == 'Bích Động'
    tdp = [kk for kk in kho_ui._nho if kk[0] == 'tdp']
    assert len(tdp) <= 2, f'{len(tdp)} mục ("tdp", id, phiên bản) còn trong _nho sau 30 phiên bản; tổng _nho = {len(kho_ui._nho)}'
    assert len(kho_ui._nho) <= 6, f'_nho giữ {len(kho_ui._nho)} mục (mục đã hết hạn không được dọn)'


def test_t7_204_kho_dung_chung_hai_luong_id_moi_indexerror(kg):
    """T7-205. kho_ui.ket_noi() trả MỘT (Kho, Bang) cho mọi phiên trình duyệt / luồng. Kho._id_moi kiểm-rồi-lấy (if not _id_san … pop())
    không khóa: hai luồng cùng tạo file mới khi lô ID dựng sẵn còn đúng 1 → luồng sau IndexError (ép xen kẽ bằng Barrier ở bước kiểm,
    tương đương GIL đổi luồng giữa hai câu lệnh)."""
    k = kg.k
    rao = threading.Barrier(2, timeout=10)

    class LoId(list):
        def __bool__(self):
            co = len(self) > 0
            try:
                rao.wait()
            except threading.BrokenBarrierError:
                pass
            return co
    k._id_san = LoId(k.dr.generate_ids(1))
    loi, ids = [], []

    def lam():
        try:
            ids.append(k._id_moi())
        except Exception as e:  # noqa: BLE001
            loi.append(repr(e))
    ts = [threading.Thread(target=lam) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(15)
    assert not loi, loi
    assert len(set(ids)) == 2


# ---------------------------------------------------------------- T8-210: cache Streamlit dùng chung cả tiến trình pytest
TRANG_BCN = str(VIEWS / '7_bao_cao_ngay.py')


def _da_thu_thap(cfg, thua):
    """Mở trang Báo cáo ngày (chế độ máy) với Bước 1 giả `thua` của TDP Bích Động → số 'Đã thu thập' trong bảng tính thử."""
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], 'Bích Động', thua)
    cfg.BAO_CAO_NGAY_PATH.parent.mkdir(parents=True, exist_ok=True)
    _mau_gia(cfg.BAO_CAO_NGAY_PATH, ['Bích Động'])
    at = AppTest.from_file(TRANG_BCN, default_timeout=60)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.dataframe, 'không thấy bảng số liệu tính thử'
    return int(at.dataframe[0].value['Đã thu thập'].iloc[0])


def test_a_bich_dong_bon_thua(dia_ban_tam):
    assert _da_thu_thap(dia_ban_tam, THUA) == 4


def test_b_bich_dong_hai_thua_khong_nhan_so_cua_test_truoc(dia_ban_tam):
    """T8-210. ĐÚNG mong đợi: 2 (dữ liệu của chính test này). Trước khi sửa: 4 — st.cache_data `_tinh` còn giữ kết quả của test_a
    (khóa trùng ('t/p', False, 0), tmp_path khác nhau không nằm trong khóa)."""
    assert _da_thu_thap(dia_ban_tam, THUA[:2]) == 2


# ---------------------------------------------------------------- T9-104: mã chết
NGHI = [('ui/core/images.py', 'crop_bytes'), ('ui/core/images.py', 'zoom_box'),
        ('ui/core/image_viewer.py', 'HEIGHTS'), ('ui/core/paths.py', 'list_dgn')]


def _so_lan(ten):
    pat = re.compile(r'\b' + re.escape(ten) + r'\b')
    return sum(len(pat.findall(p.read_text(encoding='utf-8', errors='replace')))
               for p in ROOT.rglob('*.py') if '.claude' not in p.relative_to(ROOT).parts and p.name != Path(__file__).name)


@pytest.mark.ma_nguon
def test_control_ham_dang_dung_co_nguoi_goi():
    """CONTROL: images.jpeg_size và paths.list_ban_do (cùng file) có nơi gọi — cách đếm không sai."""
    assert _so_lan('jpeg_size') > 1 and _so_lan('list_ban_do') > 1


@pytest.mark.ma_nguon
@pytest.mark.parametrize('file,ten', NGHI)
def test_t9_104_ten_khong_ai_goi(file, ten):
    """T9-104. Bốn tên chỉ xuất hiện ở dòng định nghĩa (không ai gọi, không test) — tên nào còn định nghĩa thì phải có nơi dùng."""
    if not re.search(r'^(def ' + re.escape(ten) + r'\b|' + re.escape(ten) + r'\s*=)', (ROOT / file).read_text(encoding='utf-8'), re.M):
        return
    n = _so_lan(ten)
    assert n > 1, f'{file}: {ten} chỉ xuất hiện {n} lần (chính dòng định nghĩa) — không ai gọi, không test'
