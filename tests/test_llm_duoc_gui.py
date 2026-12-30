"""Bảng loại ảnh được gửi model OCR (BM-10, 01/12/2026): config.LLM_IMAGE_KIND / LLM_SEND_ALLOWED — cột "Dữ liệu ra ngoài máy" của
docs/bao-mat-luu-tru.md mục 7. llm_ocr.transcribe chỉ gửi khi image_type= có trong LLM_SEND_ALLOWED; không ghi loại / loại không được phép thì
không gửi gì, ghi cảnh báo, trả (None, lý do).

Buộc liệt kê (như test_cau_sql_rust): mọi chỗ trong mã nguồn chạm tới llm_ocr.transcribe phải ghi image_type=; hàm chuyển tiếp loại ảnh
(nhận `image_type` rồi đưa xuống transcribe) phải có trong DUONG_TRUYEN và mọi nơi gọi chúng phải đưa loai_anh; không mô-đun nào khác tự gửi tới
endpoint model; bản Rust gửi ảnh chỉ ở các chỗ trong NOI_GUI_RUST, chỗ không qua cầu Python phải kiểm `ly_do_chan`. Không gọi mạng."""

import ast
import logging
import re
from pathlib import Path

import pytest

import config
from ocr import llm_ocr

GOC = Path(__file__).resolve().parents[1]
# Mã Python chạy thật (không test, không ui/web, không bản đóng gói)
THU_MUC = ('scripts', 'ui/core', 'trung_tam')
# Hàm nhận `image_type` rồi đưa xuống llm_ocr.transcribe (hay hàm khác trong bảng này): (tệp, tên hàm). Thêm đường gọi model kiểu mới mà
# không ghi vào đây thì test_duong_truyen_du đỏ.
DUONG_TRUYEN = {
    ('scripts/ocr/extract.py', '_detect_rotation_llm'),
    ('scripts/ocr/extract.py', 'detect_rotation'),
    ('scripts/ocr/extract.py', 'llm_page'),
    ('scripts/ocr/extract.py', 'read_pdf'),
    ('scripts/ocr/toa_do.py', 'llm_box'),
}
# Chỉ hai tệp này được chạm phần gửi (endpoint, _send_image, CALLERS, cầu Rust llm_doc_trang)
NOI_GUI_PY = {'scripts/ocr/llm_ocr.py', 'scripts/llm_rust.py'}
# Bản Rust: chỗ gọi doc_trang / doc_trang_dem ngoài crate llm_ocr → có tự kiểm cổng không (False: cầu Python, đã qua cổng của
# transcribe bản Python)
NOI_GUI_RUST = {'banin/src/buoc_4/trang.rs': True, 'py/src/llm.rs': False,
                'tho/src/phieu.rs': True}          # đọc phiếu kê thửa ở máy thợ (việc doc_phieu, 02/12/2026)


def _tep_nguon():
    for th in THU_MUC:
        for p in sorted((GOC / th).rglob('*.py')):
            yield p.relative_to(GOC).as_posix(), ast.parse(p.read_text(encoding='utf-8'))


def _cha(cay):
    cha = {}
    for n in ast.walk(cay):
        for c in ast.iter_child_nodes(n):
            cha[c] = n
    return cha


def _ham_chua(node, cha):
    while node in cha:
        node = cha[node]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return node.name
    return '<mô-đun>'


def _co_loai(call):
    return next((k.value for k in call.keywords if k.arg == 'image_type'), None)


# ---------- bảng ----------

def test_bang_mac_dinh_cho_phep_du_nhu_truoc():
    """Mặc định không chặn thêm gì so với trước BM-10: mọi loại trong bảng đều được gửi; LLM_SEND_ALLOWED chỉ gồm khóa của bảng."""
    assert set(config.LLM_SEND_ALLOWED) == set(config.LLM_IMAGE_KIND) == {'gcn', 'gt', 'don', 'phieu_ke_thua'}
    assert len(config.LLM_SEND_ALLOWED) == len(set(config.LLM_SEND_ALLOWED))
    assert all(isinstance(v, str) and v for v in config.LLM_IMAGE_KIND.values())


