"""Rà soát — trang Bản đồ (AppTest và JS chạy trong node), xóa .dgn, bảng cập nhật thửa CAP_NHAT_THUA, tự lưu chế độ kho, file hỏng ở Bản đồ / Báo cáo ngày.

Gộp ngày 02/11/2026 từ 8 file test_rs_c* theo chủ đề; mỗi lớp Test<Nguồn> là một file cũ, giữ nguyên
test, docstring và mốc ngày của file đó (docstring của lớp = docstring của file cũ). Nguồn theo thứ tự:
- test_rs_c4b_ban_do.py
- test_rs_c4b_ban_do_js.py
- test_rs_c1b_ban_do_xoa.py
- test_rs_c1b_cap_nhat_thua.py
- test_rs_c5b_tu_luu_ban_do.py
- test_rs_c2c_ban_do_bao_cao_ngay.py
- test_rs_c1_rv.py (phần B)
- test_rs_c4_rv.py (phần B)"""

import functools
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import config
import openpyxl
import pandas as pd
import pytest
import streamlit as st
from kho.bang_gia import SheetsGia
from kho.kho_gia import DriveGia

from conftest import ROOT
from test_bang_kho_loai_b import DB
from test_rs_giao_dien import _khoi
from test_rs_ra_soat_ocr import BINH
from test_ui_pages import _thua, _to_json
import test_bang_kho_loai_b
import test_giao_dien_kho

sys.path.insert(0, str(ROOT / 'ui'))

from core import ban_do as BD, huong_dan, kho_ui  # noqa: E402

try:
    from streamlit.testing.v1 import AppTest  # noqa: E402
except ImportError:      # thiếu streamlit.testing: chỉ bỏ qua các lớp cần AppTest (trước 02/11/2026 là importorskip cả file)
    AppTest = None
CAN_APPTEST = pytest.mark.skipif(AppTest is None, reason='cần streamlit.testing.v1')


# ======================================================================== từ test_rs_c4b_ban_do.py
PAGES = ROOT / 'ui' / 'views'
SRC = (PAGES / '5_ban_do.py').read_text(encoding='utf-8')
HD = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
GD = (ROOT / 'docs' / 'giao-dien.md').read_text(encoding='utf-8')
COT = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
       'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']


def _ghi_to(cfg, ma_bo, so, thua):
    tm = cfg.thu_muc_bo_ban_do(ma_bo)
    tm['JSON'].mkdir(parents=True, exist_ok=True)
    (tm['JSON'] / f'{so}.json').write_text(json.dumps(_to_json(so, thua)), encoding='utf-8')
    return tm


def _ghi_buoc1(cfg, sheet, dong):
    """dong: [(mã tờ-thửa, tên chủ, địa chỉ, tờ, thửa)] → PHAN_LOAI_DAT.xlsx giả của phiên dot1, một sheet."""
    import pandas as pd
    td = cfg.thu_muc_dot('dot1')
    td['PHAN_LOAI'].mkdir(parents=True, exist_ok=True)
    rows = [[''] * len(COT), COT] + [[i + 1, ma, dc, chu, to, so, chu, dc, 80.0, 'LUC', ''] for i, (ma, chu, dc, to, so) in enumerate(dong)]
    with pd.ExcelWriter(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE) as w:
        pd.DataFrame(rows).to_excel(w, sheet_name=sheet, index=False, header=False)


def _trang(**ss):
    at = AppTest.from_file(str(PAGES / '5_ban_do.py'), default_timeout=60)
    for k, v in ss.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, at.exception
    return at


def _bat_st_folium(monkeypatch):
    """Thay st_folium bằng spy: ghi lại tham số (height, key…) của từng lần vẽ bản đồ, không trả cú bấm nào."""
    import streamlit_folium
    goi = []
    monkeypatch.setattr(streamlit_folium, 'st_folium', lambda fig, **kw: goi.append((fig, kw)) or {})
    return goi


# ---------------------------------------------------------------- T10-109 (chốt người dùng): Đọc lại đúng 1 file đã chọn nhận ô Số tờ
def _bo_co_hai_file(cfg):
    tm = _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0)])
    tm['DGN'].mkdir(parents=True, exist_ok=True)
    for ten in ('DC81.dgn', 'DC85-4.dgn'):          # DC85-4.dgn: tờ thật không phải 85 (tên file không chứa đúng số tờ)
        (tm['DGN'] / ten).write_bytes(b'gia')
    return tm


def _chon_dong(at, *ten):
    bang = next(d.value for d in at.dataframe if 'File' in d.value.columns)
    at.session_state['bang_dgn_sau_quy_hoach'] = {'selection': {'rows': [list(bang['File']).index(t) for t in ten], 'columns': [], 'cells': []}}
    at.run()
    assert not at.exception, at.exception


# ---------------------------------------------------------------- T5-102: đổi địa bàn bỏ thửa đang mở
def _hai_dia_ban_co_hai_bo(cfg):
    """t/p và t/q mỗi địa bàn hai bộ Trước / Sau quy hoạch (mã bộ trùng nhau), mỗi bộ một tờ 81 có thửa 1; kết thúc ở t/p."""
    from core import ban_do as BD
    cfg.tao_dia_ban('t', 'q', root=cfg.DATA_ROOT)
    for db in ('t/q', 't/p'):
        cfg.dat_dia_ban(db, root=cfg.DATA_ROOT, root_mau=cfg.PROJECT_ROOT, luu=True)
        BD.tao_bo('Trước quy hoạch')
        BD.tao_bo('Sau quy hoạch')
        for ma in ('truoc_quy_hoach', 'sau_quy_hoach'):
            _ghi_to(cfg, ma, 81, [_thua(1, 0)])


# ---------------------------------------------------------------- T9-102: KML / Excel chỉ dựng khi bấm tải
def _hai_bo_co_buoc1(cfg):
    for ma, loai in (('sau_quy_hoach', 'ODT'), ('truoc_quy_hoach', 'CLN')):
        _ghi_to(cfg, ma, 81, [_thua(i, 10 * i, loai) for i in (1, 2, 3)])
    _ghi_buoc1(cfg, 'Đất ở - Có chủ', [(f'81_{i}', f'Giả {i}', '', 81, i) for i in (1, 2, 3)])


