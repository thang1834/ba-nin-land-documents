"""
Dựng HTML cho khung log của trang Chạy bước (thuần Python, test bằng pytest).

- Tô màu từng dòng theo loại (bước, lỗi, cảnh báo, xong…).
- Bước 4 chạy nhiều hồ sơ song song nên dòng "· <file> trang n: …" của các hồ sơ xen kẽ nhau; ở đây gom mọi dòng
  của một hồ sơ (trang đã đọc, dòng ✗, dòng • tổng kết) vào một khối <details> thu gọn, tiêu đề là dòng tổng kết
  của hồ sơ đó (hoặc "đang đọc… k trang" khi chưa xong).
- Khung log hiển thị trong iframe (ui/trang/nhung.py: st.iframe, bản cũ components.html) kèm JS nhỏ: nhớ vị trí cuộn và khối nào đang mở trong
  sessionStorage, nên mỗi lần log làm mới (1 s/lần) không nhảy về đầu; đang ở cuối thì tự theo dòng mới.
"""

import html
import re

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

PAGE_RE = re.compile(r'^\s*· (?P<file>.+?\.pdf) trang \d+: ')              # extract.llm_page / ocr từng trang
ERR_RE = re.compile(r'^\s*✗ (?P<ma>[^:]+): (?P<file>.+?\.pdf) trang \d+')  # process_ho_so: trang chưa OCR
DONE_RE = re.compile(r'^\s*• \[\d+/\d+\] (?P<ma>.+?): GCN \d+ file')         # _done: hồ sơ xong


def classify(line):
    s = line.strip()
    if not s:
        return 'dim'
    if any(n in line for n in NOISE):
        return 'dim'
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
    """Mã hồ sơ của một dòng log thuộc về một hồ sơ (trang đã đọc / lỗi trang / tổng kết hồ sơ); None nếu dòng chung."""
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
            return ma, 'page'
    return None, None


def nhom_ho_so(lines):
    """Gom dòng theo hồ sơ. Trả danh sách phần tử theo thứ tự xuất hiện:
    ('line', text) cho dòng chung; ('group', {'ma', 'lines': [(loai, text)…], 'done': text|None, 'err': n, 'pages': n})
    đặt tại vị trí dòng đầu tiên của hồ sơ đó."""
    items, groups = [], {}
    for ln in lines:
        ma, loai = _ma_cua_dong(ln)
        if ma is None:
            items.append(('line', ln))
            continue
        g = groups.get(ma)
        if g is None:
            g = groups[ma] = {'ma': ma, 'lines': [], 'done': None, 'err': 0, 'pages': 0}
            items.append(('group', g))
        if loai == 'done':
            g['done'] = ln
        else:
            g['lines'].append((loai, ln))
            g['pages' if loai == 'page' else 'err'] += 1
    return items


def _span(ln):
    cls = classify(ln)
    return f'<span class="{cls}">{html.escape(ln)}</span>' if cls else html.escape(ln)


def _group_html(g):
    if g['done']:
        title = _span(g['done'].strip())
        if g['err']:
            title += f' <span class="err">({g["err"]} trang chưa OCR)</span>'
    else:
        title = (f'<span class="run">• {html.escape(g["ma"])}: đang đọc… {g["pages"]} trang xong</span>'
                 + (f' <span class="err">({g["err"]} trang chưa OCR)</span>' if g['err'] else ''))
    body = '\n'.join(f'<span class="page {"err" if loai == "err" else ""}">{html.escape(ln.strip())}</span>' for loai, ln in g['lines'])
    return f'<details data-k="{html.escape(g["ma"], quote=True)}"><summary>{title}</summary>{body}</details>'


def render(text, hide_noise=True, gom_ho_so=True):
    """HTML đầy đủ (CSS + khung + JS) để nhúng vào iframe (ui/trang/nhung.py)."""
    lines = text.split('\n') if text else ['(chưa có)']
    if hide_noise:
        lines = [ln for ln in lines if not (classify(ln) == 'dim' and ln.strip())]
    out = []
    for kind, val in (nhom_ho_so(lines) if gom_ho_so else [('line', ln) for ln in lines]):
        out.append(_group_html(val) if kind == 'group' else _span(val))
    return CSS + '<div id="gtdd-log" class="gtdd-log">' + '\n'.join(out) + '</div>' + JS