def test_hang_rust_khop_config():
    """rust/crates/llm_ocr: LLM_SEND_ALLOWED trùng config, câu lý do chặn trùng từng ký tự bản Python."""
    rs = (GOC / 'rust' / 'crates' / 'llm_ocr' / 'src' / 'lib.rs').read_text(encoding='utf-8')
    m = re.search(r'pub const LLM_SEND_ALLOWED: &\[&str\] = &\[([^\]]*)\];', rs)
    assert m and re.findall(r'"([^"]*)"', m.group(1)) == list(config.LLM_SEND_ALLOWED)
    assert llm_ocr.block_reason(None) in rs
    assert llm_ocr.block_reason('X').replace("'X'", "'{l}'") in rs


# ---------- cổng ----------

@pytest.fixture
def gui(monkeypatch):
    goi = []
    monkeypatch.setattr(llm_ocr, '_send_image', lambda *a: (goi.append(a), ('chữ', 'gia:gia'))[1])
    return goi


@pytest.mark.parametrize('loai', [None, '', 'so_do'])
def test_khong_loai_hay_loai_la_thi_chan(gui, caplog, loai):
    caplog.set_level(logging.WARNING, logger='llm_ocr')
    log = []
    chu, ly_do = llm_ocr.transcribe('a.png', log=log, prompt='P', image_type=loai)
    assert chu is None and ly_do.startswith('chặn gửi model: ') and gui == []
    assert log == [[ly_do]]
    assert [r.getMessage() for r in caplog.records if r.name == 'llm_ocr'] == [ly_do]
    assert 'a.png' not in ly_do                                 # nhật ký không mang tên tệp / chữ
    assert llm_ocr.cause(ly_do) == 'khac'                 # log Bước 4: "lỗi khác: chặn gửi model…"


def test_loai_duoc_phep_thi_gui_nguyen_tham_so(gui):
    assert llm_ocr.transcribe('a.png', None, None, 90, 'P', 600, 'nho', image_type='gt') == ('chữ', 'gia:gia')
    assert gui == [('a.png', None, None, 90, 'P', 600, 'nho')]


def test_bot_loai_khoi_bang_thi_chan_loai_do(gui, monkeypatch):
    monkeypatch.setattr(config, 'LLM_SEND_ALLOWED', ('gcn',))
    assert llm_ocr.transcribe('a.png', image_type='gt') == (None, "chặn gửi model: loại ảnh 'gt' không có trong config.LLM_SEND_ALLOWED")
    assert llm_ocr.transcribe('a.png', image_type='gcn')[0] == 'chữ' and len(gui) == 1


def test_llm_page_dua_loai_cua_trang_xuong_moi_luot(tmp_path, monkeypatch):
    """Một trang GCN: hỏi hướng, đọc, đọc lại dòng viết tay — cả ba lượt mang loại của file; file chặn thì không lượt nào gửi."""
    from PIL import Image

    from ocr import extract
    img = tmp_path / 'p1.png'
    Image.new('RGB', (40, 40), 'white').save(img)
    goi = []

    def gia(*a, **kw):
        goi.append(kw.get('image_type'))
        return ('0' if kw.get('prompt') == llm_ocr.CORNER_PROMPT else 'Việt Yên, ngày 1 tháng 2 năm 2020\nSố vào sổ cấp GCN: CS 1'), 'gia:gia'
    monkeypatch.setattr(llm_ocr, 'transcribe', gia)
    monkeypatch.setattr(config, 'LLM_REREAD_HANDWRITING', True)
    monkeypatch.setattr(config, 'ROTATE_DETECT', 'llm')
    monkeypatch.setattr(config, 'LLM_AUTO_ROTATE', True)
    pr, _ = extract.llm_page(img, 'HS-GCN.pdf', 1, image_type='gcn')
    assert pr is not None and pr.text_focus and goi == ['gcn', 'gcn', 'gcn']


# ---------- Bước 4: file loại bị chặn ----------