@CAN_APPTEST
class TestC4bBanDo:
    """Rà soát C4b — trang Bản đồ (ui/views/5_ban_do.py) bằng AppTest: ô Số tờ khi Đọc lại đúng một file (T10-109, chốt người dùng),
    ô có key theo giá trị trên đĩa (bộ chính, tên/màu bộ, Tờ của Cần quy chủ — T6-303; gợi ý Thêm bộ — T6-302), đổi địa bàn bỏ thửa đang
    mở (T5-102), một câu khi chưa có bộ (T6-110), kích thước khung bản đồ / ô Tờ / ô tìm thửa (T6-109, T6-205 — số đo ảnh 1366×768, còn
    cần kiểm mắt), tải KML / Excel dựng khi bấm (T9-102), chữ dữ liệu escape trong thẻ thửa (T6-304 / T9-101b).

    Dữ liệu bịa hoàn toàn (tên, địa chỉ giả)."""

    def test_t10_109_doc_lai_dung_mot_file_da_chon_dung_o_so_to(self, dia_ban_tam, monkeypatch):
        from core.runner import get_runner
        _bo_co_hai_file(dia_ban_tam)
        goi = []
        monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append(args))
        at = _trang()
        assert 'Đọc lại 1 file đã chọn' in at.text_input(key='so_to_nhap').help
        at.text_input(key='so_to_nhap').set_value('99')
        _chon_dong(at, 'DC85-4.dgn')
        assert at.button(key='btn_doc_chon').label == 'Đọc lại 1 file đã chọn thành tờ 99'      # nhãn ghi số tờ sẽ áp (RV-2 của C4)
        at.button(key='btn_doc_chon').click().run()
        assert not at.exception, at.exception
        assert goi[-1][goi[-1].index('--dgn') + 1].endswith('DC85-4.dgn') and goi[-1][-2:] == ['--to', '99'], goi[-1]

    def test_t10_109_hai_file_hay_doc_lai_tat_ca_khong_dung_o_so_to(self, dia_ban_tam, monkeypatch):
        """Ô Số tờ chỉ áp cho đúng một file: chọn hai dòng, hay Đọc lại tất cả, thì mỗi file vẫn theo số trong tên (không gán một số tờ cho
        nhiều file)."""
        from core.runner import get_runner
        _bo_co_hai_file(dia_ban_tam)
        goi = []
        monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append(args))
        at = _trang()
        at.text_input(key='so_to_nhap').set_value('99')
        _chon_dong(at, 'DC81.dgn', 'DC85-4.dgn')
        at.button(key='btn_doc_chon').click().run()
        assert not at.exception, at.exception
        at.button(key='btn_doc_tat_ca').click().run()
        assert not at.exception, at.exception
        assert len(goi) == 2 and all('--to' not in a for a in goi), goi

    def test_t10_109_tai_lieu_ten_nut_va_cach_sua_so_to(self):
        """HUONG_DAN mục 2b và Hỏi đáp (giống từng chữ ở ui/core/huong_dan.py) gọi đúng nhãn nút thật và cách sửa số tờ có tác dụng;
        docs/giao-dien.md gọi đúng tên khối; câu nhắc trên trang không nói nút "Đọc" trơn."""
        dong = next(ln for ln in HD.split('\n') if ln.startswith('| **Bản đồ** |'))
        tl = next(a for _, q, a in huong_dan.HOI_DAP if q == 'Trang Bản đồ đọc file .dgn thế nào?')
        for ten, s in (('HUONG_DAN 2b', dong), ('Hỏi đáp', tl)):
            sai = [c for c in ('nút **Đọc**', 'bấm **Đọc**', 'gõ vào ô **Số tờ** và **Đọc lại**', 'gõ ô **Số tờ** rồi **Đọc lại**') if c in s]
            assert not sai, (ten, sai)
            assert '**Đọc N file cần đọc**' in s and '**Số tờ (tùy chọn)**' in s and '**Đọc lại 1 file đã chọn**' in s, ten
        assert 'Bản đồ DGN của địa bàn' not in GD and '6.4 Khối File bản đồ (.dgn) của địa bàn' in GD
        assert 'rồi bấm "Đọc".' not in SRC

    # ---------------------------------------------------------------- T6-302 / T6-303: ô có key nhận giá trị trên đĩa khi đĩa đổi
    def test_t6_302_t6_303_tao_hai_bo_lien_tiep_mot_tab(self, dia_ban_tam):
        """Luồng chuẩn của địa bàn mới: Tạo bộ theo gợi ý hai lần. Lần hai gợi ý bộ kế tiếp (tên + màu), không báo 'Đã có bộ tên'; tao_bo tự
        đặt Sau quy hoạch làm bộ chính → radio 'Chọn bộ chính' chấm đúng bộ đó, không có nút 'Đặt làm bộ chính' để đổi ngược."""
        cfg = dia_ban_tam
        at = _trang()
        assert (at.text_input(key='bo_moi_ten').value, at.color_picker(key='bo_moi_mau').value) == ('Trước quy hoạch', cfg.BAN_DO_BO_MAU[0])
        at.button(key='btn_tao_bo').click().run()
        assert not at.exception, at.exception
        assert (at.text_input(key='bo_moi_ten').value, at.color_picker(key='bo_moi_mau').value) == ('Sau quy hoạch', cfg.BAN_DO_BO_MAU[1])
        at.button(key='btn_tao_bo').click().run()
        assert not at.exception, at.exception
        assert not at.error, [e.value for e in at.error]
        bo = cfg.doc_bo_ban_do()
        assert list(bo['bo']) == ['truoc_quy_hoach', 'sau_quy_hoach'] and bo['chinh'] == 'sau_quy_hoach'
        assert bo['bo']['sau_quy_hoach']['mau'] == cfg.BAN_DO_BO_MAU[1]                 # hai bộ khác màu viền
        assert at.radio(key='chon_bo_chinh').value == 'sau_quy_hoach'
        assert not any(b.key == 'btn_bo_chinh' for b in at.button)

    def test_t6_303_bo_chinh_va_ten_bo_doi_o_tab_khac(self, dia_ban_tam):
        """Tab / máy khác đổi bộ chính và tên bộ: lượt sau radio 'Chọn bộ chính' và ô 'Tên hiển thị của bộ' theo giá trị mới trên đĩa, nút
        'Đặt làm bộ chính' không hiện, 'Lưu tên/màu' khóa — không đổi ngược thay đổi của người kia."""
        cfg = dia_ban_tam
        from core import ban_do as BD
        _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0)])
        _ghi_to(cfg, 'truoc_quy_hoach', 81, [_thua(1, 0)])
        at = _trang()
        assert at.radio(key='chon_bo_chinh').value == 'sau_quy_hoach' and at.selectbox(key='bo_dgn').value == 'sau_quy_hoach'
        assert at.text_input(key='ten_bo_sau_quy_hoach').value == 'Sau quy hoạch' and at.button(key='btn_doi_bo_sau_quy_hoach').disabled
        BD.dat_bo_chinh('truoc_quy_hoach')                                     # tab khác
        BD.doi_bo('sau_quy_hoach', ten='Sau quy hoạch (bản 2)', mau='#43a047')
        at.run()
        assert not at.exception, at.exception
        assert at.radio(key='chon_bo_chinh').value == 'truoc_quy_hoach'
        assert not any(b.key == 'btn_bo_chinh' for b in at.button)
        assert at.text_input(key='ten_bo_sau_quy_hoach').value == 'Sau quy hoạch (bản 2)'
        assert at.color_picker(key='mau_bo_sau_quy_hoach').value == '#43a047'
        assert at.button(key='btn_doi_bo_sau_quy_hoach').disabled
        # sửa tay vẫn giữ tới khi lưu (ô chỉ được gán lại khi giá trị trên đĩa đổi)
        at.text_input(key='ten_bo_sau_quy_hoach').set_value('Sau QH').run()
        assert at.text_input(key='ten_bo_sau_quy_hoach').value == 'Sau QH' and not at.button(key='btn_doi_bo_sau_quy_hoach').disabled
        # sang bộ khác rồi quay lại (ô của bộ cũ không vẽ một lượt → Streamlit dọn khóa): ô vẫn hiện tên trên đĩa, không trống
        at.selectbox(key='bo_dgn').set_value('truoc_quy_hoach').run()
        at.selectbox(key='bo_dgn').set_value('sau_quy_hoach').run()
        assert not at.exception, at.exception
        assert at.text_input(key='ten_bo_sau_quy_hoach').value in ('Sau QH', 'Sau quy hoạch (bản 2)')

    def test_t6_303b_to_can_quy_chu_theo_to_ban_do(self, dia_ban_tam):
        cfg = dia_ban_tam
        _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0)])
        _ghi_to(cfg, 'sau_quy_hoach', 82, [_thua(1, 0)])
        _ghi_buoc1(cfg, 'NN - Chưa có chủ', [('81_1', None, '', 81, 1), ('82_1', None, '', 82, 1)])
        at = _trang()
        to = next(sb for sb in at.selectbox if sb.label == 'Tờ bản đồ')
        assert str(to.value) == '81' and at.selectbox(key='qc_to').value == '81'
        to.select('82').run()
        assert not at.exception, at.exception
        assert at.selectbox(key='qc_to').value == '82'
        at.selectbox(key='qc_to').select('81').run()                         # chọn tờ khác ở Cần quy chủ (chưa chọn thửa) vẫn giữ
        assert not at.exception, at.exception
        assert at.selectbox(key='qc_to').value == '81' and str(next(sb for sb in at.selectbox if sb.label == 'Tờ bản đồ').value) == '82'

    def test_t5_102_doi_dia_ban_khong_mo_thua_cung_ma_o_dia_ban_moi(self, dia_ban_tam, monkeypatch):
        cfg = dia_ban_tam
        _hai_dia_ban_co_hai_bo(cfg)
        ve = _bat_st_folium(monkeypatch)
        at = _trang(to_truoc='81', thua_truoc={'to': 81, 'ma_to_thua': '81_1'}, tim_thua={'to': '81', 'thua': '1'},
                    cn_xung_dot_81_1=[{'cot': 'Ghi chú', 'ly_do': 'người khác vừa sửa'}])
        assert any(m.value.startswith('#### Tờ 81 · thửa 1') for m in at.markdown)
        assert ve[-1][1]['key'].startswith('map_t/p_')
        cfg.dat_dia_ban('t/q', root=cfg.DATA_ROOT, root_mau=cfg.PROJECT_ROOT, luu=True)     # như app.py _chon_dia_ban
        st.cache_data.clear()
        at.run()
        assert not at.exception, at.exception
        assert not [m.value for m in at.markdown if m.value.startswith('#### Tờ')]
        assert not any('Không lưu "Ghi chú"' in w.value for w in at.warning)
        for k in ('thua_truoc', 'tim_thua', 'cn_xung_dot_81_1'):
            assert k not in at.session_state, k
        assert ve[-1][1]['key'].startswith('map_t/q_')                      # khung bản đồ mới: không trả lại cú bấm của địa bàn cũ
        at.run()                                                            # lượt kế ở cùng địa bàn: không bỏ gì thêm
        assert not at.exception, at.exception
        assert at.session_state['ban_do_cua'] == 't/q'

    # ---------------------------------------------------------------- T6-110: địa bàn chưa có bộ — một câu hướng dẫn
    def test_t6_110_chua_co_bo_mot_cau_huong_dan(self, dia_ban_tam):
        at = _trang()
        cau = [a.value for a in list(at.info) + list(at.warning) if 'Chưa có bộ bản đồ nào' in a.value]
        assert len(cau) == 1, cau

    # ---------------------------------------------------------------- T6-109 / T6-205: kích thước (số đo ảnh 1366×768 — còn cần kiểm mắt)
    def test_t6_109_khung_ban_do_vua_man_768_va_o_to_du_chu(self, dia_ban_tam, monkeypatch):
        """Ảnh 1366×768: iframe bản đồ bắt đầu ở y=202, cao 720 → đáy 922 (khuất thước tỉ lệ, nút ?). Khung mới ≤ 768 − 202 px.
        Ô 'Tờ bản đồ': ở 1366 một phần cột rộng 154 px, chữ ~6,6 px/ký tự ('47 (Sau quy hoạch, Trước quy hoạch)' = 230 px)."""
        for ma, so in (('sau_quy_hoach', 81), ('truoc_quy_hoach', 81), ('truoc_quy_hoach', 82)):
            _ghi_to(dia_ban_tam, ma, so, [_thua(1, 0)])
        ve = _bat_st_folium(monkeypatch)
        at = _trang()
        assert ve and ve[-1][1]['height'] <= 768 - 202, ve[-1][1]['height']
        to = next(sb for sb in at.selectbox if sb.label == 'Tờ bản đồ')
        assert to.options == ['81 (cả 2 bộ)', '82 (chỉ Trước quy hoạch)']
        cot = next(c for c in at.columns if any(sb.label == 'Tờ bản đồ' for sb in c.selectbox))
        rong = 154 * cot.weight * 6                                          # weight đã chuẩn hóa (tổng 1); 1 phần / 6 phần = 154 px
        assert max(len(o) for o in to.options) * 6.6 <= rong, (to.options, rong)

    @pytest.mark.ma_nguon
    def test_t6_205_o_tim_thua_du_rong_cho_placeholder(self):
        """Ô tìm trong iframe bản đồ: rộng cố định (CSS), chữ đệm trái 14 px + phải 38 px (kính lúp); font 13 px ~7 px/ký tự."""
        rong = int(re.search(r'\.bdk \.tim \{ position: relative; width: (\d+)px;', SRC).group(1))
        ph = re.search(r'id="bdk-tim" placeholder="([^"]+)"', SRC).group(1)
        assert '145_74' in ph                                                # giữ ví dụ cú pháp tờ_thửa
        assert len(ph) * 7 < rong - 52, (ph, rong)

    # ---------------------------------------------------------------- T6-304 / T9-101b: chữ dữ liệu vào st.markdown(unsafe_allow_html) được escape
    def test_t6_304_t9_101b_the_thua_escape_chu_du_lieu(self, dia_ban_tam):
        cfg = dia_ban_tam
        from core import ban_do as BD
        _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0, chu='<i>Chủ bản vẽ</i>')])
        _ghi_to(cfg, 'truoc_quy_hoach', 81, [_thua(1, 0, chu='<u>Chủ cũ</u>')])
        _ghi_buoc1(cfg, 'Đất ở - Có chủ', [('81_1', 'Lê <b>Văn</b> Giả & con', 'Thôn <chưa rõ> Giả', 81, 1)])
        BD.doi_bo('sau_quy_hoach', ten='Bộ <img src=x onerror=alert(1)>')
        BD.doi_bo('truoc_quy_hoach', ten='QH <b>cũ</b>')
        at = _trang(to_truoc='81', thua_truoc={'to': 81, 'ma_to_thua': '81_1'})
        md = [m.value for m in at.markdown if m.proto.allow_html]
        assert any('tt-dong' in v for v in md), 'không thấy thẻ thửa'
        tho = [s for s in ('<b>Văn</b>', '<chưa rõ>', '<img src=x', '<i>Chủ bản vẽ</i>', '<u>Chủ cũ</u>', 'QH <b>cũ</b>') if any(s in v for v in md)]
        assert not tho, tho
        assert any('Lê &lt;b&gt;Văn&lt;/b&gt; Giả &amp; con' in v for v in md) and any('Bộ &lt;img src=x onerror=alert(1)&gt;' in v for v in md)


# ======================================================================== từ test_rs_c4b_ban_do_js.py
NODE = shutil.which('node')

CHU_DOC = '<img src=x onerror=alert(1)>'        # chữ chủ ghi trên bản vẽ DGN
CHU_GO = 'Lê Văn Giả <chua ro>'                  # kiểu ghi chú trong ngoặc nhọn
TEN_CHINH = '<img src=x onerror=alert(2)>'      # tên bộ trong bo_ban_do.json (gõ ở 'Tên hiển thị của bộ' / bộ trên kho)
TEN_PHU = 'QH <b>cũ</b> & mới'

HARNESS = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const LS = JSON.parse(process.argv[3] || 'null');
const PHIM = JSON.parse(process.argv[4] || '[]');
const sinks = [];
function el(tag) {
  const o = {
    tagName: String(tag || 'div').toUpperCase(), style: {setProperty() {}, removeProperty() {}}, dataset: {}, value: '', checked: false,
    classList: {toggle() {}, add() {}, remove() {}, contains() { return false; }}, _h: '',
    querySelector() { return el(); }, querySelectorAll() { return []; }, appendChild() {}, addEventListener() {},
    removeEventListener() {}, focus() {}, blur() {}, click() {}, remove() {}, closest() { return null; },
    getAttribute() { return null; }, getBoundingClientRect() { return {left: 0, top: 0, width: 800, height: 600}; },
  };
  Object.defineProperty(o, 'innerHTML', {get() { return this._h; }, set(v) { this._h = v; sinks.push(['innerHTML', String(v)]); }});
  return o;
}
const ngheCha = [];
const cha = {document: {addEventListener(t, f, c) { if (t === 'keydown') ngheCha.push(f); }, removeEventListener() {},
                        body: el('body'), createElement(t) { return el(t); }}};
global.document = {getElementById() { return el(); }, querySelector() { return el(); }, querySelectorAll() { return []; },
                   createElement(t) { return el(t); }, addEventListener() {}, removeEventListener() {}};
global.window = global; window.parent = cha; window.frameElement = el('iframe');
global.getComputedStyle = function () { return {}; };
global.localStorage = {getItem(k) { return k === 'gtdd_ban_do' && LS ? JSON.stringify(LS) : null; }, setItem() {}};
function layer(f) {
  return {feature: f, bindTooltip(c) { sinks.push(['tooltip', String(c)]); return this; }, on() { return this; }, setStyle() {},
          addTo() { return this; }, getBounds() { return {getCenter() { return {}; }}; }, bringToFront() {}};
}
let veTo = 0;
const mapStub = {
  createPane() { return {style: {}}; }, removeLayer() {}, hasLayer() { return true; }, addControl(c) { c.onAdd(mapStub); },
  on() {}, fitBounds() { veTo++; }, setView() {}, getContainer() { return el(); }, getCenter() { return {lat: 0, lng: 0}; },
  getZoom() { return 17; }, latLngToContainerPoint() { return {x: 0}; }, invalidateSize() {}, dragging: {enable() {}, disable() {}},
};
global.L = {
  svg() { return {_container: null}; },
  layerGroup() { return {addTo() { return this; }, clearLayers() {}, eachLayer() {}}; },
  geoJSON(data, opts) {
    const ls = data.features.map(f => { const l = layer(f); opts.onEachFeature(f, l); return l; });
    return {addTo() { return this; }, eachLayer(cb) { ls.forEach(cb); }};
  },
  marker(ll, o) { return {addTo() { return this; }, getElement() { return null; }, getLatLng() { return ll; }}; },
  divIcon(o) { sinks.push(['divIcon', String(o.html)]); return o; },
  tileLayer() { return {addTo() { return this; }}; },
  Control: {extend(o) { return function () { Object.assign(this, o); }; }},
  DomUtil: {create(t) { return el(t); }},
  DomEvent: {disableClickPropagation() {}, disableScrollPropagation() {}, on() {}, stop() {}},
  control: {scale() { return {addTo() {}}; }},
};
global.__MAP__ = mapStub;
// src = JS của trang (macro BanDoTuongTac của dự án, dựng trong test từ dữ liệu giả)
eval(src);
const phim = PHIM.map(function (p) {
  const t = el(p.tag); t.type = p.type || ''; t.getAttribute = function (k) { return (p.attr || {})[k] || null; };
  const ev = {key: p.key, target: p.tag === 'body' ? cha.document.body : t, ctrlKey: false, altKey: false, metaKey: false,
              _chan: false, _huy: false, stopPropagation() { this._chan = true; }, preventDefault() { this._huy = true; }};
  const truoc = veTo;
  ngheCha.forEach(function (f) { f(ev); });
  return {chan: ev._chan, huy: ev._huy, ve_to: veTo > truoc};
});
process.stdout.write(JSON.stringify({sinks: sinks, phim: phim, nghe_cha: ngheCha.length}));
process.exit(0);
"""


class _The(HTMLParser):
    """Thẻ mở mà trình duyệt dựng khi gán chuỗi vào innerHTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.the = []

    def handle_starttag(self, tag, attrs):
        self.the.append((tag, dict(attrs)))


