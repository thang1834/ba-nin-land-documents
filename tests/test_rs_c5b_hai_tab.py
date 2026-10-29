"""Rà soát C5b (T5-101, chép từ hunter T5 đợt B): hai tab Streamlit cùng máy dùng chung module config (địa bàn là biến của cả tiến
trình). Tab khác đổi địa bàn thì cú bấm của tab này (vẽ cho địa bàn cũ) không được chạy trên địa bàn mới — trang nạp lại theo địa bàn
mới, báo rõ thao tác vừa bấm đã bị bỏ.

Hai tab = hai AppTest cùng tiến trình (như hai tab trình duyệt dùng chung tiến trình Streamlit)."""

import json
import sys

import pytest
import streamlit as st

from conftest import ROOT
from test_rs_c5b_tai_len import _con_giu, mgr_chung  # noqa: F401 — fixture mgr_chung
from test_ui_pages import _thua, _to_json

sys.path.insert(0, str(ROOT / 'ui'))
from core import ban_do as BD  # noqa: E402

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest


@pytest.fixture(autouse=True)
def _cache_sach():
    st.cache_data.clear()
    st.cache_resource.clear()
    yield
    st.cache_data.clear()
    st.cache_resource.clear()


def _app():
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def _hai_dia_ban_co_hai_bo(cfg):
    """t/p và t/q mỗi địa bàn hai bộ (Trước / Sau quy hoạch — tên gợi ý mặc định nên mã bộ trùng nhau), mỗi bộ một .dgn + một tờ."""
    root, mau = cfg.DATA_ROOT, cfg.PROJECT_ROOT
    cfg.tao_dia_ban('t', 'q', root=root)
    for db in ('t/q', 't/p'):                                  # kết thúc ở t/p (địa bàn của fixture)
        cfg.dat_dia_ban(db, root=root, root_mau=mau, luu=True)
        BD.tao_bo('Trước quy hoạch')
        BD.tao_bo('Sau quy hoạch')
        for ma in ('truoc_quy_hoach', 'sau_quy_hoach'):
            tm = cfg.thu_muc_bo_ban_do(ma)
            tm['DGN'].mkdir(parents=True, exist_ok=True)
            (tm['DGN'] / 'DC81.dgn').write_bytes(b'dgn')
            tm['JSON'].mkdir(parents=True, exist_ok=True)
            (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0)])), encoding='utf-8')
    return {db: root / 'data' / db / 'dau_vao' / 'ban_do' / 'truoc_quy_hoach' / 'DC81.dgn' for db in ('t/p', 't/q')}


def test_tab_cu_bam_xoa_hai_bo_xoa_bo_cua_dia_ban_tab_kia_vua_chon(dia_ban_tam):
    """T5-101. Tab B mở Bản đồ địa bàn t/p, chọn bộ 'Trước quy hoạch', mở popover 'Xóa bộ Trước quy hoạch' (nội dung tính cho t/p).
    Tab A (cùng máy) đổi ô Địa bàn sang t/q. Tab B bấm 'Xóa hẳn bộ' → trước khi sửa: lượt chạy lại của tab B đọc config.DIA_BAN = t/q
    (biến toàn tiến trình), app.py lặng lẽ đổi ô Địa bàn của tab B theo, nút cùng key vẫn nhận cú bấm → BD.xoa_bo xóa bộ của t/q.
    MONG ĐỢI: bộ của t/q còn nguyên, tab B hiện địa bàn t/q kèm cảnh báo thao tác vừa bấm không được thực hiện."""
    cfg = dia_ban_tam
    dgn = _hai_dia_ban_co_hai_bo(cfg)
    tab_b = _app()
    tab_b.switch_page('views/5_ban_do.py').run()
    assert not tab_b.exception, tab_b.exception
    tab_b.radio(key='bo_dgn').set_value('truoc_quy_hoach').run()
    assert not tab_b.exception, tab_b.exception
    assert tab_b.button(key='btn_xoa_bo_truoc_quy_hoach').label == 'Bỏ bộ, dời .dgn sang _cu_'        # popover xóa vẽ cho t/p
    assert tab_b.selectbox(key='dia_ban_chon').value == 't/p'

    tab_a = _app()
    tab_a.selectbox(key='dia_ban_chon').select('t/q').run()
    assert not tab_a.exception, tab_a.exception
    assert cfg.DIA_BAN == 't/q'
    assert not [w.value for w in tab_a.warning if 'tab khác' in w.value]           # tab tự đổi thì không cảnh báo

    tab_b.button(key='btn_xoa_bo_truoc_quy_hoach').click().run()
    assert not tab_b.exception, tab_b.exception
    canh_bao = [w.value for w in tab_b.warning]
    print('t/p còn:', dgn['t/p'].exists(), '| t/q còn:', dgn['t/q'].exists(), '| ô Địa bàn tab B:',
          tab_b.selectbox(key='dia_ban_chon').value, '| cảnh báo:', canh_bao[:3])
    assert dgn['t/q'].exists(), ('Cú bấm "Xóa hẳn bộ" của tab đang hiển thị t/p đã xóa bộ "Trước quy hoạch" của t/q '
                                 '(địa bàn tab khác vừa chọn) — không cảnh báo')
    assert dgn['t/p'].exists()
    assert tab_b.selectbox(key='dia_ban_chon').value == 't/q'
    assert any('tab khác' in c and 'KHÔNG được thực hiện' in c for c in canh_bao), canh_bao
    tab_b.run()                                                 # lượt sau: cảnh báo chỉ hiện một lần
    assert not tab_b.exception, tab_b.exception
    assert not [w.value for w in tab_b.warning if 'tab khác' in w.value]