def test_read_pdf_loai_bi_chan_ghi_trang_chan(tmp_path, monkeypatch, gui, caplog, capsys):
    """File loại không được gửi: không lượt nào tới model, một cảnh báo + một dòng log cho cả file, mọi trang status 'chan' (không 'loi')."""
    from PIL import Image

    from ocr import extract
    pdf = tmp_path / 'HS - GCN.pdf'
    Image.new('RGB', (60, 80), 'white').save(pdf, save_all=True, append_images=[Image.new('RGB', (60, 80), 'white')])
    monkeypatch.setattr(config, 'LLM_SEND_ALLOWED', ('gt',))
    caplog.set_level(logging.WARNING, logger='llm_ocr')
    pages = extract.read_pdf(pdf, tmp_path, engine='llm', image_type='gcn')
    ly_do = "chặn gửi model: loại ảnh 'gcn' không có trong config.LLM_SEND_ALLOWED"
    assert gui == [] and [(p.status, p.engine, p.error) for p in pages] == [('chan', 'none', ly_do)] * 2
    assert [r.getMessage() for r in caplog.records if r.name == 'llm_ocr'] == [ly_do]
    assert capsys.readouterr().out.count('không gửi model') == 1


def test_trang_chan_khong_tinh_la_chua_ocr():
    """Trang 'chan': đếm trang_chan, không vào trang_loi / trang_chua_ocr / page_pending (OCR mới không gửi lại); ghi chú hồ sơ
    "KHÔNG GỬI MODEL", không đặt "Chưa OCR xong". Câu ghi chú trùng bản Rust (banin buoc-4)."""
    import importlib
    b4 = importlib.import_module('4_ocr_processor')
    ly = "chặn gửi model: loại ảnh 'gcn' không có trong config.LLM_SEND_ALLOWED"
    hs = {'documents': [{'file': 'HS - GCN.pdf', 'loai': 'GCN', 'pages': [{'page': 1, 'status': 'chan', 'engine': 'none', 'error': ly}]}]}
    st = b4.count_page_json([hs])
    assert st['trang_chan'] == 1 and st['trang_loi'] == st['trang_chua_ocr'] == st['trang_ok'] == 0
    assert b4.page_pending(hs) == 0
    rows, issues = [{'_issues': [], '_phan_loai': 'Cần bổ sung'}], []
    b4._error_note(hs['documents'], rows, issues, True)
    msg = 'KHÔNG GỬI MODEL (loại ảnh không có trong config.LLM_SEND_ALLOWED): HS - GCN.pdf trang 1 — đọc ảnh và nhập tay'
    assert issues == [msg] and rows == [{'_issues': [msg], '_phan_loai': 'Cần bổ sung'}]
    rs = (GOC / 'rust' / 'crates' / 'banin' / 'src' / 'buoc_4' / 'ho_so.rs').read_text(encoding='utf-8')
    assert msg in rs                                                     # test Rust trang_chan_khong_phai_chua_ocr dùng đúng câu này
    assert b4.PAGE_KEYS[-1] == 'trang_chan'


# ---------- buộc liệt kê ----------
# Dò theo bí danh nhập: `from ocr import llm_ocr as L`, `import ocr.llm_ocr [as L]`, `from . import llm_ocr`, getattr(L, '…');
# nhập riêng hàm (`from ocr.llm_ocr import transcribe`) hay `import *` của llm_ocr bị cấm.

CAM_PY = {'_send_image', 'CALLERS', '_call_openai', '_call_gemini'}        # phần gửi của llm_ocr (sau cổng)


def _bi_danh(cay):
    """Tên trong tệp trỏ tới mô-đun ocr.llm_ocr: 'llm_ocr' và mọi bí danh nhập."""
    ten = {'llm_ocr'}
    for n in ast.walk(cay):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                if a.name == 'llm_ocr' or (isinstance(n, ast.Import) and a.name.endswith('.llm_ocr')):
                    ten.add(a.asname or a.name)
    return ten