def _the(s):
    p = _The()
    p.feed(s)
    p.close()
    return p.the


def _chay(m, tmp_path, cai=None, phim=()):
    tt = next(c for c in m._children.values() if type(c).__name__ == 'BanDoTuongTac')
    js = re.sub(r'var map = map_\w+;', 'var map = __MAP__;', tt._template.module.script(tt), count=1)
    assert 'var map = __MAP__;' in js
    (tmp_path / 'ban_do.js').write_text(js, encoding='utf-8')
    (tmp_path / 'harness.js').write_text(HARNESS, encoding='utf-8')
    r = subprocess.run([NODE, str(tmp_path / 'harness.js'), str(tmp_path / 'ban_do.js'), json.dumps(cai), json.dumps(list(phim))],
                       capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(NODE is None, reason='cần node để chạy JS của trang')
@CAN_APPTEST
class TestC4bBanDoJs:
    """Rà soát C4b — JS của bản đồ (lớp BanDoTuongTac trong ui/views/5_ban_do.py) chạy thật trong node với Leaflet / DOM giả:

    - T9-101: chủ thửa, tên bộ, màu bộ đi vào bindTooltip / divIcon.html / innerHTML phải được escape (không dựng thẻ từ dữ liệu);
    - T9-105: bộ nghe phím ở trang cha (pha capture) không nuốt Space khi tiêu điểm ở ô đánh dấu / nút / tiêu đề khối của trang.

    Lấy đúng chuỗi JS mà streamlit-folium gửi xuống (macro script của phần tử, như streamlit_folium/__init__.py), thay biến bản đồ bằng bản
    đồ giả rồi chạy. Không có node thì bỏ qua. Dữ liệu bịa."""

    @pytest.fixture
    def ban_do(self, dia_ban_tam, monkeypatch):
        """Hai bộ (chính sau_quy_hoach, phụ truoc_quy_hoach), tờ 81 có hai thửa mang chủ chứa thẻ; tên bộ chứa thẻ.
        → (AppTest đã chạy, danh sách bản đồ folium đã vẽ)."""
        cfg = dia_ban_tam
        for ma in ('sau_quy_hoach', 'truoc_quy_hoach'):
            tm = cfg.thu_muc_bo_ban_do(ma)
            tm['JSON'].mkdir(parents=True)
            (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0, chu=CHU_DOC), _thua(2, 10, chu=CHU_GO)])), encoding='utf-8')
        cfg.ghi_bo_ban_do({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': TEN_CHINH, 'mau': '#1e88e5'},
                                                            'truoc_quy_hoach': {'ten': TEN_PHU, 'mau': '#e53935'}}})
        ve = []
        import streamlit_folium
        monkeypatch.setattr(streamlit_folium, 'st_folium', lambda fig, **kw: ve.append(fig) or {})
        at = AppTest.from_file(str(PAGES / '5_ban_do.py'), default_timeout=60)
        at.session_state['to_truoc'] = '81'
        at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_1'}
        at.run()
        assert not at.exception, at.exception
        assert ve, 'trang không vẽ bản đồ'
        return at, ve

    def test_t9_101_tooltip_nhan_bang_lop_khong_dung_the_tu_du_lieu(self, ban_do, tmp_path):
        _, ve = ban_do
        kq = _chay(ve[-1], tmp_path, cai={'ten': True, 'swipe': True})      # như đã bật H (tên chủ) và gạt so sánh — lưu ở localStorage
        sinks = kq['sinks']
        assert {'tooltip', 'divIcon', 'innerHTML'} <= {loai for loai, _ in sinks}
        the_du_lieu = [(loai, s[:120]) for loai, s in sinks if 'QH <b>cũ</b>' in s or any(tag in ('img', 'chua') for tag, _ in _the(s))]
        assert not the_du_lieu, the_du_lieu
        tip = [s for loai, s in sinks if loai == 'tooltip']
        assert any('Lê Văn Giả &lt;chua ro&gt;' in s for s in tip)                 # chữ trong ngoặc nhọn vẫn hiện, không bị nuốt
        assert any('QH &lt;b&gt;cũ&lt;/b&gt; &amp; mới' in s for loai, s in sinks if loai == 'innerHTML')

    def test_t9_101c_chu_xac_minh_go_tay_hien_dung_trong_tooltip(self, ban_do, tmp_path, monkeypatch, dia_ban_tam):
        at, _ = ban_do
        import streamlit_folium
        ve = []
        monkeypatch.setattr(streamlit_folium, 'st_folium', lambda fig, **kw: ve.append(fig) or {})
        _b1_chua_chu(dia_ban_tam, ['81_1'])            # chế độ máy ghi thẳng file phân loại: thửa phải có dòng Bước 1 (05/11/2026)
        at.run()
        next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh').set_value('Nguyễn Thị Giả <chua ro>').run()
        assert not at.exception, at.exception
        tip = [s for loai, s in _chay(ve[-1], tmp_path)['sinks'] if loai == 'tooltip' and 'Nguyễn Thị Giả' in s]
        assert tip and not any(tag == 'chua' for s in tip for tag, _ in _the(s)), tip
        assert 'Nguyễn Thị Giả &lt;chua ro&gt;' in tip[0]

    def test_t9_105_space_tren_o_danh_dau_nut_tieu_de_khoi_khong_bi_ban_do_nuot(self, ban_do, tmp_path):
        """Space là phím bật ô đánh dấu / bấm nút / mở tiêu đề khối của trang. Bộ nghe phím ở trang cha (pha capture) gọi preventDefault +
        stopPropagation khi nhận phím → trình duyệt không kích hoạt phần tử đang có tiêu điểm. Mong đợi: Space trên các phần tử đó đi tiếp;
        Space trên vùng trống (body) và ô chọn đang đóng (vừa chọn tờ) vẫn về trọn tờ; chữ cái F/H… trên nút vẫn là phím tắt bản đồ."""
        _, ve = ban_do
        phim = [{'key': ' ', 'tag': 'input', 'type': 'checkbox'}, {'key': ' ', 'tag': 'input', 'type': 'radio'},
                {'key': ' ', 'tag': 'button'}, {'key': ' ', 'tag': 'summary'}, {'key': ' ', 'tag': 'div', 'attr': {'role': 'tab'}},
                {'key': ' ', 'tag': 'body'}, {'key': ' ', 'tag': 'input', 'type': 'text', 'attr': {'role': 'combobox', 'aria-expanded': 'false'}},
                {'key': 'h', 'tag': 'button'}, {'key': ' ', 'tag': 'input', 'type': 'text'}]
        kq = _chay(ve[-1], tmp_path, phim=phim)
        assert kq['nghe_cha'] == 1
        ten = ['checkbox', 'radio', 'button', 'summary', 'role=tab', 'body', 'ô chọn đóng', 'H trên nút', 'ô nhập chữ']
        r = dict(zip(ten, kq['phim']))
        bi_nuot = [t for t in ten[:5] if r[t]['chan'] or r[t]['huy'] or r[t]['ve_to']]
        assert not bi_nuot, {t: r[t] for t in bi_nuot}
        assert r['body']['ve_to'] and r['body']['huy'] and r['ô chọn đóng']['ve_to']           # Space ở chỗ khác: vẫn về trọn tờ
        assert r['H trên nút']['huy'] and r['H trên nút']['chan']                              # chữ cái vẫn là phím tắt
        assert not (r['ô nhập chữ']['huy'] or r['ô nhập chữ']['ve_to'])                         # đang gõ: không đụng


# ======================================================================== từ test_rs_c1b_ban_do_xoa.py
def _tra_loi(cau):
    return next(a for _, q, a in huong_dan.HOI_DAP if q == cau)


def _bo_co_dgn(cfg, ma='sau_quy_hoach'):
    tm = cfg.thu_muc_bo_ban_do(ma)
    tm['DGN'].mkdir(parents=True)
    tm['JSON'].mkdir(parents=True)
    (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
    (tm['JSON'] / '81.json').write_text(json.dumps({'to': 81, 'nguon': 'DC81.dgn', 'xuat_luc': '2099-01-01T00:00:00', 'thua': []}),
                                        encoding='utf-8')
    return tm


@CAN_APPTEST
class TestC1bBanDoXoa:
    """Rà soát C1b — T10-104: tài liệu nói "Không xóa. File trong dau_vao/ không bị sửa", còn trang Bản đồ (chế độ máy) xóa vĩnh viễn file .dgn
    trong dau_vao/ban_do/<bộ>/ (nút Xóa hẳn / Xóa hẳn bộ). Chốt 29/10/2026: hai nút đổi thành dời .dgn sang dau_vao/ban_do/_cu_<giờ>/,
    tài liệu "không xóa" giữ nguyên. Chép từ test_rs_t10_huong_dan_ui.py (giữ ID), đổi phần mã theo phương án đã chốt; control là
    tests/test_ui_pages.py::test_map_page_with_two_sets. Dữ liệu giả."""

    def test_t10_104_khong_xoa_trai_xoa_dgn_ban_do(self, dia_ban_tam):
        """T10-104: nút 'Xóa N file đã chọn' → 'Xóa hẳn' gọi BD.xoa_dgn → unlink file .dgn người dùng đặt trong dau_vao/, trái câu Hỏi đáp
        'Không xóa. File trong dau_vao/ không bị sửa'. ĐÚNG (chốt): file .dgn dời sang dau_vao/ban_do/_cu_<giờ>/<bộ>/, tờ đã đọc (JSON)
        bỏ khỏi bộ; câu Hỏi đáp giữ nguyên."""
        cfg = dia_ban_tam
        tm = _bo_co_dgn(cfg)
        assert BD.xoa_dgn('DC81.dgn', ma_bo='sau_quy_hoach') == ['81']
        assert not (tm['DGN'] / 'DC81.dgn').exists() and not (tm['JSON'] / '81.json').exists()
        cu = sorted(cfg.INPUT_BAN_DO.glob('_cu_*/sau_quy_hoach/DC81.dgn'))
        assert len(cu) == 1 and cu[0].read_bytes() == b'gia', 'file .dgn bị xóa vĩnh viễn, không có bản ở dau_vao/ban_do/_cu_<giờ>/'
        tl = _tra_loi('Chương trình có xóa hay ghi đè dữ liệu không?')
        assert tl.startswith('Không xóa. File trong `dau_vao/` không bị sửa (trừ *Tự xếp hồ sơ* và ghép ảnh'), tl[:90]

    def test_t10_104_xoa_bo_doi_dgn_sang_cu(self, dia_ban_tam):
        """T10-104: 'Xóa hẳn bộ' gọi BD.xoa_bo → rmtree cả thư mục .dgn của bộ. ĐÚNG (chốt): thư mục .dgn của bộ dời nguyên sang
        dau_vao/ban_do/_cu_<giờ>/<bộ>/, tờ đã đọc bỏ, bộ biến mất khỏi danh sách."""
        cfg = dia_ban_tam
        BD.tao_bo('Sau quy hoạch')
        ma, _ = BD.tao_bo('Thử nghiệm')
        tm = cfg.thu_muc_bo_ban_do(ma)
        (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
        cfg_moi = BD.xoa_bo(ma)
        assert ma not in cfg_moi['bo'] and not tm['DGN'].exists() and not tm['JSON'].exists()
        cu = sorted(cfg.INPUT_BAN_DO.glob(f'_cu_*/{ma}/DC81.dgn'))
        assert len(cu) == 1 and cu[0].read_bytes() == b'gia', 'thư mục .dgn của bộ bị xóa vĩnh viễn'
        assert ma not in cfg.doc_bo_ban_do()['bo']                       # thư mục _cu_ không thành bộ mới khi quét

    def test_t10_104_nut_tren_trang_khong_con_xoa_han(self, dia_ban_tam):
        """T10-104: nhãn nút và hộp xác nhận nói đúng việc dời sang _cu_ (không còn 'Xóa hẳn' / 'Không hoàn tác được')."""
        from test_ui_pages import _thua, _to_json
        tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
        tm['DGN'].mkdir(parents=True)
        tm['JSON'].mkdir(parents=True)
        (tm['DGN'] / 'DC81.dgn').write_bytes(b'gia')
        (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0)])), encoding='utf-8')
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        nhan = [b.label for b in at.button if (b.key or '').startswith('btn_xoa')]
        assert nhan and not any('Xóa hẳn' in n for n in nhan), nhan
        chu = ' '.join(m.value for m in [*at.markdown, *at.caption])     # câu bỏ bộ là caption trong hộp ⚙ (04/11/2026)
        assert 'Không hoàn tác được' not in chu and '_cu_' in chu