def test_control_chinh_tab_doi_dia_ban_khong_canh_bao(dia_ban_tam):
    """CONTROL: tab tự đổi ô Địa bàn thì chuyển ngay, không báo 'đổi ở tab khác' (hộp Thêm địa bàn: AppTest không giữ st.dialog
    mở qua lượt chạy lại nên không thử ở đây)."""
    cfg = dia_ban_tam
    _hai_dia_ban_co_hai_bo(cfg)
    tab = _app()
    tab.selectbox(key='dia_ban_chon').select('t/q').run()
    assert not tab.exception, tab.exception
    assert cfg.DIA_BAN == 't/q' and tab.selectbox(key='dia_ban_chon').value == 't/q'
    tab.run()
    assert not tab.exception, tab.exception
    assert not [w.value for w in tab.warning if 'tab khác' in w.value]


def _chan_runner(monkeypatch):
    """runner.start giả: ghi lại lời gọi, không chạy xuat_ban_do.py (không mở MicroStation)."""
    from core.runner import get_runner
    goi = []
    monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append((nhan, script, args, extra_env)))
    return goi


def _chon_dgn(at, ten, nd):
    next(f for f in at.get('file_uploader') if f.key == 'up_dgn').set_value((ten, nd, 'application/octet-stream')).run()
    assert not at.exception, at.exception


def test_rv1_tab_cu_chon_file_dgn_khong_ghi_de_dia_ban_tab_kia_vua_chon(dia_ban_tam, monkeypatch, mgr_chung):
    """RV-1 (rà soát bản sửa T5-101). Khung tải .dgn dùng on_change=_bat_dau_doc — Streamlit chạy callback TRƯỚC thân app.py nên
    _dia_ban_doi_o_tab_khac() chưa kịp chặn: callback đọc cfg.DIA_BAN (= địa bàn tab kia vừa chọn), ghi đè DC81.dgn của t/q và chạy
    đọc trên t/q, rồi app.py mới báo 'thao tác vừa bấm KHÔNG được thực hiện' (sai). MONG ĐỢI: .dgn của t/q không đổi, không chạy đọc,
    tab B báo chọn lại file; file bị bỏ không nằm lại bộ nhớ Streamlit (chọn lại thì chỉ bản mới được đọc)."""
    cfg = dia_ban_tam
    dgn = _hai_dia_ban_co_hai_bo(cfg)
    goi = _chan_runner(monkeypatch)
    tab_b = _app()
    tab_b.switch_page('views/5_ban_do.py').run()
    assert not tab_b.exception, tab_b.exception
    tab_b.radio(key='bo_dgn').set_value('truoc_quy_hoach').run()
    assert not tab_b.exception, tab_b.exception

    tab_a = _app()
    tab_a.selectbox(key='dia_ban_chon').select('t/q').run()
    assert not tab_a.exception, tab_a.exception
    assert cfg.DIA_BAN == 't/q'

    _chon_dgn(tab_b, 'DC81.dgn', b'dgn cua t/p')
    canh_bao, loi = [w.value for w in tab_b.warning], [e.value for e in tab_b.error]
    print('t/q:', dgn['t/q'].read_bytes(), '| t/p:', dgn['t/p'].read_bytes(), '| runner.start:', goi, '| lỗi:', loi[:3])
    assert dgn['t/q'].read_bytes() == b'dgn', 'file .dgn chọn ở tab đang hiển thị t/p đã ghi đè .dgn của t/q (địa bàn tab kia vừa chọn)'
    assert dgn['t/p'].read_bytes() == b'dgn'
    assert goi == [], f'lệnh đọc vẫn chạy trên địa bàn mới: {goi}'
    assert any('tab khác' in c and 'KHÔNG được thực hiện' in c for c in canh_bao), canh_bao
    assert any('tab khác' in e and 'chọn lại file' in e for e in loi), loi
    assert _con_giu(mgr_chung) == 0


def test_control_rv1_cung_tab_chon_file_dgn_ghi_va_doc_tren_dia_ban_dang_hien(dia_ban_tam, monkeypatch):
    """CONTROL: không tab nào đổi địa bàn → chọn file là ghi vào bộ đang chọn của địa bàn đang hiển thị và chạy đọc ngay."""
    cfg = dia_ban_tam
    dgn = _hai_dia_ban_co_hai_bo(cfg)
    goi = _chan_runner(monkeypatch)
    tab = _app()
    tab.switch_page('views/5_ban_do.py').run()
    tab.radio(key='bo_dgn').set_value('truoc_quy_hoach').run()
    assert not tab.exception, tab.exception
    _chon_dgn(tab, 'DC81.dgn', b'dgn moi')
    assert dgn['t/p'].read_bytes() == b'dgn moi' and dgn['t/q'].read_bytes() == b'dgn'
    assert len(goi) == 1 and goi[0][3] == {'GTDD_DIA_BAN': 't/p'} and '--bo' in goi[0][2] and 'truoc_quy_hoach' in goi[0][2], goi
    assert not [e.value for e in tab.error if 'tab khác' in e.value]
