"""Bảng loại ảnh được gửi model OCR (BM-10, 01/12/2026): config.LLM_LOAI_ANH / LLM_DUOC_GUI — cột "Dữ liệu ra ngoài máy" của
docs/bao-mat-luu-tru.md mục 7. llm_ocr.transcribe chỉ gửi khi loai_anh= có trong LLM_DUOC_GUI; không ghi loại / loại không được phép thì
không gửi gì, ghi cảnh báo, trả (None, lý do).

Buộc liệt kê (như test_cau_sql_rust): mọi chỗ trong mã nguồn chạm tới llm_ocr.transcribe phải ghi loai_anh=; hàm chuyển tiếp loại ảnh
(nhận `loai_anh` rồi đưa xuống transcribe) phải có trong DUONG_TRUYEN và mọi nơi gọi chúng phải đưa loai_anh; không mô-đun nào khác tự gửi tới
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
# Hàm nhận `loai_anh` rồi đưa xuống llm_ocr.transcribe (hay hàm khác trong bảng này): (tệp, tên hàm). Thêm đường gọi model kiểu mới mà
# không ghi vào đây thì test_duong_truyen_du đỏ.
DUONG_TRUYEN = {
    ('scripts/ocr/extract.py', '_detect_rotation_llm'),
    ('scripts/ocr/extract.py', 'detect_rotation'),
    ('scripts/ocr/extract.py', 'llm_page'),
    ('scripts/ocr/extract.py', 'read_pdf'),
    ('scripts/ocr/toa_do.py', 'hop_llm'),
}
# Chỉ hai tệp này được chạm phần gửi (endpoint, _gui_anh, CALLERS, cầu Rust llm_doc_trang)
NOI_GUI_PY = {'scripts/ocr/llm_ocr.py', 'scripts/llm_rust.py'}
# Bản Rust: chỗ gọi doc_trang / doc_trang_dem ngoài crate llm_ocr → có tự kiểm cổng không (False: cầu Python, đã qua cổng của
# transcribe bản Python)
NOI_GUI_RUST = {'banin/src/buoc_4/trang.rs': True, 'py/src/llm.rs': False}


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
    return next((k.value for k in call.keywords if k.arg == 'loai_anh'), None)


# ---------- bảng ----------

def test_bang_mac_dinh_cho_phep_du_nhu_truoc():
    """Mặc định không chặn thêm gì so với trước BM-10: mọi loại trong bảng đều được gửi; LLM_DUOC_GUI chỉ gồm khóa của bảng."""
    assert set(config.LLM_DUOC_GUI) == set(config.LLM_LOAI_ANH) == {'gcn', 'gt', 'don', 'phieu_ke_thua'}
    assert len(config.LLM_DUOC_GUI) == len(set(config.LLM_DUOC_GUI))
    assert all(isinstance(v, str) and v for v in config.LLM_LOAI_ANH.values())


def test_hang_rust_khop_config():
    """rust/crates/llm_ocr: LLM_DUOC_GUI trùng config, câu lý do chặn trùng từng ký tự bản Python."""
    rs = (GOC / 'rust' / 'crates' / 'llm_ocr' / 'src' / 'lib.rs').read_text(encoding='utf-8')
    m = re.search(r'pub const LLM_DUOC_GUI: &\[&str\] = &\[([^\]]*)\];', rs)
    assert m and re.findall(r'"([^"]*)"', m.group(1)) == list(config.LLM_DUOC_GUI)
    assert llm_ocr.ly_do_chan(None) in rs
    assert llm_ocr.ly_do_chan('X').replace("'X'", "'{l}'") in rs


# ---------- cổng ----------

@pytest.fixture
def gui(monkeypatch):
    goi = []
    monkeypatch.setattr(llm_ocr, '_gui_anh', lambda *a: (goi.append(a), ('chữ', 'gia:gia'))[1])
    return goi


@pytest.mark.parametrize('loai', [None, '', 'so_do'])
def test_khong_loai_hay_loai_la_thi_chan(gui, caplog, loai):
    caplog.set_level(logging.WARNING, logger='llm_ocr')
    log = []
    chu, ly_do = llm_ocr.transcribe('a.png', log=log, prompt='P', loai_anh=loai)
    assert chu is None and ly_do.startswith('chặn gửi model: ') and gui == []
    assert log == [[ly_do]]
    assert [r.getMessage() for r in caplog.records if r.name == 'llm_ocr'] == [ly_do]
    assert 'a.png' not in ly_do                                 # nhật ký không mang tên tệp / chữ
    assert llm_ocr.nguyen_nhan(ly_do) == 'khac'                 # log Bước 4: "lỗi khác: chặn gửi model…"


def test_loai_duoc_phep_thi_gui_nguyen_tham_so(gui):
    assert llm_ocr.transcribe('a.png', None, None, 90, 'P', 600, 'nho', loai_anh='gt') == ('chữ', 'gia:gia')
    assert gui == [('a.png', None, None, 90, 'P', 600, 'nho')]


def test_bot_loai_khoi_bang_thi_chan_loai_do(gui, monkeypatch):
    monkeypatch.setattr(config, 'LLM_DUOC_GUI', ('gcn',))
    assert llm_ocr.transcribe('a.png', loai_anh='gt') == (None, "chặn gửi model: loại ảnh 'gt' không có trong config.LLM_DUOC_GUI")
    assert llm_ocr.transcribe('a.png', loai_anh='gcn')[0] == 'chữ' and len(gui) == 1


def test_llm_page_dua_loai_cua_trang_xuong_moi_luot(tmp_path, monkeypatch):
    """Một trang GCN: hỏi hướng, đọc, đọc lại dòng viết tay — cả ba lượt mang loại của file; file chặn thì không lượt nào gửi."""
    from PIL import Image

    from ocr import extract
    img = tmp_path / 'p1.png'
    Image.new('RGB', (40, 40), 'white').save(img)
    goi = []

    def gia(*a, **kw):
        goi.append(kw.get('loai_anh'))
        return ('0' if kw.get('prompt') == llm_ocr.PROMPT_GOC else 'Việt Yên, ngày 1 tháng 2 năm 2020\nSố vào sổ cấp GCN: CS 1'), 'gia:gia'
    monkeypatch.setattr(llm_ocr, 'transcribe', gia)
    monkeypatch.setattr(config, 'LLM_DOC_LAI_VIET_TAY', True)
    monkeypatch.setattr(config, 'ROTATE_DETECT', 'llm')
    monkeypatch.setattr(config, 'LLM_AUTO_ROTATE', True)
    pr, _ = extract.llm_page(img, 'HS-GCN.pdf', 1, loai_anh='gcn')
    assert pr is not None and pr.text_focus and goi == ['gcn', 'gcn', 'gcn']


# ---------- buộc liệt kê ----------

def test_moi_cho_cham_transcribe_deu_ghi_loai():
    """Mọi tham chiếu llm_ocr.transcribe trong mã nguồn: gọi thẳng có loai_anh=, hay partial(llm_ocr.transcribe, loai_anh=…). Loại ghi chữ
    phải có trong config.LLM_LOAI_ANH; mỗi dòng của bảng có ít nhất một chỗ dùng (không để dòng thừa)."""
    sai, dung = [], set()
    for ten, cay in _tep_nguon():
        if ten == 'scripts/ocr/llm_ocr.py':
            continue
        cha = _cha(cay)
        for n in ast.walk(cay):
            if not (isinstance(n, ast.Attribute) and n.attr == 'transcribe' and isinstance(n.value, ast.Name)
                    and n.value.id == 'llm_ocr'):
                continue
            p = cha.get(n)
            goi = p if isinstance(p, ast.Call) and (p.func is n or (p.args and p.args[0] is n and isinstance(p.func, ast.Name)
                                                                     and p.func.id == 'partial')) else None
            v = _co_loai(goi) if goi is not None else None
            if v is None:
                sai.append(f'{ten}:{n.lineno} ({_ham_chua(n, cha)})')
            elif isinstance(v, ast.Constant):
                dung.add(v.value)
    assert not sai, 'chạm llm_ocr.transcribe mà không ghi loai_anh=: ' + ', '.join(sai)
    # loại ghi chữ ở nơi gọi hàm chuyển tiếp (read_pdf…) và bảng loại tài liệu → loại ảnh của toa_do
    for ten, cay in _tep_nguon():
        for n in ast.walk(cay):
            if isinstance(n, ast.Call) and isinstance(v := _co_loai(n), ast.Constant):
                dung.add(v.value)
    from ocr import toa_do
    dung |= set(toa_do.LOAI_ANH_LLM.values())
    assert dung <= set(config.LLM_LOAI_ANH), dung - set(config.LLM_LOAI_ANH)
    assert set(config.LLM_LOAI_ANH) <= dung, set(config.LLM_LOAI_ANH) - dung


def test_duong_truyen_du_va_noi_goi_dua_loai():
    """Hàm có tham số `loai_anh` và đưa nó tiếp vào một lời gọi = đường truyền loại ảnh: phải khớp DUONG_TRUYEN. Mọi lời gọi các hàm đó
    trong mã nguồn phải đưa loai_anh (từ khóa, hay đủ vị trí tới tham số đó)."""
    thay, vi_tri = set(), {}
    for ten, cay in _tep_nguon():
        if ten == 'scripts/ocr/llm_ocr.py':
            continue
        for f in ast.walk(cay):
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            ts = [a.arg for a in f.args.posonlyargs + f.args.args]
            if 'loai_anh' not in ts + [a.arg for a in f.args.kwonlyargs]:
                continue
            dua = any(isinstance(c, ast.Call) and any(isinstance(x, ast.Name) and x.id == 'loai_anh'
                                                      for x in list(c.args) + [k.value for k in c.keywords])
                      for c in ast.walk(f))
            if dua:
                thay.add((ten, f.name))
                vi_tri[f.name] = ts.index('loai_anh') if 'loai_anh' in ts else None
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
    """Endpoint model (/chat/completions, :generateContent) và phần gửi (_gui_anh, CALLERS, _call_*, cầu Rust llm_doc_trang) chỉ ở
    NOI_GUI_PY — nơi khác muốn gửi ảnh phải qua llm_ocr.transcribe (có cổng)."""
    cam = {'_gui_anh', 'CALLERS', '_call_openai', '_call_gemini'}           # thuộc tính của llm_ocr
    sai = []
    for ten, cay in _tep_nguon():
        if ten in NOI_GUI_PY:
            continue
        for n in ast.walk(cay):
            if isinstance(n, ast.Attribute) and (n.attr == 'llm_doc_trang' or n.attr in cam and isinstance(n.value, ast.Name)
                                                 and n.value.id == 'llm_ocr'):
                sai.append(f'{ten}:{n.lineno}')
            if isinstance(n, (ast.Import, ast.ImportFrom)) and isinstance(n, ast.ImportFrom) and n.module == 'ocr.llm_ocr'                     and {a.name for a in n.names} & (cam | {'transcribe'}):
                sai.append(f'{ten}:{n.lineno} (nhập riêng phần gửi / transcribe — dùng llm_ocr.transcribe)')
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and ('/chat/completions' in n.value
                                                                            or ':generateContent' in n.value):
                sai.append(f'{ten}:{n.lineno}')
    assert not sai, sai


def test_ban_rust_gui_anh_chi_o_cho_da_liet_ke():
    """rust/crates: gọi doc_trang / doc_trang_dem ngoài crate llm_ocr chỉ ở NOI_GUI_RUST; chỗ không qua cầu Python (banin buoc-4)
    kiểm ly_do_chan trong cùng hàm gửi, trước doc_trang_dem."""
    goc = GOC / 'rust' / 'crates'
    thay = {}
    for p in sorted(goc.rglob('*.rs')):
        ten = p.relative_to(goc).as_posix()
        if ten.startswith('llm_ocr/'):
            continue
        rs = p.read_text(encoding='utf-8')
        # doc_trang của crate llm_ocr (không phải hàm cùng tên của crate khác): gọi qua đường dẫn, hay nhập trong `use llm_ocr::{…}`
        if re.search(r'(?:\bllm_ocr|\bl)::doc_trang', rs) or any(re.search(r'\bdoc_trang(?:_dem)?\b', b)
                                                                for b in re.findall(r'use llm_ocr::\{([^}]*)\}', rs)):
            thay[ten] = rs
    assert set(thay) == set(NOI_GUI_RUST), set(thay) ^ set(NOI_GUI_RUST)
    for ten, tu_kiem in NOI_GUI_RUST.items():
        if not tu_kiem:
            continue
        rs = thay[ten]
        for m in re.finditer(r'\bdoc_trang_dem\s*\(', rs):
            than = rs[rs.rfind('\nfn ', 0, m.start()):m.start()]
            assert 'ly_do_chan(' in than, f'{ten}: gửi doc_trang_dem mà hàm không kiểm ly_do_chan'