# ======================================================================== từ test_rs_c1b_cap_nhat_thua.py
def _chay_song_song(ham, n=2):
    """ham(i) trên n luồng (như n tab Streamlit — mỗi phiên một luồng trong cùng tiến trình). → [('ok', kq) | ('loi', exc)]."""
    kq = [None] * n

    def _w(i):
        try:
            kq[i] = ('ok', ham(i))
        except BaseException as e:  # noqa: BLE001
            kq[i] = ('loi', e)
    ts = [threading.Thread(target=_w, args=(i,)) for i in range(n)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=90)
    assert all(not t.is_alive() for t in ts), 'luồng treo'
    return kq


class _CongDoiTen:
    """Ép lịch tại os.replace(.tmp → <ten_dich>): A chạy tới chỗ đổi tên (đã lưu .tmp) → B bắt đầu, chạy tới chỗ đổi tên (đè .tmp
    của A) → A đổi tên xong → B đổi tên. Khác bản của hunter: B không bắt buộc phải tới chỗ đổi tên trong lúc A chờ — sau khi sửa
    luu_cap_nhat giữ khóa nên B đứng chờ khóa; cổng của A mở sau 2 s và B chạy trọn sau A."""

    def __init__(self, monkeypatch, ten_dich):
        self.ten, self.cong, self.toi, self.goc = ten_dich, {}, {}, os.replace
        monkeypatch.setattr(os, 'replace', self._replace)

    def _replace(self, src, dst):
        if Path(dst).name == self.ten:
            ten = threading.current_thread().name
            self.toi[ten].set()
            assert self.cong[ten].wait(timeout=20), 'cổng không mở'
        return self.goc(src, dst)

    def chay(self, viec_a, viec_b):
        loi = {}

        def boc(ten, f):
            def _():
                try:
                    f()
                except BaseException as e:      # noqa: BLE001
                    loi[ten] = e
                    self.toi[ten].set()
            return _

        self.toi = {'A': threading.Event(), 'B': threading.Event()}
        self.cong = {'A': threading.Event(), 'B': threading.Event()}
        ta = threading.Thread(target=boc('A', viec_a), name='A', daemon=True)
        ta.start()
        assert self.toi['A'].wait(timeout=20), 'A không tới chỗ đổi tên'
        tb = threading.Thread(target=boc('B', viec_b), name='B', daemon=True)
        tb.start()
        self.toi['B'].wait(timeout=2)
        self.cong['A'].set()
        ta.join(timeout=20)
        self.cong['B'].set()
        tb.join(timeout=20)
        assert not ta.is_alive() and not tb.is_alive(), 'luồng treo'
        return {k: f'{type(v).__name__}: {v}' for k, v in loi.items()}


class TestC1bCapNhatThua:
    """Rà soát C1b — bảng cập nhật thửa từ bản đồ CAP_NHAT_THUA.xlsx (chế độ máy): luu_cap_nhat đọc-sửa-ghi cả file không khóa, tên .tmp
    cố định (T1-301, T4-104, T1-302); bộ bản đồ tên "Sao lưu" / "Raw" nhận chính thư mục hệ thống ban_do/sao_luu/ (T1-310). Chép từ bộ
    test tái lập của đợt rà soát (test_rs_t1_cap_nhat_thua.py, test_rs_t4a_tmp_chung.py), giữ ID trong tên hàm; chỗ khác bản của hunter
    ghi ở docstring; test control xanh trước và sau khi sửa. Dữ liệu toàn bịa."""

    kg = staticmethod(test_bang_kho_loai_b.kg)

    # ---------------------------------------------------------------- T1-301 / T4-104 / T1-302: luu_cap_nhat chế độ máy
    def test_hai_tab_luu_hai_thua_khac_nhau_cung_luc_mat_mot_ban_ghi(self, tmp_path, monkeypatch):
        """T1-301: luu_cap_nhat nạp CẢ file → tat_ca[khoa] = rec → ghi lại CẢ file, không khóa. Hai tab tự lưu hai thửa khác nhau trong
        cùng khoảnh khắc: cả hai thấy toast 'Đã lưu thửa …' nhưng file cuối chỉ còn một thửa. ĐÚNG: file cuối có 81_1, 81_2 và 81_3.
        Khác bản của hunter: rào "cả hai đã nạp" có hạn 2 s và được bỏ qua khi vỡ — sau khi sửa, khóa không cho hai lần nạp chồng nhau."""
        p = tmp_path / 'CAP_NHAT_THUA.xlsx'
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'có sẵn'}, backup_dir=tmp_path / 'sl')
        rao, khoa_ghi = threading.Barrier(2, timeout=2), threading.Lock()
        goc_nap, goc_ghi, goc_copy = BD.nap_cap_nhat, BD._ghi_cap_nhat, BD.shutil.copy2

        def nap_roi_cho(path):
            d = goc_nap(path)
            try:
                rao.wait()                                    # cả hai tab đã nạp trạng thái cũ (cùng bấm lưu)
            except threading.BrokenBarrierError:
                pass
            return d

        def sao_luu_giu_khoa(src, dst):                       # sao lưu + ghi của mỗi tab chạy trọn, không chen nhau — chỉ còn lỗi đọc-sửa-ghi
            khoa_ghi.acquire()
            try:
                return goc_copy(src, dst)
            except BaseException:
                khoa_ghi.release()
                raise

        def ghi_tra_khoa(path, tat_ca):
            try:
                goc_ghi(path, tat_ca)
            finally:
                khoa_ghi.release()
        monkeypatch.setattr(BD, 'nap_cap_nhat', nap_roi_cho)
        monkeypatch.setattr(BD.shutil, 'copy2', sao_luu_giu_khoa)
        monkeypatch.setattr(BD, '_ghi_cap_nhat', ghi_tra_khoa)
        thua = ['81_2', '81_3']
        kq = _chay_song_song(lambda i: BD.luu_cap_nhat(p, thua[i], 81, 2 + i, {'Chủ sử dụng xác minh': f'Chủ Giả {i}', 'Xác minh chủ': 'Đã xác minh'},
                                                       backup_dir=tmp_path / 'sl'))
        assert all(k[0] == 'ok' for k in kq), kq              # cả hai tab đều 'Đã lưu thửa …'
        con = goc_nap(p)
        assert set(con) == {'81_1', '81_2', '81_3'}, f'mất bản ghi: file chỉ còn {sorted(con)}'

    def test_hai_tab_cung_ten_tmp_mot_tab_FileNotFoundError(self, tmp_path, monkeypatch):
        """T1-302: _ghi_cap_nhat ghi ra tên tạm CỐ ĐỊNH CAP_NHAT_THUA.tmp.xlsx rồi os.replace. Hai tab cùng ghi: .tmp của tab sau đè .tmp
        của tab trước; os.replace của tab replace sau ném FileNotFoundError (trang chỉ bắt PermissionError/KhoLoi). ĐÚNG: hai luồng cùng ghi
        không ném lỗi, file có cả hai thửa, không để file tạm."""
        p = tmp_path / 'CAP_NHAT_THUA.xlsx'
        rao, khoa, khoa_replace = threading.Barrier(2, timeout=30), threading.Lock(), threading.Lock()
        goc_save, goc_replace = openpyxl.Workbook.save, os.replace

        def save_roi_cho(self, filename):
            with khoa:
                goc_save(self, filename)
            if Path(str(filename)).name == 'CAP_NHAT_THUA.tmp.xlsx':
                rao.wait()                                    # cả hai đã ghi xong CÙNG MỘT .tmp, giờ mới os.replace

        def replace_tuan_tu(src, dst):
            with khoa_replace:                                # hai os.replace chạy lần lượt
                goc_replace(src, dst)
        monkeypatch.setattr(openpyxl.Workbook, 'save', save_roi_cho)
        monkeypatch.setattr(os, 'replace', replace_tuan_tu)
        kq = _chay_song_song(lambda i: BD.luu_cap_nhat(p, f'81_{i + 1}', 81, i + 1, {'Ghi chú': f'ghi chú {i}'}, backup_dir=tmp_path / 'sl'))
        loi = [k[1] for k in kq if k[0] == 'loi']
        assert not loi, f'một tab vỡ: {[repr(e) for e in loi]}'
        assert set(BD.nap_cap_nhat(p)) == {'81_1', '81_2'}
        assert sorted(x.name for x in tmp_path.iterdir() if x.is_file()) == [p.name]

    def test_T4_104_ban_do_cap_nhat_thua_hai_tab_mat_thua_va_FileNotFoundError(self, tmp_path, monkeypatch):
        """T4-104: luu_cap_nhat nạp CẢ file CAP_NHAT_THUA.xlsx → thêm thửa → ghi lại cả file qua CAP_NHAT_THUA.tmp.xlsx cố định; trang Bản đồ
        tự lưu khi đổi ô, hai tab sửa hai thửa gần cùng lúc: thửa của tab trước biến mất, tab sau FileNotFoundError.
        MONG ĐỢI: cả hai thửa đều được lưu, không traceback."""
        p = tmp_path / 'ban_do' / config.BAN_DO_CAP_NHAT_FILE
        bk = tmp_path / 'ban_do' / 'sao_luu'
        cong = _CongDoiTen(monkeypatch, p.name)
        loi = cong.chay(lambda: BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'tab A'}, backup_dir=bk),
                        lambda: BD.luu_cap_nhat(p, '81_5', 81, 5, {'Ghi chú': 'tab B'}, backup_dir=bk))
        co = {k: v['Ghi chú'] for k, v in BD.nap_cap_nhat(p).items()}
        assert not loi and co == {'81_1': 'tab A', '81_5': 'tab B'}, f'CAP_NHAT_THUA sau hai lượt: {co}; tab bị traceback: {loi}'

    def test_control_kho_upsert_theo_dong_hai_may_khong_mat_cung_thua_bao_xung_dot(self, kg):
        """CONTROL T1-301 (xanh): chế độ kho luu_cap_nhat_kho ghi theo DÒNG bằng bang.upsert_theo_khoa với ky_vong = bản ghi lúc nạp: hai
        máy cùng phiên lưu hai thửa khác nhau từ cùng một bản nạp cũ → cả hai còn; lưu CÙNG thửa với bản nạp cũ → ô người kia vừa ghi
        không bị đè, báo xung_dot."""
        (k1, b1), (k2, b2) = kg.mo(viec='ban_do'), kg.mo(viec='ban_do')
        _, kq1 = BD.luu_cap_nhat_kho(k1, b1, DB, '81_1', 81, 1, {'Chủ sử dụng xác minh': 'Chủ Giả A', 'Xác minh chủ': 'Đã xác minh'}, {})
        _, kq2 = BD.luu_cap_nhat_kho(k2, b2, DB, '81_2', 81, 2, {'Ghi chú': 'ghi chú B'}, {})
        assert not kq1.xung_dot and not kq2.xung_dot
        t = k1.thong_tin(BD.cap_nhat_tren_kho(DB))
        con = BD.nap_cap_nhat_kho(b1, t.id)
        assert set(con) == {'81_1', '81_2'} and con['81_1']['Chủ sử dụng xác minh'] == 'Chủ Giả A' and con['81_2']['Ghi chú'] == 'ghi chú B'
        _, kq3 = BD.luu_cap_nhat_kho(k2, b2, DB, '81_1', 81, 1, {'Chủ sử dụng xác minh': 'Chủ Giả B', 'Số điện thoại': '0900000000'}, {})
        assert 'Chủ sử dụng xác minh' in {x['cot'] for x in kq3.xung_dot}
        con = BD.nap_cap_nhat_kho(b1, t.id)
        assert con['81_1']['Chủ sử dụng xác minh'] == 'Chủ Giả A' and con['81_1']['Số điện thoại'] == '0900000000'

    def test_t1_302_trang_ban_do_bat_loi_ghi_khac(self, dia_ban_tam, monkeypatch):
        """T1-302 / T4-104: trang Bản đồ chỉ bắt PermissionError / KhoLoi → FileNotFoundError (hay lỗi ghi khác) khi tự lưu thửa là
        traceback. ĐÚNG: báo lỗi trên thẻ, giá trị vẫn còn trong ô."""
        import json
        import pandas as pd
        from streamlit.testing.v1 import AppTest
        from test_ui_pages import _thua, _to_json
        tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
        tm['JSON'].mkdir(parents=True)
        (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])), encoding='utf-8')
        td = dia_ban_tam.thu_muc_dot('dot1')
        td['PHAN_LOAI'].mkdir(parents=True)
        cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
               'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
        with pd.ExcelWriter(td['PHAN_LOAI'] / dia_ban_tam.PHAN_LOAI_FILE) as w:
            pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', '']]).to_excel(
                w, sheet_name='NN - Chưa có chủ', index=False, header=False)

        def nem(*a, **k):
            raise FileNotFoundError(2, 'không thấy file tạm')
        import quy_chu
        monkeypatch.setattr(quy_chu, 'ghi_nhat_ky', nem)        # chế độ máy: tự lưu = ghi nhật ký quy chủ (05/11/2026)
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
        at.session_state['to_truoc'] = '81'
        at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_2'}
        at.run()
        assert not at.exception, at.exception
        next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh').set_value('Chủ Giả').run()
        assert not at.exception, at.exception
        assert any('Không ghi được nhật ký quy chủ' in e.value for e in at.error), [e.value for e in at.error]
        assert next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh').value == 'Chủ Giả'

    # ---------------------------------------------------------------- T1-310: bộ bản đồ tên trùng thư mục hệ thống
    def test_bo_ban_do_ten_sao_luu_nhan_chinh_thu_muc_sao_luu_cap_nhat(self, dia_ban_tam):
        """T1-310: ma_bo_tu_ten('Sao Lưu') = 'sao_luu' và thu_muc_bo_ban_do ghép thẳng mã vào ban_do/<mã> → thư mục TỜ của bộ trùng
        config.BAN_DO_BACKUP (ban_do/sao_luu/); tương tự 'Raw' trùng raw/. ĐÚNG: mã bộ không bao giờ là thư mục hệ thống (tên vẫn tạo
        được, mã nhận hậu tố)."""
        cfg = dia_ban_tam
        for ten in ('Sao Lưu', 'Raw'):
            try:
                ma, _ = BD.tao_bo(ten)
            except ValueError:
                continue
            assert BD._tm(ma)['JSON'] != cfg.BAN_DO_BACKUP and BD._tm(ma)['JSON'] != cfg.BAN_DO_DIR / 'raw', \
                f'bộ "{ten}" → mã {ma!r}, thư mục tờ {BD._tm(ma)["JSON"]} là thư mục hệ thống'
        assert BD.ma_bo_tu_ten('Sao lưu') == 'sao_luu_2' and BD.ma_bo_tu_ten('RAW') == 'raw_2'

    def test_xoa_bo_ten_sao_luu_xoa_het_sao_luu_cap_nhat_thua(self, dia_ban_tam):
        """T1-310 (hệ quả): xoa_bo rmtree thư mục tờ của bộ = ban_do/sao_luu/ → mọi bản sao lưu CAP_NHAT_THUA bị xóa bằng nút xóa bộ.
        ĐÚNG mong đợi: sao lưu còn nguyên sau khi xóa bộ.
        Khác bản của hunter: không skip khi đã sửa — bộ 'Sao Lưu' tạo được với mã khác thư mục sao lưu, xóa bộ đó không đụng sao lưu."""
        cfg = dia_ban_tam
        p = cfg.BAN_DO_CAP_NHAT
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'lần 1'})                  # chưa có file → chưa sao lưu
        BD.luu_cap_nhat(p, '81_1', 81, 1, {'Ghi chú': 'lần 2'})                  # sao lưu vào ban_do/sao_luu/
        sao_luu = sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx'))
        assert sao_luu
        ma, _ = BD.tao_bo('Sao Lưu')
        BD.xoa_bo(ma)
        assert sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx')) == sao_luu, 'xóa bộ "Sao Lưu" xóa luôn thư mục sao lưu CAP_NHAT_THUA'

    def test_t1_310_bo_cu_trung_thu_muc_he_thong_khong_xoa(self, dia_ban_tam):
        """T1-310 (bổ sung): bộ ghi trong bo_ban_do.json từ trước khi chặn tên (mã 'sao_luu') → xoa_bo từ chối, sao lưu còn nguyên."""
        cfg = dia_ban_tam
        BD.luu_cap_nhat(cfg.BAN_DO_CAP_NHAT, '81_1', 81, 1, {'Ghi chú': 'lần 1'})
        BD.luu_cap_nhat(cfg.BAN_DO_CAP_NHAT, '81_1', 81, 1, {'Ghi chú': 'lần 2'})
        sao_luu = sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx'))
        cfg.ghi_bo_ban_do({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau quy hoạch', 'mau': '#000000'},
                                                             'sao_luu': {'ten': 'Sao lưu', 'mau': '#111111'}}})
        with pytest.raises(ValueError, match='thư mục hệ thống'):
            BD.xoa_bo('sao_luu')
        assert sorted(cfg.BAN_DO_BACKUP.glob('*.xlsx')) == sao_luu and sao_luu


