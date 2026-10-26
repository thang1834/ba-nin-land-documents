"""
Khung xem ảnh GCN/GT cho trang Rà soát OCR: HTML + JS tự chứa nhúng vào iframe (ui/trang/nhung.py) — lăn chuột phóng quanh con trỏ,
kéo để di, ◀ ▶ đi qua mọi trang của dòng (GCN rồi GT), xoay từng 90° phía trình duyệt, panel văn bản OCR, toàn màn hình
(Fullscreen API — iframe của Streamlit có allow="fullscreen"), phím tắt khi khung có focus.
Ảnh nhúng một lần dạng base64 JPEG (cạnh dài SIDE), xoay sẵn ở server theo góc Bước 4 đã dò.
Trạng thái (trang, zoom, vị trí, góc xoay, panel) nhớ trong sessionStorage như core/logview.py nên rerun của form
không làm mất; sang dòng khác thì mở trang đầu cùng loại (GCN/GT) đang xem và vừa khung.
Ảnh đặt làm nền (background-image) của một <div> thay vì <img> để thanh tải ảnh nổi của Cốc Cốc không đè lên thanh công cụ.
Thuần Python, test bằng pytest.
"""

import base64
import json

from core import images

SIDE = 2200            # cạnh dài JPEG nhúng: zoom 2–3 lần vẫn đọc được chữ viết tay (~400–600 KB/trang)
HEIGHTS = {'Vừa': 680, 'Cao': 880}


def tach_file(s):
    return [f.strip() for f in (s or '').split(',') if f.strip()]


def danh_sach_trang(bdir, row):
    """Trang ảnh của một dòng theo thứ tự GCN rồi GT:
    [{'kind': 'gcn'|'gt', 'file': tên PDF, 'path': Path ảnh, 'page': n, 'label': 'GCN 1/2', 'k': 'file#n'}]."""
    out = []
    for kind, field in (('gcn', '_file_gcn'), ('gt', '_file_gt')):
        pgs = [(f, p) for f in tach_file(row.get(field, '')) for p in images.page_images(bdir, f, row.get('_ma_ho_so'))]
        for n, (f, p) in enumerate(pgs, 1):
            page = int(p.stem.rsplit('_p', 1)[1])
            out.append({'kind': kind, 'file': f, 'path': p, 'page': page, 'label': f'{kind.upper()} {n}/{len(pgs)}', 'k': f'{f}#{page}'})
    return out


def _js(o):
    # '<' → < để text OCR chứa "</script>" không phá HTML
    return json.dumps(o, ensure_ascii=False).replace('<', '\\u003c')


def render(pages, key, row_id):
    """HTML đầy đủ để nhúng vào iframe (ui/trang/nhung.py). pages: [{'label', 'kind', 'k', 'jpeg': bytes, 'text', 'text_focus'}].
    key: chuỗi phân biệt đợt/bảng (khóa sessionStorage); row_id: _id dòng (để biết cùng dòng hay dòng mới)."""
    if not pages:
        return CSS + '<div class="empty">Không có ảnh trang.</div>'
    payload = []
    for p in pages:
        w, h = images.jpeg_size(p['jpeg'])
        payload.append({'label': p['label'], 'kind': p['kind'], 'k': p['k'], 'w': w, 'h': h,
                        'text': p.get('text') or '', 'focus': p.get('text_focus') or '',
                        'src': 'data:image/jpeg;base64,' + base64.b64encode(p['jpeg']).decode('ascii')})
    return CSS + BODY + '<script>const PAGES=' + _js(payload) + ',KEY=' + _js('gtdd_viewer:' + key) + ',ROW=' + _js(row_id) + ';' + JS + '</script>'


