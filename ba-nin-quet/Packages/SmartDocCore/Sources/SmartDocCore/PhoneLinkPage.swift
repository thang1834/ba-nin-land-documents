import Foundation

public enum PhoneLinkPage {
    /// Trang HTML duy nhất cho Safari iPhone (và Android). `token` nil → chỉ một dòng "Quét mã QR trên màn hình Mac
    /// để bắt đầu." Không tải gì từ ngoài (không CDN, không font). Hỗ trợ prefers-color-scheme.
    ///
    /// `gcnTitle` là nhãn của ô GCN trên các nút và dòng đếm: "GCN" khi quét hồ sơ (trang giữ nguyên từng byte như trước
    /// nay), "Đơn" ở khu Đăng ký đất đai. Chỉ đổi chữ hiển thị; loại giấy gửi về Mac vẫn là "GCN"/"GT".
    public static func html(token: String?, gcnTitle: String = DocumentKind.gcn.rawValue) -> String {
        guard let token else { return head + idleBody }
        return head + appBody(token: jsString(token), slot: Slot(title: gcnTitle))
    }

    /// Chữ của ô GCN ở từng chỗ trên trang, đã thoát đúng kiểu của chỗ đó.
    private struct Slot {
        /// Trong HTML.
        let label: String
        /// Dòng nhỏ dưới nút chụp.
        let hint: String
        /// Chuỗi JS "<nhãn> " mở đầu dòng đếm trang.
        let counter: String
        /// Biểu thức JS cho tên loại giấy của trang `p`.
        let pageKind: String

        init(title: String) {
            let scan = title == DocumentKind.gcn.rawValue
            label = PhoneLinkPage.htmlText(title)
            hint = scan ? "Giấy chứng nhận" : "Tờ đơn đã ký"
            counter = PhoneLinkPage.jsString(title + " ")
            pageKind = scan ? "kindOf(p)" : "(kindOf(p)===\"GT\"?\"GT\":\(PhoneLinkPage.jsString(title)))"
        }
    }