# ======================================================================== từ test_rs_c5b_tu_luu_ban_do.py
DOC_SHEETS = {'sheets_lay', 'sheets_doc'}


class Dem:
    def __init__(self):
        self.nk, self._sau = [], threading.local()

    def moc(self):
        return len(self.nk)

    def tu(self, moc):
        ds = self.nk[moc:]
        drive = [t for l, t, _ in ds if l == 'drive']
        sh = [t for l, t, _ in ds if l == 'sheets']
        return SimpleNamespace(drive=len(drive), sh_doc=sum(t in DOC_SHEETS for t in sh), sh_ghi=sum(t not in DOC_SHEETS for t in sh),
                               chi_tiet=Counter(f'{l}.{t}' for l, t, _ in ds))


GT0 = {'Chủ sử dụng xác minh': '', 'Xác minh chủ': '', 'Tình trạng cấp GCN': '', 'Số điện thoại': '0900000000', 'Ghi chú': 'a'}


# Thẻ thửa chỉ còn ô Chủ sử dụng xác minh + Ghi chú (04/11/2026); Số điện thoại có sẵn trong GT0 phải còn nguyên sau các lần lưu
DOI = [('Chủ sử dụng xác minh', 'NGUYEN VAN GIA'), ('Ghi chú', 'b'), ('Ghi chú', 'c')]


def _o(at, nhan):
    return next(o for o in [*at.text_input, *at.text_area] if o.label == nhan)


class _Resp429:
    status_code = 429
    headers = {}
    text = '{"error": {"code": 429, "message": "Quota exceeded for quota metric \'Read requests\'", "status": "RESOURCE_EXHAUSTED"}}'

    def json(self):
        return json.loads(self.text)


@CAN_APPTEST
class TestC5bTuLuuBanDo:
    """Rà soát C5b (T7-201, chép từ hunter T7b): trang Bản đồ chế độ kho tự lưu mỗi lần đổi MỘT ô (người dùng chốt 24/10/2026, giữ nguyên).
    Đếm lời gọi Drive / Sheets ở lớp DriveGia / SheetsGia (mỗi phương thức công khai = một yêu cầu HTTP của DriveRest / SheetsRest thật,
    chỉ tính lời gọi ngoài cùng). Hạn mức Sheets: 60 đọc/phút/người, 300/phút cả dự án (một OAuth client chung)."""

    kg = staticmethod(test_giao_dien_kho.kg)

    @pytest.fixture
    def dem(self, monkeypatch):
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

    # ---------------------------------------------------------------- trang thật (AppTest): tự lưu không đọc lại cả bảng
    @pytest.fixture
    def trang(self, kg, monkeypatch):
        """Trang Bản đồ chế độ kho, tờ 81 (2 thửa) của bộ chính trên kho, thửa 81_1 đã có một dòng trong bảng cập nhật; thẻ thửa mở."""
        k, b = kg.k, kg.b
        k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/81.json', json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])).encode())
        k.ghi_bytes(f'{DB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
        BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, GT0, {})
        monkeypatch.setattr(BD, 'ket_noi_kho', lambda: kg.mo())
        kho_ui.lam_moi()
        st.cache_resource.clear()
        st.cache_data.clear()
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
        at.session_state['to_truoc'] = '81'
        at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_1'}
        at.run()
        assert not at.exception, at.exception
        yield at
        st.cache_resource.clear()
        st.cache_data.clear()

    def test_t7_201_ban_do_tu_luu_moi_o_khong_doc_lai_ca_bang(self, kg, dem, trang):
        """T7-201 (phần trong phạm vi trang). Mỗi lần rời một ô: luu_cap_nhat_kho (upsert) rồi st.rerun. Trước khi sửa trang clear
        _tep_cap_nhat + _nap_cap_nhat_kho nên lượt vẽ lại đọc lại cả bảng (thêm 1 đọc Sheets + 1 files_get mỗi ô: 3 đọc + 2 ghi).
        MONG ĐỢI: bản ghi vừa lưu đè lên bảng đã nạp (tới khi phiên bản bảng trên kho đổi) → mỗi ô ≤ 2 đọc + 2 ghi (chỉ phần upsert),
        ô giữ giá trị vừa gõ, lần lưu sau không báo xung đột giả, không tự lưu lặp."""
        at = trang
        bang = []
        for c, v in DOI:
            m = dem.moc()
            _o(at, c).input(v).run()
            assert not at.exception, at.exception
            r = dem.tu(m)
            bang.append((c, v, r.sh_doc, r.sh_ghi, r.drive, dict(r.chi_tiet)))
            assert not [w.value for w in at.warning if 'Không lưu' in w.value], [w.value for w in at.warning]
            assert _o(at, c).value == v
        print('\nô | giá trị | Sheets đọc | Sheets ghi | Drive | chi tiết')
        for x in bang:
            print(' | '.join(str(y) for y in x))
        for c, v, doc, ghi, _, ct in bang:
            assert ghi == 2, f'ô {c}: {ghi} ghi (tự lưu lặp?) {ct}'
            assert doc <= 2, f'ô {c}: {doc} đọc Sheets mỗi lần đổi ô — lượt vẽ lại đọc lại cả bảng cập nhật: {ct}'
        tren_kho = BD.nap_cap_nhat_kho(kg.b, kg.k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['81_1']
        assert (tren_kho['Số điện thoại'], tren_kho['Chủ sử dụng xác minh'], tren_kho['Ghi chú']) == ('0900000000', 'NGUYEN VAN GIA', 'c')

    def test_control_t7_201_nguoi_khac_luu_xen_giua_van_bao_xung_dot(self, kg, trang):
        """CONTROL: người khác sửa đúng ô này trên kho giữa hai lần lưu → lần lưu sau vẫn không đè (kỳ vọng = bản đã nạp / vừa lưu), báo
        'Không lưu …', thẻ nạp lại giá trị trên kho. Sheets giả không tăng version Drive khi sửa ô; Drive thật có — test tăng tay để
        khóa ô (theo phiên bản) đổi như trên máy thật."""
        at = trang
        _o(at, 'Ghi chú').input('An ghi').run()
        assert not at.exception, at.exception
        k2, b2 = kg.mo(may='MAY_B', email='binh@gmail.com')
        t = k2.thong_tin(BD.cap_nhat_tren_kho(DB))
        goc = BD.nap_cap_nhat_kho(b2, t.id)['81_1']
        BD.luu_cap_nhat_kho(k2, b2, DB, '81_1', 81, 1, {**{c: goc[c] for c in BD.CAP_NHAT_SUA}, 'Ghi chú': 'Bình ghi'}, goc)
        kg.mc.files[t.id]['version'] += 1
        _o(at, 'Ghi chú').input('An ghi lại').run()
        assert not at.exception, at.exception
        assert any('Không lưu "Ghi chú"' in w.value for w in at.warning), [w.value for w in at.warning]
        tren_kho = BD.nap_cap_nhat_kho(kg.b, kg.k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['81_1']
        assert tren_kho['Ghi chú'] == 'Bình ghi'

    # ---------------------------------------------------------------- lớp bảng (ngoài phạm vi C5b): ≤ 1 đọc + 1 ghi mỗi lần lưu
    def test_t7_do_ban_do_tu_luu(self, kg, dem):
        """Đo (không khẳng định): BD.luu_cap_nhat_kho mỗi lần đổi một ô — thửa mới, rồi đổi lần lượt 4 ô của thửa đó. Sau bản sửa trang
        không còn lượt đọc lại cả bảng, nên chỉ còn chi phí của một lần upsert."""
        k, b = kg.k, kg.b
        bang, goc = [], {}
        gt = {**GT0, 'Ghi chú': ''}
        for i, (c, v) in enumerate([('Ghi chú', 'a'), *DOI]):
            gt = {**gt, c: v}
            m = dem.moc()
            goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, goc)
            r = dem.tu(m)
            bang.append((f'ban_do_luu_o_{i}_{c}', r.drive, r.sh_doc, r.sh_ghi, dict(r.chi_tiet)))
        print('\nlượt | Drive | Sheets đọc | Sheets ghi | chi tiết')
        for x in bang:
            print(' | '.join(str(y) for y in x))

    def test_t7_201b_ban_do_tu_luu_moi_o_giu_2_doc_2_ghi_co_kiem_lai(self, kg, dem, monkeypatch):
        """T7-201 (người dùng chốt 29/10/2026 "giữ an toàn 2+2, không gộp"): mỗi lần đổi một ô = luu_cap_nhat_kho (upsert) đúng 2 đọc + 2
        ghi Sheets — đọc bảng, ghi ô (values.batchUpdate), đọc lại cột khóa (_kiem_lai: dòng bị dời vì người khác chèn / xóa / sắp xếp thì
        ghi lại đúng dòng, trả giá trị cũ cho ô ghi nhầm), ghi _NHAT_KY (values.append). Phương án gộp ghi ô + _NHAT_KY một batchUpdate và
        bỏ _kiem_lai (bản xfail trước: ≤ 1 đọc + 1 ghi mỗi ô) KHÔNG được chọn — test giữ đúng chi phí hiện tại, đổi là phải hỏi lại."""
        from kho import bang as B
        k, b = kg.k, kg.b
        kiem, goc_kiem = [], B.Bang._kiem_lai
        monkeypatch.setattr(B.Bang, '_kiem_lai', lambda self, *a, **kw: kiem.append(1) or goc_kiem(self, *a, **kw))
        gt = dict(GT0)
        goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, {})                # thửa đã có dòng trong bảng cập nhật
        for c, v in DOI:
            gt = {**gt, c: v}
            m, n = dem.moc(), len(kiem)
            goc, _ = BD.luu_cap_nhat_kho(k, b, DB, '1_1', 1, 1, gt, goc)           # tự lưu khi rời ô (trang giữ bản vừa lưu)
            r = dem.tu(m)
            assert (r.sh_doc, r.sh_ghi) == (2, 2), f'ô {c}: {r.sh_doc} đọc + {r.sh_ghi} ghi Sheets: {dict(r.chi_tiet)}'
            assert (r.chi_tiet['sheets.sheets_doc'], r.chi_tiet['sheets.sheets_ghi_nhieu'], r.chi_tiet['sheets.sheets_noi_dong']) == (2, 1, 1), \
                dict(r.chi_tiet)
            assert len(kiem) - n == 1, f'ô {c}: không đọc lại cột khóa sau khi ghi (_kiem_lai)'
        tren_kho = BD.nap_cap_nhat_kho(b, k.thong_tin(BD.cap_nhat_tren_kho(DB)).id)['1_1']
        assert (tren_kho['Số điện thoại'], tren_kho['Chủ sử dụng xác minh'], tren_kho['Ghi chú']) == ('0900000000', 'NGUYEN VAN GIA', 'c')

    def test_t7_201c_het_lan_thu_vi_429_bao_vuot_han_muc(self):
        """T7-201: Google trả 429 hết 8 lần thử → câu nêu Google Sheets (theo URL) quá hạn mức 429, chờ khoảng một phút rồi sửa lại ô —
        trước đây 'Drive không phản hồi sau 8 lần thử (…)' cả khi là Sheets."""
        from kho.drive_rest import DriveRest
        from kho.loi import KhoMatKetNoi

        class Phien:
            def request(self, *a, **kw):
                return _Resp429()
        with pytest.raises(KhoMatKetNoi) as e:
            DriveRest(Phien(), ngu=lambda s: None)._goi('GET', 'https://sheets.googleapis.com/v4/spreadsheets/x/values:batchGet')
        cau = str(e.value)
        assert 'hạn mức' in cau, cau
        assert cau.startswith('Google Sheets quá hạn mức (429') and 'chờ khoảng một phút rồi sửa lại ô' in cau and 'không phản hồi' not in cau, cau

    def test_control_t7_201c_het_lan_thu_vi_5xx_van_la_khong_phan_hoi(self):
        """CONTROL: hết lần thử vì 503 (máy chủ quá tải, không phải hạn mức) → vẫn 'Drive không phản hồi sau 8 lần thử'; 429 của Drive
        (URL googleapis.com/drive) nêu Google Drive."""
        from kho.drive_rest import DriveRest
        from kho.loi import KhoMatKetNoi

        class Resp503(_Resp429):
            status_code = 503
            text = '{"error": {"code": 503, "message": "Backend Error", "status": "UNAVAILABLE"}}'

        class Phien:
            def __init__(self, resp):
                self.resp = resp

            def request(self, *a, **kw):
                return self.resp
        with pytest.raises(KhoMatKetNoi, match='^Drive không phản hồi sau 8 lần thử'):
            DriveRest(Phien(Resp503()), ngu=lambda s: None)._goi('GET', 'https://sheets.googleapis.com/v4/spreadsheets/x/values:batchGet')
        with pytest.raises(KhoMatKetNoi, match=r'^Google Drive quá hạn mức \(429'):
            DriveRest(Phien(_Resp429()), ngu=lambda s: None)._goi('GET', 'https://www.googleapis.com/drive/v3/files')