def _la_mo_dun(x, ten):
    """x trỏ tới mô-đun llm_ocr: tên / bí danh, hay đường dẫn thuộc tính kết thúc .llm_ocr (ocr.llm_ocr)."""
    return (isinstance(x, ast.Name) and x.id in ten) or (isinstance(x, ast.Attribute) and x.attr == 'llm_ocr')


def _cham(cay, thuoc_tinh):
    """→ [(nút, có phải getattr)] chỗ chạm `<mô-đun llm_ocr>.<thuộc tính>` (cả getattr(L, 'tên'))."""
    ten, ra = _bi_danh(cay), []
    for n in ast.walk(cay):
        if isinstance(n, ast.Attribute) and n.attr in thuoc_tinh and _la_mo_dun(n.value, ten):
            ra.append((n, False))
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('getattr', 'setattr') and len(n.args) >= 2
              and _la_mo_dun(n.args[0], ten) and isinstance(n.args[1], ast.Constant) and n.args[1].value in thuoc_tinh):
            ra.append((n, True))
    return ra


def _nhap_rieng(cay, ten_ham):
    """Dòng `from ocr.llm_ocr import <ten_ham | *>` (kể cả `from .llm_ocr import …`)."""
    return [n.lineno for n in ast.walk(cay) if isinstance(n, ast.ImportFrom) and (n.module or '').split('.')[-1] == 'llm_ocr'
            and {a.name for a in n.names} & (set(ten_ham) | {'*'})]


def _transcribe_thieu_loai(cay):
    """→ (chỗ chạm llm_ocr.transcribe mà không ghi image_type=, nút giá trị loai_anh đã ghi)."""
    cha, sai, gia_tri = _cha(cay), [], []
    for n, la_getattr in _cham(cay, {'transcribe'}):
        p = cha.get(n)
        goi = None
        if not la_getattr and isinstance(p, ast.Call):
            la_partial = (isinstance(p.func, ast.Name) and p.func.id == 'partial') or (isinstance(p.func, ast.Attribute)
                                                                                    and p.func.attr == 'partial')
            if p.func is n or (la_partial and p.args and p.args[0] is n):
                goi = p
        v = _co_loai(goi) if goi is not None else None
        if v is None:
            sai.append(f'{n.lineno} ({_ham_chua(n, cha)})')
        else:
            gia_tri.append(v)
    sai += [f'{d} (nhập riêng transcribe)' for d in _nhap_rieng(cay, {'transcribe'})]
    return sai, gia_tri


def _tu_gui_model(cay):
    """Dòng tự chạm phần gửi model (bỏ qua cổng): phần gửi của llm_ocr qua mọi bí danh / getattr / nhập riêng, cầu Rust llm_doc_trang,
    chuỗi endpoint model."""
    sai = [n.lineno for n, _ in _cham(cay, CAM_PY)] + _nhap_rieng(cay, CAM_PY)
    for n in ast.walk(cay):
        if isinstance(n, ast.Attribute) and n.attr == 'llm_doc_trang':
            sai.append(n.lineno)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and ('/chat/completions' in n.value or ':generateContent' in n.value):
            sai.append(n.lineno)
    return sorted(sai)


@pytest.mark.parametrize('ma, thieu', [
    ('from ocr import llm_ocr as L\nL.transcribe("a")', ['2 (<mô-đun>)']),
    ('import ocr.llm_ocr\nocr.llm_ocr.transcribe("a")', ['2 (<mô-đun>)']),
    ('import ocr.llm_ocr as L\nf = L.transcribe', ['2 (<mô-đun>)']),
    ('from ocr import llm_ocr as L\ngetattr(L, "transcribe")("a", image_type="gcn")', ['2 (<mô-đun>)']),
    ('from ocr.llm_ocr import transcribe as T\nT("a")', ['1 (nhập riêng transcribe)']),
    ('from ocr.llm_ocr import *', ['1 (nhập riêng transcribe)']),
    ('import functools\nfrom ocr import llm_ocr as L\nfunctools.partial(L.transcribe, image_type="gt")', []),
    ('from ocr import llm_ocr as L\nL.transcribe("a", image_type="gt")', []),
])
def test_do_transcribe_qua_bi_danh(ma, thieu):
    """Bộ dò của test dưới bắt được mọi cách chạm tới transcribe (bí danh, đường dẫn, getattr, nhập riêng)."""
    assert _transcribe_thieu_loai(ast.parse(ma))[0] == thieu


