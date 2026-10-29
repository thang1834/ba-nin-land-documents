"""Rà soát C4b — trang Bản đồ (ui/views/5_ban_do.py) bằng AppTest: ô Số tờ khi Đọc lại đúng một file (T10-109, chốt người dùng),
ô có key theo giá trị trên đĩa (bộ chính, tên/màu bộ, Tờ của Cần quy chủ — T6-303; gợi ý Thêm bộ — T6-302), đổi địa bàn bỏ thửa đang
mở (T5-102), một câu khi chưa có bộ (T6-110), kích thước khung bản đồ / ô Tờ / ô tìm thửa (T6-109, T6-205 — số đo ảnh 1366×768, còn
cần kiểm mắt), tải KML / Excel dựng khi bấm (T9-102), chữ dữ liệu escape trong thẻ thửa (T6-304 / T9-101b).

Dữ liệu bịa hoàn toàn (tên, địa chỉ giả)."""

import json
import re
import sys
from pathlib import Path

import pytest
import streamlit as st

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import huong_dan  # noqa: E402
from test_ui_pages import _thua, _to_json  # noqa: E402

PAGES = ROOT / 'ui' / 'views'
SRC = (PAGES / '5_ban_do.py').read_text(encoding='utf-8')
HD = (ROOT / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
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


def test_t10_109_doc_lai_dung_mot_file_da_chon_dung_o_so_to(dia_ban_tam, monkeypatch):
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


def test_t10_109_hai_file_hay_doc_lai_tat_ca_khong_dung_o_so_to(dia_ban_tam, monkeypatch):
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


def test_t10_109_tai_lieu_ten_nut_va_cach_sua_so_to():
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
def test_t6_302_t6_303_tao_hai_bo_lien_tiep_mot_tab(dia_ban_tam):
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


def test_t6_303_bo_chinh_va_ten_bo_doi_o_tab_khac(dia_ban_tam):
    """Tab / máy khác đổi bộ chính và tên bộ: lượt sau radio 'Chọn bộ chính' và ô 'Tên hiển thị của bộ' theo giá trị mới trên đĩa, nút
    'Đặt làm bộ chính' không hiện, 'Lưu tên/màu' khóa — không đổi ngược thay đổi của người kia."""
    cfg = dia_ban_tam
    from core import ban_do as BD
    _ghi_to(cfg, 'sau_quy_hoach', 81, [_thua(1, 0)])
    _ghi_to(cfg, 'truoc_quy_hoach', 81, [_thua(1, 0)])
    at = _trang()
    assert at.radio(key='chon_bo_chinh').value == 'sau_quy_hoach' and at.radio(key='bo_dgn').value == 'sau_quy_hoach'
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
    at.radio(key='bo_dgn').set_value('truoc_quy_hoach').run()
    at.radio(key='bo_dgn').set_value('sau_quy_hoach').run()
    assert not at.exception, at.exception
    assert at.text_input(key='ten_bo_sau_quy_hoach').value in ('Sau QH', 'Sau quy hoạch (bản 2)')


def test_t6_303b_to_can_quy_chu_theo_to_ban_do(dia_ban_tam):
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


def test_t5_102_doi_dia_ban_khong_mo_thua_cung_ma_o_dia_ban_moi(dia_ban_tam, monkeypatch):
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
def test_t6_110_chua_co_bo_mot_cau_huong_dan(dia_ban_tam):
    at = _trang()
    cau = [a.value for a in list(at.info) + list(at.warning) if 'Chưa có bộ bản đồ nào' in a.value]
    assert len(cau) == 1, cau


# ---------------------------------------------------------------- T6-109 / T6-205: kích thước (số đo ảnh 1366×768 — còn cần kiểm mắt)
def test_t6_109_khung_ban_do_vua_man_768_va_o_to_du_chu(dia_ban_tam, monkeypatch):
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
def test_t6_205_o_tim_thua_du_rong_cho_placeholder():
    """Ô tìm trong iframe bản đồ: rộng cố định (CSS), chữ đệm trái 14 px + phải 38 px (kính lúp); font 13 px ~7 px/ký tự."""
    rong = int(re.search(r'\.bdk \.tim \{ position: relative; width: (\d+)px;', SRC).group(1))
    ph = re.search(r'id="bdk-tim" placeholder="([^"]+)"', SRC).group(1)
    assert '145_74' in ph                                                # giữ ví dụ cú pháp tờ_thửa
    assert len(ph) * 7 < rong - 52, (ph, rong)


# ---------------------------------------------------------------- T9-102: KML / Excel chỉ dựng khi bấm tải
def _hai_bo_co_buoc1(cfg):
    for ma, loai in (('sau_quy_hoach', 'ODT'), ('truoc_quy_hoach', 'CLN')):
        _ghi_to(cfg, ma, 81, [_thua(i, 10 * i, loai) for i in (1, 2, 3)])
    _ghi_buoc1(cfg, 'Đất ở - Có chủ', [(f'81_{i}', f'Giả {i}', '', 81, i) for i in (1, 2, 3)])


def test_t9_102_kml_va_excel_dung_khi_bam_tai(dia_ban_tam, monkeypatch):
    import io
    import pandas as pd
    from ban_do import kml
    from streamlit.delta_generator import DeltaGenerator
    _hai_bo_co_buoc1(dia_ban_tam)
    _bat_st_folium(monkeypatch)
    dem = {'kml': 0, 'xlsx': 0}
    goc_kml, goc_w = kml.tao_kml, pd.ExcelWriter

    def tao_kml(*a, **kw):
        dem['kml'] += 1
        return goc_kml(*a, **kw)

    class Writer(goc_w):
        def __new__(cls, path, *a, **kw):
            if isinstance(path, io.BytesIO):
                dem['xlsx'] += 1
            return goc_w(path, *a, **kw)
    monkeypatch.setattr(kml, 'tao_kml', tao_kml)
    monkeypatch.setattr(pd, 'ExcelWriter', Writer)
    nut, goc_nut = {}, DeltaGenerator.download_button
    monkeypatch.setattr(DeltaGenerator, 'download_button',
                        lambda self, label, data, **kw: nut.__setitem__(kw.get('key'), data) or goc_nut(self, label, data, **kw))
    at = _trang(to_truoc='81', thua_truoc={'to': 81, 'ma_to_thua': '81_1'})
    at.session_state['thua_truoc'] = {'to': 81, 'ma_to_thua': '81_2'}      # như bấm thửa khác: một lượt chạy lại
    at.run()
    assert not at.exception, at.exception
    assert dem == {'kml': 0, 'xlsx': 0}, dem
    assert {'dl_kml', 'dl_doi_chieu', 'dl_so_sanh'} <= set(nut) and all(callable(nut[k]) for k in ('dl_kml', 'dl_doi_chieu', 'dl_so_sanh'))
    k = nut['dl_kml']()                                                  # bấm tải: lúc đó mới dựng
    assert dem['kml'] == 1 and '<kml' in (k.decode('utf-8') if isinstance(k, bytes) else k)
    for khoa in ('dl_doi_chieu', 'dl_so_sanh'):
        assert nut[khoa]()[:2] == b'PK'
    assert dem['xlsx'] == 2


# ---------------------------------------------------------------- T6-304 / T9-101b: chữ dữ liệu vào st.markdown(unsafe_allow_html) được escape
def test_t6_304_t9_101b_the_thua_escape_chu_du_lieu(dia_ban_tam):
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