# ======================================================================== từ test_rs_c2c_ban_do_bao_cao_ngay.py
def _mo(page, **session):
    at = AppTest.from_file(str(PAGES / page), default_timeout=60)
    for k, v in session.items():
        at.session_state[k] = v
    at.run()
    return at


def _loi(at):
    return ' | '.join(f'{getattr(e, "type", "")}: {e.value}' for e in at.exception)


def _nhat_ky_xlsx(cfg, ten_sheet):
    """nhat_ky_quy_chu.xlsx đúng cột nhưng tên sheet ten_sheet (sửa tay trong Excel)."""
    import quy_chu
    wb = openpyxl.Workbook()
    wb.active.title = ten_sheet
    wb.active.append(quy_chu.COT)
    cfg.BAN_DO_NHAT_KY.parent.mkdir(parents=True, exist_ok=True)
    wb.save(cfg.BAN_DO_NHAT_KY)


def _b1_chua_chu(cfg, ma, ma_dot='dot1'):
    """Kết quả Bước 1 giả: các thửa ma (tờ 81) ở sheet 'NN - Chưa có chủ' của phiên ma_dot."""
    td = cfg.thu_muc_dot(ma_dot)
    td['PHAN_LOAI'].mkdir(parents=True, exist_ok=True)
    cot = ['STT', 'Mã tờ-thửa', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ', 'Diện tích', 'Mã loại đất', 'Ghi chú']
    with pd.ExcelWriter(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot] + [[i, m, None, 81, int(m.split('_')[1]), None, 80.0, 'LUC', None] for i, m in enumerate(ma, 1)]
                     ).to_excel(w, sheet_name='NN - Chưa có chủ', index=False, header=False)


def _to_81(cfg):
    tm = cfg.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0)])), encoding='utf-8')
    return tm


def _bao_cao_gia(cfg, tdp='Bích Động'):
    """Trang Báo cáo ngày chế độ máy có dữ liệu: Bước 1 giả cho một TDP + file mẫu (helper của tests/test_bao_cao_ngay.py)."""
    from test_bao_cao_ngay import THUA, _mau_gia, _phan_loai_gia
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], tdp, THUA)
    cfg.BAO_CAO_NGAY_DIR.mkdir(parents=True, exist_ok=True)
    _mau_gia(cfg.BAO_CAO_NGAY_PATH, [tdp, 'Tự'])


@CAN_APPTEST
class TestC2cBanDoBaoCaoNgay:
    """Rà soát C2c — trang Bản đồ và Báo cáo ngày với file hỏng (chế độ máy, thư mục tạm dia_ban_tam).

    T2-204  ban_do/<bộ>/<tờ>.json hỏng → st.error 'Tờ N (…): không đọc được …' thay traceback JSONDecodeError.
    T2-205  file cập nhật thửa thiếu / đổi tên sheet → câu nêu tên file + sheet ở trang Bản đồ và khối 'Số liệu hiện tại' của Báo cáo
            ngày (trước: KeyError của openpyxl). Từ 05/11/2026 chế độ máy đọc nhật ký quy chủ ban_do/nhat_ky_quy_chu.xlsx (sheet NHAT KY)
            thay CAP_NHAT_THUA.xlsx.
    T2-207 / T2-302  bao_cao_ngay.json hỏng → st.warning nêu file, không nói 'Chưa cập nhật lần nào'.
    """

    # ---------------------------------------------------------------- Bản đồ
    def test_t2_204_ban_do_json_to_hong_traceback(self, dia_ban_tam):
        """T2-204: 81.json hỏng (chép dở, sửa tay) → st.error nêu tờ + cách đọc lại; trang không traceback."""
        tm = dia_ban_tam.thu_muc_bo_ban_do('sau_quy_hoach')
        tm['JSON'].mkdir(parents=True)
        (tm['JSON'] / '81.json').write_text('{"to": 81, "thua": [', encoding='utf-8')
        at = _mo('5_ban_do.py')
        assert not at.exception, _loi(at)
        assert any('81' in e.value and 'không đọc được' in e.value and 'Đọc lại' in e.value for e in at.error), [e.value for e in at.error]

    def test_t2_205_ban_do_nhat_ky_quy_chu_hong_traceback(self, dia_ban_tam):
        """T2-205 (chế độ máy, từ 05/11/2026 là nhật ký quy chủ): nhat_ky_quy_chu.xlsx bị đổi tên sheet 'NHAT KY' / hỏng → st.error nêu
        file và sheet bắt buộc, không traceback KeyError / BadZipFile."""
        _to_81(dia_ban_tam)
        _nhat_ky_xlsx(dia_ban_tam, 'Sheet1')
        at = _mo('5_ban_do.py')
        assert not at.exception, _loi(at)
        assert any('NHAT KY' in e.value and 'nhat_ky_quy_chu.xlsx' in e.value for e in at.error), [e.value for e in at.error]
        dia_ban_tam.BAN_DO_NHAT_KY.write_bytes(b'khong phai excel')
        at = _mo('5_ban_do.py')
        assert not at.exception, _loi(at)
        assert any('nhat_ky_quy_chu.xlsx hỏng' in e.value for e in at.error), [e.value for e in at.error]

    # ---------------------------------------------------------------- Báo cáo ngày
    def test_t2_205b_bao_cao_ngay_nhat_ky_thieu_sheet_traceback(self, dia_ban_tam):
        """T2-205b: khối 'Số liệu hiện tại' đọc nhật ký quy chủ (chế độ máy, 05/11/2026); LOI ở chế độ máy là (ValueError,) → bắt được,
        st.error 'Không tính được: …' nêu sheet thiếu."""
        _bao_cao_gia(dia_ban_tam)
        _nhat_ky_xlsx(dia_ban_tam, 'Sheet1')
        at = _mo('7_bao_cao_ngay.py')
        assert not at.exception, _loi(at)
        assert any(e.value.startswith('Không tính được') and 'NHAT KY' in e.value for e in at.error), [e.value for e in at.error]

    def test_t2_207_bao_cao_ngay_json_hong_bao_sai_nguyen_nhan(self, dia_ban_tam):
        """T2-207: bao_cao_ngay.json hỏng → st.warning nêu file, không nói 'Chưa cập nhật lần nào' (file báo cáo đã có dòng hôm nay)."""
        import bao_cao_ngay as BCN
        _bao_cao_gia(dia_ban_tam)
        (dia_ban_tam.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT).write_text('{"phien_ban": 1, "luc": "2026-10-29T08:0', encoding='utf-8')
        at = _mo('7_bao_cao_ngay.py')
        assert not at.exception, _loi(at)
        assert any(BCN.TEN_TOM_TAT in w.value and 'Cập nhật hôm nay' in w.value for w in at.warning), \
            {'info': [i.value for i in at.info], 'warning': [w.value for w in at.warning]}
        assert not any('Chưa cập nhật lần nào' in i.value for i in at.info)

    def test_t2_302_bao_cao_ngay_json_hong_bao_chua_cap_nhat_lan_nao(self, dia_ban_tam):
        """T2-302: file báo cáo mẫu trắng + bao_cao_ngay.json cụt → có câu nêu 'bao_cao_ngay.json', không 'Chưa cập nhật lần nào'."""
        from core import paths
        BC = paths.load_script('bao_cao_ngay.py')
        ng = BC.NguonMay(dia_ban_tam.DIA_BAN)
        ng.tep.parent.mkdir(parents=True, exist_ok=True)
        openpyxl.Workbook().save(ng.tep)
        (ng.tep.parent / BC.TEN_TOM_TAT).write_text('{"luc": "2026-10-29T08:00", "ngay": ', encoding='utf-8')
        at = _mo('7_bao_cao_ngay.py')
        assert not at.exception, _loi(at)
        bao = [x.value for x in list(at.error) + list(at.warning)]
        assert any(BC.TEN_TOM_TAT in v for v in bao), bao
        assert not any('Chưa cập nhật lần nào' in i.value for i in at.info), [i.value for i in at.info]

    def test_t2_207_chua_co_json_van_bao_chua_cap_nhat(self, dia_ban_tam):
        """Chưa có bao_cao_ngay.json (chưa cập nhật lần nào) → vẫn câu cũ, không cảnh báo file hỏng."""
        import bao_cao_ngay as BCN
        _bao_cao_gia(dia_ban_tam)
        at = _mo('7_bao_cao_ngay.py')
        assert not at.exception, _loi(at)
        assert any('Chưa cập nhật lần nào' in i.value for i in at.info)
        assert not any(BCN.TEN_TOM_TAT in w.value for w in at.warning)

    def test_t2_207_control_bao_cao_ngay_ma_thoat_loi_cong_thuc_va_dung(self, dia_ban_tam, monkeypatch):
        """Control (xanh trước và sau): json hợp lệ có 'tinh_lai.loi' → st.error 'Công thức lỗi…'; mã thoát ≠ 0 → ⚠ 'dừng / có lỗi'."""
        import bao_cao_ngay as BCN
        from core.runner import get_runner
        _bao_cao_gia(dia_ban_tam)
        tt = {'phien_ban': 1, 'luc': '2026-10-29T08:00:00', 'ngay': '2026-10-29', 'may': 'MAY_T2', 'email': '', 'tdp': {}, 'bo_qua': [],
              'canh_bao': [], 'tinh_lai': {'engine': 'soffice', 'loi': ['#REF! ở B4'], 'tong': {}}}
        (dia_ban_tam.BAO_CAO_NGAY_DIR / BCN.TEN_TOM_TAT).write_text(json.dumps(tt, ensure_ascii=False), encoding='utf-8')
        r = get_runner()
        s = {'running': False, 'label': 'Báo cáo ngày', 'argv': ['bao_cao_ngay.py'], 'elapsed': '0 phút 3 giây', 'returncode': 1, 'log_file': ''}
        monkeypatch.setattr(r, 'status', lambda: dict(s))
        monkeypatch.setattr(r, 'tail', lambda n=400: '✗ lỗi')
        monkeypatch.setattr(r, 'finished_count', lambda: 0)
        at = _mo('7_bao_cao_ngay.py')
        assert not at.exception, _loi(at)
        assert any('dừng / có lỗi' in w.value and 'mã thoát' not in w.value for w in at.warning), [w.value for w in at.warning]
        assert any(e.value.startswith('Công thức lỗi sau khi điền: #REF! ở B4') for e in at.error), [e.value for e in at.error]


