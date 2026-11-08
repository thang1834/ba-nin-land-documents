"""
Khung xem ảnh GCN/GT cho trang Rà soát OCR: HTML + JS tự chứa nhúng vào iframe (ui/trang/nhung.py) — lăn chuột phóng quanh con trỏ,
kéo để di, ◀ ▶ đi qua mọi trang của dòng (GCN rồi GT), xoay từng 90° phía trình duyệt, panel văn bản OCR, toàn màn hình
(Fullscreen API — iframe của Streamlit có allow="fullscreen"), phím tắt khi khung có focus.
Ảnh nhúng một lần dạng base64 JPEG (cạnh dài SIDE), xoay sẵn ở server theo góc Bước 4 đã dò.
Trạng thái (trang, zoom, vị trí, góc xoay, panel) nhớ trong sessionStorage như core/logview.py nên rerun của form
không làm mất; sang dòng khác thì mở trang đầu cùng loại (GCN/GT) đang xem và vừa khung.
Ảnh đặt làm nền (background-image) của một <div> thay vì <img> để thanh tải ảnh nổi của Cốc Cốc không đè lên thanh công cụ.
Lăn chuột phóng theo độ lăn (bàn rê Mac không phóng vọt); bien_cao: khung tự cao vừa cửa sổ trang và báo chiều cao cho trang cha;
⤢ Mở rộng (M): iframe phủ kín cửa sổ trình duyệt (không cần quyền Fullscreen như ⛶), bấm lại / Esc để thu.
Bấm vào ô của form Rà soát (ra_soat.TIEU_DIEM_JS gọi window.__gtddO(cột)): khung sang trang đã đọc ô; ô có hộp thật (bbox 0–1 từ
khung dòng RapidOCR — ocr/toa_do, images.ho_so_khung_o) → vẽ khung đỏ đúng ô và phóng vào đó; không có → phóng quanh dải ước lượng
(ra_soat.vi_tri_o — theo thứ tự dòng văn bản OCR), tô dải vàng; dòng trong panel Văn bản tô <mark> (08/11/2026).
Thuần Python, test bằng pytest.
"""

import base64
import json

from core import images
from ocr import don_dkdd

SIDE = 1600            # cạnh dài JPEG nhúng: zoom 2 lần vẫn đọc được chữ viết tay (~350–450 KB/trang; 07/11/2026 hạ từ 2200 — trang dựng
                       # từ PDF 700–900 KB/trang, hồ sơ 6 trang gửi 6 MB lên trình duyệt làm đổi hồ sơ chậm)


def tach_file(s):
    return [f.strip() for f in (s or '').split(',') if f.strip()]


def danh_sach_trang(bdir, row):
    """Trang ảnh của một dòng theo thứ tự GCN rồi GT:
    [{'kind': 'gcn'|'gt', 'file': tên PDF, 'path': Path PDF trong ho_so/<Mã>/, 'page': n, 'label': 'GCN 1/2', 'k': 'file#n'}].
    Dòng đơn ĐKĐĐ (ocr/don_dkdd.la_dong_ddk): file "GCN" là đơn → nhãn 'Đơn ĐKĐĐ 1/2', file GT là CCCD → 'CCCD 1/2'."""
    out = []
    for kind, field in (('gcn', '_file_gcn'), ('gt', '_file_gt')):
        pgs = [(f, p, n) for f in tach_file(row.get(field, '')) for p, n in images.page_images(bdir, f, row.get('_ma_ho_so', ''))]
        ten = nhan_loai(row, kind)
        for i, (f, p, page) in enumerate(pgs, 1):
            out.append({'kind': kind, 'file': f, 'path': p, 'page': page, 'label': f'{ten} {i}/{len(pgs)}', 'k': f'{f}#{page}'})
    return out


def nhan_loai(row, kind):
    """Nhãn loại tài liệu trên khung ảnh: 'GCN' / 'GT'; dòng đơn ĐKĐĐ → 'Đơn ĐKĐĐ' / 'CCCD'."""
    if don_dkdd.la_dong_ddk(row):
        return 'Đơn ĐKĐĐ' if kind == 'gcn' else 'CCCD'
    return kind.upper()


