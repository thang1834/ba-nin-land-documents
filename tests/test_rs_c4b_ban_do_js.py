"""Rà soát C4b — JS của bản đồ (lớp BanDoTuongTac trong ui/views/5_ban_do.py) chạy thật trong node với Leaflet / DOM giả:

- T9-101: chủ thửa, tên bộ, màu bộ đi vào bindTooltip / divIcon.html / innerHTML phải được escape (không dựng thẻ từ dữ liệu);
- T9-105: bộ nghe phím ở trang cha (pha capture) không nuốt Space khi tiêu điểm ở ô đánh dấu / nút / tiêu đề khối của trang.

Lấy đúng chuỗi JS mà streamlit-folium gửi xuống (macro script của phần tử, như streamlit_folium/__init__.py), thay biến bản đồ bằng bản
đồ giả rồi chạy. Không có node thì bỏ qua. Dữ liệu bịa."""

import json
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

st_testing = pytest.importorskip('streamlit.testing.v1')
AppTest = st_testing.AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))
from test_ui_pages import _thua, _to_json  # noqa: E402

PAGES = ROOT / 'ui' / 'views'
NODE = shutil.which('node')
pytestmark = pytest.mark.skipif(NODE is None, reason='cần node để chạy JS của trang')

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


@pytest.fixture
def ban_do(dia_ban_tam, monkeypatch):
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


def test_t9_101_tooltip_nhan_bang_lop_khong_dung_the_tu_du_lieu(ban_do, tmp_path):
    _, ve = ban_do
    kq = _chay(ve[-1], tmp_path, cai={'ten': True, 'swipe': True})      # như đã bật H (tên chủ) và gạt so sánh — lưu ở localStorage
    sinks = kq['sinks']
    assert {'tooltip', 'divIcon', 'innerHTML'} <= {loai for loai, _ in sinks}
    the_du_lieu = [(loai, s[:120]) for loai, s in sinks if 'QH <b>cũ</b>' in s or any(tag in ('img', 'chua') for tag, _ in _the(s))]
    assert not the_du_lieu, the_du_lieu
    tip = [s for loai, s in sinks if loai == 'tooltip']
    assert any('Lê Văn Giả &lt;chua ro&gt;' in s for s in tip)                 # chữ trong ngoặc nhọn vẫn hiện, không bị nuốt
    assert any('QH &lt;b&gt;cũ&lt;/b&gt; &amp; mới' in s for loai, s in sinks if loai == 'innerHTML')


def test_t9_101c_chu_xac_minh_go_tay_hien_dung_trong_tooltip(ban_do, tmp_path, monkeypatch):
    at, _ = ban_do
    import streamlit_folium
    ve = []
    monkeypatch.setattr(streamlit_folium, 'st_folium', lambda fig, **kw: ve.append(fig) or {})
    next(t for t in at.text_input if t.label == 'Chủ sử dụng xác minh').set_value('Nguyễn Thị Giả <chua ro>').run()
    assert not at.exception, at.exception
    tip = [s for loai, s in _chay(ve[-1], tmp_path)['sinks'] if loai == 'tooltip' and 'Nguyễn Thị Giả' in s]
    assert tip and not any(tag == 'chua' for s in tip for tag, _ in _the(s)), tip
    assert 'Nguyễn Thị Giả &lt;chua ro&gt;' in tip[0]


def test_t9_105_space_tren_o_danh_dau_nut_tieu_de_khoi_khong_bi_ban_do_nuot(ban_do, tmp_path):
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