CSS = """
<style>
html,body{margin:0;height:100%;background:#111;overflow:hidden;font:13px system-ui,Segoe UI,sans-serif}
.empty{color:#9ca3af;padding:24px;text-align:center}
#root{height:100vh;display:flex;flex-direction:column;outline:none;background:#111}
#root:focus-within #bar{box-shadow:inset 0 -2px #60a5fa}
#bar{display:flex;gap:4px;align-items:center;padding:4px 6px;background:#1f2937;color:#e5e7eb;flex-wrap:wrap}
#bar button{background:#374151;color:#fff;border:0;border-radius:4px;padding:3px 9px;cursor:pointer;font-size:13px}
#bar button:hover{background:#4b5563}
#lbl{margin:0 6px;font-weight:600;min-width:64px;text-align:center}
#lbl.gt{color:#fbbf24}
#hint{margin-left:auto;opacity:.6;font-size:11px}
#stage{flex:1;position:relative;overflow:hidden;cursor:grab;touch-action:none;background:#222}
#stage.drag{cursor:grabbing}
#box{position:absolute;left:0;top:0;transform-origin:0 0;will-change:transform}
#box #im{position:absolute;transform-origin:center center;background:#fff center/100% 100% no-repeat}
#kinds{display:inline-flex;gap:2px;margin:0 6px}#kinds .kind{background:#334155;opacity:.75}#kinds .kind.on{background:#2563eb;opacity:1}
#txt{display:none;position:absolute;right:0;top:0;bottom:0;width:38%;overflow:auto;background:rgba(255,255,255,.96);
     color:#111;margin:0;padding:8px;white-space:pre-wrap;word-break:break-word;font:12px Consolas,'Cascadia Mono',monospace;border-left:1px solid #999}
#root.txt #txt{display:block}
#txt b{color:#b45309}
</style>
"""

BODY = """
<div id="root" tabindex="0">
 <div id="bar">
  <span id="kinds"></span><button data-a="prev" title="Trang trước (←)">◀</button><span id="lbl"></span><button data-a="next" title="Trang sau (→)">▶</button>
  <button data-a="out" title="Thu nhỏ (−)">−</button><button data-a="in" title="Phóng to (+)">+</button>
  <button data-a="fit" title="Vừa khung (0)">Vừa</button><button data-a="one" title="Kích thước thật (1)">1:1</button>
  <button data-a="rot" title="Xoay 90° (R)">⟳</button><button data-a="txt" title="Văn bản OCR của trang (T)">Văn bản</button>
  <button data-a="fs" title="Toàn màn hình (F), Esc để thoát">⛶</button>
  <span id="hint">bấm vào ảnh rồi: ← → trang · lăn chuột phóng · kéo di · 0 vừa · 1 thật · T văn bản · F toàn màn hình</span>
 </div>
 <div id="stage"><div id="box"><div id="im"></div></div><pre id="txt"></pre></div>
</div>
"""