def _js(o):
    # '<' → < để text OCR chứa "</script>" không phá HTML
    return json.dumps(o, ensure_ascii=False).replace('<', '\\u003c')


def render(pages, key, row_id, bien_cao=None, vi_tri=None):
    """HTML đầy đủ để nhúng vào iframe (ui/trang/nhung.py). pages: [{'label', 'kind', 'k', 'jpeg': bytes, 'text', 'text_focus'}].
    key: chuỗi phân biệt đợt/bảng (khóa sessionStorage); row_id: _id dòng (để biết cùng dòng hay dòng mới).
    bien_cao: tên biến CSS (vd '--rs-cao') — có thì khung tự cao vừa cửa sổ trang (VUA_JS) và ghi chiều cao vào biến đó trên trang cha
    để khối khác cùng cao (form trang Rà soát); không có thì giữ chiều cao trang đặt.
    vi_tri: {cột: {'k', 'y', 'dong', 'bbox'?}} (ra_soat.vi_tri_o) — trang cha gọi window.__gtddO(cột) khi bấm vào ô của form: khung sang
    trang k; có 'bbox' [x0, y0, x1, y1] (0–1) → khung đỏ đúng ô, phóng vào đó; không → phóng quanh dải y (ước lượng), tô dải vàng; dòng
    trong panel Văn bản tô <mark> (08/11/2026)."""
    vua = '<script>const BIEN_CAO=' + _js(bien_cao) + ';' + VUA_JS + '</script>' if bien_cao else ''
    if not pages:
        return CSS + '<div class="empty">Không có ảnh trang.</div>' + vua
    payload = []
    for p in pages:
        w, h = images.jpeg_size(p['jpeg'])
        payload.append({'label': p['label'], 'kind': p['kind'], 'k': p['k'], 'w': w, 'h': h,
                        'text': p.get('text') or '', 'focus': p.get('text_focus') or '',
                        'src': 'data:image/jpeg;base64,' + base64.b64encode(p['jpeg']).decode('ascii')})
    return (CSS + BODY + vua + '<script>const PAGES=' + _js(payload) + ',KEY=' + _js('gtdd_viewer:' + key) + ',ROW=' + _js(row_id)
            + ',VI_TRI=' + _js(vi_tri or {}) + ';' + JS + '</script>')


CSS = """
<style>
html,body{margin:0;height:100%;background:#111;overflow:hidden;font:13px system-ui,Segoe UI,sans-serif}
.empty{color:#9ca3af;padding:24px;text-align:center}
#root{height:100vh;display:flex;flex-direction:column;outline:none;background:#111}
#root:focus-within #bar{box-shadow:inset 0 -2px #60a5fa}
#root.mr [data-a=mr]{background:#2563eb}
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
#txt mark{background:#fde68a;color:#111}
#vet{display:none;position:absolute;left:0;right:0;background:rgba(250,204,21,.22);border-top:2px solid #f59e0b;border-bottom:2px solid #f59e0b;pointer-events:none}
#o{display:none;position:absolute;border:3px solid #dc2626;border-radius:3px;box-shadow:0 0 0 2px rgba(255,255,255,.7);pointer-events:none}
</style>
"""

BODY = """
<div id="root" tabindex="0">
 <div id="bar">
  <span id="kinds"></span><button data-a="prev" title="Trang trước (←)">◀</button><span id="lbl"></span><button data-a="next" title="Trang sau (→)">▶</button>
  <button data-a="out" title="Thu nhỏ (−)">−</button><button data-a="in" title="Phóng to (+)">+</button>
  <button data-a="fit" title="Vừa khung (0)">Vừa</button><button data-a="one" title="Kích thước thật (1)">1:1</button>
  <button data-a="rot" title="Xoay 90° (R)">⟳</button><button data-a="txt" title="Văn bản OCR của trang (T)">Văn bản</button>
  <button data-a="mr" title="Mở rộng: phủ kín cửa sổ trình duyệt (M), bấm lại hoặc Esc để thu">⤢</button>
  <button data-a="fs" title="Toàn màn hình (F), Esc để thoát">⛶</button>
  <span id="hint">bấm ô của form: ảnh tới ô (khung đỏ; dải vàng = ước lượng) · bấm vào ảnh rồi: ← → trang · lăn chuột phóng · kéo di · 0 vừa · 1 thật · T văn bản · M mở rộng · F toàn màn hình</span>
 </div>
 <div id="stage"><div id="box"><div id="im"></div><div id="vet"></div><div id="o"></div></div><pre id="txt"></pre></div>
</div>
"""