# ======================================================================== từ test_rs_c1_rv.py (phần B: test_rv_2_…)
# ================================================================ RV-2: thẻ thửa trang Bản đồ khi tab / máy khác vừa lưu
TRANG_BD = ROOT / 'ui' / 'views' / '5_ban_do.py'


CHU = 'Chủ sử dụng xác minh'


def _the_may(cfg):
    """Tờ 81 (thửa 1, 2), Bước 1 có 81_1 và 81_2 chưa có chủ; nhật ký quy chủ đã có 81_9 (chế độ máy, 05/11/2026). → đường dẫn nhật ký."""
    from test_ui_pages import _thua, _to_json
    tm = cfg.thu_muc_bo_ban_do('sau_quy_hoach')
    tm['JSON'].mkdir(parents=True)
    (tm['JSON'] / '81.json').write_text(json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])), encoding='utf-8')
    td = cfg.thu_muc_dot('dot1')
    td['PHAN_LOAI'].mkdir(parents=True)
    cot = ['STT', 'Mã tờ-thửa', 'Địa chỉ thửa đất', 'Tên chủ', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Thông tin chủ',
           'Địa chỉ thửa đất chi tiết', 'Diện tích', 'Mã loại đất', 'Tên loại đất']
    with pd.ExcelWriter(td['PHAN_LOAI'] / cfg.PHAN_LOAI_FILE) as w:
        pd.DataFrame([[''] * len(cot), cot, [1, '81_2', None, None, 81, 2, None, '', 80.0, 'LUC', ''],
                      [2, '81_1', None, None, 81, 1, None, '', 80.0, 'LUC', '']]).to_excel(
            w, sheet_name='NN - Chưa có chủ', index=False, header=False)
    _nk_luu(cfg.BAN_DO_NHAT_KY, '81_9', 'Tên chủ', 'Có sẵn')
    return cfg.BAN_DO_NHAT_KY


def _nk_luu(p, ma, cot, moi):
    """Một tab khác tự lưu một ô của thửa ma (chế độ máy: một dòng nhật ký quy chủ)."""
    import quy_chu
    quy_chu.ghi_nhat_ky(p, [{'TDP': '', 'Phiên': 'dot1', 'Sheet': 'NN - Chưa có chủ', 'Mã tờ-thửa': ma, 'Cột': cot, 'Cũ': '', 'Mới': moi}])


def _nk(p):
    import quy_chu
    return quy_chu.moi_nhat(quy_chu.doc_nhat_ky(p))


def _mo_the(ma, so=None):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(TRANG_BD), default_timeout=60)
    at.session_state['to_truoc'] = '81'
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': ma}
    at.run()
    assert not at.exception, at.exception
    return at


def _o_the(at, nhan):
    return next(t for t in list(at.text_input) + list(at.text_area) if t.label == nhan)


def _binh_luu(kg_bd, gia_tri):
    """Bình (máy khác) lưu thửa 81_1 lên Sheet từ bản đang có; trang của An đọc lại kho ở lượt sau (hết hạn nhớ 20 s)."""
    k, b = kg_bd.mo(BINH, 'ban_do')
    cn = BD.nap_cap_nhat_kho(b, k.thong_tin(BD.cap_nhat_tren_kho(kg_bd.DB)).id)['81_1']
    BD.luu_cap_nhat_kho(k, b, kg_bd.DB, '81_1', 81, 1, {**{c: cn[c] for c in BD.CAP_NHAT_SUA}, **gia_tri}, cn)
    st.cache_data.clear()


def _sheet_81_1(kg_bd):
    k, b = kg_bd.mo(BINH)
    return BD.nap_cap_nhat_kho(b, k.thong_tin(BD.cap_nhat_tren_kho(kg_bd.DB)).id)['81_1']


@CAN_APPTEST
class TestC1Rv:
    """Rà soát C1 — các phát hiện của reviewer độc lập trên nhánh C1 (RV-1…RV-5), giữ ID trong tên hàm. Chép và siết từ bộ kiểm của
    reviewer (rv_c1_fac8/tests/test_rv_kiem_c1.py): RV-1 đổi 'Bảng rà soát' sang bảng có cùng ID dòng, RV-2 thẻ thửa trang Bản đồ khi tab
    / máy khác vừa lưu, RV-3 ghi chú bị trùng kèm 'Đã kiểm', RV-4 Sổ theo dõi đổi tập dòng cùng lượt với ô vừa sửa, RV-5 đệm còn thửa đã
    bị xóa khỏi sổ. Chỉ dữ liệu giả, Drive giả + Sheets giả."""

    def test_rv_2_tab_khac_vua_luu_thua_khac_thi_o_vua_doi_van_luu(self, dia_ban_tam):
        """RV-2: khóa ô thẻ thửa chứa mtime file cập nhật → tab A tự lưu thửa 81_1 xong, tab B (đang mở 81_2) đổi ô 'Chủ sử dụng xác
        minh' thì lượt chạy đổi key: ô hiện lại '', không lưu, không báo. ĐÚNG (docs/giao-dien.md: hai tab tự lưu hai thửa đều còn):
        81_2 được lưu với giá trị tab B vừa gõ, 81_1 và 81_9 vẫn còn, có toast 'Đã lưu thửa 81_2'. Từ 05/11/2026 chế độ máy lưu vào nhật
        ký quy chủ (cột Tên chủ của file phân loại)."""
        p = _the_may(dia_ban_tam)
        at = _mo_the('81_2')
        time.sleep(0.05)
        _nk_luu(p, '81_1', 'Tên chủ', 'Tab A lưu')                                    # tab A tự lưu thửa khác
        _o_the(at, CHU).set_value('Tab B gõ').run()                                   # tab B rời ô thửa 81_2
        assert not at.exception, at.exception
        d = _nk(p)
        assert sorted(d) == ['81_1', '81_2', '81_9'], f'ô tab B vừa đổi không được lưu: {sorted(d)}'
        assert d['81_2']['Tên chủ'] == 'Tab B gõ' and d['81_1']['Tên chủ'] == 'Tab A lưu'
        assert any('Đã lưu thửa 81_2' in t.value for t in at.toast)
        assert _o_the(at, CHU).value == 'Tab B gõ'

    def test_rv_2_tab_khac_vua_luu_o_khac_cung_thua_thi_khong_ghi_tra_ve_cu(self, dia_ban_tam):
        """RV-2 (chỉ ghi ô đã đổi): tab A lưu 'Ghi chú' của 81_2 sau khi tab B mở thẻ 81_2; tab B đổi 'Chủ sử dụng xác minh' → bản ghi 81_2
        có cả Chủ của tab B lẫn Ghi chú của tab A (ô tab B không đổi không ghi trả về giá trị cũ); lưu xong thẻ nạp lại giá trị mới."""
        p = _the_may(dia_ban_tam)
        at = _mo_the('81_2')
        time.sleep(0.05)
        _nk_luu(p, '81_2', 'Ghi chú', 'Tab A ghi')
        _o_the(at, CHU).set_value('Tab B gõ').run()
        assert not at.exception, at.exception
        d = _nk(p)
        assert d['81_2']['Tên chủ'] == 'Tab B gõ' and d['81_2']['Ghi chú'] == 'Tab A ghi', d.get('81_2')
        assert _o_the(at, 'Ghi chú').value == 'Tab A ghi'                         # lưu xong (bộ đếm lần lưu đổi) → ô nạp lại từ file

    @pytest.fixture
    def kg_bd(self, tmp_path, monkeypatch, dia_ban_tam):
        """Trang Bản đồ chế độ kho: fixture kg của test_bang_kho_loai_b (Drive giả + Sheets giả, An), thêm: mỗi lần ghi Sheet qua SheetsGia
        thì phiên bản file trên Drive giả tăng như Drive thật; tờ 81 + Bước 1 (81_1 có chủ) trên kho; trang kết nối bằng An."""
        import config
        import kho
        from core import kho_ui
        from kho import bang as B, chia_se, dinh_danh as dd, khoa
        from kho.bang_gia import MayChuSheets, SheetsGia
        from kho.kho import Kho, NguoiLam
        from kho.kho_gia import MayChuGia
        from test_bang_kho_loai_b import AN, DB, KHO, _gd1_gia
        from test_ui_pages import _thua, _to_json
        monkeypatch.setenv(config.KHO_TAM_ENV, str(tmp_path / 'GTDD_TAM'))
        monkeypatch.setattr(khoa, 'CHO_CHI_MUC', 0)
        monkeypatch.setattr(khoa.GiuKhoa.__init__, '__defaults__', (khoa.TTL, 0, 0, khoa.time.sleep))
        mc = MayChuGia(KHO)
        mc.goc = mc.tao_goc()
        kk = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYQT', email=KHO), cho_chi_muc=0)
        for p in (DB, '_he_thong'):
            chia_se.cap_quyen(kk, kk.dam_bao_diem_vao(p).duong_dan, AN)
            chia_se.cap_quyen(kk, kk.dam_bao_diem_vao(p).duong_dan, BINH)
        ms = MayChuSheets(KHO, nguon=lambda fid: (mc.files.get(fid) or {}).get('noi_dung'))
        xong_goc = SheetsGia._xong

        def _xong(self, sheet_id, bang):
            xong_goc(self, sheet_id, bang)
            f = mc.files.get(sheet_id)
            if f is not None:
                f['version'] += 1
                f['modifiedTime'] = mc._gio()
        monkeypatch.setattr(SheetsGia, '_xong', _xong)

        def mo(email=AN, viec=None):
            k = Kho(mc.ket_noi(email), mc.goc, KHO, NguoiLam(may='MAY01', email=email, viec=viec), cho_chi_muc=0)
            return k, B.Bang(ms.ket_noi(email), k.ai, KHO)
        monkeypatch.setattr(kho, 'mo_kho_bang', lambda vai=None, viec=None: mo(AN, viec))
        k, b = mo(AN, 'ban_do')
        k.ghi_bytes(f'{DB}/ban_do/sau_quy_hoach/81.json', json.dumps(_to_json(81, [_thua(1, 0), _thua(2, 10)])).encode())
        k.ghi_bytes(f'{DB}/ban_do/bo_ban_do.json', json.dumps({'chinh': 'sau_quy_hoach', 'bo': {'sau_quy_hoach': {'ten': 'Sau QH'}}}).encode())
        _gd1_gia(tmp_path / config.PHAN_LOAI_FILE)
        k.tai_len(tmp_path / config.PHAN_LOAI_FILE, f'{DB}/dot/p1/phan_loai/{config.PHAN_LOAI_FILE}', kieu=dd.SHEET)
        k.ghi_bytes(f'{DB}/dot/p1/phan_loai/phan_loai.json', json.dumps({'tdp': 'A'}).encode())
        BD.luu_cap_nhat_kho(k, b, DB, '81_1', 81, 1, {CHU: 'NGUYEN VAN A', 'Xác minh chủ': 'Đã xác minh'}, {})
        monkeypatch.setenv('KHO_BACKEND', 'drive')
        monkeypatch.setattr(BD, 'ket_noi_kho', lambda: mo(AN, 'ban_do'))
        monkeypatch.setattr(kho_ui, 'ket_noi', lambda: mo(AN, 'giao_dien'))
        kho_ui.lam_moi()
        st.cache_resource.clear()
        st.cache_data.clear()
        yield SimpleNamespace(mo=mo, DB=DB)
        kho_ui.lam_moi()
        st.cache_resource.clear()
        st.cache_data.clear()

    def test_rv_2_kho_may_khac_luu_o_khac_cung_thua_thi_o_minh_doi_van_luu(self, kg_bd):
        """RV-2 chế độ kho: khóa ô thẻ chứa phiên bản Drive của CAP_NHAT_THUA → Bình lưu 'Ghi chú' của 81_1 xong, An đổi chủ sử dụng
        thì ô bị bỏ lặng lẽ. ĐÚNG: Sheet có cả tên chủ của An lẫn ghi chú của Bình, không báo trùng (ô Số điện thoại bỏ 04/11/2026)."""
        at = _mo_the('81_1')
        _binh_luu(kg_bd, {'Ghi chú': 'Bình ghi'})
        _o_the(at, CHU).set_value('NGUYEN VAN B').run()
        assert not at.exception, at.exception
        r = _sheet_81_1(kg_bd)
        assert r[CHU] == 'NGUYEN VAN B' and r['Ghi chú'] == 'Bình ghi' and r['Xác minh chủ'] == 'Đã xác minh', r
        assert not at.warning, [w.value for w in at.warning]

    def test_kho_xoa_chu_cua_thua_da_xac_minh_thi_bo_xac_minh(self, kg_bd):
        """Thẻ không còn ô Xác minh chủ (04/11/2026): thửa "Đã xác minh" mà xóa tên chủ → vẫn lưu (không kẹt lỗi "Đã xác minh nhưng
        trống chủ sử dụng" vì không còn ô để chọn lại), "Xác minh chủ" về trống. Từ 05/11/2026 bảng CAP_NHAT_THUA chỉ còn ở chế độ kho
        (chế độ máy ghi thẳng file phân loại) nên test chạy trên kho giả."""
        at = _mo_the('81_1')
        _o_the(at, CHU).input('').run()
        assert not at.exception, at.exception
        assert not [e.value for e in at.error], [e.value for e in at.error]
        r = _sheet_81_1(kg_bd)
        assert (r[CHU], r['Xác minh chủ']) == ('', ''), r

    def test_rv_2_kho_may_khac_sua_cung_o_thi_bao_trung_khong_de(self, kg_bd):
        """RV-2 chế độ kho: Bình sửa 'Chủ sử dụng xác minh' của 81_1 sau khi An mở thẻ; An đổi chính ô đó → không đè ô của Bình mà báo
        trùng (giá trị kỳ vọng là giá trị lúc An mở thẻ), ô nạp lại giá trị trên kho."""
        at = _mo_the('81_1')
        _binh_luu(kg_bd, {CHU: 'BINH SUA'})
        _o_the(at, CHU).set_value('AN SUA').run()
        assert not at.exception, at.exception
        assert _sheet_81_1(kg_bd)[CHU] == 'BINH SUA'
        canh_bao = [w.value for w in at.warning]
        assert any(CHU in m and 'đã được sửa ở trình duyệt' in m and 'BINH SUA' in m for m in canh_bao), canh_bao
        assert _o_the(at, CHU).value == 'BINH SUA'


