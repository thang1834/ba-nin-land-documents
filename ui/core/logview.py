"""
Dựng HTML cho khung log của trang Chạy bước (thuần Python, test bằng pytest).

- Tô màu từng dòng theo loại (bước, lỗi, cảnh báo, xong…).
- Bước 4 chạy nhiều hồ sơ song song nên dòng "· <file> trang n: …" của các hồ sơ xen kẽ nhau; ở đây gom mọi dòng
  của một hồ sơ (số trang cần đọc, trang đã đọc / không đọc được, dòng ✗ "K/N trang chưa OCR — nguyên nhân", dòng • tổng kết) vào
  một khối <details> thu gọn, tiêu đề là dòng tổng kết của hồ sơ đó kèm "(K/N trang chưa OCR — nguyên nhân)", hoặc "đang đọc… x/y
  trang, z trang lỗi" khi chưa xong (31/10/2026). Sau khối không thêm dòng xuống (trong pre-wrap thành một dòng trống).
- Danh sách đủ dưới một dòng ⚠ (dòng mở đầu '↳', Bước 5: mã tờ-thửa không có trong sổ, dòng thiếu V/W, ID dòng trùng…) gom vào
  khối <details> thu gọn, tiêu đề là dòng ⚠ kèm số mục (02/11/2026).
- Nút tải log (ten_tai / noi_dung_tai): file .txt UTF-8 có BOM, đọc lúc bấm.
- Khung log hiển thị trong iframe (ui/trang/nhung.py: st.iframe, bản cũ components.html) kèm JS nhỏ: nhớ vị trí cuộn và khối nào đang mở trong
  sessionStorage, nên mỗi lần log làm mới (1 s/lần) không nhảy về đầu; đang ở cuối thì tự theo dòng mới.
"""

import html
import re
from pathlib import Path

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path)
from ocr import ingest

CSS = """
<style>
html,body{margin:0;padding:0;background:#0f172a}
.gtdd-log{font-family:Consolas,'Cascadia Mono',monospace;font-size:13px;line-height:1.45;background:#0f172a;color:#e2e8f0;
  padding:12px 14px;border-radius:8px;height:calc(100vh - 6px);box-sizing:border-box;overflow:auto;white-space:pre-wrap;word-break:break-word}
.gtdd-log .ok{color:#4ade80}.gtdd-log .warn{color:#fbbf24}.gtdd-log .err{color:#f87171;font-weight:600}
.gtdd-log .step{color:#7dd3fc;font-weight:700}.gtdd-log .rule{color:#475569}.gtdd-log .dim{color:#64748b}
.gtdd-log .done{color:#a7f3d0;font-weight:700}.gtdd-log .bullet{color:#cbd5e1}.gtdd-log .run{color:#94a3b8;font-style:italic}
.gtdd-log details{margin:0}.gtdd-log details .page{display:block;padding-left:22px;color:#94a3b8}
.gtdd-log summary{cursor:pointer;list-style:none}.gtdd-log summary::before{content:'▸ ';color:#64748b}
.gtdd-log details[open]>summary::before{content:'▾ '}
</style>
"""

JS = """
<script>
(function(){
  var el=document.getElementById('gtdd-log'); if(!el) return;
  var K='gtdd_log_view', st={};
  try{ st=JSON.parse(sessionStorage.getItem(K)||'{}'); }catch(e){}
  var open=st.open||{};
  el.querySelectorAll('details[data-k]').forEach(function(d){ if(open[d.dataset.k]) d.open=true; });
  if(st.follow===false && typeof st.top==='number') el.scrollTop=st.top; else el.scrollTop=el.scrollHeight;
  function save(){
    var atBottom=(el.scrollHeight-el.scrollTop-el.clientHeight)<40, o={};
    el.querySelectorAll('details[data-k]').forEach(function(d){ if(d.open) o[d.dataset.k]=1; });
    try{ sessionStorage.setItem(K, JSON.stringify({top:el.scrollTop, follow:atBottom, open:o})); }catch(e){}
  }
  el.addEventListener('scroll', save);
  el.querySelectorAll('details').forEach(function(d){ d.addEventListener('toggle', save); });
})();
</script>
"""

NOISE = ('UserWarning', 'warn(msg)', 'Multiple definitions in dictionary', 'site-packages')

