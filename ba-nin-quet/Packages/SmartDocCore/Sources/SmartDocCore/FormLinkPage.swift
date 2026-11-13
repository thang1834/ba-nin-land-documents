import Foundation

public enum FormLinkPage {
    /// Trang HTML duy nhất cho điện thoại của cửa sổ Đơn đăng ký: chụp hai mặt căn cước, ký tên, và chụp phiếu kê thửa khi
    /// Mac nhận phiếu cho đơn đang mở (đơn nhiều thửa đang sửa). Đơn trên Mac đã xong thì ảnh đầu tiên mở đơn mới cho người
    /// kế tiếp (`FormLinkState.next`). `token` nil → chỉ một dòng "Quét mã QR trên màn hình Mac để bắt đầu." Không tải gì
    /// từ ngoài (không CDN, không font), theo sáng/tối của máy; riêng khung ký luôn nền trắng như tờ giấy.
    public static func html(token: String?) -> String {
        guard let token else { return head + idleBody }
        return head + appBody(token: PhoneLinkPage.jsString(token))
    }

    /// Chữ thường của từng mục để ghép câu ("Chụp mặt trước", "Bỏ ảnh mặt sau").
    static func label(_ item: FormLinkItem) -> String { item.title.lowercased() }

    /// Ba mục của hồ sơ, tính vào câu "Đã đủ…". Phiếu kê thửa chỉ là ảnh cho sheet đang mở trên Mac, không thuộc hồ sơ.
    static let recordItems: [FormLinkItem] = [.front, .back, .signature]
    /// Thứ tự thẻ trên trang theo thứ tự làm một đơn: hai mặt thẻ, phiếu kê thửa (chỉ hiện ở đơn nhiều thửa), rồi ký.
    static let order: [FormLinkItem] = [.front, .back, .slip, .signature]

    private static func hint(_ item: FormLinkItem) -> String {
        switch item {
        case .front: "Mặt có ảnh chân dung"
        case .back: "Mặt có chip"
        case .signature: "Người kê khai ký bằng ngón tay trên màn hình"
        case .slip: "Bảng tờ, thửa, diện tích viết tay. Chụp thẳng, thấy đủ cả tờ."
        }
    }

    /// Một thẻ lớn: tên mục, dấu trạng thái, lời nhắc của Mac, câu của lần gửi gần nhất, nút chính và nút bỏ. Thẻ phiếu ẩn
    /// cho tới khi Mac báo nhận phiếu cho đơn này.
    private static func card(_ item: FormLinkItem) -> String {
        let key = item.rawValue
        let action = item == .signature ? "Ký tên" : "Chụp \(label(item))"
        return """
        <div class="card" id="c_\(key)"\(item == .slip ? " hidden" : "")>
        <div class="head"><h2>\(item.title)</h2><span class="chip none" id="s_\(key)">Chưa có</span></div>
        <p class="hint">\(hint(item))</p>
        <ul class="warns" id="w_\(key)" hidden></ul>
        <p class="note" id="n_\(key)" hidden></p>
        <div class="acts"><button class="go" id="b_\(key)" disabled>\(action)</button>\
        <button class="drop" id="d_\(key)" hidden></button></div>
        </div>

        """
    }