JS = """
(function(){
 const $=id=>document.getElementById(id), root=$('root'), stage=$('stage'), box=$('box'), im=$('im'), lbl=$('lbl'), txt=$('txt');
 let st={}; try{st=JSON.parse(sessionStorage.getItem(KEY)||'{}')}catch(e){}
 const same=st.row===ROW, rot=(same&&st.rot)||{};
 let i=0, s=1, tx=0, ty=0;
 if(same && typeof st.i==='number' && st.i<PAGES.length) i=st.i;
 else { const j=PAGES.findIndex(p=>p.kind===st.kind); i=j<0?0:j; }
 const dims=()=>{const p=PAGES[i]; return (rot[p.k]||0)%180 ? [p.h,p.w] : [p.w,p.h];};
 const apply=()=>{box.style.transform=`translate(${tx}px,${ty}px) scale(${s})`;};
 function layout(){const p=PAGES[i],[W,H]=dims(); box.style.width=W+'px'; box.style.height=H+'px';
   im.style.width=p.w+'px'; im.style.height=p.h+'px'; im.style.left=(W-p.w)/2+'px'; im.style.top=(H-p.h)/2+'px';
   im.style.transform=`rotate(${rot[p.k]||0}deg)`;}
 // nút chuyển nhanh GCN / GT (thẻ): nhảy tới trang đầu của loại đó
 const TEN={gcn:'GCN',gt:'GT (thẻ)'}, kinds=[...new Set(PAGES.map(p=>p.kind))], kbox=$('kinds');
 kinds.forEach(k=>{const b=document.createElement('button'); b.className='kind'; b.dataset.kind=k;
   b.textContent=`${TEN[k]||k.toUpperCase()} · ${PAGES.filter(p=>p.kind===k).length} trang`; b.title='Xem '+(TEN[k]||k);
   b.addEventListener('click',()=>{show(PAGES.findIndex(p=>p.kind===k)); root.focus();}); kbox.appendChild(b);});
 const markKind=()=>kbox.querySelectorAll('.kind').forEach(b=>b.classList.toggle('on', b.dataset.kind===PAGES[i].kind));
 function fit(){const [W,H]=dims(); s=Math.min(stage.clientWidth/W, stage.clientHeight/H);
   tx=(stage.clientWidth-W*s)/2; ty=(stage.clientHeight-H*s)/2; apply();}
 // khôi phục zoom/vị trí chỉ khi cùng dòng VÀ cùng kích thước khung (hộp thoại "Mở rộng" lớn hơn → vừa khung lại)
 const sameBox=()=>same && st.sw===stage.clientWidth && st.sh===stage.clientHeight && typeof st.s==='number';
 function save(){try{sessionStorage.setItem(KEY,JSON.stringify({row:ROW,i,kind:PAGES[i].kind,s,tx,ty,rot,txt:root.classList.contains('txt'),
   sw:stage.clientWidth,sh:stage.clientHeight}))}catch(e){}}
 function esc(t){return t.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
 function show(j,restore){i=(j+PAGES.length)%PAGES.length; const p=PAGES[i]; im.style.backgroundImage=`url("${p.src}")`; lbl.textContent=p.label; lbl.className=p.kind; markKind();
   txt.innerHTML=(p.focus?'<b>★ Đọc lại dòng viết tay:</b>\\n'+esc(p.focus)+'\\n\\n':'')+esc(p.text||'(không có text)'); layout();
   if(restore && sameBox()){s=st.s;tx=st.tx;ty=st.ty;apply();} else fit(); save();}
 function zoomAt(k,mx,my){const ns=Math.min(Math.max(s*k,.05),8); k=ns/s; s=ns; tx=mx-(mx-tx)*k; ty=my-(my-ty)*k; apply(); save();}
 const mid=()=>[stage.clientWidth/2, stage.clientHeight/2];
 const A={prev:()=>show(i-1), next:()=>show(i+1), in:()=>zoomAt(1.25,...mid()), out:()=>zoomAt(.8,...mid()),
   fit:()=>{fit();save();}, one:()=>{const [W,H]=dims(); s=1; tx=(stage.clientWidth-W)/2; ty=(stage.clientHeight-H)/2; apply(); save();},
   rot:()=>{const k=PAGES[i].k; rot[k]=((rot[k]||0)+90)%360; layout(); fit(); save();},
   txt:()=>{root.classList.toggle('txt');save();},
   fs:()=>{if(document.fullscreenElement) document.exitFullscreen();
           else root.requestFullscreen().catch(()=>alert('Trình duyệt chặn toàn màn hình — bấm F11 của trình duyệt.'));}};
 document.querySelectorAll('#bar button').forEach(b=>b.addEventListener('click',()=>{A[b.dataset.a](); root.focus();}));
 stage.addEventListener('wheel',e=>{e.preventDefault(); const r=stage.getBoundingClientRect();
   zoomAt(e.deltaY<0?1.2:1/1.2, e.clientX-r.left, e.clientY-r.top);},{passive:false});
 let drag=null;
 stage.addEventListener('pointerdown',e=>{if(e.target===txt||txt.contains(e.target)) return;
   drag=[e.clientX-tx,e.clientY-ty]; stage.setPointerCapture(e.pointerId); stage.classList.add('drag'); root.focus();});
 stage.addEventListener('pointermove',e=>{if(drag){tx=e.clientX-drag[0]; ty=e.clientY-drag[1]; apply();}});
 const up=()=>{if(drag){drag=null; stage.classList.remove('drag'); save();}};
 stage.addEventListener('pointerup',up); stage.addEventListener('pointercancel',up);
 stage.addEventListener('dblclick',e=>{const r=stage.getBoundingClientRect(); zoomAt(2,e.clientX-r.left,e.clientY-r.top);});
 root.addEventListener('keydown',e=>{const m={ArrowLeft:'prev',ArrowRight:'next',PageUp:'prev',PageDown:'next','+':'in','=':'in','-':'out',
   '0':'fit','1':'one',f:'fs',F:'fs',t:'txt',T:'txt',r:'rot',R:'rot'}[e.key]; if(m){e.preventDefault(); A[m]();}});
 document.addEventListener('fullscreenchange',()=>{fit(); save();});
 window.addEventListener('resize',()=>{if(!document.fullscreenElement){fit();}});
 if(!document.fullscreenEnabled) document.querySelector('[data-a=fs]').style.display='none';
 if(same && st.txt) root.classList.add('txt');
 show(i,true);
})();
"""