# ======================================================================== từ test_rs_c4_rv.py (phần B: test_rv2_, test_rv3_…)
# ---------------------------------------------------------------- RV-2: ô Số tờ không mang số cũ sang lần đọc khác
def _spy_start(monkeypatch):
    from core.runner import get_runner
    goi = []
    monkeypatch.setattr(get_runner(), 'start', lambda nhan, script, args, extra_env=None: goi.append(args))
    return goi


# ---------------------------------------------------------------- RV-3: trang Bản đồ theo quy ước nhãn nút chung
class _RunnerDoc:
    """JobRunner giả: việc 'Đọc bản đồ' đang chạy."""

    def __init__(self):
        self.chay, self.dung, self.started_at, self.ended_at = True, 0, datetime.now(), None
        self.label, self.argv = 'Đọc bản đồ', ['xuat_ban_do.py', '--bo', 'sau_quy_hoach']

    def status(self):
        return {'running': self.chay, 'label': self.label, 'argv': list(self.argv), 'elapsed': '0 phút 5 giây',
                'returncode': None if self.chay else 1, 'log_file': ''}

    def is_running(self):
        return self.chay

    def finished_count(self):
        return 0

    def tail(self, n=400):
        return ''

    def stop(self):
        self.dung += 1
        self.chay = False
        return True


@CAN_APPTEST
class TestC4Rv:
    """Rà soát C4 — các phát hiện của reviewer độc lập trên nhánh gộp C4 (RV-1…RV-3), giữ ID trong tên hàm:
    RV-1 cờ T6-202 bỏ cảnh báo 'sẽ bị ghi đè' cả khi lệnh Bước 1 sắp chạy KHÁC lệnh vừa xong (đổi File TDP mới, chọn lại '＋ Phiên mới…'
    với mã mặc định trùng phiên vừa chạy); RV-2 ô 'Số tờ (tùy chọn)' trang Bản đồ giữ số cũ rồi âm thầm áp vào 'Đọc lại 1 file đã chọn'
    của file khác / file tổng (T10-109); RV-3 trang Bản đồ còn nút 'Hủy' dừng ngay không hỏi và nút tải không có ⬇ (T6-102 / T6-104).
    Chỉ dữ liệu giả."""

    def test_rv2_doc_lai_mot_file_dung_so_to_xong_o_tu_xoa(self, dia_ban_tam, monkeypatch):
        """RV-2: gõ 99, chọn DC85-4.dgn, 'Đọc lại 1 file đã chọn' → --to 99 (T10-109). Trước khi sửa ô vẫn giữ '99': chọn DC81.dgn rồi bấm
        'Đọc lại 1 file đã chọn' (nhãn không nói gì về số tờ) → lệnh lại có --to 99, 99.json bị ghi đè bằng ranh của DC81, tờ 81 không cập
        nhật. ĐÚNG: nhãn nút ghi số tờ sẽ áp; đọc xong ô tự xóa; lần đọc sau theo số trong tên file."""
        _bo_co_hai_file(dia_ban_tam)
        goi = _spy_start(monkeypatch)
        at = _trang()
        at.text_input(key='so_to_nhap').set_value('99')
        _chon_dong(at, 'DC85-4.dgn')
        assert at.button(key='btn_doc_chon').label == 'Đọc lại 1 file đã chọn thành tờ 99'
        at.button(key='btn_doc_chon').click().run()
        assert not at.exception, at.exception
        assert goi[-1][-2:] == ['--to', '99'], goi[-1]
        assert at.text_input(key='so_to_nhap').value == '', 'đọc xong mà ô Số tờ vẫn giữ số vừa dùng'
        _chon_dong(at, 'DC81.dgn')
        assert at.button(key='btn_doc_chon').label == 'Đọc lại 1 file đã chọn'
        at.button(key='btn_doc_chon').click().run()
        assert not at.exception, at.exception
        assert len(goi) == 2 and '--to' not in goi[-1] and goi[-1][goi[-1].index('--dgn') + 1].endswith('DC81.dgn'), goi

    def test_rv2_tai_len_mot_file_dung_so_to_xong_o_tu_xoa(self, dia_ban_tam, monkeypatch):
        """RV-2 lối tải lên: gõ 85, tải lên dc_x.dgn → đọc thành tờ 85 (đúng ý). Trước khi sửa ô vẫn giữ '85' cho lần đọc sau. ĐÚNG: ô tự
        xóa sau lần đọc đã dùng nó; 'Đọc lại 1 file đã chọn' của file khác không có --to."""
        _bo_co_hai_file(dia_ban_tam)
        goi = _spy_start(monkeypatch)
        at = _trang()
        at.text_input(key='so_to_nhap').set_value('85')
        next(f for f in at.get('file_uploader') if f.key.startswith('up_dgn_')).set_value(('dc_x.dgn', b'dgn', 'application/octet-stream')).run()
        assert not at.exception, at.exception
        assert goi and goi[0][goi[0].index('--dgn') + 1].endswith('dc_x.dgn') and goi[0][-2:] == ['--to', '85'], goi
        assert at.text_input(key='so_to_nhap').value == '', 'tải lên đọc xong mà ô Số tờ vẫn giữ số vừa dùng'
        _chon_dong(at, 'DC85-4.dgn')
        at.button(key='btn_doc_chon').click().run()
        assert not at.exception, at.exception
        assert len(goi) == 2 and '--to' not in goi[-1], goi

    def test_rv2_file_tong_nhieu_to_khong_nhan_so_to(self, dia_ban_tam, monkeypatch):
        """RV-2: --to tắt việc tách khung tờ (xuat_ban_do.py: khung = [] khi có --to) nên đọc lại file tổng 26 tờ với số ở ô thì cả file
        thành một tờ. ĐÚNG: file đã đọc ra nhiều tờ thì không thêm --to, nhãn nút không ghi số tờ, ô giữ số (chưa dùng)."""
        tm = _ghi_to(dia_ban_tam, 'sau_quy_hoach', 1, [_thua(1, 0)])
        for so in (1, 2):
            tj = json.loads((tm['JSON'] / '1.json').read_text(encoding='utf-8'))
            (tm['JSON'] / f'{so}.json').write_text(json.dumps({**tj, 'to': so, 'nguon': 'BanDoTong.dgn'}), encoding='utf-8')
        tm['DGN'].mkdir(parents=True, exist_ok=True)
        (tm['DGN'] / 'BanDoTong.dgn').write_bytes(b'gia')
        goi = _spy_start(monkeypatch)
        at = _trang()
        at.text_input(key='so_to_nhap').set_value('85')
        _chon_dong(at, 'BanDoTong.dgn')
        assert at.button(key='btn_doc_chon').label == 'Đọc lại 1 file đã chọn'
        at.button(key='btn_doc_chon').click().run()
        assert not at.exception, at.exception
        assert goi and '--to' not in goi[-1], goi
        assert at.text_input(key='so_to_nhap').value == '85'

    def test_rv3_ban_do_dang_doc_dung_qua_xac_nhan(self, dia_ban_tam, monkeypatch):
        """RV-3 (T6-102 trang Bản đồ): đang đọc .dgn, nút 'Hủy' dừng ngay tiến trình đọc và MicroStation, không hỏi — khác '⏹ Dừng' →
        'Xác nhận dừng' ở Chạy bước, Báo cáo ngày, Quản trị kho, và trái quy ước '"Hủy" chỉ để đóng hộp thoại / bỏ thao tác'.
        ĐÚNG: popover '⏹ Dừng', không còn nút 'Hủy'; chỉ bấm 'Xác nhận dừng' (key btn_huy) mới dừng."""
        from core import runner as R
        _bo_co_hai_file(dia_ban_tam)
        r = _RunnerDoc()
        monkeypatch.setattr(R, 'get_runner', lambda: r)
        at = AppTest.from_file(str(ROOT / 'ui' / 'views' / '5_ban_do.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert '⏹ Dừng' in [p.proto.popover.label for p in _khoi(at.main, 'popover')]
        assert not [b for b in at.button if b.label == 'Hủy'], 'trang Bản đồ còn nút Hủy dừng ngay'
        assert at.button(key='btn_huy').label == 'Xác nhận dừng' and r.dung == 0
        at.button(key='btn_huy').click().run()
        assert not at.exception, at.exception
        assert r.dung == 1

    @pytest.mark.ma_nguon
    def test_rv3_ban_do_nut_tai_co_mui_ten_xuong(self):
        """RV-3 (T6-104 trang Bản đồ): bốn nút tải (KML, bảng đối chiếu, bảng so sánh, file log) không có ⬇ như các trang khác.
        ĐÚNG: mọi st.download_button của trang có nhãn bắt đầu '⬇ Tải'. Từ 03/11/2026 ba nút đầu bỏ cùng khối "Tờ N: thông tin đọc từ
        bản vẽ…" — còn nút tải file log."""
        import ast
        cay = ast.parse((ROOT / 'ui' / 'views' / '5_ban_do.py').read_text(encoding='utf-8'))
        nhan = [n.args[0] for n in ast.walk(cay)
                if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'download_button' and n.args]
        chu = [a.value if isinstance(a, ast.Constant) else ''.join(v.value for v in a.values if isinstance(v, ast.Constant)) for a in nhan]
        assert len(chu) == 1 and all(c.startswith('⬇ Tải') for c in chu), chu

    @pytest.mark.ma_nguon
    def test_rv3_tai_lieu_va_cau_bao_goi_nut_dung_ban_do(self):
        """Tài liệu và câu báo gọi đúng nhãn mới: không còn 'bấm Hủy ở trang Bản đồ' / 'nút **Hủy**' (dừng đọc); docs/bao-tri.md bỏ câu
        ngoại lệ 'Trang Bản đồ … chưa đổi'."""
        from ban_do import doc_dgn
        import inspect
        hd = (ROOT / 'docs' / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
        app = huong_dan.noi_dung('t/p')
        gd = (ROOT / 'docs' / 'giao-dien.md').read_text(encoding='utf-8')
        bt = (ROOT / 'docs' / 'bao-tri.md').read_text(encoding='utf-8')
        for ten, s in (('HUONG_DAN', hd), ('huong_dan.py', app), ('doc_dgn.py', inspect.getsource(doc_dgn.PhienMicroStation))):
            assert 'Hủy ở trang Bản đồ' not in s and 'nút **Hủy**' not in s and '**Hủy** dừng đọc' not in s, ten
        assert 'bấm **⏹ Dừng** ở trang Bản đồ' in hd and 'bấm **⏹ Dừng** ở trang Bản đồ' in app
        assert 'Trang Bản đồ còn nút **Hủy**' not in bt and 'chưa đổi.' not in bt.split('Nhãn nút một họ')[1].split('\n')[0]
        assert 'nút Hủy (tắt MicroStation' not in gd and '**Hủy** tắt riêng script' not in gd