@pytest.mark.parametrize('ma, dong', [
    ('from ocr import llm_ocr as L\nL._send_image("a")', [2]),
    ('import ocr.llm_ocr\nocr.llm_ocr.CALLERS', [2]),
    ('from ocr import llm_ocr as L\ngetattr(L, "_call_openai")', [2]),
    ('from ocr.llm_ocr import _send_image', [1]),
    ('from .llm_ocr import *', [1]),
    ('x.llm_doc_trang(1)', [1]),
    ('u = "http://h/v1/chat/completions"', [1]),
    ('from ocr import llm_ocr as L\nL.ly_do_chan("gcn")', []),
])
def test_do_tu_gui_qua_bi_danh(ma, dong):
    """Bộ dò của test_khong_mo_dun_nao_khac_tu_gui_model bắt được bí danh, getattr, nhập riêng, `import *`."""
    assert _tu_gui_model(ast.parse(ma)) == dong


def test_moi_cho_cham_transcribe_deu_ghi_loai():
    """Mọi chỗ chạm llm_ocr.transcribe trong mã nguồn (mọi bí danh): gọi thẳng có image_type=, hay partial(<transcribe>, image_type=…).
    Loại ghi chữ phải có trong config.LLM_IMAGE_KIND; mỗi dòng của bảng có ít nhất một chỗ dùng (không để dòng thừa)."""
    sai, dung = [], set()
    for ten, cay in _tep_nguon():
        if ten == 'scripts/ocr/llm_ocr.py':
            continue
        s, gt = _transcribe_thieu_loai(cay)
        sai += [f'{ten}:{x}' for x in s]
        dung |= {v.value for v in gt if isinstance(v, ast.Constant)}
    assert not sai, 'chạm llm_ocr.transcribe mà không ghi image_type=: ' + ', '.join(sai)
    # loại ghi chữ ở nơi gọi hàm chuyển tiếp (read_pdf…) và bảng loại tài liệu → loại ảnh của toa_do
    for ten, cay in _tep_nguon():
        for n in ast.walk(cay):
            if isinstance(n, ast.Call) and isinstance(v := _co_loai(n), ast.Constant):
                dung.add(v.value)
    from ocr import toa_do
    dung |= set(toa_do.LLM_IMAGE_TYPES.values())
    assert dung <= set(config.LLM_IMAGE_KIND), dung - set(config.LLM_IMAGE_KIND)
    assert set(config.LLM_IMAGE_KIND) <= dung, set(config.LLM_IMAGE_KIND) - dung


def test_duong_truyen_du_va_noi_goi_dua_loai():
    """Hàm có tham số `image_type` và đưa nó tiếp vào một lời gọi = đường truyền loại ảnh: phải khớp DUONG_TRUYEN. Mọi lời gọi các hàm đó
    trong mã nguồn phải đưa loai_anh (từ khóa, hay đủ vị trí tới tham số đó)."""
    thay, vi_tri = set(), {}
    for ten, cay in _tep_nguon():
        if ten == 'scripts/ocr/llm_ocr.py':
            continue
        for f in ast.walk(cay):
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            ts = [a.arg for a in f.args.posonlyargs + f.args.args]
            if 'image_type' not in ts + [a.arg for a in f.args.kwonlyargs]:
                continue
            dua = any(isinstance(c, ast.Call) and any(isinstance(x, ast.Name) and x.id == 'image_type'
                                                      for x in list(c.args) + [k.value for k in c.keywords])
                      for c in ast.walk(f))
            if dua:
                thay.add((ten, f.name))
                vi_tri[f.name] = ts.index('image_type') if 'image_type' in ts else None
    assert thay == DUONG_TRUYEN, (thay ^ DUONG_TRUYEN)
    sai = []
    for ten, cay in _tep_nguon():
        cha = _cha(cay)
        for n in ast.walk(cay):
            if not isinstance(n, ast.Call):
                continue
            ten_ham = n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id if isinstance(n.func, ast.Name) else None
            if ten_ham not in vi_tri:
                continue
            vt = vi_tri[ten_ham]
            if _co_loai(n) is None and not (vt is not None and len(n.args) > vt):
                sai.append(f'{ten}:{n.lineno} {ten_ham}() trong {_ham_chua(n, cha)}')
    assert not sai, 'gọi hàm chuyển tiếp loại ảnh mà không đưa loai_anh: ' + ', '.join(sai)