PAGE_RE = re.compile(r'^\s*· (?P<file>.+?\.pdf) trang \d+: ')              # extract.llm_page: trang đọc được / "✗ LLM không đọc được"
START_RE = re.compile(r'^\s*· (?P<ma>.+?): (?P<n>\d+) trang cần đọc')          # process_ho_so: tổng số trang của hồ sơ
ERR_RE = re.compile(r'^\s*✗ (?P<ma>[^:\[]+?): (?P<k>\d+)/(?P<n>\d+) trang chưa OCR(?P<tail>.*)$')  # dong_loi_ho_so: một dòng / hồ sơ
DONE_RE = re.compile(r'^\s*• \[\d+/\d+\] (?P<ma>.+?): GCN \d+ file')         # _done: hồ sơ xong


def classify(line):
    s = line.strip()
    if not s:
        return 'dim'
    if any(n in line for n in NOISE):
        return 'dim'
    if s.startswith('↳'):
        return 'sub'
    if s.startswith('✗') or 'Traceback' in s or s.startswith('Error') or 'CHƯA ĐẠT' in s:
        return 'err'
    if s.startswith('⚠'):
        return 'warn'
    if s.startswith('✓') or s.startswith('✅'):
        return 'ok'
    if s.startswith('⏱'):
        return 'done'
    if s.startswith('[') and ']' in s:
        return 'step'
    if s.startswith('===') or s.startswith('---'):
        return 'rule'
    if s.startswith('•') or s.startswith('-') or s.startswith('📁') or s.startswith('📄') or s.startswith('📊'):
        return 'bullet'
    return ''


def _ma_cua_dong(line):
    """Mã hồ sơ của một dòng log thuộc về một hồ sơ → (mã, loại): 'done' tổng kết, 'err' dòng ✗ của hồ sơ, 'start' số trang cần đọc,
    'page' trang đọc được, 'page_loi' trang không đọc được; (None, None) nếu dòng chung."""
    m = DONE_RE.match(line)
    if m:
        return m.group('ma').strip(), 'done'
    m = ERR_RE.match(line)
    if m:
        return m.group('ma').strip(), 'err'
    m = PAGE_RE.match(line)
    if m:
        ma, _, _, _ = ingest.parse_name(m.group('file').strip())
        if ma:
            return ma, 'page_loi' if '✗' in line[m.end():] else 'page'
    m = START_RE.match(line)
    if m:
        return m.group('ma').strip(), 'start'
    return None, None


def nhom_ho_so(lines):
    """Gom dòng theo hồ sơ. Trả danh sách phần tử theo thứ tự xuất hiện:
    ('line', text) cho dòng chung; ('group', {'ma', 'lines': [(loai, text)…], 'done': text|None, 'pages': trang đọc được, 'loi': trang
    không đọc được, 'tong': số trang cần đọc|None, 'err': K của dòng ✗, 'err_tail': "K/N trang chưa OCR — nguyên nhân"}) đặt tại vị
    trí dòng đầu tiên của hồ sơ đó."""
    items, groups = [], {}
    for ln in lines:
        ma, loai = _ma_cua_dong(ln)
        if ma is None:
            items.append(('line', ln))
            continue
        g = groups.get(ma)
        if g is None:
            g = groups[ma] = {'ma': ma, 'lines': [], 'done': None, 'pages': 0, 'loi': 0, 'tong': None, 'err': 0, 'err_tail': ''}
            items.append(('group', g))
        if loai == 'done':
            g['done'] = ln
            continue
        g['lines'].append((loai, ln))
        if loai == 'err':
            m = ERR_RE.match(ln)
            g['err'], g['err_tail'] = int(m.group('k')), f'{m.group("k")}/{m.group("n")} trang chưa OCR{m.group("tail").rstrip()}'
        elif loai == 'start':
            g['tong'] = int(START_RE.match(ln).group('n'))
        else:
            g['pages' if loai == 'page' else 'loi'] += 1
    return items


def _span(ln):
    cls = classify(ln)
    return f'<span class="{cls}">{html.escape(ln)}</span>' if cls else html.escape(ln)


def _group_html(g):
    if not g['done'] and all(loai == 'err' for loai, _ in g['lines']):    # chỉ có dòng ✗ (lọc "Chỉ cảnh báo & lỗi"): dòng thường,
        return '\n'.join(_span(ln) for _, ln in g['lines'])                # không khối "đang đọc… 0 trang"
    loi = f' <span class="err">({html.escape(g["err_tail"])})</span>' if g['err'] else ''
    if g['done']:
        title = _span(g['done'].strip()) + loi
    else:
        x = g['pages'] + g['loi']
        title = (f'<span class="run">• {html.escape(g["ma"])}: đang đọc… {x}' + (f'/{g["tong"]}' if g['tong'] is not None else '')
                 + ' trang</span>' + (f'<span class="err">, {g["loi"]} trang lỗi</span>' if g['loi'] else '') + loi)
    body = '\n'.join(f'<span class="page {"err" if loai in ("err", "page_loi") else ""}">{html.escape(ln.strip())}</span>'
                     for loai, ln in g['lines'])
    return f'<details data-k="{html.escape(g["ma"], quote=True)}"><summary>{title}</summary>{body}</details>'


