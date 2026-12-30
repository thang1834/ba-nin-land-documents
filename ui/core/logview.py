"""
Phân loại / gom dòng log của trang Chạy bước (thuần Python, test bằng pytest). Máy chủ giao diện dùng classify, _record_code_of_line, ERR_RE,
START_RE (ui/api/viec.py dong_log) và download_file_name / download_content; khung log của SPA gom dòng bằng bản TypeScript
(ui/web/src/components/chung/nhom-log.ts). render dựng HTML tĩnh của khung log cũ (giao diện Streamlit, đã bỏ 11/11/2026).

- Tô màu từng dòng theo loại (bước, lỗi, cảnh báo, xong…).
- Bước 4 chạy nhiều hồ sơ song song nên dòng "· <file> trang n: …" của các hồ sơ xen kẽ nhau; ở đây gom mọi dòng
  của một hồ sơ (số trang cần đọc, trang đã đọc / không đọc được, dòng ✗ "K/N trang chưa OCR — nguyên nhân", dòng • tổng kết) vào
  một khối <details> thu gọn, tiêu đề là dòng tổng kết của hồ sơ đó kèm "(K/N trang chưa OCR — nguyên nhân)", hoặc "đang đọc… x/y
  trang, z trang lỗi" khi chưa xong (31/10/2026). Sau khối không thêm dòng xuống (trong pre-wrap thành một dòng trống).
- Danh sách đủ dưới một dòng ⚠ (dòng mở đầu '↳', Bước 5: mã tờ-thửa không có trong sổ, dòng thiếu V/W, ID dòng trùng…) gom vào
  khối <details> thu gọn, tiêu đề là dòng ⚠ kèm số mục (02/11/2026).
- Nút tải log (download_file_name / download_content): file .txt UTF-8 có BOM, đọc lúc bấm.
- render: HTML đầy đủ kèm JS nhỏ nhớ vị trí cuộn và khối nào đang mở trong sessionStorage (khung iframe của giao diện cũ).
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
START_RE = re.compile(r'^\s*· (?P<ma>.+?): (?P<n>\d+) trang cần đọc')          # process_dossier: tổng số trang của hồ sơ
ERR_RE = re.compile(r'^\s*✗ (?P<ma>[^:\[]+?): (?P<k>\d+)/(?P<n>\d+) trang chưa OCR(?P<tail>.*)$')  # row_error_dossier: một dòng / hồ sơ
DONE_RE = re.compile(r'^\s*• \[\d+/\d+\] (?P<ma>.+?): GCN \d+ file')         # _done: hồ sơ xong


def classify(line):
    stripped = line.strip()
    if not stripped:
        return 'dim'
    if any(noise in line for noise in NOISE):
        return 'dim'
    if stripped.startswith('↳'):
        return 'sub'
    if stripped.startswith('✗') or 'Traceback' in stripped or stripped.startswith('Error') or 'CHƯA ĐẠT' in stripped:
        return 'err'
    if stripped.startswith('⚠'):
        return 'warn'
    if stripped.startswith('✓') or stripped.startswith('✅'):
        return 'ok'
    if stripped.startswith('⏱'):
        return 'done'
    if stripped.startswith('[') and ']' in stripped:
        return 'step'
    if stripped.startswith('===') or stripped.startswith('---'):
        return 'rule'
    if stripped.startswith('•') or stripped.startswith('-') or stripped.startswith('📁') or stripped.startswith('📄') or stripped.startswith('📊'):
        return 'bullet'
    return ''


def _record_code_of_line(line):
    """Mã hồ sơ của một dòng log thuộc về một hồ sơ → (mã, loại): 'done' tổng kết, 'err' dòng ✗ của hồ sơ, 'start' số trang cần đọc,
    'page' trang đọc được, 'page_loi' trang không đọc được; (None, None) nếu dòng chung."""
    match = DONE_RE.match(line)
    if match:
        return match.group('ma').strip(), 'done'
    match = ERR_RE.match(line)
    if match:
        return match.group('ma').strip(), 'err'
    match = PAGE_RE.match(line)
    if match:
        code, _, _, _ = ingest.parse_name(match.group('file').strip())
        if code:
            return code, 'page_loi' if '✗' in line[match.end():] else 'page'
    match = START_RE.match(line)
    if match:
        return match.group('ma').strip(), 'start'
    return None, None


def group_lines_by_record(lines):
    """Gom dòng theo hồ sơ. Trả danh sách phần tử theo thứ tự xuất hiện:
    ('line', text) cho dòng chung; ('group', {'ma', 'lines': [(loai, text)…], 'done': text|None, 'pages': trang đọc được, 'loi': trang
    không đọc được, 'tong': số trang cần đọc|None, 'err': K của dòng ✗, 'err_tail': "K/N trang chưa OCR — nguyên nhân"}) đặt tại vị
    trí dòng đầu tiên của hồ sơ đó."""
    items, groups = [], {}
    for line in lines:
        code, kind = _record_code_of_line(line)
        if code is None:
            items.append(('line', line))
            continue
        group = groups.get(code)
        if group is None:
            group = groups[code] = {'ma': code, 'lines': [], 'done': None, 'pages': 0, 'loi': 0, 'tong': None, 'err': 0, 'err_tail': ''}
            items.append(('group', group))
        if kind == 'done':
            group['done'] = line
            continue
        group['lines'].append((kind, line))
        if kind == 'err':
            match = ERR_RE.match(line)
            group['err'], group['err_tail'] = int(match.group('k')), f'{match.group("k")}/{match.group("n")} trang chưa OCR{match.group("tail").rstrip()}'
        elif kind == 'start':
            group['tong'] = int(START_RE.match(line).group('n'))
        else:
            group['pages' if kind == 'page' else 'loi'] += 1
    return items


def _span(line):
    css_class = classify(line)
    return f'<span class="{css_class}">{html.escape(line)}</span>' if css_class else html.escape(line)


def _group_html(group):
    if not group['done'] and all(kind == 'err' for kind, _ in group['lines']):    # chỉ có dòng ✗ (lọc "Chỉ cảnh báo & lỗi"): dòng thường,
        return '\n'.join(_span(line) for _, line in group['lines'])                # không khối "đang đọc… 0 trang"
    err_note = f' <span class="err">({html.escape(group["err_tail"])})</span>' if group['err'] else ''
    if group['done']:
        title = _span(group['done'].strip()) + err_note
    else:
        read_count = group['pages'] + group['loi']
        title = (f'<span class="run">• {html.escape(group["ma"])}: đang đọc… {read_count}' + (f'/{group["tong"]}' if group['tong'] is not None else '')
                 + ' trang</span>' + (f'<span class="err">, {group["loi"]} trang lỗi</span>' if group['loi'] else '') + err_note)
    body = '\n'.join(f'<span class="page {"err" if kind in ("err", "page_loi") else ""}">{html.escape(line.strip())}</span>'
                     for kind, line in group['lines'])
    return f'<details data-k="{html.escape(group["ma"], quote=True)}"><summary>{title}</summary>{body}</details>'


def group_detail_lines(items):
    """Dòng '↳ …' (danh sách đủ dưới một dòng ⚠ của Bước 5: mã tờ-thửa không có trong sổ, ID dòng trùng…) gom vào khối thu gọn của
    dòng chung ngay trên: ('list', {'dau': dòng trên, 'con': [dòng ↳…]}). Dòng ↳ không có dòng chung ngay trên giữ là dòng thường."""
    out = []
    for kind, value in items:
        if kind == 'line' and value.lstrip().startswith('↳') and out and out[-1][0] in ('line', 'list'):
            if out[-1][0] == 'line':
                out[-1] = ('list', {'dau': out[-1][1], 'con': []})
            out[-1][1]['con'].append(value)
        else:
            out.append((kind, value))
    return out


def _list_html(group):
    title = _span(group['dau'].strip()) + f' <span class="dim">({len(group["con"])} mục — bấm ▸ để xem)</span>'
    body = '\n'.join(f'<span class="page">{html.escape(line.strip())}</span>' for line in group['con'])
    return f'<details data-k="{html.escape("ds:" + group["dau"].strip()[:120], quote=True)}"><summary>{title}</summary>{body}</details>'


def download_file_name(path, default_name='log.txt'):
    """Tên file log khi tải về máy: đuôi .txt (người dùng yêu cầu 31/10/2026 — mở thẳng bằng Notepad); file trên đĩa giữ tên .log."""
    return Path(path).with_suffix('.txt').name if path else default_name


def download_content(path, live_text=''):
    """Nội dung nút tải log — gọi LÚC BẤM (download_button nhận hàm), không phải lúc vẽ trang: trước 31/10/2026 nút đọc file khi vẽ cả
    trang, nằm ngoài fragment log tự làm mới nên bấm ▶ Chạy xong tải ngay ra file trắng. live_text: log trong bộ nhớ của bộ chạy khi
    path là log của việc hiện tại (runner chỉ ghi đĩa qua bộ đệm, file có thể chậm vài KB) — lấy bản có nhiều dòng hơn. File mất giữa
    chừng → một dòng báo, không vỡ trang. → bytes UTF-8 có BOM để Notepad đọc đúng dấu tiếng Việt."""
    try:
        text = Path(path).read_text(encoding='utf-8', errors='replace') if path else ''
    except OSError as err:
        text = f'(không đọc được file log {Path(path).name}: {err.strerror or "lỗi đọc file"})\n'
    if live_text and live_text.count('\n') + 1 >= text.count('\n'):
        text = live_text + '\n'
    return ('\ufeff' + text.lstrip('\ufeff')).encode('utf-8')


def render(text, hide_noise=True, group_records=True):
    """HTML đầy đủ (CSS + khung + JS) để nhúng vào iframe."""
    lines = text.split('\n') if text else ['(chưa có)']
    if hide_noise:
        lines = [line for line in lines if not (classify(line) == 'dim' and line.strip())]
    out = []
    for kind, value in group_detail_lines(group_lines_by_record(lines) if group_records else [('line', line) for line in lines]):
        out.append(_group_html(value) if kind == 'group' else _list_html(value) if kind == 'list' else _span(value))
    return CSS + '<div id="gtdd-log" class="gtdd-log">' + '\n'.join(out).replace('</details>\n', '</details>') + '</div>' + JS