def test_khong_mo_dun_nao_khac_tu_gui_model():
    """Endpoint model (/chat/completions, :generateContent) và phần gửi (_send_image, CALLERS, _call_*, cầu Rust llm_doc_trang) chỉ ở
    NOI_GUI_PY — nơi khác muốn gửi ảnh phải qua llm_ocr.transcribe (có cổng). Dò qua mọi bí danh nhập, getattr và nhập riêng."""
    sai = [f'{ten}:{d}' for ten, cay in _tep_nguon() if ten not in NOI_GUI_PY for d in _tu_gui_model(cay)]
    assert not sai, sai


# Bản Rust: hàm của crate llm_ocr gửi ảnh / dựng yêu cầu gửi ảnh. `Gui::gui` (GuiHttp) gửi thẳng — tệp vừa có GuiHttp vừa gọi .gui(
# cũng tính là chỗ gửi.
GUI_RUST = ('doc_trang', 'doc_trang_dem', 'yeu_cau_doc')
FN_RUST = re.compile(r'(?m)^[ \t]*(?:pub(?:\([^)]*\))?\s+)?(?:(?:const|async|unsafe|extern\s+"[^"]*")\s+)*fn\s+\w+')


def _bo_chu_thich(rs):
    """Bỏ chú thích dòng `//` (cả `///`, `//!`): cả dòng, hay phần cuối dòng sau mã — không đụng `//` trong chuỗi (như "http://")."""
    return re.sub(r'(?m)^\s*//.*$|(?<=[;,{}()\s])//[^"\n]*$', '', rs)


def _cho_gui_rust(rs):
    """→ vị trí các lời gọi phần gửi ảnh của crate llm_ocr trong mã Rust (đã bỏ chú thích): qua đường dẫn `llm_ocr::` / bí danh
    (`use llm_ocr as x`, `use llm_ocr::{self as x}`), tên nhập trong `use llm_ocr::{…}` (kể cả `as` đổi tên), `use llm_ocr::*` rồi gọi
    tên trần; `.gui(` / `Gui::gui` trong tệp có GuiHttp. Tệp nhập phần gửi mà không thấy lời gọi → [-1] (vẫn tính là chỗ gửi)."""
    goc = {'llm_ocr'} | set(re.findall(r'\buse\s+(?:::)?llm_ocr\s+as\s+(\w+)', rs)) | set(
        re.findall(r'\buse\s+(?:::)?llm_ocr::\{[^;]*?\bself\s+as\s+(\w+)', rs))
    g = '|'.join(map(re.escape, sorted(goc)))
    ham, nhap = set(GUI_RUST), False
    for u in re.findall(rf'\buse\s+(?:::)?(?:{g})\b[^;]*;', rs):
        for h in GUI_RUST:
            if re.search(rf'\b{h}\b', u):
                nhap = True
                ham |= set(re.findall(rf'\b{h}\s+as\s+(\w+)', u))
        if re.search(r'::\s*\*', u):
            nhap = True
    ten = '|'.join(sorted(ham))
    vt = [m.start() for m in re.finditer(rf'(?:\b(?:{g})::(?:\w+::)*)?\b(?:{ten})\s*\(', rs)
          if nhap or re.match(rf'(?:{g})::', rs[m.start():])]
    if 'GuiHttp' in rs:
        vt += [m.start() for m in re.finditer(r'\.gui\s*\(|\bGui::gui\b', rs)]
    return sorted(vt) or ([-1] if nhap else [])