def chi_canh_bao(text):
    """Bộ lọc "Chỉ cảnh báo & lỗi": giữ dòng bước / lỗi / cảnh báo / xong; dòng '↳' giữ khi dòng nó thuộc về được giữ (danh sách dưới
    dòng ⚠ còn đủ, dưới dòng '-' thường thì ẩn theo — không bám nhầm vào dòng ⚠ trước đó)."""
    out, giu = [], False
    for ln in text.split('\n'):
        loai = classify(ln)
        if loai == 'sub':
            if giu:
                out.append(ln)
            continue
        giu = loai in ('err', 'warn', 'step', 'ok', 'done')
        if giu:
            out.append(ln)
    return '\n'.join(out)


def nhom_chi_tiet(items):
    """Dòng '↳ …' (danh sách đủ dưới một dòng ⚠ của Bước 5: mã tờ-thửa không có trong sổ, ID dòng trùng…) gom vào khối thu gọn của
    dòng chung ngay trên: ('list', {'dau': dòng trên, 'con': [dòng ↳…]}). Dòng ↳ không có dòng chung ngay trên giữ là dòng thường."""
    out = []
    for kind, val in items:
        if kind == 'line' and val.lstrip().startswith('↳') and out and out[-1][0] in ('line', 'list'):
            if out[-1][0] == 'line':
                out[-1] = ('list', {'dau': out[-1][1], 'con': []})
            out[-1][1]['con'].append(val)
        else:
            out.append((kind, val))
    return out


def _list_html(g):
    title = _span(g['dau'].strip()) + f' <span class="dim">({len(g["con"])} mục — bấm ▸ để xem)</span>'
    body = '\n'.join(f'<span class="page">{html.escape(ln.strip())}</span>' for ln in g['con'])
    return f'<details data-k="{html.escape("ds:" + g["dau"].strip()[:120], quote=True)}"><summary>{title}</summary>{body}</details>'


def ten_tai(path, mac_dinh='log.txt'):
    """Tên file log khi tải về máy: đuôi .txt (người dùng yêu cầu 31/10/2026 — mở thẳng bằng Notepad); file trên đĩa giữ tên .log."""
    return Path(path).with_suffix('.txt').name if path else mac_dinh


def noi_dung_tai(path, dang_ghi=''):
    """Nội dung nút tải log — gọi LÚC BẤM (download_button nhận hàm), không phải lúc vẽ trang: trước 31/10/2026 nút đọc file khi vẽ cả
    trang, nằm ngoài fragment log tự làm mới nên bấm ▶ Chạy xong tải ngay ra file trắng. dang_ghi: log trong bộ nhớ của bộ chạy khi
    path là log của việc hiện tại (runner chỉ ghi đĩa qua bộ đệm, file có thể chậm vài KB) — lấy bản có nhiều dòng hơn. File mất giữa
    chừng → một dòng báo, không vỡ trang. → bytes UTF-8 có BOM để Notepad đọc đúng dấu tiếng Việt."""
    try:
        text = Path(path).read_text(encoding='utf-8', errors='replace') if path else ''
    except OSError as e:
        text = f'(không đọc được file log {Path(path).name}: {type(e).__name__})\n'
    if dang_ghi and dang_ghi.count('\n') + 1 >= text.count('\n'):
        text = dang_ghi + '\n'
    return ('\ufeff' + text.lstrip('\ufeff')).encode('utf-8')


def render(text, hide_noise=True, gom_ho_so=True):
    """HTML đầy đủ (CSS + khung + JS) để nhúng vào iframe (ui/trang/nhung.py)."""
    lines = text.split('\n') if text else ['(chưa có)']
    if hide_noise:
        lines = [ln for ln in lines if not (classify(ln) == 'dim' and ln.strip())]
    out = []
    for kind, val in nhom_chi_tiet(nhom_ho_so(lines) if gom_ho_so else [('line', ln) for ln in lines]):
        out.append(_group_html(val) if kind == 'group' else _list_html(val) if kind == 'list' else _span(val))
    return CSS + '<div id="gtdd-log" class="gtdd-log">' + '\n'.join(out).replace('</details>\n', '</details>') + '</div>' + JS