    /// Bảng màu và cỡ chữ lấy theo trang "Quét từ nhiều điện thoại" (`PhoneLinkPage`) để hai trang trông là một app.
    private static let head = #"""
    <!doctype html>
    <html lang="vi">
    <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
    <meta name="format-detection" content="telephone=no">
    <meta name="color-scheme" content="light dark">
    <link rel="icon" href="data:,">
    <title>Đơn đăng ký đất đai</title>
    <style>
    :root{--bg:#f2f2f7;--card:#fff;--text:#1c1c1e;--sub:#6c6c70;--line:#d1d1d6;--main:#0a66d6;
    --soft:#e5e5ea;--err:#c62828;--errbg:#fdecea;--okbg:#e3f6e8;--ok:#1d6b38;--wbg:#fff1dc;--w:#9a5a00}
    @media (prefers-color-scheme:dark){:root{--bg:#000;--card:#1c1c1e;--text:#f2f2f7;--sub:#a1a1a6;--line:#38383a;
    --main:#1f6fd6;--soft:#2c2c2e;--err:#ff6b60;--errbg:#3a1714;--okbg:#14321e;--ok:#6fd690;--wbg:#3a2a10;
    --w:#ffb35c}}
    *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
    html,body{margin:0;background:var(--bg);color:var(--text)}
    body{font:18px/1.4 -apple-system,system-ui,"Segoe UI",Roboto,sans-serif;-webkit-text-size-adjust:100%;
    padding:calc(16px + env(safe-area-inset-top)) calc(16px + env(safe-area-inset-right))
    calc(24px + env(safe-area-inset-bottom)) calc(16px + env(safe-area-inset-left))}
    main{max-width:520px;margin:0 auto}
    h1{font-size:20px;font-weight:600;margin:0 0 14px}
    h2{font-size:22px;font-weight:700;margin:0}
    .card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-bottom:14px}
    .card.err{border-color:var(--err);background:var(--errbg)}
    .card.err #msg{color:var(--err)}
    #msg{font-size:20px;font-weight:500;margin:0}
    #read{font-size:18px;font-weight:600;margin:10px 0 0;word-break:break-word}
    .head{display:flex;align-items:center;justify-content:space-between}
    .chip{display:inline-block;padding:6px 12px;border-radius:999px;font-size:16px;font-weight:600;white-space:nowrap;
    margin-left:10px}
    .chip.none{background:var(--soft);color:var(--sub)}.chip.busy{background:var(--soft);color:var(--text)}
    .chip.ok{background:var(--okbg);color:var(--ok)}.chip.warn{background:var(--wbg);color:var(--w)}
    .chip.bad{background:var(--errbg);color:var(--err)}
    .hint{color:var(--sub);font-size:16px;margin:4px 0 0}
    .warns{margin:12px 0 0;padding:10px 12px 10px 32px;border-radius:12px;background:var(--wbg);color:var(--w);
    font-size:17px}
    .note{font-size:17px;margin:12px 0 0}
    .note.bad{color:var(--err)}
    .acts{display:flex;margin-top:14px}
    button{font:inherit;font-size:20px;font-weight:600;border:0;border-radius:16px;min-height:60px;padding:8px 16px;
    cursor:pointer;touch-action:manipulation;-webkit-user-select:none;user-select:none}
    button:disabled{opacity:.45}
    button:active:not(:disabled){filter:brightness(.85)}
    .go{flex:1;background:var(--main);color:#fff}
    .go.done,.drop{background:var(--soft);color:var(--text)}
    .drop{font-size:17px;margin-left:10px}
    .drop.again{background:var(--main);color:#fff}
    .vh{position:absolute;width:1px;height:1px;opacity:0;overflow:hidden;pointer-events:none}
    [hidden]{display:none!important}
    #pad{position:fixed;top:0;left:0;right:0;bottom:0;z-index:10;overflow:hidden;background:#fff;color:#1c1c1e;
    touch-action:none;overscroll-behavior:none;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
    #sheet{position:absolute;top:0;left:0;display:flex;flex-direction:column;-webkit-transform-origin:0 0;
    transform-origin:0 0;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom)
    env(safe-area-inset-left)}
    #sheet.rot{padding:env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)
    env(safe-area-inset-top)}
    #ptitle{margin:0;padding:10px 16px 8px;font-size:18px;font-weight:600;white-space:nowrap;overflow:hidden;
    text-overflow:ellipsis}
    #ptitle.bad{color:#c62828}
    #area{position:relative;flex:1;min-height:0;margin:0 12px;border:1px dashed #c7c7cc;border-radius:14px;
    overflow:hidden;background:#fff}
    #base{position:absolute;left:7%;right:7%;top:68%;border-top:2px solid #d1d1d6}
    #hint{position:absolute;left:0;right:0;top:68%;margin:10px 0 0;text-align:center;color:#8e8e93;font-size:16px}
    #ink{position:absolute;top:0;left:0;width:100%;height:100%;touch-action:none;cursor:crosshair}
    #pveil{position:absolute;top:0;left:0;right:0;bottom:0;display:flex;align-items:center;justify-content:center;
    background:rgba(255,255,255,.82);font-size:20px;font-weight:600}
    #pbar{display:flex;padding:10px 12px}
    #pbar button{flex:1;min-height:56px;background:#e5e5ea;color:#1c1c1e;margin-right:10px}
    #pbar #pDone{flex:1.6;background:#0a66d6;color:#fff;margin-right:0}
    </style>
    </head>

    """#

    private static let idleBody = #"""
    <body><main><h1>Đơn đăng ký đất đai</h1>
    <div class="card"><p id="msg">Quét mã QR trên màn hình Mac để bắt đầu.</p></div></main>
    </body></html>

    """#

    // Mọi chữ do Mac gửi về (lời nhắc, câu trả lời, họ tên, số) đều đặt bằng textContent, không bao giờ dựng thành HTML.
    private static func appBody(token: String) -> String {
        let keys = recordItems.map { PhoneLinkPage.jsString($0.rawValue) }.joined(separator: ",")
        let labels = FormLinkItem.allCases.map { "\(PhoneLinkPage.jsString($0.rawValue)):\(PhoneLinkPage.jsString(label($0)))" }
            .joined(separator: ",")
        let megabytes = FormLinkHub.maxUpload / (1024 * 1024)
        return #"""
        <body><main id="main">
        <h1>Đơn đăng ký đất đai</h1>
        <div class="card" id="top"><p id="msg" role="status" aria-live="polite">Đang kết nối với Mac…</p>
        <p id="read" hidden></p></div>
        <section id="items" hidden>
        \#(order.map(card).joined())</section>
        <input class="vh" type="file" id="cam" accept="image/*" capture="environment" tabindex="-1" aria-hidden="true">
        </main>
        <div id="pad" role="dialog" aria-modal="true" aria-label="Ký tên" hidden><div id="sheet">
        <p id="ptitle" role="status" aria-live="polite"></p>
        <div id="area"><div id="base"></div><p id="hint"></p>
        <canvas id="ink" aria-label="Khung ký tên"></canvas><div id="pveil" hidden>Đang gửi…</div></div>
        <div id="pbar"><button id="pCancel">Hủy</button><button id="pClear">Ký lại</button>
        <button id="pDone">Xong</button></div>
        </div></div>
        <script>
        (function(){
        "use strict";
        var T=\#(token),ITEMS=[\#(keys)],LABEL={\#(labels)},SIG=\#(PhoneLinkPage.jsString(FormLinkItem.signature.rawValue)),
        SLIP=\#(PhoneLinkPage.jsString(FormLinkItem.slip.rawValue)),ALL=ITEMS.concat([SLIP]),
        MAX=\#(FormLinkHub.maxUpload),st=null,dead=false,busy=false,sending="",doing="",polling=false,timer=null,misses=0,
        gen=0,notice="",noticeBad=false,notes={},retry={},want=null,
        NEXT="Chụp mặt trước căn cước của người kế tiếp: Mac tự mở đơn mới.",
        BIG="Ảnh quá lớn (trên \#(megabytes) MB). Chụp lại bằng camera của điện thoại.",
        LOST="Không gửi được sang Mac. Kiểm tra Wi-Fi và Bá Nin Quét trên Mac còn mở.";
        function $(id){return document.getElementById(id);}
        function href(p,q){var s=p+"?t="+encodeURIComponent(T),k;for(k in q)s+="&"+k+"="+encodeURIComponent(q[k]);return s;}
        // Mất mạng giữa chừng thì không treo mãi: quá hạn là báo lỗi.
        function call(p,q,opt,ms){
        var o=opt||{},ac=window.AbortController?new AbortController():null,to=null;
        o.cache="no-store";
        if(ac){o.signal=ac.signal;to=setTimeout(function(){ac.abort();},ms);}
        return fetch(href(p,q),o).then(function(r){
        if(r.ok)return r.json();
        return r.json().catch(function(){return {};}).then(function(j){
        var e=new Error("HTTP "+r.status);e.status=r.status;e.reply=j||{};throw e;});
        }).then(function(v){clearTimeout(to);return v;},function(e){clearTimeout(to);throw e;});}
        function errText(e){
        if(e&&e.reply&&e.reply.message)return e.reply.message;
        if(e&&e.status===413)return BIG;
        if(e&&e.name==="AbortError")return "Mac trả lời quá lâu. Thử lại.";
        return e&&e.status?"Mac báo lỗi. Thử lại.":LOST;}
        function sig(k){return k===SIG;}
        function entry(k){return st&&st.items&&st.items[k]||null;}
        function redo(e){return !!e&&(e.cropped===false||!!(e.warnings&&e.warnings.length));}
        function tell(t,bad){notice=t;noticeBad=!!bad;}
        // Câu trên cùng khi không có gì cần báo: việc nên làm tiếp, tính từ trạng thái của Mac.
        function guide(){
        var have=0,again=0,i,e;
        if(!st)return "Đang kết nối với Mac…";
        if(st.next)return NEXT;
        if(!st.form)return "Mac chưa mở đơn nào. Mở Đơn đăng ký trên Mac rồi chụp.";
        for(i=0;i<ITEMS.length;i++){e=entry(ITEMS[i]);if(e){have++;if(redo(e))again++;}}
        if(again)return "Có ảnh nên chụp lại. Xem lời nhắc ở dưới.";
        if(st.sheet&&!entry(SLIP))return "Mac đang mở Đọc phiếu bằng AI: chụp phiếu kê thửa.";
        if(have===ITEMS.length)return "Đã đủ hai mặt thẻ và chữ ký. Xem lại đơn trên Mac.";
        if(st.slip&&!entry(SLIP)&&entry(ITEMS[0])&&entry(ITEMS[1]))return "Đã đủ hai mặt thẻ. Chụp phiếu kê thửa để AI đọc.";
        return "Chụp hai mặt thẻ căn cước, rồi mời người dân ký tên.";}
        function fill(ul,lines){
        var i,li;
        ul.textContent="";ul.hidden=!lines.length;
        for(i=0;i<lines.length;i++){li=document.createElement("li");li.textContent=lines[i];ul.appendChild(li);}}
        function paint(){
        var on=!!st&&!dead,ready=on&&!!st.form&&!busy,lost=misses>1&&!dead,i,k,e,r,n,text,cls,lines,el,who;
        $("items").hidden=!on;
        for(i=0;i<ALL.length;i++){
        k=ALL[i];e=entry(k);r=retry[k];n=notes[k];lines=[];
        if(sending===k){text=doing;cls="busy";}
        else if(r){text="Chưa gửi được";cls="bad";}
        else if(!e){text="Chưa có";cls="none";}
        else if(redo(e)){
        text=sig(k)?"Cần ký lại":"Cần chụp lại";cls="warn";
        lines=e.warnings&&e.warnings.length?e.warnings:["Mac chưa cắt được thẻ. Chụp lại cho thấy đủ bốn mép thẻ."];}
        else{text="Đã gửi ✓";cls="ok";}
        el=$("s_"+k);el.textContent=text;el.className="chip "+cls;
        fill($("w_"+k),lines);
        el=$("n_"+k);el.hidden=!n;el.textContent=n?n.t:"";el.className="note"+(n&&n.bad?" bad":"");
        el=$("b_"+k);el.disabled=!ready;
        el.textContent=sig(k)?(e?"Ký lại":"Ký tên"):(e?"Chụp lại ":"Chụp ")+LABEL[k];
        el.className="go"+(r||(e&&!redo(e))?" done":"");
        // Ảnh phiếu không có nút bỏ: nó nằm trong sheet trên Mac, thay hay bỏ ở đó; chỉ còn Gửi lại khi chưa tới được Mac.
        el=$("d_"+k);el.disabled=!ready;el.hidden=!(r||(e&&k!==SLIP));
        el.textContent=r?"Gửi lại":sig(k)?"Bỏ chữ ký":"Bỏ ảnh";el.className="drop"+(r?" again":"");}
        // Thẻ phiếu hiện khi Mac nhận ảnh phiếu cho đơn này, và còn ở lại khi có việc dở (đang gửi, chờ Gửi lại, câu báo lỗi).
        $("c_"+SLIP).hidden=!on||!(st.slip||sending===SLIP||!!retry[SLIP]||(!!notes[SLIP]&&notes[SLIP].bad));
        who=on?[st.name,st.number].filter(function(x){return !!x;}).join(" · "):"";
        $("read").hidden=!who;$("read").textContent=who?"Đã đọc: "+who:"";
        $("msg").textContent=dead?"Mã QR này đã cũ. Quét lại mã QR trên màn hình Mac."
        :lost?"Mất kết nối với Mac. Đang thử lại…":notice||guide();
        $("top").className="card"+(dead||lost||(notice&&noticeBad)?" err":"");}
        function reset(){notes={};retry={};closePad();}
        // own: trạng thái đến kèm trả lời của chính lần gửi này (ảnh của người kế tiếp vừa mở đơn mới), không phải Mac tự
        // sang đơn khác, nên không báo "Đơn mới". Mac vừa lưu đơn (next) thì câu hướng dẫn đã nói việc tiếp theo.
        function show(s,own){
        var moved,k;
        if(!s||typeof s.form!=="string")return;
        moved=!!st&&st.form!==s.form;st=s;
        if(moved){reset();if(s.form&&!s.next&&!own)tell("Đơn mới — chụp cho người kế tiếp.",false);}
        // Ảnh Mac không còn giữ thì câu "đã nhận" của nó cũng thôi; câu báo lỗi ở lại tới lần bấm sau.
        for(k in notes)if(!entry(k)&&!notes[k].bad)delete notes[k];
        paint();}
        function expire(){dead=true;poll();closePad();paint();}
        // Trả lời /state cũ hơn một thao tác vừa làm thì bỏ, kẻo hiện lại ảnh đã bỏ.
        function refresh(){
        var g=gen;
        if(dead||busy||polling)return;
        polling=true;
        call("/state",{},null,10000).then(function(s){
        polling=false;
        if(misses>1)tell("Đã nối lại với Mac.",false);
        misses=0;
        if(!busy&&g===gen)show(s);else paint();
        },function(e){
        polling=false;
        if(e&&e.status===403)return expire();
        misses++;paint();});}
        function visible(){return document.visibilityState?document.visibilityState==="visible":!document.hidden;}
        function poll(){
        var on=!dead&&visible();
        if(on&&!timer)timer=setInterval(refresh,3000);
        if(!on&&timer){clearInterval(timer);timer=null;}}
        // Gửi hay bỏ ảnh: mỗi lúc một việc. ko(câu, mất): mất là không nhận được trả lời nào của Mac.
        function act(path,k,form,opt,verb,ok,ko){
        busy=true;sending=k;doing=verb;gen++;notice="";delete notes[k];delete retry[k];paint();
        call(path,{item:k,form:form},opt,90000).then(function(r){
        busy=false;sending="";
        if(r.state)show(r.state,true);
        if(r.ok===false)ko(r.message||"Mac không nhận. Thử lại.",false);else ok(r);
        paint();
        },function(e){
        busy=false;sending="";
        if(e&&e.status===403)return expire();
        if(e&&e.reply&&e.reply.state)show(e.reply.state);
        ko(errText(e),!(e&&e.status));
        paint();});}
        // Ảnh không tới được Mac thì giữ lại để Gửi lại (thành nút nổi), khỏi chụp lần nữa. Gửi trùng không sao: mỗi mặt
        // chỉ một ảnh.
        function photo(k,blob,form){
        if(blob.size>MAX){delete retry[k];notes[k]={t:BIG,bad:true};paint();return;}
        act("/upload",k,form,{method:"POST",body:blob,headers:{"Content-Type":blob.type||"image/jpeg"}},"Đang gửi…",
        function(r){if(r.message)notes[k]={t:r.message,bad:false};},
        function(text,lostReply){notes[k]={t:text,bad:true};if(lostReply)retry[k]={blob:blob,form:form};});}
        function drop(k){
        if(!st||!st.form||!entry(k))return;
        if(!confirm("Bỏ "+(sig(k)?"":"ảnh ")+LABEL[k]+" khỏi đơn?"))return;
        act("/remove",k,st.form,{method:"POST"},"Đang bỏ…",
        function(r){if(r.message)tell(r.message,false);},
        function(text){notes[k]={t:text,bad:true};});}
        // Mã đơn ghi lúc bấm nút: ảnh chụp cho người này không rơi vào đơn của người sau nếu Mac đã bấm Đơn mới.
        function wire(k){
        $("b_"+k).onclick=function(){
        var c=$("cam");
        if(busy||dead||!st||!st.form)return;
        if(sig(k))return openPad();
        want={k:k,form:st.form};notice="";c.value="";c.click();};
        $("d_"+k).onclick=function(){
        var r=retry[k];
        if(busy||dead)return;
        if(r)photo(k,r.blob,r.form);else if(k!==SLIP)drop(k);};}

        // Khung ký: nét lưu thành danh sách điểm (theo điểm CSS của khung) để vẽ lại khi xoay máy và trước khi gửi.
        var pad=$("pad"),sheet=$("sheet"),cv=$("ink"),ctx=null,strokes=[],cur=null,pid=null,W=0,H=0,rot=false,open=false,
        padBusy=false,padForm="",hist=false,popSkip=0,scrollY0=0;
        function padSay(t){
        var p=$("ptitle");
        p.textContent=t||(st&&st.name?"Người ký: "+st.name:"Ký tên vào khung");p.className=t?"bad":"";}
        function padLock(on){
        $("pCancel").disabled=on;$("pClear").disabled=on;$("pDone").disabled=on;$("pveil").hidden=!on;}
        function pen(){ctx.lineWidth=3;ctx.lineCap="round";ctx.lineJoin="round";ctx.strokeStyle="#000";ctx.fillStyle="#000";}
        function mid(a,b){return {x:(a.x+b.x)/2,y:(a.y+b.y)/2};}
        function dot(p){ctx.beginPath();ctx.arc(p.x,p.y,1.5,0,2*Math.PI);ctx.fill();}
        // Đoạn mới nhất của nét đang ký: cong qua trung điểm hai điểm liền nhau, nên nét mượt dù ngón tay đi nhanh.
        function grow(s){
        var k=s.length-1,a,m;
        if(k<1)return;
        m=mid(s[k-1],s[k]);ctx.beginPath();
        if(k===1){ctx.moveTo(s[0].x,s[0].y);ctx.lineTo(m.x,m.y);}
        else{a=mid(s[k-2],s[k-1]);ctx.moveTo(a.x,a.y);ctx.quadraticCurveTo(s[k-1].x,s[k-1].y,m.x,m.y);}
        ctx.stroke();}
        // Cả một nét, đúng hình đã vẽ dần ở trên.
        function trace(s){
        var n=s.length,i,m;
        if(n===1)return dot(s[0]);
        m=mid(s[0],s[1]);ctx.beginPath();ctx.moveTo(s[0].x,s[0].y);ctx.lineTo(m.x,m.y);
        for(i=1;i<n-1;i++){m=mid(s[i],s[i+1]);ctx.quadraticCurveTo(s[i].x,s[i].y,m.x,m.y);}
        ctx.lineTo(s[n-1].x,s[n-1].y);ctx.stroke();}
        // Không tô nền: nền trắng và đường kẻ là của trang, khung chỉ có nét.
        function redraw(){
        var i;
        if(!ctx)return;
        ctx.save();ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,cv.width,cv.height);ctx.restore();
        pen();
        for(i=0;i<strokes.length;i++)trace(strokes[i]);}
        function inkLength(){
        var t=0,i,j,s,dx,dy;
        for(i=0;i<strokes.length;i++){s=strokes[i];
        for(j=1;j<s.length;j++){dx=s[j].x-s[j-1].x;dy=s[j].y-s[j-1].y;t+=Math.sqrt(dx*dx+dy*dy);}}
        return t;}
        // Khung đổi cỡ (xoay máy, thanh địa chỉ co giãn): nét giữ cỡ và vị trí tương đối, chỉ thu nhỏ khi khung mới
        // không chứa nổi. Không co giãn theo khung, kẻo xoay qua lại vài lần chữ ký nhỏ dần.
        function refit(w,h){
        var ax=1e9,ay=1e9,bx=-1e9,by=-1e9,m=12,i,j,p,k,cx,cy,nx,ny,hw,hh;
        if(!strokes.length||!W||!H)return;
        for(i=0;i<strokes.length;i++)for(j=0;j<strokes[i].length;j++){p=strokes[i][j];
        if(p.x<ax)ax=p.x;if(p.x>bx)bx=p.x;if(p.y<ay)ay=p.y;if(p.y>by)by=p.y;}
        k=Math.max(.05,Math.min(1,(w-2*m)/Math.max(bx-ax,1),(h-2*m)/Math.max(by-ay,1)));
        cx=(ax+bx)/2;cy=(ay+by)/2;hw=(bx-ax)*k/2+m;hh=(by-ay)*k/2+m;
        nx=Math.max(hw,Math.min(w-hw,cx/W*w));ny=Math.max(hh,Math.min(h-hh,cy/H*h));
        for(i=0;i<strokes.length;i++)for(j=0;j<strokes[i].length;j++){p=strokes[i][j];
        p.x=(p.x-cx)*k+nx;p.y=(p.y-cy)*k+ny;}}
        // Chữ ký cần bề ngang: máy đang cầm dọc thì khung tự quay ngang theo cạnh dài, người ký chỉ việc xoay máy
        // (kể cả khi máy khóa xoay màn hình).
        function fit(){
        var iw=pad.clientWidth,ih=pad.clientHeight,w,h,d;
        if(!open||!iw||!ih)return;
        rot=ih>iw;
        sheet.className=rot?"rot":"";
        sheet.style.width=(rot?ih:iw)+"px";sheet.style.height=(rot?iw:ih)+"px";
        sheet.style.webkitTransform=sheet.style.transform=rot?"translateX("+iw+"px) rotate(90deg)":"none";
        $("hint").textContent=rot?"Xoay ngang điện thoại cho rộng, rồi ký trên đường kẻ":"Ký tên trên đường kẻ";
        w=cv.clientWidth;h=cv.clientHeight;
        if(!w||!h||(ctx&&w===W&&h===H))return;
        d=Math.min(window.devicePixelRatio||1,3);
        cur=null;pid=null;refit(w,h);W=w;H=h;
        cv.width=Math.round(w*d);cv.height=Math.round(h*d);
        ctx=cv.getContext("2d");ctx.setTransform(d,0,0,d,0,0);
        redraw();}
        // Tọa độ trong khung dù khung đang quay 90°; ra ngoài mép thì nét bám mép.
        function at(e){
        var r=cv.getBoundingClientRect(),x=rot?e.clientY-r.top:e.clientX-r.left,y=rot?r.right-e.clientX:e.clientY-r.top;
        return {x:Math.max(0,Math.min(W,x)),y:Math.max(0,Math.min(H,y))};}
        // Chỉ theo một ngón: bàn tay tì lên màn hình không vẽ thêm nét.
        function down(e,id){
        if(pid!==null||padBusy||!ctx)return;
        pid=id;cur=[at(e)];strokes.push(cur);pen();dot(cur[0]);
        $("hint").hidden=true;padSay("");}
        function move(e){
        var p=at(e),a=cur[cur.length-1],dx=p.x-a.x,dy=p.y-a.y;
        if(dx*dx+dy*dy<1)return;
        cur.push(p);grow(cur);}
        function up(){
        var k=cur?cur.length-1:0,m;
        if(k>0){m=mid(cur[k-1],cur[k]);ctx.beginPath();ctx.moveTo(m.x,m.y);ctx.lineTo(cur[k].x,cur[k].y);ctx.stroke();}
        cur=null;pid=null;}
        function touchOf(e){
        var l=e.changedTouches,i;
        for(i=0;i<l.length;i++)if(l[i].identifier===pid)return l[i];
        return null;}
        if(window.PointerEvent){
        cv.addEventListener("pointerdown",function(e){
        if(pid!==null||(e.pointerType==="mouse"&&e.button!==0))return;
        e.preventDefault();
        try{cv.setPointerCapture(e.pointerId);}catch(x){}
        down(e,e.pointerId);});
        cv.addEventListener("pointermove",function(e){
        var l,i;
        if(e.pointerId!==pid||!cur)return;
        e.preventDefault();
        l=e.getCoalescedEvents?e.getCoalescedEvents():null;
        if(!l||!l.length)l=[e];
        for(i=0;i<l.length;i++)move(l[i]);});
        cv.addEventListener("pointerup",function(e){if(e.pointerId===pid)up();});
        cv.addEventListener("pointercancel",function(e){if(e.pointerId===pid)up();});
        }else{
        // Safari cũ chưa có pointer events.
        cv.addEventListener("touchstart",function(e){
        var t=e.changedTouches[0];
        e.preventDefault();
        if(pid===null)down(t,t.identifier);},{passive:false});
        cv.addEventListener("touchmove",function(e){
        var t=cur?touchOf(e):null;
        e.preventDefault();
        if(t)move(t);},{passive:false});
        cv.addEventListener("touchend",function(e){if(cur&&touchOf(e))up();});
        cv.addEventListener("touchcancel",function(e){if(cur&&touchOf(e))up();});}
        // Đang ký thì trang không cuộn, không phóng to, không hiện menu giữ ngón.
        pad.addEventListener("touchmove",function(e){e.preventDefault();},{passive:false});
        pad.addEventListener("gesturestart",function(e){e.preventDefault();});
        cv.addEventListener("contextmenu",function(e){e.preventDefault();});
        // Gửi các nét chứ không gửi ảnh: Mac dựng lại nét và biết người ký viết theo hướng nào, nên cầm máy ngang hay dọc,
        // chữ ký vào đơn vẫn đúng chiều giấy. Toạ độ theo điểm CSS của khung, một chữ số lẻ.
        function inkJSON(){
        var s=[],i,j,a,p;
        for(i=0;i<strokes.length;i++){a=[];
        for(j=0;j<strokes[i].length;j++){p=strokes[i][j];a.push(Math.round(p.x*10)/10,Math.round(p.y*10)/10);}
        s.push(a);}
        return JSON.stringify({w:W,h:H,s:s});}
        // Nút lùi của máy đóng khung ký chứ không rời trang: mở khung thì thêm một mốc lịch sử.
        function openPad(){
        if(open||busy||dead||!st||!st.form)return;
        open=true;padBusy=false;padForm=st.form;notice="";strokes=[];cur=null;pid=null;
        scrollY0=window.pageYOffset||0;
        $("main").hidden=true;pad.hidden=false;
        padLock(false);padSay("");$("hint").hidden=false;
        fit();redraw();
        try{history.pushState({pad:1},"");hist=true;}catch(e){hist=false;}}
        function closePad(viaBack){
        if(!open)return;
        open=false;padBusy=false;strokes=[];cur=null;pid=null;
        pad.hidden=true;$("main").hidden=false;window.scrollTo(0,scrollY0);
        if(hist&&!viaBack){popSkip=Date.now()+600;try{history.back();}catch(e){}}
        hist=false;paint();}
        function finish(){
        if(padBusy||!open)return;
        if(cur)up();
        if(inkLength()<20){padSay("Chưa có nét ký — ký vào khung rồi bấm Xong.");return;}
        padBusy=true;padLock(true);
        act("/upload",SIG,padForm,{method:"POST",body:inkJSON(),headers:{"Content-Type":"application/json"}},"Đang gửi…",
        function(r){if(r.message)notes[SIG]={t:r.message,bad:false};closePad();},
        function(text){
        if(open){padBusy=false;padLock(false);padSay(text);}
        else notes[SIG]={t:text,bad:true};});}
        $("pDone").onclick=finish;
        $("pCancel").onclick=function(){if(!padBusy)closePad();};
        $("pClear").onclick=function(){
        if(padBusy)return;
        strokes=[];cur=null;pid=null;redraw();$("hint").hidden=false;padSay("");};
        window.addEventListener("popstate",function(){if(Date.now()<popSkip)popSkip=0;else closePad(true);});
        window.addEventListener("resize",fit);
        window.addEventListener("orientationchange",function(){setTimeout(fit,300);});
        document.addEventListener("keydown",function(e){if(open&&!padBusy&&e.keyCode===27)closePad();});

        for(var i=0;i<ALL.length;i++)wire(ALL[i]);
        $("cam").onchange=function(){
        var f=this.files&&this.files[0],w=want;
        want=null;this.value="";
        if(f&&w)photo(w.k,f,w.form);};
        document.addEventListener("visibilitychange",function(){poll();if(visible())refresh();});
        paint();poll();refresh();
        })();
        </script>
        </body></html>

        """#
    }
}