def _than_ham(rs, vi_tri):
    """Phần thân hàm chứa vị trí (từ dòng `fn` gần nhất phía trên — kể cả `pub fn`, `pub(crate) fn`, hàm thụt lề trong impl)."""
    ds = [m.start() for m in FN_RUST.finditer(rs, 0, max(vi_tri, 0))]
    return rs[ds[-1]:vi_tri] if ds else rs[:vi_tri]


@pytest.mark.parametrize('rs, so', [
    ('use llm_ocr::doc_trang;\nfn a() { doc_trang(x); }', 1),
    ('use llm_ocr::{anh::{LoiAnh}, doc_trang_dem as d};\nfn a() { d(x); }', 1),
    ('use ::llm_ocr as x;\nfn a() { x::doc_trang(y); }', 1),
    ('use llm_ocr::{self as k};\nfn a() { k::yeu_cau_doc(y); }', 1),
    ('use llm_ocr::*;\nfn a() { yeu_cau_doc(y); }', 1),
    ('use llm_ocr::GuiHttp;\nfn a() { GuiHttp.gui(y); }', 1),
    ('fn a() { llm_ocr::doc_trang(y); }', 1),
    ('// llm_ocr::doc_trang(y)\nfn doc_trang(a: u8) {}\nfn b() { doc_trang(1); }', 0),
    ('use llm_ocr::{GuiHttp, thu_model};\nfn a() { let u = "http://x"; thu_model(&d, 1.0, &GuiHttp); }', 0),
])
def test_do_cho_gui_rust(rs, so):
    """Bộ dò của test dưới bắt được bí danh, đổi tên, `use …::*`, GuiHttp.gui; bỏ qua chú thích và hàm cùng tên của crate khác."""
    assert len([v for v in _cho_gui_rust(_bo_chu_thich(rs)) if v >= 0]) == so


@pytest.mark.parametrize('rs, kiem', [
    ('fn a() { ly_do_chan(x); }\npub fn b() { doc_trang_dem(y); }', False),
    ('impl X {\n    pub(crate) fn b(&self) {\n        ly_do_chan(x);\n        doc_trang_dem(y);\n    }\n}', True),
    ('fn a() {\n    ly_do_chan(x);\n}\n    fn b() { doc_trang_dem(y); }', False),
])
def test_than_ham_rust(rs, kiem):
    """Thân hàm tìm từ `fn` gần nhất kể cả `pub fn` / hàm thụt lề — không lấy nhầm hàm phía trên có ly_do_chan."""
    assert ('ly_do_chan(' in _than_ham(rs, rs.index('doc_trang_dem('))) == kiem


def test_ban_rust_send_image_chi_o_cho_da_liet_ke():
    """rust/crates: gọi phần gửi ảnh của crate llm_ocr (GUI_RUST, GuiHttp.gui) ngoài crate đó chỉ ở NOI_GUI_RUST; chỗ không qua cầu
    Python (banin buoc-4) kiểm ly_do_chan trong cùng hàm, trước mọi lời gọi gửi."""
    goc = GOC / 'rust' / 'crates'
    thay = {}
    for p in sorted(goc.rglob('*.rs')):
        ten = p.relative_to(goc).as_posix()
        if ten.startswith('llm_ocr/'):
            continue
        rs = _bo_chu_thich(p.read_text(encoding='utf-8'))
        if vt := _cho_gui_rust(rs):
            thay[ten] = (rs, vt)
    assert set(thay) == set(NOI_GUI_RUST), set(thay) ^ set(NOI_GUI_RUST)
    for ten, tu_kiem in NOI_GUI_RUST.items():
        if not tu_kiem:
            continue
        rs, vt = thay[ten]
        for v in vt:
            assert v >= 0 and 'ly_do_chan(' in _than_ham(rs, v), \
                f'{ten}:{rs.count(chr(10), 0, max(v, 0)) + 1}: gửi model mà hàm không kiểm ly_do_chan trước'