    /// Chữ đặt vào giữa các thẻ HTML.
    static func htmlText(_ value: String) -> String {
        value.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;").replacingOccurrences(of: "\"", with: "&quot;")
    }

    /// Chuỗi JS trong dấu nháy kép, an toàn cả khi nằm trong <script>: không để lọt "</script>", "<!--" hay xuống dòng.
    static func jsString(_ value: String) -> String {
        var out = "\""
        for scalar in value.unicodeScalars {
            switch scalar {
            case "\"": out += "\\\""
            case "\\": out += "\\\\"
            case "<", ">", "&", "'", "\u{2028}", "\u{2029}":
                out += String(format: "\\u%04x", scalar.value)
            default:
                if scalar.value < 0x20 || scalar.value == 0x7f {
                    out += String(format: "\\u%04x", scalar.value)
                } else {
                    out.unicodeScalars.append(scalar)
                }
            }
        }
        return out + "\""
    }

    private static let head = #"""
    <!doctype html>
    <html lang="vi">
    <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="format-detection" content="telephone=no">
    <meta name="color-scheme" content="light dark">
    <title>Bá Nin Quét</title>
    <style>
    :root{--bg:#f2f2f7;--card:#fff;--text:#1c1c1e;--sub:#6c6c70;--line:#d1d1d6;--gcn:#0a66d6;--gt:#1f8a4c;
    --soft:#e5e5ea;--err:#c62828;--errbg:#fdecea;--okbg:#e3f6e8;--ok:#1d6b38;--wbg:#fff1dc;--w:#9a5a00}
    @media (prefers-color-scheme:dark){:root{--bg:#000;--card:#1c1c1e;--text:#f2f2f7;--sub:#a1a1a6;--line:#38383a;
    --gcn:#1f6fd6;--gt:#1f7a43;--soft:#2c2c2e;--err:#ff6b60;--errbg:#3a1714;--okbg:#14321e;--ok:#6fd690;--wbg:#3a2a10;
    --w:#ffb35c}}
    *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
    html,body{margin:0;background:var(--bg);color:var(--text)}
    body{font:18px/1.4 -apple-system,system-ui,"Segoe UI",Roboto,sans-serif;-webkit-text-size-adjust:100%;
    padding:calc(16px + env(safe-area-inset-top)) calc(16px + env(safe-area-inset-right))
    calc(24px + env(safe-area-inset-bottom)) calc(16px + env(safe-area-inset-left))}
    main{max-width:520px;margin:0 auto}
    h1{font-size:20px;font-weight:600;margin:0 0 14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;margin-bottom:16px}
    .card.err{border-color:var(--err);background:var(--errbg)}
    .card.err #msg{color:var(--err)}
    #msg{font-size:20px;font-weight:500;margin:0}
    #serial{font-size:30px;font-weight:700;letter-spacing:.5px;margin:10px 0 0;word-break:break-all}
    #counts,.hint{color:var(--sub);font-size:16px;margin:10px 0 0}
    button{font:inherit;font-size:20px;font-weight:600;border:0;border-radius:16px;min-height:64px;width:100%;
    cursor:pointer;touch-action:manipulation}
    button:disabled{opacity:.45}
    button:active:not(:disabled){filter:brightness(.85)}
    .big{min-height:110px;font-size:28px;color:#fff;margin-bottom:14px}
    .big small{display:block;font-size:16px;font-weight:400}
    #bGCN{background:var(--gcn)}#bGT{background:var(--gt)}#bRetake{background:#d9730d}
    #bCancel{margin-bottom:14px}
    #pv{margin-bottom:12px}
    .pw{position:relative}
    .shot{width:100%;min-height:120px;max-height:38vh;object-fit:contain;background:#111;border-radius:12px;display:block}
    #veil{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;border-radius:12px;
    background:rgba(0,0,0,.5);color:#fff;font-size:20px;font-weight:600}
    .chip{display:inline-block;padding:6px 12px;border-radius:999px;font-size:16px;font-weight:600;margin-top:10px}
    .chip.ok{background:var(--okbg);color:var(--ok)}.chip.warn{background:var(--wbg);color:var(--w)}
    .chip.bad{background:var(--errbg);color:var(--err)}
    #pv .row{margin-top:10px}
    .row{display:grid;grid-template-columns:1fr 1fr;gap:10px}
    .row button,.plain{background:var(--soft);color:var(--text);font-size:16px;padding:8px}
    .row .wide{grid-column:1/-1}
    .main{background:var(--gcn);color:#fff;margin-top:14px}
    h2{font-size:20px;font-weight:600;margin:0 0 12px}
    .case{display:block;text-align:left;background:var(--card);color:var(--text);border:1px solid var(--line);
    padding:12px 16px;margin-bottom:10px}
    .case small{display:block;font-size:16px;font-weight:400;color:var(--sub)}
    .case .chip{margin-top:6px}
    #bBack{position:sticky;bottom:calc(12px + env(safe-area-inset-bottom));border:1px solid var(--line);margin-top:4px}
    label{display:block;font-size:16px;color:var(--sub);margin-bottom:8px}
    input[type=text]{font:inherit;font-size:20px;width:100%;min-height:56px;padding:0 14px;border-radius:12px;
    border:1px solid var(--line);background:var(--card);color:var(--text)}
    .vh{position:absolute;width:1px;height:1px;opacity:0;overflow:hidden;pointer-events:none}
    [hidden]{display:none!important}
    @media (max-height:700px){.shot{max-height:24vh}.big{min-height:84px}#serial{font-size:24px}}
    </style>
    </head>

    """#

    private static let idleBody = #"""
    <body><main><h1>Bá Nin Quét</h1><div class="card"><p id="msg">Quét mã QR trên màn hình Mac để bắt đầu.</p></div></main>
    </body></html>

    """#

    // Mọi chữ do Mac gửi về đều đặt bằng textContent, không bao giờ qua innerHTML; ảnh Mac chỉ nhận đường "/thumb?".
    private static func appBody(token: String, slot: Slot) -> String {
        #"""
        <body><main>
        <h1 id="title">Bá Nin Quét</h1>
        <div class="card" id="card">
        <div id="pv" hidden><div class="pw"><img class="shot" id="shot" alt="Trang vừa chụp" hidden>
        <div id="veil" hidden>Đang gửi…</div></div>
        <span class="chip" id="chip" aria-live="polite" hidden></span>
        <div class="row" id="acts" hidden><button id="bRe">Chụp lại</button><button id="bDel">Bỏ trang này</button></div>
        <div class="row" id="eacts" hidden><button id="bSend">Gửi lại</button><button id="bSkip">Bỏ qua</button></div>
        </div>
        <p id="msg" role="status" aria-live="polite">Đang kết nối với Mac…</p><p id="serial" hidden></p>
        <p id="counts" hidden></p></div>
        <section id="join" hidden>
        <label for="name">Tên bạn (tùy chọn)</label>
        <input type="text" id="name" maxlength="24" autocomplete="nickname" enterkeyhint="go" placeholder="Ví dụ: Lan">
        <button class="main" id="bJoin">Bắt đầu</button>
        </section>
        <section id="app" hidden>
        <button class="big" id="bGCN" data-k="GCN">Chụp \#(slot.label)<small>\#(slot.hint)</small></button>
        <button class="big" id="bGT" data-k="GT">Chụp GT<small>Giấy tờ tùy thân</small></button>
        <button class="big" id="bRetake" hidden>Chụp lại</button>
        <button class="plain" id="bCancel" hidden>Thôi</button>
        <div class="row" id="more">
        <button id="pGCN" data-k="GCN">Thêm \#(slot.label) từ Ảnh</button>
        <button id="pGT" data-k="GT">Thêm GT từ Ảnh</button>
        <button class="wide" id="bFix">Bổ sung hồ sơ cũ</button>
        <button class="wide" id="bNew">Hồ sơ mới</button>
        </div>
        <p class="hint">Chụp xong là ảnh tự gửi sang Mac. Xem lại trang ở trên trước khi chụp tiếp.</p>
        </section>
        <section id="pick" hidden>
        <h2>Chọn hồ sơ cần bổ sung</h2>
        <div id="list"></div>
        <button class="plain" id="bBack">Thôi</button>
        </section>
        <input class="vh" type="file" id="cGCN" accept="image/*" capture="environment" tabindex="-1">
        <input class="vh" type="file" id="cGT" accept="image/*" capture="environment" tabindex="-1">
        <input class="vh" type="file" id="fGCN" accept="image/*" multiple tabindex="-1">
        <input class="vh" type="file" id="fGT" accept="image/*" multiple tabindex="-1">
        </main>
        <script>
        (function(){
        "use strict";
        var T=\#(token),KEY="smartdoc.lane."+T,lane=null,snap=null,queue=[],sent=0,total=0,running=false,busy=false,
        timer=null,gen=0,failed=null,failMsg="",held=null,obj=null,cur=null,muted="",misses=0,polling=false,warns=[],big=0,
        picking=false,
        MAX=40*1024*1024,BIG="Ảnh quá lớn để gửi. Chụp bằng camera thay vì chọn ảnh gốc.",
        LOST="Không gửi được sang Mac. Kiểm tra Wi-Fi và Bá Nin Quét trên Mac còn mở.";
        function $(id){return document.getElementById(id);}
        function load(){try{return localStorage.getItem(KEY);}catch(e){return null;}}
        function save(v){try{if(v)localStorage.setItem(KEY,v);else localStorage.removeItem(KEY);}catch(e){}}
        function url(p,q){var s=p+"?t="+encodeURIComponent(T);for(var k in q)s+="&"+k+"="+encodeURIComponent(q[k]);return s;}
        function say(text,bad){$("msg").textContent=text;$("card").classList.toggle("err",!!bad);}
        function Gone(status){this.status=status;}
        // Mất mạng giữa chừng thì không treo mãi: quá hạn là báo lỗi, người dùng bấm Gửi lại.
        function call(p,q,opt,ms){
        var o=opt||{cache:"no-store"},ac=window.AbortController?new AbortController():null,to=null;
        if(ac){o.signal=ac.signal;to=setTimeout(function(){ac.abort();},ms||90000);}
        return fetch(url(p,q),o).then(function(r){
        if(r.status===403||r.status===404)throw new Gone(r.status);
        if(!r.ok)return r.json().catch(function(){return {};}).then(function(j){
        var e=new Error("HTTP "+r.status);e.status=r.status;e.msg=j&&j.message;throw e;});
        return r.json();}).then(function(v){clearTimeout(to);return v;},function(e){clearTimeout(to);throw e;});}
        function kindOf(p){return p&&p.kind==="GT"?"GT":"GCN";}
        function nameOf(p){return "trang "+(p.number||"")+" của "+\#(slot.pageKind);}
        // Giữ đúng một objectURL: của ảnh đang gửi hoặc ảnh gửi lỗi; đổi ảnh thì thu hồi cái cũ.
        function hold(f){
        if(f&&f===held)return;
        if(obj){try{URL.revokeObjectURL(obj);}catch(e){}}
        held=f||null;obj=null;
        if(f){try{obj=URL.createObjectURL(f);}catch(e){}}}
        function pic(src){
        if(src===cur)return;
        cur=src;var i=$("shot");i.hidden=!src;
        if(src)i.src=src;else i.removeAttribute("src");}
        // Vùng ảnh: đang gửi > gửi lỗi > trang Mac vừa lưu > ẩn.
        function render(){
        var p=snap&&snap.page,re=!!(snap&&snap.retake&&p),src=null,chip="",lvl="",a=false,e=false;
        if(running&&obj)src=obj;
        else if(failed){src=obj;chip=failMsg;lvl="bad";e=true;}
        else if(p){
        if(typeof p.thumb==="string"&&p.thumb.indexOf("/thumb?")===0)src=p.thumb;
        chip=p.verdict||"";lvl=p.level==="warn"?"warn":"ok";a=!re;}
        pic(src);
        $("veil").hidden=!(running&&obj);
        var c=$("chip");c.hidden=!chip;c.textContent=chip;c.className="chip "+lvl;
        $("acts").hidden=!a;$("eacts").hidden=!e;
        $("pv").hidden=!(src||chip||a||e);
        $("bGCN").hidden=re;$("bGT").hidden=re;$("more").hidden=re;
        $("bRetake").hidden=!re;$("bCancel").hidden=!re;
        $("bNew").textContent=snap&&snap.pinned?"Xong bổ sung":"Hồ sơ mới";
        if(re)$("bRetake").textContent="Chụp lại "+nameOf(p);}
        // Đang có lỗi chưa xử lý hoặc câu vừa bỏ qua thì không để /state ghi đè lời báo.
        function show(s){
        if(!s)return;
        snap=s;
        $("title").textContent="Bá Nin Quét · "+(s.name||"");
        if(s.message&&!failed&&s.message!==muted)say(s.message,false);
        var se=$("serial");se.hidden=!s.serial;se.textContent=s.serial||"";
        var c=$("counts");c.hidden=false;
        c.textContent=\#(slot.counter)+(s.gcn||0)+" · GT "+(s.gt||0)+" · hồ sơ "+(s.cases||0);
        render();}
        function lock(on){
        var b=document.querySelectorAll("#app button,#card button,#pick button");
        for(var i=0;i<b.length;i++)b[i].disabled=on;}
        // Màn chọn hồ sơ thay chỗ các nút chụp; Mac quên máy thì màn ấy cũng đóng.
        function screen(joined){
        if(!joined)picking=false;
        $("join").hidden=joined;$("app").hidden=!joined||picking;$("pick").hidden=!joined||!picking;
        if(!joined){$("title").textContent="Bá Nin Quét";$("serial").hidden=true;$("counts").hidden=true;}
        poll();}
        // Mã QR cũ thì Bắt đầu cũng hỏng: giấu đi, chỉ còn lời bảo quét lại.
        function forget(status){
        lane=null;save(null);queue=[];failed=null;snap=null;hold(null);
        render();screen(false);
        if(status===403)$("join").hidden=true;
        say(status===403?"Mã QR này đã cũ. Quét lại mã QR trên màn hình Mac."
        :"Mac đã đóng phiên của máy này. Bấm Bắt đầu để vào lại.",true);}
        function errText(e){
        if(e&&e.status===413)return BIG;
        if(e&&e.msg)return e.msg;
        if(e&&e.name==="AbortError")return "Mac trả lời quá lâu. Thử lại.";
        return navigator.onLine===false||e instanceof TypeError?LOST:"Mac báo lỗi. Thử lại.";}
        function fail(e){if(e instanceof Gone)forget(e.status);else say(errText(e),true);}
        function join(){
        var b=$("bJoin");if(b.disabled)return;
        b.disabled=true;gen++;say("Đang kết nối với Mac…",false);
        call("/join",{name:$("name").value.trim()},{method:"POST"}).then(function(s){
        if(!s||!s.lane)throw new Error("no lane");
        lane=s.lane;save(lane);screen(true);
        if(s.message)show(s);else{$("title").textContent="Bá Nin Quét · "+(s.name||"");refresh();}
        }).catch(fail).then(function(){b.disabled=false;});}
        // Trả lời /state cũ hơn một thao tác vừa làm thì bỏ, kẻo hiện lại trang đã bỏ.
        // Hai lần liền không hỏi được Mac thì báo ngay, không đợi tới lúc gửi ảnh mới biết.
        function refresh(){
        if(!lane||running||busy||polling)return;
        var g=gen;polling=true;
        call("/state",{lane:lane},null,10000).then(function(s){
        polling=false;
        if(misses>1&&!failed)say("Đã nối lại với Mac.",false);
        misses=0;
        if(!running&&!busy&&g===gen)show(s);}).catch(function(e){
        polling=false;
        if(g!==gen)return;
        if(e instanceof Gone)forget(e.status);
        else if(++misses===2&&!failed&&!running&&!busy)say(LOST,true);});}
        function poll(){
        var want=!!lane&&document.visibilityState==="visible";
        if(want&&!timer)timer=setInterval(refresh,3000);
        if(!want&&timer){clearInterval(timer);timer=null;}}
        // Ảnh gửi lỗi còn giữ thì đi trước ảnh mới, đúng thứ tự chụp, không bị bỏ âm thầm.
        function enqueue(files,kind){
        muted="";
        if(failed){queue=failed.concat(queue);total+=failed.length;failed=null;}
        for(var i=0;i<files.length;i++)queue.push({f:files[i],k:kind});
        total+=files.length;
        if(!running)next();}
        // Ảnh lỗi giữ lại cùng các ảnh chưa gửi sau nó, để Gửi lại không phải chụp lại.
        function stop(job,text){
        failed=[job].concat(queue);queue=[];failMsg=text;
        var left=failed.length-1;
        say(text+(left?" Còn "+left+" ảnh chưa gửi.":""),true);}
        // Gửi xong cả loạt: nhắc trang nên chụp lại và ảnh quá lớn, vì lời của từng ảnh đã trôi qua.
        function finish(){
        var t=[];
        if(big)t.push(big+" ảnh quá lớn nên không gửi. Chụp bằng camera thay vì chọn ảnh gốc.");
        if(warns.length&&total>1)t.push("Nên chụp lại "+warns.join(", ")+": bỏ trang đó trên Mac rồi chụp lại.");
        if(lane&&!failed&&t.length){say(t.join(" "),true);muted=snap&&snap.message||"";}}
        function next(){
        var job=queue.shift();
        if(!job||!lane){finish();running=false;queue=[];sent=0;total=0;warns=[];big=0;lock(false);render();return;}
        if(job.f.size>MAX){sent++;big++;return next();}
        running=true;gen++;lock(true);sent++;hold(job.f);
        if(job.p===undefined)job.p=snap&&snap.page?snap.page.thumb:"";
        var n=total>1?" "+sent+"/"+total:"";
        say("Đang gửi ảnh…"+n,false);$("veil").textContent="Đang gửi…"+n;render();
        call("/upload",{lane:lane,kind:job.k},{method:"POST",body:job.f,
        headers:{"Content-Type":job.f.type||"image/jpeg"}}).then(function(r){
        if(r.lane)show(r.lane);
        if(r.ok===false)stop(job,r.message||"Mac không nhận ảnh này.");
        else{
        if(r.message)say(r.message,false);hold(null);
        var p=r.lane&&r.lane.page;if(p&&p.level==="warn")warns.push(nameOf(p));}
        next();
        }).catch(function(e){
        if(e instanceof Gone)forget(e.status);
        else if(e&&e.status===413){big++;hold(null);}
        else stop(job,errText(e));
        next();});}
        function act(p,q){
        var o={lane:lane};for(var k in q)o[k]=q[k];
        busy=true;gen++;muted="";lock(true);
        call(p,o,{method:"POST"}).then(show).catch(function(e){fail(e);muted=snap&&snap.message||"";})
        .then(function(){busy=false;lock(running);refresh();});}
        function pick(on){picking=on;screen(!!lane);window.scrollTo(0,0);}
        function note(text){
        var l=$("list"),p=document.createElement("p");
        l.textContent="";p.className="hint";p.textContent=text;l.appendChild(p);}
        // Mỗi hồ sơ một nút dựng bằng DOM: tên, số trang, và nhãn còn thiếu gì nếu có.
        function row(c){
        var b=document.createElement("button"),s=document.createElement("small");
        b.className="case";b.appendChild(document.createTextNode(c.name||"Chưa có tên"));
        s.textContent=\#(slot.counter)+(c.gcn||0)+" · GT "+(c.gt||0);b.appendChild(s);
        if(c.need){var w=document.createElement("span");w.className="chip warn";w.textContent=c.need;b.appendChild(w);}
        b.onclick=function(){if(running||busy)return;pick(false);act("/attach",{"case":c.id});};
        return b;}
        // Danh sách lấy mới mỗi lần mở, vì hồ sơ trên Mac đổi liên tục.
        function fix(){
        if(running||busy||!lane)return;
        note("Đang lấy danh sách hồ sơ…");pick(true);
        busy=true;muted="";lock(true);
        call("/cases",{lane:lane},null,10000).then(function(r){
        var a=r&&r.cases||[],l=$("list");
        if(!a.length)return note("Lô này chưa có hồ sơ nào.");
        l.textContent="";
        for(var i=0;i<a.length;i++)l.appendChild(row(a[i]));
        }).catch(function(e){pick(false);fail(e);muted=snap&&snap.message||"";})
        .then(function(){busy=false;lock(running);});}
        function picker(btn,input){
        $(btn).onclick=function(){if(!running&&!busy)$(input).click();};
        $(input).onchange=function(){
        var f=Array.prototype.slice.call(this.files||[]);this.value="";
        if(f.length)enqueue(f,$(btn).getAttribute("data-k"));};}
        picker("bGCN","cGCN");picker("bGT","cGT");picker("pGCN","fGCN");picker("pGT","fGT");
        $("bRetake").onclick=function(){var p=snap&&snap.page;if(p&&!running&&!busy)$("c"+kindOf(p)).click();};
        $("bCancel").onclick=function(){if(!running&&!busy)act("/retake",{cancel:"1"});};
        $("bRe").onclick=function(){if(snap&&snap.page&&!running&&!busy)act("/retake",{});};
        $("bDel").onclick=function(){
        var p=snap&&snap.page;
        if(!p||running||busy||!confirm("Bỏ "+nameOf(p)+" khỏi hồ sơ?"))return;
        act("/delete",{page:p.id});};
        // Mất trả lời nhưng Mac đã lưu: hỏi lại trước, kẻo Gửi lại thành hai trang giống nhau.
        $("bSend").onclick=function(){
        if(running||busy||!failed)return;
        function go(){queue=failed;failed=null;sent=0;total=queue.length;next();}
        if(failed.length!==1)return go();
        var j=failed[0];busy=true;lock(true);
        call("/state",{lane:lane},null,10000).then(function(s){
        busy=false;lock(false);
        var p=s&&s.page;
        if(p&&j.p!==undefined&&p.thumb!==j.p){failed=null;hold(null);muted="";show(s);say("Mac đã nhận ảnh này.",false);}
        else go();
        }).catch(function(e){busy=false;lock(false);if(e instanceof Gone)forget(e.status);else go();});};
        $("bSkip").onclick=function(){
        if(running)return;
        failed=null;hold(null);muted=snap&&snap.message||"";say("Đã bỏ ảnh chưa gửi.",false);render();};
        $("shot").onerror=function(){this.hidden=true;};
        $("bNew").onclick=function(){
        if(running||busy||!confirm(snap&&snap.pinned?"Xong bổ sung? Ảnh gửi sau sẽ vào hồ sơ mới."
        :"Bắt đầu hồ sơ mới? Ảnh gửi sau sẽ vào hồ sơ khác."))return;
        act("/new",{});};
        $("bFix").onclick=fix;
        $("bBack").onclick=function(){if(!running&&!busy)pick(false);};
        $("bJoin").onclick=join;
        $("name").onkeydown=function(e){if(e.key==="Enter"&&!e.isComposing)join();};
        document.addEventListener("visibilitychange",function(){poll();if(document.visibilityState==="visible")refresh();});
        lane=load();
        if(lane){screen(true);refresh();}
        else{screen(false);say("Nhập tên rồi bấm Bắt đầu để gửi ảnh sang Mac.",false);}
        })();
        </script>
        </body></html>

        """#
    }
}