# Chạy trước JS chính (khung đúng cỡ trước khi khôi phục zoom). Đỉnh khung tới đáy vùng cuộn của trang, chừa phần còn lại của cột
# (hàng nút Mở rộng) và đệm dưới; trước 03/11/2026 khung cố định 620 px: màn cao thừa khoảng trắng dưới, màn thấp phải cuộn trang.
# Tính lại khi trang cha đổi cỡ hay phần trên khung đổi cao (ResizeObserver vùng trang); đang ⤢ Mở rộng (fr.dataset.mr) thì thôi. Khung
# trong hộp thoại giữ nguyên; khung bị gỡ (sang dòng khác) thì bỏ nghe resize / ResizeObserver của trang cha.
VUA_JS = """
(function(){
 const fr=window.frameElement, P=window.parent; if(!fr||fr.closest('[role=dialog]')) return;
 let ro=null;
 function vua(){
   if(!window.frameElement){P.removeEventListener('resize',vua); if(ro) ro.disconnect(); return;}
   // bo: ô bọc iframe của Streamlit (flex-basis = chiều cao trang đặt) — chỉ đổi iframe thì khung tràn đè hàng nút bên dưới
   const main=fr.closest('[data-testid=stMain]'), bo=fr.parentElement, cot=bo.parentElement;
   if(!main||!cot||document.fullscreenElement||fr.dataset.mr) return;
   const rb=bo.getBoundingClientRect(), dinh=rb.top-main.getBoundingClientRect().top+main.scrollTop,
         h=Math.max(420, Math.floor(main.clientHeight-dinh-(cot.getBoundingClientRect().bottom-rb.bottom)-12));
   if(Math.abs(h-rb.height)>=1){bo.style.flex='0 0 '+h+'px'; bo.style.height=fr.style.height=h+'px'; fr.getBoundingClientRect();}
   P.document.documentElement.style.setProperty(BIEN_CAO,h+'px');
 }
 P.addEventListener('resize',vua); vua(); setTimeout(vua,500);
 // phần trên khung đổi cao (mở danh sách chip vấn đề, cảnh báo đầu trang) → tính lại; hoãn một nhịp (setTimeout) tránh vòng
 // lặp ResizeObserver
 const kc=fr.closest('[data-testid=stMainBlockContainer]');
 if(kc&&P.ResizeObserver){ro=new P.ResizeObserver(()=>P.setTimeout(vua,0)); ro.observe(kc);}
})();
"""

JS = """
(function(){
 const $=id=>document.getElementById(id), root=$('root'), stage=$('stage'), box=$('box'), im=$('im'), lbl=$('lbl'), txt=$('txt');
 let st={}; try{st=JSON.parse(sessionStorage.getItem(KEY)||'{}')}catch(e){}
 const same=st.row===ROW, rot=(same&&st.rot)||{};
 let i=0, s=1, tx=0, ty=0, kt='';      // kt: cỡ khung lúc vẽ trang — resize không đổi cỡ (khung vừa cửa sổ) không làm mất zoom khôi phục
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
 // dau: ô của form đang chọn (__gtddO) — {k trang, y tâm dải 0–1, dong văn bản, b hộp [x0,y0,x1,y1] 0–1 nếu có tọa độ thật}: có hộp →
 // khung đỏ #o đúng ô (đệm 0,4 % trang); không → dải vàng #vet cao 12 % trang (y chỉ ước lượng); <mark> dòng trong panel Văn bản.
 // Trang k chưa xoay tay mới vẽ; sang trang khác ẩn, quay lại trang k hiện lại
 const vet=$('vet'), o=$('o'); let dau=null;
 function vanBan(){const p=PAGES[i]; let t=esc(p.text||'(không có text)'), co=dau&&dau.k===p.k;
   if(co&&dau.dong){const e=esc(dau.dong); t=t.replace(e,'<mark>'+e+'</mark>');}
   txt.innerHTML=(p.focus?'<b>★ Đọc lại dòng viết tay:</b>\\n'+esc(p.focus)+'\\n\\n':'')+t;
   const th=co&&!((rot[p.k]||0)%180), hop=th&&Array.isArray(dau.b), ve=th&&!hop&&typeof dau.y==='number';
   o.style.display=hop?'block':'none'; if(hop){const b=dau.b,d=.004; o.style.left=(b[0]-d)*p.w+'px'; o.style.top=(b[1]-d)*p.h+'px';
     o.style.width=(b[2]-b[0]+2*d)*p.w+'px'; o.style.height=(b[3]-b[1]+2*d)*p.h+'px';}
   vet.style.display=ve?'block':'none'; if(ve){vet.style.top=(dau.y-.06)*p.h+'px'; vet.style.height=.12*p.h+'px';}}
 function show(j,restore){i=(j+PAGES.length)%PAGES.length; const p=PAGES[i]; im.style.backgroundImage=`url("${p.src}")`; lbl.textContent=p.label; lbl.className=p.kind; markKind();
   vanBan(); layout();
   kt=stage.clientWidth+'x'+stage.clientHeight; if(restore && sameBox()){s=st.s;tx=st.tx;ty=st.ty;apply();} else fit(); save();}
 // Trang cha gọi khi bấm vào ô của form (ra_soat.TIEU_DIEM_JS): sang trang đã đọc ô; có hộp thật (bbox) → phóng vào ô (thấy ít nhất 35 %
 // bề ngang trang, tối đa ×4, ô ở giữa khung) và vẽ khung đỏ; không → phóng vừa bề ngang (ít nhất thấy nửa trang) quanh dải ước lượng,
 // tô dải vàng; không biết dòng (chỉ 'k') thì chỉ sang trang; trang đang xoay tay thì không phóng
 window.__gtddO=function(c){const v=VI_TRI[c]; if(!v) return; const j=PAGES.findIndex(p=>p.k===v.k); if(j<0) return;
   dau={k:v.k,y:v.y,dong:v.dong,b:v.bbox}; if(j!==i) show(j); else vanBan();
   const p=PAGES[i]; if((rot[p.k]||0)%180) return;
   if(Array.isArray(v.bbox)){const b=v.bbox, cx=(b[0]+b[2])/2, cy=(b[1]+b[3])/2;
     s=Math.min(4,stage.clientWidth/(Math.max(b[2]-b[0]+.1,.35)*p.w)); tx=stage.clientWidth/2-cx*p.w*s; ty=stage.clientHeight/2-cy*p.h*s;}
   else if(typeof v.y==='number'){s=Math.min(3,Math.max(stage.clientWidth/p.w, stage.clientHeight/(.5*p.h))); tx=(stage.clientWidth-p.w*s)/2; ty=stage.clientHeight/2-v.y*p.h*s;}
   else return;
   apply(); save();
   const m=txt.querySelector('mark'); if(m&&root.classList.contains('txt')) m.scrollIntoView({block:'center'});};
 function zoomAt(k,mx,my){const ns=Math.min(Math.max(s*k,.05),8); k=ns/s; s=ns; tx=mx-(mx-tx)*k; ty=my-(my-ty)*k; apply(); save();}
 const mid=()=>[stage.clientWidth/2, stage.clientHeight/2];
 const A={prev:()=>show(i-1), next:()=>show(i+1), in:()=>zoomAt(1.25,...mid()), out:()=>zoomAt(.8,...mid()),
   fit:()=>{fit();save();}, one:()=>{const [W,H]=dims(); s=1; tx=(stage.clientWidth-W)/2; ty=(stage.clientHeight-H)/2; apply(); save();},
   rot:()=>{const k=PAGES[i].k; rot[k]=((rot[k]||0)+90)%360; layout(); fit(); save();},
   txt:()=>{root.classList.toggle('txt');save();}, mr:()=>moRong(),
   fs:()=>{if(document.fullscreenElement) document.exitFullscreen();
           else root.requestFullscreen().catch(()=>alert('Trình duyệt chặn toàn màn hình — bấm F11 của trình duyệt.'));}};
 // ⤢ Mở rộng: iframe (cùng origin) phủ kín cửa sổ trình duyệt trên mọi thứ của Streamlit; ô bọc giữ chỗ nên trang không nhảy. Thu lại
 // trả style cũ (chiều cao VUA_JS đặt); trước 03/11/2026 là nút "⛶ Mở rộng" dưới khung mở hộp thoại st.dialog
 function moRong(){const fr=window.frameElement; if(!fr) return;
   if(fr.dataset.mr){fr.style.cssText=fr.dataset.mr; delete fr.dataset.mr; root.classList.remove('mr');
     window.parent.dispatchEvent(new Event('resize'));}                 // cửa sổ có thể đã đổi cỡ lúc mở rộng → VUA_JS tính lại
   else {fr.dataset.mr=fr.style.cssText||' '; fr.style.cssText+=';position:fixed;inset:0;width:100vw;height:100vh;z-index:1000000';
         root.classList.add('mr');}}
 if(!window.frameElement) document.querySelector('[data-a=mr]').style.display='none';
 document.querySelectorAll('#bar button').forEach(b=>b.addEventListener('click',()=>{A[b.dataset.a](); root.focus();}));
 // phóng theo độ lăn (03/11/2026): chuột Windows ~100 px mỗi nấc → ×1.2 như trước; bàn rê Mac gửi hàng chục sự kiện nhỏ mỗi lần vuốt
 // (trước mỗi sự kiện ×1.2 → phóng vọt); chụm hai ngón (ctrlKey, độ lăn nhỏ) theo tỉ lệ chụm. Một sự kiện tối đa ×1.2
 const LN=Math.log(1.2);
 stage.addEventListener('wheel',e=>{e.preventDefault(); const r=stage.getBoundingClientRect();
   const d=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?stage.clientHeight:1), m=d*(e.ctrlKey?.01:LN/100);
   zoomAt(Math.exp(-Math.max(-LN,Math.min(LN,m))), e.clientX-r.left, e.clientY-r.top);},{passive:false});
 let drag=null;
 stage.addEventListener('pointerdown',e=>{if(e.target===txt||txt.contains(e.target)) return;
   drag=[e.clientX-tx,e.clientY-ty]; stage.setPointerCapture(e.pointerId); stage.classList.add('drag'); root.focus();});
 stage.addEventListener('pointermove',e=>{if(drag){tx=e.clientX-drag[0]; ty=e.clientY-drag[1]; apply();}});
 const up=()=>{if(drag){drag=null; stage.classList.remove('drag'); save();}};
 stage.addEventListener('pointerup',up); stage.addEventListener('pointercancel',up);
 stage.addEventListener('dblclick',e=>{const r=stage.getBoundingClientRect(); zoomAt(2,e.clientX-r.left,e.clientY-r.top);});
 root.addEventListener('keydown',e=>{const m={ArrowLeft:'prev',ArrowRight:'next',PageUp:'prev',PageDown:'next','+':'in','=':'in','-':'out',
   '0':'fit','1':'one',f:'fs',F:'fs',t:'txt',T:'txt',r:'rot',R:'rot',m:'mr',M:'mr'}[e.key];
   if(!m && e.key==='Escape' && root.classList.contains('mr') && !document.fullscreenElement){e.preventDefault(); moRong(); return;}
   if(m){e.preventDefault(); A[m]();}});
 document.addEventListener('fullscreenchange',()=>{fit(); save();});
 window.addEventListener('resize',()=>{const c=stage.clientWidth+'x'+stage.clientHeight; if(!document.fullscreenElement && c!==kt){kt=c; fit();}});
 if(!document.fullscreenEnabled) document.querySelector('[data-a=fs]').style.display='none';
 if(same && st.txt) root.classList.add('txt');
 show(i,true);
})();
"""
