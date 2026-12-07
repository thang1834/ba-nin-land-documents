/*
 * Thư viện thao tác trang VBDLIS (bước riêng của Xã Cẩm Lý) – chạy trong MAIN world của trang (để dùng jQuery/Select2 của trang).
 * Mỗi bước được gọi qua window.__vbd.run(tenBuoc, thamSo) và luôn trả về {ok, data, log, error}.
 * Không đọc cookie/token, không gọi API nội bộ – chỉ thao tác giao diện như người dùng.
 */
(() => {
  const VERSION = 34;
  let DELAY = 2000; // thời gian chờ tải dữ liệu sau xác nhận/chuyển tiếp (ms), Extension gửi sang
  // Lần cuối NGƯỜI DÙNG bấm / gõ trên trang (sự kiện thật, isTrusted) – luồng Việt Yên không bấm nút khi người dùng đang thao tác
  if (!window.__vbdUserHook) {
    window.__vbdUserHook = true; window.__vbdUserAt = 0;
    ['mousedown', 'keydown', 'wheel', 'touchstart'].forEach((ev) => window.addEventListener(ev, (e) => { if (e.isTrusted) window.__vbdUserAt = Date.now(); }, true));
  }
  if (window.__vbd && window.__vbd.version === VERSION) return;

  // ---------- tiện ích chung ----------
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const vis = (e) => !!(e && e.isConnected && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const norm = (s) => String(s == null ? '' : s).normalize('NFC').replace(/\s+/g, ' ').trim();
  const low = (s) => norm(s).toLowerCase();
  const q = (sel, root = document) => (root ? root.querySelector(sel) : null);
  const qa = (sel, root = document) => (root ? [...root.querySelectorAll(sel)] : []);
  const J = () => window.jQuery;

  // đang chờ gì đó mà trang bật hộp "Số biên nhận … đã được sử dụng" → thôi chờ ngay (không đợi hết thời gian)
  let inDup = false;
  const dupOpen = () => { const j = openJc(); return !!j && /đã được sử dụng/i.test(norm(j.textContent)); };
  async function waitFor(fn, timeout = 15000, step = 200, label = '') {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
      try { const v = fn(); if (v) return v; } catch (e) { /* bỏ qua, thử lại */ }
      if (!inDup && dupOpen()) throw new Error('TRÙNG_DLG');
      await sleep(step);
    }
    throw new Error('Hết thời gian chờ: ' + label);
  }

  function must(el, label) { if (!el) throw new Error('Không tìm thấy: ' + label); return el; }

  function click(el) {
    must(el, 'phần tử để bấm');
    try { el.scrollIntoView({ block: 'center' }); } catch (e) {}
    el.click();
  }

  // Gán giá trị ô nhập như người dùng gõ
  function setVal(el, v, { blur = true } = {}) {
    must(el, 'ô nhập');
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
    try { el.focus(); } catch (e) {}
    setter.call(el, v == null ? '' : String(v));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    if (blur) el.dispatchEvent(new Event('blur', { bubbles: true }));
  }


  // ---------- điền ô có định dạng (input mask / số) ----------
  function readNum(el) {
    let v = '';
    try { if (el.inputmask && el.inputmask.unmaskedvalue) v = String(el.inputmask.unmaskedvalue()); } catch (e) {}
    if (!v) v = String(el.value || '');
    v = v.replace(/[^\d.,-]/g, '');
    if (v.includes('.') && v.includes(',')) v = v.indexOf(',') < v.indexOf('.') ? v.replace(/,/g, '') : v.replace(/\./g, '').replace(',', '.');
    else if (v.includes(',')) v = /,\d{3}$/.test(v) ? v.replace(/,/g, '') : v.replace(',', '.');
    return v === '' ? NaN : parseFloat(v);
  }
  const sameVal = (el, v, numeric) => numeric ? Math.abs(readNum(el) - parseFloat(v)) < 1e-6 : norm(el.value) === norm(v);

  async function fill(el, v, { numeric = false, label = '' } = {}) {
    must(el, label || 'ô nhập');
    const s = String(v);
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    const fire = (t) => el.dispatchEvent(new Event(t, { bubbles: true }));
    try { el.focus(); } catch (e) {}
    // Cách 1: API inputmask hoặc jQuery .val() (thư viện mask móc vào valHooks)
    try {
      if (el.inputmask && el.inputmask.setValue) el.inputmask.setValue(s);
      else if (J()) J()(el).val(s);
      else setter.call(el, s);
    } catch (e) { setter.call(el, s); }
    fire('change');
    await sleep(150);
    if (sameVal(el, s, numeric)) { fire('blur'); await sleep(100); if (sameVal(el, s, numeric)) return; }
    // Cách 2: gõ từng ký tự
    try { el.focus(); } catch (e) {}
    setter.call(el, ''); fire('input');
    for (const ch of s) {
      const kc = ch.charCodeAt(0);
      el.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: ch, keyCode: kc, which: kc }));
      setter.call(el, el.value + ch);
      el.dispatchEvent(new InputEvent('input', { bubbles: true, data: ch, inputType: 'insertText' }));
      el.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: ch, keyCode: kc, which: kc }));
      await sleep(40);
    }
    fire('change'); fire('blur');
    await sleep(200);
    if (!sameVal(el, s, numeric)) throw new Error(`Không ghi được "${label}": cần "${s}", ô đang là "${el.value}"`);
  }


  // ---------- chờ trang tải xong dữ liệu ----------
  function busy(root = document) {
    if (qa('.dataTables_processing, .blockUI, .loading, .spinner, .loader, [class*="processing"]', root)
      .some((e) => vis(e) && e.offsetWidth > 20)) return true;
    return qa('div, span', root).some((e) => vis(e) && e.children.length < 3 && /^Đang xử lý/i.test(norm(e.textContent)));
  }
  async function waitIdle(root, label = 'tải dữ liệu', timeout = 30000) {
    await sleep(300);
    await waitFor(() => !busy(root), timeout, 200, label);
    await sleep(300);
    await waitFor(() => !busy(root), timeout, 200, label);
  }

  // ---------- bắt hộp alert() của trang trong lúc Extension thao tác ----------
  const alerts = [];
  const origAlert = window.alert;
  function hookAlert(on) {
    if (on) window.alert = (msg) => { alerts.push(norm(msg)); console.warn('[VBDLIS-Ext] alert bị chặn:', msg); };
    else window.alert = origAlert;
  }
  function takeAlert() { return alerts.length ? alerts.splice(0).join(' | ') : ''; }

  function topModal(prefix) { return qa(`[id^="${prefix}"]`).filter(vis).pop() || null; }
  const byText = (root, sel, text) => qa(sel, root).filter(vis).find((b) => norm(b.textContent) === text);

  // ---------- jQuery-confirm ----------
  const openJc = () => qa('.jconfirm.jconfirm-open').filter(vis).pop() || null;
  function jcInfo(j) {
    return {
      title: norm(q('.jconfirm-title', j) && q('.jconfirm-title', j).textContent),
      text: norm((q('.jconfirm-content', j) || j).textContent).slice(0, 400),
      buttons: qa('.jconfirm-buttons button', j).map((b) => norm(b.textContent)),
      red: /jconfirm-type-red/.test(j.innerHTML) || !!q('.jconfirm-buttons button.btn-red', j),
    };
  }
  async function jcClick(j, kind = 'ok') {
    let b;
    if (kind === 'ok') {
      b = q('.jconfirm-buttons button.btn-orange', j) ||
        qa('.jconfirm-buttons button', j).find((x) => /đồng ý|ok|có|xác nhận|đóng/i.test(x.textContent)) ||
        q('.jconfirm-buttons button', j);
    } else {
      b = q('.jconfirm-buttons button.btn-default', j);
    }
    click(must(b, 'nút trong hộp thoại'));
    await waitFor(() => !j.isConnected || !j.classList.contains('jconfirm-open') || !vis(j), 8000, 100, 'đóng hộp thoại');
    await sleep(DELAY);
  }
  // thông báo trùng: "đã tồn tại", "Số biên nhận … đã được sử dụng cho hồ sơ khác"…
  const DUP_RE = /đã tồn tại|trùng|đã có|đã được sử dụng/i;
  async function throwIfDupDialog() {
    const j = openJc(); if (!j) return;
    const info = jcInfo(j);
    if (DUP_RE.test(info.title + ' ' + info.text)) {
      await jcClick(j, 'ok').catch(() => {});
      await waitFor(() => !openJc(), 5000, 150, 'đóng hộp thông báo').catch(() => {});
      throw new Error(`TRÙNG: ${info.title} – ${info.text}`);
    }
  }
  // Hộp "Số biên nhận … đã được sử dụng cho hồ sơ khác" có thể bật ra ở BẤT KỲ lúc nào của Tiếp nhận (rời ô Số biên nhận,
  // thêm thửa, Lưu…) → bấm ĐỒNG Ý ngay và báo TRÙNG để tool ghi Trạng thái, sang hồ sơ sau
  async function dupSoBN(waitMs) {
    if (inDup) return '';
    inDup = true;
    try { return await dupSoBN0(waitMs); } finally { inDup = false; }
  }
  async function dupSoBN0(waitMs) {
    const t0 = Date.now();
    for (;;) {
      const j = openJc();
      if (j) {
        const i = jcInfo(j);
        if (/đã được sử dụng/i.test(i.title + ' ' + i.text)) {
          await jcClick(j, 'ok').catch(() => {});
          await waitFor(() => !openJc(), 5000, 150, 'đóng hộp thông báo').catch(() => {});
          return `TRÙNG: ${i.title} – ${i.text}`;
        }
      }
      if (Date.now() - t0 >= waitMs) return '';
      await sleep(150);
    }
  }
  // ô nhập theo nhãn (đúng nhãn, bỏ dấu *) trong một vùng
  function inputByLabel(root, re) {
    const lb = qa('label', root).filter(vis).find((l) => re.test(norm(l.textContent).replace(/\s*\*\s*$/, '')));
    if (!lb) return null;
    if (lb.htmlFor) { const x = document.getElementById(lb.htmlFor); if (x) return x; }
    const grp = lb.closest('.form-group, .col, [class*="col-"]') || lb.parentElement;
    return q('input:not([type=hidden]), textarea', grp);
  }
  // Hộp báo lỗi: hộp đỏ (jconfirm-type-red / nút btn-red, vd. "Không thể cập nhật dữ liệu pháp lý"), hoặc chữ báo lỗi
  // (theo DLG_ERR / ERR_TOAST của luồng Việt Yên – so không dấu)
  const ERR_RE = /(khong the|khong duoc|that bai|khong thanh cong|(co|bi|gap|xay ra) loi|^loi\b|\bloi:|vui long|chua chon|chua dap ung|khong co quyen|khong co ma dinh danh|\berror\b|exception)/;
  const fold = (x) => norm(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
  // hộp đỏ chỉ tính là lỗi khi không phải câu hỏi xác nhận ("…có muốn / thật sự / xác nhận…?")
  const isErrorNotice = (info) => (!!info.red && !/\?|muon|xac nhan|that su/.test(fold(info.title + ' ' + info.text))) ||
    ERR_RE.test(fold(info.title)) || ERR_RE.test(fold(info.text));
  // gợi ý cách sửa cho các lỗi hay gặp trên trang thật
  function errHint(info) {
    const t = fold(info.title + ' ' + info.text);
    if (/ma dinh danh/.test(t)) return ' → GỢI Ý: chủ sử dụng trong đơn chưa có mã định danh (CCCD 12 số; CMND 9 số không đủ). Mở Nhập đơn đăng ký → sửa người đó: Loại giấy tờ = Căn cước công dân, Số giấy tờ + Mã số định danh = số CCCD 12 số → Lưu, rồi làm lại Cập nhật dữ liệu pháp lý.';
    if (/chua dap ung nhom/.test(t)) return ' → GỢI Ý: thông tin đăng ký (chủ / thửa) còn thiếu so với yêu cầu nhóm dữ liệu – xem chi tiết trong hộp, sửa ở Nhập đơn đăng ký rồi làm lại.';
    return '';
  }

  function collectNotices() {
    const out = [];
    const j = openJc(); if (j) out.push(jcInfo(j));
    qa('.jq-toast-single, .toast, .noty_bar, .growl, .bootbox, .swal2-popup').filter(vis)
      .forEach((t) => out.push({ title: 'toast', text: norm(t.textContent).slice(0, 300) }));
    qa('label.error, .field-validation-error').filter(vis)
      .forEach((t) => out.push({ title: 'validate', text: norm(t.textContent).slice(0, 200) }));
    return out;
  }

  // Bấm một nút rồi xử lý mọi hộp thông báo cho tới khi doneFn() đúng
  // allow: chỉ Đồng ý những hộp có chữ khớp (hộp hỏi của đúng bước này / báo thành công); hộp lạ → dừng, không bấm
  async function actAndSettle(btn, doneFn, label, notices, { timeout = 30000, quietMs = 0, allow = null } = {}) {
    click(btn);
    const t0 = Date.now(); let last = Date.now();
    while (Date.now() - t0 < timeout) {
      const j = openJc();
      if (j) {
        const info = jcInfo(j); notices.push(info); last = Date.now();
        if (isErrorNotice(info)) { await jcClick(j, 'ok').catch(() => {}); throw new Error(`${label}: hệ thống báo "${info.title} – ${info.text}"${errHint(info)}`); }
        if (allow && !allow.test(info.title + ' ' + info.text) && !/thành công/i.test(info.title + ' ' + info.text)) throw new Error(`${label}: trang hiện hộp lạ "${info.title} – ${info.text}" – tool không bấm, kiểm tra tay`);
        await jcClick(j, 'ok');
        continue;
      }
      if (quietMs && Date.now() - last > quietMs && Date.now() - t0 > quietMs) { if (!doneFn || doneFn()) return; }
      if (!quietMs && doneFn()) return;
      await sleep(200);
    }
    throw new Error('Hết thời gian chờ: ' + label);
  }

  // ---------- Select2 ----------
  const s2Items = () => qa('.select2-container--open .select2-results__option')
    .filter((x) => !x.classList.contains('select2-results__message') && !x.classList.contains('loading-results') &&
      x.getAttribute('aria-disabled') !== 'true');

  function typeInto(f, text) {
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
    setter.call(f, text);
    f.dispatchEvent(new Event('input', { bubbles: true }));
    f.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, key: 'a' }));
  }

  // Nút “+ Thêm tổ dân phố "…"” VBDLIS hiện trong dropdown khi gõ tên không có trong danh sách (vd. Ba Gò)
  const s2AddBtn = (re) => qa('.select2-container--open .select2-results button, .select2-container--open .select2-results a')
    .filter(vis).find((b) => re.test(norm(b.textContent)));

  async function sel2UI(el, pick, searchText, { addRe = null, addAfter = 2500 } = {}) {
    const $ = J(); const $el = $(el);
    $el.select2('open');
    await waitFor(() => qa('.select2-container--open .select2-results').length, 4000, 100, 'mở dropdown ' + el.name);
    if (searchText != null) {
      const f = await waitFor(() => qa('.select2-container--open .select2-search__field').filter(vis)[0], 3000, 100, 'ô tìm kiếm');
      typeInto(f, searchText);
      await sleep(600);
    }
    // có gợi ý khớp → chọn; không có gợi ý mà có nút “+ Thêm …” (chờ addAfter ms cho chắc danh sách đã lọc xong) → bấm nút đó
    const t0 = Date.now(); let addBtn = null;
    const li = await waitFor(() => {
      const x = s2Items().find(pick); if (x) return x;
      if (addRe && Date.now() - t0 >= addAfter) { addBtn = s2AddBtn(addRe); if (addBtn) return addBtn; }
      return null;
    }, 10000, 200, 'lựa chọn phù hợp trong ' + el.name);
    if (addBtn) { click(addBtn); await sleep(600); return { added: true, text: norm(addBtn.textContent) }; }
    const data = $(li).data('data');
    $(li).trigger('mouseenter').trigger('mouseup');
    await sleep(250);
    if (qa('.select2-container--open .select2-results').length) {
      li.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
      await sleep(200);
    }
    if (qa('.select2-container--open .select2-results').length) $el.select2('close');
    return data;
  }

  async function sel2(el, want, { verify } = {}) {
    must(el, 'dropdown');
    // Danh sách lựa chọn có thể tải sau (vd. quy trình tải sau khi chọn xã) → chờ tối đa 20 giây
    // "want" là value của lựa chọn hoặc chữ hiển thị (khớp nguyên văn, hoặc chữ hiển thị bắt đầu bằng "want")
    let opt = null;
    try { opt = await waitFor(() => findOpt(el, want), 20000, 200, `lựa chọn "${want}" trong ${el.name}`); }
    catch (e) {
      const have = [...el.options].filter((o) => o.value && o.value !== '0').slice(0, 8).map((o) => `${o.value}=${norm(o.textContent).slice(0, 40)}`).join('; ');
      throw new Error(`Dropdown "${el.name}" không có lựa chọn "${want}" sau 20 giây (đang có: ${have || 'trống'})`);
    }
    const value = opt.value;
    const ok = verify || (() => String(el.value) === String(value));
    const $ = J();
    if ($ && $(el).data('select2')) {
      try { await sel2UI(el, (li) => { const d = $(li).data('data'); return d && String(d.id) === String(value); }); } catch (e) { /* dùng cách dự phòng */ }
      if (!ok()) {
        $(el).val(value).trigger('change');
        $(el).trigger({ type: 'select2:select', params: { data: { id: value, text: opt.text, element: opt } } });
      }
    } else {
      el.value = value; el.dispatchEvent(new Event('change', { bubbles: true }));
    }
    await waitFor(ok, 6000, 100, `chọn ${el.name} = ${value}`);
  }

  // Tìm theo chữ, chọn gợi ý đầu tiên khớp (dùng cho Tổ dân phố)
  // Điền cửa sổ "Thông tin cá nhân": Họ tên, Ngày/Năm sinh, Giới tính, Số giấy tờ (CCCD), Tổ dân phố; đọc lại kiểm tra
  // Popup "Thông tin cá nhân": Cẩm Lý (trong Hộ gia đình) = #mdlCaNhanChiTiet-…;
  // Việt Yên (Thêm → Cá nhân, đọc DOM 24/11) = #mdlChiTietChuSuDung-… chứa #vModuleCaNhanChiTietV2-… và nút #btnSaveCaNhan-…
  function caNhanModal() {
    return topModal('mdlCaNhanChiTiet-') ||
      qa('[id^="mdlChiTietChuSuDung-"]').filter(vis).filter((m) => q('[id^="btnSaveCaNhan-"]', m) && q('[id^="vModuleCaNhanChiTiet"]', m)).pop() || null;
  }
  async function fillCaNhan(cm, a, log, who) {
    await sleep(700);
    setVal(must(q('input[name="hoTen"]', cm), 'Họ tên'), a.hoTen);
    if (a.ngaySinh && !a.onlyNamSinh) await fill(q('input[name="ngaySinh"]', cm), a.ngaySinh, { label: 'Ngày sinh' });
    await sleep(300);
    // Năm sinh: ô name=namSinh, không có thì tìm theo nhãn "Năm sinh :" (Việt Yên chỉ điền ô này, Ngày sinh để trống)
    const ns = q('input[name="namSinh"]', cm) || inputByLabel(cm, /^Năm sinh\s*:?$/i);
    if (a.onlyNamSinh && a.namSinh && !ns) throw new Error('Không tìm thấy ô Năm sinh trong popup Thông tin cá nhân');
    if (ns && a.namSinh && ns.value !== a.namSinh) await fill(ns, a.namSinh, { label: 'Năm sinh' });
    if (a.onlyNamSinh && ns && a.namSinh && norm(ns.value) !== a.namSinh) throw new Error(`Không ghi được Năm sinh (${a.namSinh})`);
    const gt = must(q('input[type="checkbox"][name="gioiTinh"]', cm), 'ô Giới tính');
    if (gt.checked !== a.gioiTinhNam) { click(gt); await waitFor(() => gt.checked === a.gioiTinhNam, 3000, 100, 'giới tính'); }
    await fill(q('input[name="soGiayTo"]', cm), a.cccd, { label: 'Số giấy tờ' });
    const mdd = q('input[name="maSoDinhDanh"]', cm);
    if (mdd && /^\d{12}$/.test(a.cccd || '') && norm(mdd.value) !== a.cccd) { setVal(mdd, a.cccd); log.push('Mã số định danh = ' + a.cccd); }
    if (a.diaChiChiTiet) {
      // Việt Yên: tổ dân phố chọn thử (không được thì bỏ qua), Địa chỉ chi tiết = địa chỉ trong dữ liệu
      const tdp = q('select[name="toDanPhoId"]', cm);
      if (a.thon && tdp) { try { await sel2Search(tdp, a.thon, log); } catch (e) { log.push(`Tổ dân phố "${a.thon}": ${e.message} – bỏ qua, chỉ ghi Địa chỉ chi tiết`); } }
      await sleep(400);
      const dct = must(q('input[name="diaChiChiTiet"]', cm), 'ô Địa chỉ chi tiết');
      setVal(dct, a.diaChiChiTiet); await sleep(200);
      if (norm(dct.value) !== norm(a.diaChiChiTiet)) throw new Error(`Không ghi được Địa chỉ chi tiết của ${who}`);
    } else if (a.thon && q('select[name="toDanPhoId"]', cm)) await sel2Search(q('select[name="toDanPhoId"]', cm), a.thon, log);
    if (norm(q('input[name="hoTen"]', cm).value) !== norm(a.hoTen)) throw new Error(`Họ tên ${who} không khớp`);
    if (q('input[name="soGiayTo"]', cm).value !== a.cccd) throw new Error(`Số giấy tờ ${who} không khớp`);
    if (gt.checked !== a.gioiTinhNam) throw new Error(`Giới tính ${who} không khớp`);
    log.push(`Đã điền ${who}: ${a.hoTen} · ${a.onlyNamSinh ? 'năm sinh ' + a.namSinh : (a.ngaySinh || a.namSinh)} · ${a.gioiTinhNam ? 'Nam' : 'Nữ'} · CCCD ${a.cccd}${a.diaChiChiTiet ? ' · ' + a.diaChiChiTiet : ''}`);
  }
  // Bấm Lưu cửa sổ Cá nhân; "Giấy tờ tùy thân đã tồn tại…" → ĐỒNG Ý (quy tắc Q3); thông báo khác → dừng
  async function saveCaNhan(cm, notices, log) {
    click(must(q('[id^="btnSaveCaNhan-"]', cm), 'nút Lưu cá nhân'));
    const r = await waitFor(() => { const j = openJc(); if (j) return { j }; if (!vis(cm)) return { closed: true }; return null; }, 25000, 200, 'lưu cá nhân');
    if (r.j) {
      const info = jcInfo(r.j); notices.push(info);
      if (/đã tồn tại/i.test(info.text)) { log.push('CCCD đã tồn tại → ĐỒNG Ý'); await jcClick(r.j, 'ok'); }
      else throw new Error(`Lưu cá nhân: ${info.title} – ${info.text}`);
      await waitFor(() => !vis(cm), 20000, 200, 'đóng popup cá nhân');
    }
  }

  // Bấm nút mở hộp chọn file (vd. "Tải lên") nhưng không để hộp chọn file của máy hiện ra:
  // trong lúc bấm, mọi input[type=file] bị gọi click()/showPicker() nhận luôn "file" rồi phát sự kiện change.
  async function pickFileVia(trigger, file, fallbackInput) {
    const P = HTMLInputElement.prototype; const oc = P.click, osp = P.showPicker;
    let used = null;
    const fake = function () {
      if (this.type !== 'file') return oc.apply(this, arguments);
      const dt = new DataTransfer(); dt.items.add(file); this.files = dt.files; used = this;
      setTimeout(() => { this.dispatchEvent(new Event('input', { bubbles: true })); this.dispatchEvent(new Event('change', { bubbles: true })); }, 0);
    };
    P.click = fake; if (osp) P.showPicker = fake;
    try {
      if (trigger) { click(trigger); try { await waitFor(() => used, 4000, 100, 'ô chọn file'); } catch (e) { /* dùng dự phòng */ } }
    } finally { P.click = oc; if (osp) P.showPicker = osp; }
    if (!used) {
      const fi = must(typeof fallbackInput === 'function' ? fallbackInput() : fallbackInput, 'ô chọn file (input type=file)');
      const dt = new DataTransfer(); dt.items.add(file); fi.files = dt.files;
      fi.dispatchEvent(new Event('change', { bubbles: true }));
      used = fi;
      return 'input';
    }
    return 'button';
  }
  const b64File = (d) => { const bin = atob(d.b64); const bytes = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i); return new File([bytes], d.fileName, { type: d.mime || 'application/pdf' }); };

  // lựa chọn khớp "want": value bằng want, hoặc chữ hiển thị bằng / bắt đầu bằng want (không phân biệt hoa thường)
  function findOpt(el, want) {
    const w = norm(want).toLowerCase(); if (!w) return null;
    const os = [...el.options];
    return os.find((o) => String(o.value) === String(want)) ||
      os.find((o) => norm(o.textContent).toLowerCase() === w) ||
      os.find((o) => o.value && o.value !== '0' && norm(o.textContent).toLowerCase().startsWith(w)) || null;
  }
  // ô chọn đang ở đúng lựa chọn "want" chưa
  const isOpt = (el, want) => { const o = el && findOpt(el, want); return !!o && String(el.value) === String(o.value); };

  async function sel2Search(el, text, log) {
    must(el, 'dropdown tìm kiếm');
    const term = low(text);
    const $ = J();
    // chỉ bấm “+ Thêm tổ dân phố” khi nút ghi đúng tên đang tìm (vd. Thêm tổ dân phố "Ba Gò")
    const esc = String(text).normalize('NFC').trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const addRe = new RegExp('^\\+?\\s*Thêm\\s+tổ\\s+dân\\s+phố\\s*["“”\']?\\s*' + esc + '\\s*["“”\']?$', 'i');
    // (3.1.11) chọn gợi ý KHỚP NHẤT, không lấy gợi ý đầu tiên có chứa chữ (ảnh 27/11: gõ “Ngạc” → gợi ý đầu “Ngạc Làng”,
    // đúng phải là “Thôn Ngạc” ở dưới). Bỏ chữ “Thôn / Tổ dân phố / Xóm…” ở đầu rồi so:
    // 4 = trùng hẳn (“Thôn Ngạc” = “Ngạc”) · 2 = bắt đầu bằng tên + chữ khác (“Ngạc Làng”) · 1 = chỉ chứa tên
    const core = (x) => low(x).replace(/^(thôn|tổ dân phố|tdp|tổ|xóm|khu phố|khu|làng|ấp|bản)\s+/, '').trim();
    const T = core(text);
    const score = (x) => { const c = core(x); return !T ? 0 : c === T ? 4 : c.startsWith(T + ' ') ? 2 : c.includes(T) ? 1 : 0; };
    const liOk = (li) => { const d = $(li).data('data'); return d && d.id !== '' && d.id != null && String(d.id) !== '0' ? d : null; };
    const t0 = Date.now();
    const pick = (li) => {
      const d = liOk(li); if (!d) return false;
      const best = Math.max(0, ...s2Items().map((x) => { const e = liOk(x); return e ? score(e.text) : 0; }));
      if (!best || score(d.text) !== best) return false;
      if (best >= 4) return true;
      // chỉ có gợi ý gần đúng: chờ thêm cho danh sách lọc xong; có nút “+ Thêm tổ dân phố "<đúng tên>"” thì để bấm nút đó
      if (Date.now() - t0 < 3000 || s2AddBtn(addRe)) return false;
      return true;
    };
    let data = null;
    try { data = await sel2UI(el, pick, text, { addRe, addAfter: 3200 }); } catch (e) { /* dự phòng */ }
    if (data && data.added) {
      if (log) log.push(`Tổ dân phố "${text}" chưa có trong danh sách → bấm “${data.text}”`);
      const rendered = () => { const c = el.nextElementSibling; const r = c && c.querySelector && c.querySelector('.select2-selection__rendered'); return low(r ? r.textContent : ''); };
      const okAdd = () => (el.value && el.value !== '0') || low(el.selectedOptions[0] ? el.selectedOptions[0].text : '').includes(term) || rendered().includes(term);
      // VBDLIS hỏi lại (ảnh 27/11): “Xác nhận – Bạn có thật sự muốn thêm tổ dân phố <b>Ba Gò</b> vào đơn vị hành chính đang chọn hay không?”
      // [Đồng ý] [Không] → chỉ bấm Đồng ý khi hộp đúng câu hỏi thêm tổ dân phố VÀ có đúng tên đang thêm
      const jcAdd = () => { const j = openJc(); if (!j) return null; const i = jcInfo(j); return /thêm tổ dân phố/i.test(i.text) && low(i.text).includes(term) ? j : null; };
      const r1 = await waitFor(() => (okAdd() ? 'ok' : jcAdd()), 6000, 150, 'hỏi xác nhận thêm tổ dân phố').catch(() => null);
      if (r1 && r1 !== 'ok') {
        const i = jcInfo(r1);
        await jcClick(r1, 'ok');
        if (log) log.push(`Hộp “${i.title}”: ${i.text.slice(0, 120)} → bấm “Đồng ý”`);
      } else if (!r1 && openJc()) {
        const i = jcInfo(openJc());
        throw new Error(`Đã bấm “${data.text}” nhưng hiện hộp thoại lạ “${i.title}: ${i.text.slice(0, 150)}” – xem và bấm tay rồi chạy tiếp`);
      }
      try { await waitFor(okAdd, 10000, 200, 'thêm tổ dân phố ' + text); }
      catch (e) { throw new Error(`Đã bấm “${data.text}” nhưng ô Tổ dân phố chưa nhận "${text}" sau 10 giây – xem trang, chọn tay rồi chạy tiếp`); }
      if (qa('.select2-container--open .select2-results').length) J()(el).select2('close');
      if (log) log.push(`Tổ dân phố: "${text}" → ${el.value || '(mới thêm)'} (${norm(el.selectedOptions[0] ? el.selectedOptions[0].text : '') || rendered()})`);
      return data;
    }
    if (!el.value || el.value === '0') {
      const cand = [...el.options].filter((o) => o.value && o.value !== '0' && score(o.text) > 0).sort((a, b) => score(b.text) - score(a.text));
      const opt = cand[0];
      if (!opt) throw new Error(`Không tìm thấy tổ dân phố/thôn "${text}"`);
      $(el).val(opt.value).trigger('change');
      $(el).trigger({ type: 'select2:select', params: { data: { id: opt.value, text: opt.text, element: opt } } });
      data = { id: opt.value, text: opt.text };
    }
    await waitFor(() => el.value && el.value !== '0', 6000, 100, 'chọn thôn ' + text);
    const chon = norm(el.selectedOptions[0] && el.selectedOptions[0].text);
    if (log) log.push(`Tổ dân phố: "${text}" → ${el.value} (${chon})` + (score(chon) < 4 ? ` ⚠ không có thôn trùng hẳn tên "${text}" – đã chọn gợi ý gần nhất, kiểm tra lại` : ''));
    return data;
  }

  function resolveMdsd(sel, text) {
    const t = norm(text);
    const opts = [...sel.options].filter((o) => o.value && o.value !== '0');
    const byVal = opts.find((o) => o.value.toUpperCase() === t.toUpperCase());
    if (byVal) return byVal.value;
    const m = t.match(/^([A-ZĐ]{3})\b/i);
    if (m) { const o = opts.find((x) => x.value.toUpperCase() === m[1].toUpperCase()); if (o) return o.value; }
    const lt = low(t);
    const nameOf = (o) => { const mm = norm(o.text).match(/\((.*)\)\s*$/); return low(mm ? mm[1] : o.text); };
    let hit = opts.filter((o) => nameOf(o) === lt);
    if (hit.length === 1) return hit[0].value;
    hit = opts.filter((o) => nameOf(o).includes(lt) || lt.includes(nameOf(o)));
    if (hit.length === 1) return hit[0].value;
    return null;
  }

  // ---------- cây jsTree trong popup Nhập đơn đăng ký ----------
  function panelTree(btnSel) {
    const b = q(btnSel); if (!b) return null;
    let c = b.parentElement;
    for (let i = 0; i < 8 && c; i++, c = c.parentElement) { const t = q('.jstree', c); if (t) return t; }
    return null;
  }
  function taiSanNodes() {
    const t = panelTree('#btnThemTaiSan'); if (!t) return [];
    let lis = qa('li.jstree-node[aria-level="1"]', t);
    if (!lis.length) lis = qa(':scope > ul > li', t);
    return lis.map((li) => norm((li.querySelector(':scope > a') || li).textContent))
      .filter((x) => !/Không có dữ liệu/i.test(x));
  }
  // Số biên nhận khớp chính xác (không để .160.21 khớp nhầm .160.212)
  const hasSoBN = (text, soBN) => new RegExp(String(soBN).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![\\d.])').test(text);
  // CCCD xuất hiện đúng dãy số (không dính chữ số khác) trong text; đếm số lần (phát hiện thêm trùng)
  const cccdCount = (text, cccd) => (String(text || '').match(new RegExp(`(^|\\D)${cccd}(?=\\D|$)`, 'g')) || []).length;
  const hasCccd = (text, cccd) => cccdCount(text, cccd) > 0;
  const parcelKey = (thua, to) => `${norm(thua)} (${norm(to)})`;
  const nodeHas = (n, thua, to) => n.includes(' ' + parcelKey(thua, to) + ' ') || n.includes('_ ' + parcelKey(thua, to)) || n.includes(parcelKey(thua, to) + ' -');
  function parseNode(n) {
    const m = n.match(/(\S+)\s+\((\S+)\)\s*-\s*Diện tích:\s*([\d.,]+)/);
    return m ? { thua: m[1], to: m[2], dienTich: m[3].replace(/[.,]+$/, '') } : null;
  }
  // Diện tích trên cây có thể là 1445.3 / 1445,3 / 1.445,3 / 1,445.3 → thử mọi cách đọc
  function numCands(s) {
    s = String(s || '').trim();
    const out = new Set();
    [s.replace(/,/g, ''), s.replace(/\./g, '').replace(',', '.'), s.replace(',', '.')]
      .forEach((x) => { const v = parseFloat(x); if (!isNaN(v)) out.add(v); });
    return [...out];
  }
  const sameArea = (shown, excel) => numCands(shown).some((v) => Math.abs(v - parseFloat(excel)) < 1e-6);

  // ---------- Quy trình xử lý ----------
  const QT = '#modalQuyTrinhXuLy';
  async function ensureTicks(codes, log) {
    const m = await waitFor(() => { const x = q(QT); return vis(x) ? x : null; }, 15000, 200, 'popup Quy trình xử lý');
    await sleep(DELAY);
    for (const code of codes) {
      const cb = await waitFor(() => q(`input[type="checkbox"][data-actioncode="${code}"]`, m), 15000, 200, 'ô Đã xử lý ' + code);
      if (!cb.checked) { click(cb); await waitFor(() => cb.checked, 4000, 100, 'tick ' + code); log && log.push('Đã tick Đã xử lý: ' + code); }
    }
    return qa('tbody tr', m).map((r) => norm(r.cells[1] && r.cells[1].textContent) + (q('input[type=checkbox]', r) && q('input[type=checkbox]', r).checked ? ' [x]' : ' [ ]'));
  }

  // =====================================================================
  const STEPS = {
    async ping() { return { url: location.href, jq: !!J(), title: document.title }; },

    // ---------- Giai đoạn A: Tiếp nhận ----------
    async A_fill(a, log) {
      await waitFor(() => q('select[name="xaId"]') && q('select[name="quytrinh"]') && q('#hoTenNguoiNopHoSo'), 25000, 200, 'form Tiếp nhận hồ sơ');
      await sleep(500);
      const xa = q('select[name="xaId"]');
      if (!isOpt(xa, a.xaId)) { await sel2(xa, a.xaId); log.push('Chọn phường/xã ' + a.xaId); await sleep(800); }
      const hasRow = () => qa('#tblDanhSachQuyTrinh tbody tr').some((r) => r.cells.length > 2 && !/Vui lòng/i.test(r.textContent));
      if (!hasRow()) {
        await sel2(q('select[name="quytrinh"]'), a.quyTrinh, { verify: hasRow });
        log.push('Chọn quy trình ' + a.quyTrinh);
      }
      const n = qa('#tblDanhSachQuyTrinh tbody tr').filter((r) => r.cells.length > 2).length;
      if (n !== 1) throw new Error('Bảng quy trình có ' + n + ' dòng (mong đợi 1)');
      const start = q('#tblDanhSachQuyTrinh input.chkIsStartFirst');
      if (start && !start.checked) click(start);
      await fill(q('input[name="soBienNhan"]'), a.soBN, { label: 'Số biên nhận' });
      setVal(q('#hoTenNguoiNopHoSo'), a.hoTen);
      if (a.giayChungMinh) { const g = q('input[name="giayChungMinh"]'); if (g) await fill(g, a.giayChungMinh, { label: 'Số giấy tờ người nộp' }); }
      if (a.diaChiNguoiNop) { const d = q('input[name="diachi"]'); if (d) setVal(d, a.diaChiNguoiNop); }
      await sleep(300);
      // trang kiểm tra số biên nhận ngay khi rời ô (ảnh 24/11: "Số biên nhận … đã được sử dụng cho hồ sơ khác") → chờ tối đa 3 giây
      { const t0 = Date.now(); while (Date.now() - t0 < 3000) { await throwIfDupDialog(); await sleep(250); } }
      if (q('input[name="soBienNhan"]').value !== a.soBN) throw new Error('Không ghi được Số biên nhận');
      if (norm(q('#hoTenNguoiNopHoSo').value) !== norm(a.hoTen)) throw new Error('Không ghi được Họ tên người nộp');
      return { henTra: (q('input[name="ngayhenTra"]') || {}).value };
    },

    // Việt Yên: Thông tin tài sản → "+ Thêm thửa đất" → popup Thêm thửa đất (Số thứ tự thửa, Số hiệu tờ bản đồ, Diện tích) → Lưu
    async A_addThua(a, log) {
      // DOM thật (đọc 24/11, Việt Yên): nút a#btnOpenFormAddThuaDat → #modalAddThuaDat > form#frmAddThuaDat
      //   input[name=soThua], [name=soTo], [name=dienTich] (inputmask .area), [name=diaChi] (sẵn) → button#btnAddThuaDat "Lưu"
      //   bảng #tbThuaDat (DataTables): STT | Số thửa | Số tờ | Diện tích | Địa chỉ | Xóa
      await throwIfDupDialog();
      const tbl = q('#tbThuaDat');
      const hasRow = () => !!tbl && qa('tbody tr', tbl).some((r) => r.cells.length > 3 && norm(r.cells[1].textContent) === String(+a.thua) && norm(r.cells[2].textContent) === String(+a.to));
      if (hasRow()) { log.push(`Thửa ${a.thua} tờ ${a.to} đã có trong Thông tin tài sản – bỏ qua`); return { skipped: true }; }
      click(must(q('#btnOpenFormAddThuaDat'), 'nút + Thêm thửa đất'));
      const f = await waitFor(() => { const x = q('#frmAddThuaDat'); return vis(x) ? x : null; }, 15000, 200, 'popup Thêm thửa đất');
      await sleep(500);
      await fill(must(q('input[name="soThua"]', f), 'ô Số thứ tự thửa'), a.thua, { label: 'Số thứ tự thửa' });
      await fill(must(q('input[name="soTo"]', f), 'ô Số hiệu tờ bản đồ'), a.to, { label: 'Số hiệu tờ bản đồ' });
      await fill(must(q('input[name="dienTich"]', f), 'ô Diện tích'), String(a.dienTich), { numeric: true, label: 'Diện tích' });
      // Địa chỉ: theo dữ liệu (Địa chỉ thửa đất trong Excel; trống thì Địa chỉ người SDĐ); không có thì giữ giá trị trang điền sẵn
      const dc = must(q('input[name="diaChi"]', f), 'ô Địa chỉ (Thêm thửa đất)');
      if (a.diaChi) { setVal(dc, a.diaChi); await sleep(200); if (norm(dc.value) !== norm(a.diaChi)) throw new Error('Không ghi được Địa chỉ của thửa'); }
      if (!norm(dc.value)) throw new Error('Ô Địa chỉ của thửa trống');
      await sleep(300);
      if (norm(q('input[name="soThua"]', f).value) !== String(a.thua) || norm(q('input[name="soTo"]', f).value) !== String(a.to)) throw new Error('Không ghi được Số thửa / Số tờ vào popup Thêm thửa đất');
      click(must(q('#btnAddThuaDat', f), 'nút Lưu (Thêm thửa đất)'));
      const t0 = Date.now();
      while (Date.now() - t0 < 20000) {
        const j = openJc();
        if (j) {
          const info = jcInfo(j); log.push(`Hộp thoại: ${info.title} – ${info.text}`);
          if (/thửa/i.test(info.title + ' ' + info.text) && /đã tồn tại|trùng|đã có/i.test(info.title + ' ' + info.text) && !/số biên nhận/i.test(info.text)) {
            // "Thửa đất đã tồn tại" (1 nút ĐỒNG Ý) → Đồng ý → Hủy bỏ cửa sổ thửa → bỏ qua thửa này
            await jcClick(j, 'ok').catch(() => {});
            for (let k = 0; k < 3 && vis(f); k++) { const c = q('#btnCancelAddThuaDat', f) || q('.close, [data-dismiss="modal"]', q('#modalAddThuaDat')); if (!c) break; click(c); await sleep(600); const j2 = openJc(); if (j2) await jcClick(j2, 'ok').catch(() => {}); }
            if (vis(f)) throw new Error('Thửa đã tồn tại nhưng không đóng được cửa sổ Thêm thửa đất');
            log.push(`Thửa ${a.thua} tờ ${a.to}: ${info.title} – ${info.text} → bỏ qua thửa này`);
            return { dupParcel: true, notice: info };
          }
          if (DUP_RE.test(info.title + ' ' + info.text)) { await jcClick(j, 'ok').catch(() => {}); throw new Error(`TRÙNG: ${info.title} – ${info.text}`); }
          if (isErrorNotice(info)) { await jcClick(j, 'ok').catch(() => {}); throw new Error(`Thêm thửa đất: ${info.title} – ${info.text}`); }
          await jcClick(j, 'ok');   // vd. "Cập nhật địa chỉ tài sản" → Đồng ý
          continue;
        }
        const bad = qa('label.error, .field-validation-error', f).filter(vis).map((x) => norm(x.textContent)).filter(Boolean);
        if (bad.length) throw new Error('Popup Thêm thửa đất báo: ' + bad.join('; '));
        if (!vis(f) && hasRow()) break;
        await sleep(250);
      }
      if (vis(f)) throw new Error('Popup Thêm thửa đất chưa đóng sau khi Lưu');
      await sleep(600);
      const j2 = openJc();
      if (j2) { const info = jcInfo(j2); log.push(`Hộp thoại: ${info.title} – ${info.text}`); if (DUP_RE.test(info.title + ' ' + info.text)) { await jcClick(j2, 'ok').catch(() => {}); throw new Error(`TRÙNG: ${info.title} – ${info.text}`); } await jcClick(j2, 'ok'); }
      if (!hasRow()) throw new Error(`Đã Lưu nhưng bảng Thông tin tài sản chưa có thửa ${a.thua} tờ ${a.to}`);
      const row = qa('#tbThuaDat tbody tr').find((r) => r.cells.length > 3 && norm(r.cells[1].textContent) === String(+a.thua));
      log.push(`Thêm thửa đất (tiếp nhận): thửa ${a.thua}, tờ ${a.to}, diện tích trên trang ${norm(row.cells[3].textContent)}, địa chỉ "${norm(row.cells[4].textContent)}"`);
      return { added: true };
    },

    // Tài khoản đang đăng nhập (chữ "bgi.xxx" ở thanh trên cùng)
    async whoAmI() {
      const x = qa('a, span, b, strong, div, li').filter((e) => e.children.length === 0 && vis(e) && e.getBoundingClientRect().top < 90)
        .map((e) => norm(e.textContent)).find((t) => /^[a-z]{2,6}\.[a-z0-9_.]+$/i.test(t));
      return { user: x || '' };
    },

    // Ô "Địa chỉ tài sản" (mục Thông tin tài sản) = địa chỉ theo dữ liệu
    async A_taiSanAddr(a, log) {
      const inp = inputByLabel(document, /^Địa chỉ tài sản$/i);
      if (!inp) { log.push('Không thấy ô Địa chỉ tài sản – bỏ qua'); return { skipped: true }; }
      if (norm(inp.value) !== norm(a.diaChi)) { setVal(inp, a.diaChi); await sleep(200); }
      if (norm(inp.value) !== norm(a.diaChi)) throw new Error('Không ghi được Địa chỉ tài sản');
      log.push('Địa chỉ tài sản: ' + a.diaChi);
      return {};
    },

    // Đối chiếu bảng thửa ở Tiếp nhận: không được có thửa lạ (của hồ sơ khác còn sót trên trang)
    async A_checkThua(a, log) {
      const rows = qa('#tbThuaDat tbody tr').filter((r) => r.cells.length > 3).map((r) => ({ thua: norm(r.cells[1].textContent), to: norm(r.cells[2].textContent) }));
      const mine = new Set(a.parcels.map((t) => `${+t.to}/${+t.thua}`));
      const foreign = rows.filter((r) => !mine.has(`${+r.to}/${+r.thua}`));
      if (foreign.length) throw new Error('Bảng thửa ở Tiếp nhận có thửa không thuộc hồ sơ này: ' + foreign.map((r) => `${r.thua}/${r.to}`).join(', ') + ' – mở màn hình Tiếp nhận mới');
      const dup = rows.filter((r, i) => rows.findIndex((x) => x.to === r.to && x.thua === r.thua) !== i);
      if (dup.length) throw new Error('Bảng thửa ở Tiếp nhận có thửa bị thêm 2 lần: ' + dup.map((r) => `${r.thua}/${r.to}`).join(', '));
      return { count: rows.length };
    },

    // chỉ để kiểm tra hộp "Số biên nhận … đã được sử dụng" (run() bắt và bấm Đồng ý trước khi chạy bước)
    async ping() { return true; },

    async A_save(a, log) {
      click(must(q('#btnSaveDKHoSo'), 'nút Lưu hồ sơ'));
      const j = await waitFor(() => openJc() || (collectNotices().find((n) => n.title === 'validate') ? 'invalid' : null), 15000, 150, 'hộp xác nhận thêm mới');
      if (j === 'invalid') throw new Error('Form báo thiếu dữ liệu: ' + collectNotices().map((n) => n.text).join('; '));
      const info = jcInfo(j); log.push('Hộp thoại: ' + info.title);
      if (!/THÊM MỚI/i.test(info.title)) {
        if (DUP_RE.test(info.title + ' ' + info.text)) { await jcClick(j, 'ok').catch(() => {}); throw new Error(`TRÙNG: ${info.title} – ${info.text}`); }
        throw new Error(`Hộp thoại không mong đợi: ${info.title} – ${info.text}`);
      }
      await jcClick(j, 'ok');
      return info;
    },

    async A_openWorkflow(a, log) {
      const b = await waitFor(() => { const x = q('#btnXuLyHoSo'); return vis(x) ? x : null; }, 20000, 200, 'nút Xử lý hồ sơ');
      click(b);
      return await ensureTicks(['TiepNhan'], log);
    },

    // ---------- Chuyển tiếp ----------
    async W_chuyenTiep(a, log) {
      const m = must(q(QT), 'popup Quy trình xử lý');
      // "Chuyển tiếp" và "Chuyển lại" cùng class → chọn theo chữ
      const btnCT = qa('button.btnWorkflowCommand', m).find((b) => /^Chuyển tiếp$/i.test(norm(b.textContent)));
      click(must(btnCT, 'nút Chuyển tiếp'));
      const um = await waitFor(() => topModal('modalSelectUser-') || openJc(), 20000, 200, 'popup Chọn người xử lý');
      if (um.classList && um.classList.contains('jconfirm')) { const i = jcInfo(um); throw new Error(`Chuyển tiếp bị chặn: ${i.title} – ${i.text}`); }
      await sleep(DELAY);
      await waitFor(() => qa('#frmChuyenTiepHoSo_tbUsers tbody tr', um).some((r) => r.cells.length > 2), 20000, 200, 'danh sách cán bộ');
      const act = q('#cbbActivity', um);
      const actText = norm(act && act.selectedOptions[0] && act.selectedOptions[0].text);
      if (a.expectActivity && !actText.includes(a.expectActivity)) throw new Error(`Bước tiếp theo là "${actText}", không phải "${a.expectActivity}"`);
      // danh sách phải đứng yên (không còn tải / thay đổi) rồi mới chọn
      const sig = () => qa('#frmChuyenTiepHoSo_tbUsers tbody tr', um).map((r) => norm(r.textContent)).join('|');
      { let prev = ''; const t0 = Date.now(); for (;;) { const x = sig(); if (x && x === prev) break; prev = x; if (Date.now() - t0 > 15000) break; await sleep(700); } }
      const acc = (x) => norm(x).toLowerCase();
      const hits = qa('#frmChuyenTiepHoSo_tbUsers tbody tr', um).filter((r) => [...r.cells].some((c) => acc(c.textContent) === acc(a.username)));
      if (hits.length !== 1) throw new Error(hits.length ? `Thấy ${hits.length} dòng tài khoản ${a.username}` : `Không có tài khoản ${a.username} trong danh sách người nhận (${actText})`);
      const row = hits[0];
      if (!vis(row)) throw new Error(`Dòng tài khoản ${a.username} đang bị ẩn (ô tìm kiếm đang lọc?)`);
      // không gõ vào ô tìm kiếm (Enter có thể làm trang chạy lệnh) – chỉ bấm đúng dòng
      if (!row.classList.contains('selectUser')) { click(row.cells[1] || row); await waitFor(() => row.classList.contains('selectUser'), 5000, 100, 'chọn ' + a.username); }
      await sleep(800);
      const sel = qa('#frmChuyenTiepHoSo_tbUsers tbody tr.selectUser', um);
      if (sel.length !== 1 || sel[0] !== row) throw new Error(`Đang có ${sel.length} dòng được chọn${sel.length ? ' (' + sel.map((r) => norm(r.textContent).slice(0, 40)).join('; ') + ')' : ''} – chỉ được chọn đúng ${a.username}, không Thực thi`);
      log.push(`Người nhận: ${a.username} – bước "${actText}"`);
      return { activity: actText, user: a.username };
    },

    async W_execute(a, log) {
      const um = must(topModal('modalSelectUser-'), 'popup Chọn người xử lý');
      if (!q('#frmChuyenTiepHoSo_tbUsers tbody tr.selectUser', um)) throw new Error('Chưa chọn người nhận');
      const notices = [];
      await actAndSettle(must(q('#btnExecuteCommand', um), 'nút Thực thi'), () => !vis(um), 'Thực thi chuyển tiếp', notices, { timeout: 40000, allow: /chuyển|thực thi|xử lý|tiếp theo/i });
      notices.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
      await sleep(DELAY);
      return { notices };
    },

    // ---------- Danh sách hồ sơ ----------
    async L_search(a, log) {
      const inp = await waitFor(() => q('#txtTraCuuHoSoTiepNhan'), 25000, 200, 'ô Số biên nhận');
      await sleep(500);
      setVal(inp, a.soBN, { blur: false });
      click(must(q('#btnTraCuuHoSoTiepNhan'), 'nút tìm'));
      await sleep(1200);
      // "1 lần tìm chắc chắn": bảng không còn đang tải, ô tìm vẫn đúng số đó, mới kết luận có / không
      const busy = () => qa('.dataTables_processing').some(vis);
      const r = await waitFor(() => {
        if (busy() || norm(inp.value) !== norm(a.soBN)) return null;
        const rows = qa('#tblTraCuuHoSoTiepNhan tbody tr');
        const hit = rows.find((x) => hasSoBN(x.textContent, a.soBN));
        if (hit) return { row: hit };
        if (rows.length === 1 && /Không tìm thấy|Không có dữ liệu/i.test(rows[0].textContent)) return { none: true };
        return null;
      }, 25000, 300, 'kết quả tìm kiếm');
      if (r.none) { await sleep(1200); if (!busy() && qa('#tblTraCuuHoSoTiepNhan tbody tr').some((x) => hasSoBN(x.textContent, a.soBN))) return await this.L_search(a, log); }
      if (r.none) return { found: false };
      const txt = norm(r.row.textContent);
      const m = txt.match(/Bước XL:\s*(.+?)\s*CB chuyển/);
      return { found: true, buocXL: m ? m[1] : '', text: txt.slice(0, 300) };
    },

    async L_openWorkflow(a, log) {
      const row = must(qa('#tblTraCuuHoSoTiepNhan tbody tr').find((x) => hasSoBN(x.textContent, a.soBN)), 'dòng hồ sơ ' + a.soBN);
      if (!row.classList.contains('selected')) { click(row.cells[2] || row.cells[0] || row); await waitFor(() => row.classList.contains('selected'), 6000, 100, 'chọn dòng hồ sơ'); }
      await sleep(400);
      click(must(q('#btnXuly'), 'nút Xử lý hồ sơ'));
      await waitFor(() => vis(q(QT)) && qa(`${QT} input[type="checkbox"][data-actioncode]`).length, 20000, 200, 'popup Quy trình xử lý');
      await sleep(DELAY);
      if (a.waitCode && !q(`${QT} [data-actioncode="${a.waitCode}"]`)) throw new Error('Hồ sơ không có tác vụ ' + a.waitCode + ' (đang ở bước khác?)');
      return { tasks: qa(`${QT} tbody tr`).map((r) => norm(r.cells[1] && r.cells[1].textContent)) };
    },

    // ---------- Lãnh đạo: liệt kê hồ sơ theo tiền tố số biên nhận (đi qua mọi trang như bấm ›) ----------
    async LD_list(a, log) {
      const t = await waitFor(() => q('#tblTraCuuHoSoTiepNhan'), 25000, 200, 'bảng hồ sơ');
      const $ = J();
      await waitFor(() => $ && $.fn.dataTable && $.fn.dataTable.isDataTable(t), 15000, 200, 'bảng DataTables');
      const api = $(t).DataTable();
      // Chờ bảng nhận xong dữ liệu lần đầu từ máy chủ (ngay sau khi tải trang bảng còn rỗng)
      await waitFor(() => api.settings()[0].json !== undefined, 30000, 200, 'bảng hồ sơ tải dữ liệu');
      await waitIdle(document, 'bảng hồ sơ tải dữ liệu');
      await sleep(DELAY);
      const drawn = async (fn, label) => {
        const d0 = api.settings()[0].iDraw;
        fn();
        try { await waitFor(() => api.settings()[0].iDraw > d0, 20000, 200, label); } catch (e) { log.push('Không thấy bảng tải lại: ' + label); }
        await waitIdle(document, label);
      };
      const inp = q('#txtTraCuuHoSoTiepNhan');
      if (inp && inp.value) await drawn(() => { setVal(inp, '', { blur: false }); click(must(q('#btnTraCuuHoSoTiepNhan'), 'nút tìm')); }, 'bỏ lọc số biên nhận');
      await sleep(500);
      if (api.page.info().page !== 0) await drawn(() => api.page('first').draw('page'), 'về trang đầu');
      const all = [];
      for (let guard = 0; guard < 50; guard++) {
        api.rows({ page: 'current' }).data().toArray().forEach((d) => {
          const x = norm(d && d.soBienNhan);
          if (!x || all.some((y) => y.soBN === x)) return;
          all.push({ soBN: x, state: norm(d.StateName || (d.state && d.state.State) || ''), stateTitle: norm(d.state && d.state.Title) });
        });
        const info = api.page.info();
        if (info.page >= info.pages - 1) break;
        await drawn(() => api.page('next').draw('page'), 'trang ' + (info.page + 2));
      }
      const info = api.page.info();
      if (!all.length && info.recordsDisplay > 0) throw new Error(`Bảng báo ${info.recordsDisplay} hồ sơ nhưng chưa đọc được dòng nào – bấm Quét lại`);
      const titleRe = a.titleRe ? new RegExp(a.titleRe, 'i') : null;
      const stepOk = (x) => {
        if (!a.state && !a.states && !titleRe) return true;
        if (a.state && x.state === a.state) return true;
        if (a.states && a.states.includes(x.state)) return true;
        return !!(titleRe && titleRe.test(x.stateTitle || ''));
      };
      const mine = all.filter((x) => x.soBN.startsWith(a.prefix));
      const list = mine.filter(stepOk).map((x) => x.soBN);
      log.push(`Danh sách: ${info.recordsDisplay} hồ sơ, ${list.length} hồ sơ khớp "${a.prefix}"${a.states ? ' và bước ' + a.states.join('/') : ''}${titleRe ? ' hoặc tên bước ~ ' + a.titleRe : ''}`);
      if (mine.length && !list.length) {
        const seen = [...new Set(mine.map((x) => `${x.state || '?'} = "${x.stateTitle || '?'}"`))].slice(0, 8);
        log.push('Các bước đang có của hồ sơ khớp tiền tố (mã = tên): ' + seen.join('; '));
      }
      return { total: info.recordsDisplay, list, others: all.length - list.length };
    },

    async B_openTask(a, log) {
      const m = must(q(QT), 'popup Quy trình xử lý');
      click(must(q(`a.btnXuLyTacVu[data-actioncode="${a.code}"]`, m), 'Xử lý tác vụ ' + a.code));
      const R = '#mdlRemoteForm';
      if (a.code === 'NhapDangKy') {
        await waitFor(() => vis(q(R)) && vis(q('#btnThemTaiSan')) && q(`${R} input[name="maDon"]`), 30000, 300, 'popup Nhập đơn đăng ký');
        // Mã đơn được hệ thống điền chậm (có khi vài chục giây) → chờ tới khi có giá trị
        const maDonEl = () => q(`${R} input[name="maDon"]`);
        try { await waitFor(() => maDonEl() && norm(maDonEl().value), 60000, 400, 'Mã đơn được điền'); }
        catch (e) { throw new Error('Sau 60 giây ô Mã đơn vẫn trống – hệ thống chưa tạo đơn đăng ký cho hồ sơ này'); }
        await waitIdle(q(R), 'tải đơn đăng ký');
        await sleep(DELAY + 1000);
        const maDon = maDonEl().value;
        if (a.soBN && norm(maDon) !== norm(a.soBN)) throw new Error(`Mã đơn "${maDon}" khác số biên nhận "${a.soBN}"`);
        return { maDon };
      }
      await waitFor(() => vis(q(R)) && vis(q('#txtFileName')) && vis(q('#btnNewFile')), 30000, 300, 'popup Giấy tờ đính kèm');
      await waitIdle(q(R), 'tải danh sách giấy tờ');
      await sleep(DELAY + 1000);
      await waitIdle(q(R), 'tải danh sách giấy tờ');
      return {};
    },

    // ---------- Nhập đơn đăng ký ----------
    async B_donInfo(a, log) {
      const m = must(q('#mdlRemoteForm'), 'popup Nhập đơn');
      const dk = must(q('select[name="dieuKienCapGiay"]', m), 'Điều kiện cấp giấy');
      if (!isOpt(dk, a.dieuKienCapGiay)) { await sel2(dk, a.dieuKienCapGiay); log.push('Điều kiện cấp giấy = ' + a.dieuKienCapGiay); }
      const cb = must(q('#chkdangKyLanDau'), 'ô Đăng ký lần đầu');
      if (!cb.checked) { click(cb); await waitFor(() => cb.checked, 3000, 100, 'tick Đăng ký lần đầu'); }
      return { chu: norm((panelTree('#btnThemChuSuDung') || {}).textContent || ''), thua: taiSanNodes() };
    },

    async B_addHGD(a, log) {
      const tree = panelTree('#btnThemChuSuDung');
      if (tree && hasCccd(norm(tree.textContent), a.cccd)) { log.push('Chủ sử dụng đã có – bỏ qua'); return { skipped: true }; }
      const btn = must(q('#btnThemChuSuDung'), 'nút Thêm chủ sử dụng');
      click(btn);
      const item = await waitFor(() => { const x = btn.parentElement.querySelector(`.dropdown-menu a[data-value="${a.loaiChu}"]`); return vis(x) ? x : null; }, 5000, 100, 'menu Hộ gia đình');
      click(item);
      const hm = await waitFor(() => topModal('mdlChiTietChuSuDung-'), 20000, 200, 'popup Hộ gia đình');
      await sleep(700);
      await sel2Search(q('select[name="toDanPhoId"]', hm), a.thon, log);

      // nút + của mục Chủ hộ
      let plus = null;
      const label = qa('*', hm).find((e) => [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim() === 'Chủ hộ');
      for (let c = label, i = 0; c && i < 4 && !plus; c = c.parentElement, i++) {
        plus = qa('.btn-green, .btn-success', c).find((x) => vis(x) && !/^btnSave/.test(x.id || ''));
      }
      if (!plus) plus = qa('.btn-green, .btn-success', hm).find((x) => vis(x) && !/^btnSave/.test(x.id || ''));
      click(must(plus, 'nút + Chủ hộ'));

      const cm = await waitFor(() => topModal('mdlCaNhanChiTiet-'), 20000, 200, 'popup Thông tin cá nhân');
      await fillCaNhan(cm, a, log, 'chủ hộ');
      const notices = [];
      await saveCaNhan(cm, notices, log);
      await waitFor(() => vis(hm) && hasCccd(norm(hm.textContent), a.cccd), 20000, 200, 'chủ hộ hiện trong Hộ gia đình');
      const chuLine = (norm(hm.textContent).match(/Cá nhân[^:]*:\s*(Ông|Bà)?/) || [])[1] || '';
      if (chuLine && (chuLine === 'Ông') !== a.gioiTinhNam) log.push(`CẢNH BÁO: danh xưng "${chuLine}" không khớp giới tính`);

      await actAndSettle(must(q('[id^="btnSaveHoGiaDinh-"]', hm), 'nút Lưu Hộ gia đình'), () => !vis(hm), 'Lưu Hộ gia đình', notices, { timeout: 25000 });
      await waitFor(() => { const t = panelTree('#btnThemChuSuDung'); return t && hasCccd(norm(t.textContent), a.cccd); }, 20000, 200, 'cây Chủ sử dụng');
      notices.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
      return { added: true };
    },

    // ---------- Chung quyền: người đồng sử dụng thứ 2, 3… = mỗi người một lần "Thêm → Cá nhân" trong đơn ----------
    // Bước 1: mở cửa sổ Cá nhân và điền (chưa Lưu). Đã có CCCD trong cây Chủ sử dụng → bỏ qua (chạy lại không thêm trùng)
    async B_addCoOwner(a, log) {
      const treeText = () => norm((panelTree('#btnThemChuSuDung') || {}).textContent || '');
      if (hasCccd(treeText(), a.cccd)) { log.push(`${a.hoTen} (CCCD ${a.cccd}) đã có trong đơn – bỏ qua`); return { skipped: true }; }
      const open = caNhanModal();
      if (open) throw new Error('Đang mở một cửa sổ Thông tin cá nhân khác – Lưu hoặc Đóng cửa sổ đó rồi chạy tiếp');
      const btn = must(q('#btnThemChuSuDung'), 'nút Thêm chủ sử dụng');
      click(btn);
      // mục "Cá nhân" trong danh sách thả xuống: so theo chữ, phải duy nhất (không đoán data-value)
      const item = await waitFor(() => {
        const box = btn.closest('.dropdown, .btn-group') || btn.parentElement;
        const list = box && box.querySelector('.dropdown-menu, [role="menu"]');
        if (!list) return null;
        const items = qa('a, button, li', list).filter((x) => norm(x.textContent).toLowerCase() === 'cá nhân');
        const deep = items.filter((x) => !items.some((o) => o !== x && x.contains(o)));
        return deep.length === 1 && vis(deep[0]) ? deep[0] : null;
      }, 5000, 100, 'mục "Cá nhân" trong nút Thêm chủ sử dụng');
      if (item.tagName === 'A' && item.getAttribute('href') && !/^#|^javascript/i.test(item.getAttribute('href')))
        item.addEventListener('click', (e) => e.preventDefault(), { capture: true, once: true });
      click(item);
      const cm = await waitFor(() => caNhanModal(), 30000, 200, 'popup Thông tin cá nhân');
      await fillCaNhan(cm, a, log, 'người đồng sử dụng');
      return { filled: true };
    },
    // Bước 2: Lưu cửa sổ Cá nhân đang mở (người dùng có thể đã tự Lưu trong lúc tạm dừng) → chờ CCCD hiện trong cây
    async B_saveCoOwner(a, log) {
      const treeHas = () => hasCccd(norm((panelTree('#btnThemChuSuDung') || {}).textContent || ''), a.cccd);
      const cm = caNhanModal();
      const notices = [];
      if (cm) {
        if (q('input[name="soGiayTo"]', cm).value !== a.cccd) throw new Error(`Cửa sổ Cá nhân đang mở không phải của ${a.hoTen} (CCCD khác) – kiểm tra tay`);
        await saveCaNhan(cm, notices, log);
      } else if (!treeHas()) throw new Error(`Cửa sổ Cá nhân của ${a.hoTen} đã đóng mà đơn chưa có CCCD ${a.cccd} (bấm Đóng?) – chạy lại bước Nhập đơn để thêm lại`);
      await waitFor(treeHas, 20000, 200, `CCCD ${a.cccd} hiện trong cây Chủ sử dụng`);
      notices.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
      return { added: true };
    },
    // Đối chiếu cây Chủ sử dụng: đủ mọi CCCD của hồ sơ, không CCCD nào bị thêm 2 lần
    async B_checkChu(a) {
      const t = norm((panelTree('#btnThemChuSuDung') || {}).textContent || '');
      const problems = [];
      const nameWarn = [];
      const fold = (x) => norm(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');
      const nodes = qa('li.jstree-node', panelTree('#btnThemChuSuDung') || document.createElement('div')).map((l) => norm((l.querySelector(':scope > a') || l).textContent));
      for (const p of a.people) {
        const n = cccdCount(t, p.cccd);
        if (!n) problems.push(`thiếu ${p.hoTen} (CCCD ${p.cccd})`);
        else if (n > 1) problems.push(`${p.hoTen} (CCCD ${p.cccd}) có ${n} lần`);
        else {
          // "Giấy tờ tùy thân đã tồn tại" → Đồng ý có thể lấy lại thông tin người cũ trên hệ thống: đối chiếu tên
          const node = nodes.find((x) => cccdCount(x, p.cccd) > 0);
          if (node && !fold(node).includes(fold(p.hoTen))) nameWarn.push(`CCCD ${p.cccd}: trong đơn là "${node.slice(0, 90)}", Excel ghi ${p.hoTen}`);
          // Phiếu đối chiếu: nút "Bà: Tên - Năm sinh:1957 - … - Số CCCD:…" – năm sinh trống / khác, giới tính chưa chọn (Ông/Bà) / khác
          if (node) {
            const ns = (node.match(/Năm sinh\s*:\s*(\d{0,4})/i) || [])[1];
            if (ns !== undefined && p.namSinh) { if (!ns) problems.push(`${p.hoTen}: Năm sinh trong đơn đang trống`); else if (ns !== String(p.namSinh)) problems.push(`${p.hoTen}: Năm sinh trong đơn ${ns}, Excel ${p.namSinh}`); }
            const g = (node.match(/^(Ông\/Bà|Ông|Bà)\s*:/) || [])[1];
            if (g === 'Ông/Bà') problems.push(`${p.hoTen}: giới tính trong đơn chưa chọn (Ông/Bà)`);
            else if (g && p.gioiTinhNam != null && (g === 'Ông') !== !!p.gioiTinhNam) problems.push(`${p.hoTen}: trong đơn là "${g}", Excel ghi ${p.gioiTinhNam ? 'Nam' : 'Nữ'}`);
          }
        }
      }
      return { ok: !problems.length, problems, nameWarn };
    },

    async B_addParcel(a, log) {
      if (taiSanNodes().some((n) => nodeHas(n, a.thua, a.to))) { log.push(`Thửa ${parcelKey(a.thua, a.to)} đã có – bỏ qua`); return { skipped: true }; }
      const btn = must(q('#btnThemTaiSan'), 'nút Thêm tài sản');
      click(btn);
      const item = await waitFor(() => { const x = btn.parentElement.querySelector('.dropdown-menu a[data-value="6"]'); return vis(x) ? x : null; }, 5000, 100, 'menu Thửa đất');
      click(item);
      const pm = await waitFor(() => topModal('mdlChiTietTaiSan-'), 20000, 200, 'popup Thông tin thửa đất');
      await sleep(700);
      const dt = String(a.dienTich);
      const dts = () => qa('input[name="dienTich"]', pm);
      await fill(q('input[name="soThuTuThua"]', pm), a.thua, { label: 'Số thửa' });
      await fill(q('input[name="soHieuToBanDo"]', pm), a.to, { label: 'Số tờ' });
      // Trang thật: hộp "THÔNG BÁO – Thửa đất đã tồn tại" (1 nút ĐỒNG Ý) có thể hiện ngay lúc điền Số thửa/Số tờ
      await sleep(600);
      { const j0 = openJc(); if (j0 && /đã tồn tại|trùng|đã được sử dụng/i.test(jcInfo(j0).title + ' ' + jcInfo(j0).text)) return await parcelDup({ j: j0 }); }
      await fill(dts()[0], dt, { numeric: true, label: 'Diện tích thửa' });
      const pl = q('input[name="dienTichPhapLy"]', pm); if (pl) await fill(pl, dt, { numeric: true, label: 'Diện tích PL' });

      const md = must(q('select[name="loaiMucDichSuDungId"]', pm), 'MĐSD cấp giấy');
      let code = resolveMdsd(md, a.loaiDat);
      if (code && a.mdsdMap && a.mdsdMap[code]) { const to2 = resolveMdsd(md, a.mdsdMap[code]); if (!to2) throw new Error(`Ô MĐSD không có mã ${a.mdsdMap[code]}`); log.push(`MĐSD ${code} → ${to2} (theo cấu hình phường/xã)`); code = to2; }
      if (!code) throw new Error(`Không xác định được mã MĐSD cho "${a.loaiDat}"`);
      let rule = null;
      if (a.nhomDat.nongNghiep.includes(code)) rule = a.quyTac.nongNghiep;
      else if (a.nhomDat.datO.includes(code)) rule = a.quyTac.datO;
      if (!rule) throw new Error(`Mã ${code} không thuộc nhóm nông nghiệp/đất ở đã cấu hình`);
      await sel2(md, code);
      await sleep(400);
      if (dts()[1]) await fill(dts()[1], dt, { numeric: true, label: 'Diện tích MĐSD' });
      setVal(must(q('input[name="thoiHanSuDung"]', pm), 'Thời hạn SD'), rule.thoiHan);
      await sel2(must(q('select[name="loaiNguonGocSuDungDatId"]', pm), 'Nguồn gốc đất'), rule.nguonGoc);
      await sleep(400);
      if (dts()[2]) await fill(dts()[2], dt, { numeric: true, label: 'Diện tích nguồn gốc' });
      await sel2Search(q('select[name="toDanPhoId"]', pm), a.thon, log);
      await sleep(300);
      // kiểm tra lại toàn bộ
      const errs = [];
      const vThua = q('input[name="soThuTuThua"]', pm).value, vTo = q('input[name="soHieuToBanDo"]', pm).value;
      if (!sameVal(q('input[name="soThuTuThua"]', pm), a.thua, false)) errs.push(`Số thửa "${vThua}" ≠ ${a.thua}`);
      if (!sameVal(q('input[name="soHieuToBanDo"]', pm), a.to, false)) errs.push(`Số tờ "${vTo}" ≠ ${a.to}`);
      dts().forEach((x, i) => { if (!sameVal(x, dt, true)) errs.push(`Diện tích #${i + 1} "${x.value}" ≠ ${dt}`); });
      if (md.value !== code) errs.push('MĐSD');
      if (!isOpt(q('select[name="loaiNguonGocSuDungDatId"]', pm), rule.nguonGoc)) errs.push('Nguồn gốc');
      if (norm(q('input[name="thoiHanSuDung"]', pm).value) !== rule.thoiHan) errs.push('Thời hạn');
      if (errs.length) throw new Error('Popup thửa sai giá trị: ' + errs.join(', '));

      const save = must(byText(pm, 'button, a.btn', 'Lưu'), 'nút Lưu thửa');
      click(save);
      const r = await waitFor(() => {
        const j = openJc(); if (j) return { j };
        const other = qa('.modal').filter(vis).find((x) => x !== pm && x.id !== 'mdlRemoteForm' && x.id !== 'modalQuyTrinhXuLy');
        if (other) return { other };
        if (!vis(pm)) return { closed: true };
        return null;
      }, 25000, 200, 'lưu thửa');
      if (r.closed) {
        await waitFor(() => taiSanNodes().some((n) => nodeHas(n, a.thua, a.to)), 15000, 200, 'thửa hiện trong cây');
        log.push(`Đã thêm thửa ${parcelKey(a.thua, a.to)} – ${dt} m² – ${code} – NG ${rule.nguonGoc} – ${rule.thoiHan}`);
        return { added: true, code };
      }
      return await parcelDup(r);
      async function parcelDup(r) {
      const info = r.j ? jcInfo(r.j) : { title: 'Popup', text: norm(r.other.textContent).slice(0, 300) };
      log.push(`Hệ thống báo ở thửa ${parcelKey(a.thua, a.to)}: ${info.title} – ${info.text}`);
      // đóng thông báo + cửa sổ thửa để quay về Nhập đơn đăng ký (thửa này bỏ qua)
      let dismissed = false;
      if (a.dismiss) {
        try {
          if (r.j) { await jcClick(r.j, 'ok'); await sleep(500); }
          else if (r.other) {
            const x = byText(r.other, 'button, a.btn', 'Đóng') || q('.close, [data-dismiss="modal"]', r.other);
            if (x) { click(x); await waitFor(() => !vis(r.other), 8000, 150, 'đóng thông báo'); }
          }
          for (let k = 0; k < 3 && vis(pm); k++) {
            const close = byText(pm, 'button, a.btn', 'Đóng') || byText(pm, 'button, a.btn', 'Hủy bỏ') || q('.close, [data-dismiss="modal"]', pm);
            if (!close) break;
            click(close);
            const j2 = await waitFor(() => openJc() || (!vis(pm) ? 'closed' : null), 8000, 150, 'đóng cửa sổ thửa').catch(() => null);
            if (j2 && j2 !== 'closed') await jcClick(j2, 'ok');
          }
          dismissed = !vis(pm) && vis(q('#mdlRemoteForm')) && !openJc();
        } catch (e) { log.push('Không tự đóng được cửa sổ thửa: ' + e.message); }
        log.push(dismissed ? `Đã đóng cửa sổ thửa ${parcelKey(a.thua, a.to)} – bỏ qua thửa này` : 'Cửa sổ thửa vẫn mở – cần xử lý tay');
      }
      return { duplicate: true, notice: info, dismissed };
      }
    },

    async B_treeState() {
      return { nodes: taiSanNodes(), parsed: taiSanNodes().map(parseNode) };
    },

    async B_checkTree(a) {
      const parsed = taiSanNodes().map(parseNode).filter(Boolean);
      const problems = [];
      for (const p of a.parcels) {
        const hit = parsed.filter((x) => x.thua === String(p.thua) && x.to === String(p.to));
        if (hit.length === 0) problems.push(`thiếu thửa ${parcelKey(p.thua, p.to)}`);
        else if (hit.length > 1) problems.push(`trùng thửa ${parcelKey(p.thua, p.to)}`);
        else if (!sameArea(hit[0].dienTich, p.dienTich)) problems.push(`thửa ${parcelKey(p.thua, p.to)} diện tích ${hit[0].dienTich} ≠ ${p.dienTich}`);
      }
      const ign = (x) => (a.ignore || []).some((p) => String(+p.thua) === String(+x.thua) && String(+p.to) === String(+x.to));
      const extra = parsed.filter((x) => !a.parcels.some((p) => String(p.thua) === x.thua && String(p.to) === x.to) && !ign(x));
      extra.forEach((x) => problems.push(`thừa thửa ${parcelKey(x.thua, x.to)}`));
      return { ok: problems.length === 0, problems, count: parsed.length };
    },

    async B_finishDK(a, log) {
      const m = must(q('#mdlRemoteForm'), 'popup Nhập đơn');
      const notices = [];
      await actAndSettle(must(q('#btnLuuDangKyThongTinDangKy'), 'nút Lưu thông tin đăng ký'), null, 'Lưu thông tin đăng ký', notices, { timeout: 30000, quietMs: 5000 });
      log.push('Lưu thông tin đăng ký xong' + (notices.length ? ' – ' + notices.map((n) => n.title + ': ' + n.text).join(' | ') : ' (không có thông báo)'));
      const n2 = [];
      await actAndSettle(must(q('#btnLuuDangKyThongTinDangKyx'), 'nút Hoàn tất'), () => !vis(m) && vis(q(QT)), 'Hoàn tất', n2, { timeout: 40000 });
      log.push('Hoàn tất' + (n2.length ? ' – ' + n2.map((n) => n.title + ': ' + n.text).join(' | ') : ''));
      await sleep(600);
      const ticks = await ensureTicks(['NhapDangKy'], log);
      return { notices: notices.concat(n2), ticks };
    },

    // ---------- Giấy tờ đính kèm ----------
    async B_giayTo(a, log) {
      const m = must(q('#mdlRemoteForm'), 'popup Giấy tờ');
      const rowsOf = () => qa('table tbody tr', m).filter((r) => r.cells.length > 5);
      const rowByName = (n) => rowsOf().find((r) => [...r.cells].slice(0, 4).some((c) => norm(c.textContent) === n));
      for (const d of a.docs) {
        let r = rowByName(d.name);
        if (!r) {
          await waitIdle(m, 'trước khi thêm ' + d.name);
          setVal(must(q('#txtFileName', m), 'ô Tên tài liệu'), d.name, { blur: false });
          await sleep(400);
          click(must(q('#btnNewFile', m), 'nút + Thêm tài liệu'));
          const rr = await waitFor(() => { const al = takeAlert(); if (al) return { al }; const x = rowByName(d.name); return x ? { x } : null; }, 15000, 200, 'dòng giấy tờ ' + d.name);
          if (rr.al) throw new Error(`Trang báo lỗi khi thêm dòng ${d.name}: ${rr.al}`);
          r = rr.x;
          await waitIdle(m, 'sau khi thêm ' + d.name);
          await sleep(800);
          log.push('Thêm dòng giấy tờ ' + d.name);
        }
        const hid = () => { const rr = rowByName(d.name); return rr ? q('input[name="tepDinhKem"]', rr) : null; };
        if (!(hid() && hid().value)) {
          const fi = must(q('input[type="file"]', rowByName(d.name)), 'ô chọn file dòng ' + d.name);
          const bin = atob(d.b64); const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          const file = new File([bytes], d.fileName, { type: d.mime || 'application/pdf' });
          const dtf = new DataTransfer(); dtf.items.add(file); fi.files = dtf.files;
          fi.dispatchEvent(new Event('change', { bubbles: true }));
          const up = await waitFor(() => { const al = takeAlert(); if (al) return { al }; const j = openJc(); if (j) return { j }; return hid() && hid().value ? { ok: true } : null; }, 120000, 400, 'tải lên ' + d.fileName);
          if (up.al) throw new Error(`Trang báo lỗi khi tải ${d.fileName}: ${up.al}`);
          if (up.j) {
            const i = jcInfo(up.j);
            if (isErrorNotice(i)) throw new Error(`Tải lên ${d.fileName}: ${i.title} – ${i.text}`);
            log.push(`Thông báo khi tải ${d.name}: ${i.title} – ${i.text}`);
            await jcClick(up.j, 'ok');
            await waitFor(() => hid() && hid().value, 60000, 400, 'tải lên ' + d.fileName);
          }
          log.push(`Đã tải lên ${d.name}: ${d.fileName}`);
        }
        const mc = q('input[name="dongBoLenMotCua"]', rowByName(d.name));
        if (mc && mc.checked !== !!d.motCua) { click(mc); await waitFor(() => mc.checked === !!d.motCua, 3000, 100, 'Gửi về một cửa ' + d.name); }
      }
      // chọn tất cả
      await waitIdle(m, 'trước khi chọn tất cả');
      await sleep(DELAY);
      const sa = must(q('thead input[name="selectAll"]', m), 'ô Chọn tất cả');
      const allSel = () => rowsOf().length > 0 && rowsOf().every((r) => r.classList.contains('selected'));
      if (!allSel()) {
        if (sa.checked) { click(sa); await sleep(400); }
        click(sa);
        await waitFor(allSel, 6000, 150, 'chọn tất cả giấy tờ');
      }
      // cập nhật
      const notices = [];
      await actAndSettle(must(q('#btnUpdateAttactFile', m), 'nút Cập nhật'), () => rowsOf().every((r) => /Nhập thông tin/.test(r.textContent)) && !openJc(), 'Cập nhật giấy tờ', notices, { timeout: 40000 });
      log.push('Cập nhật giấy tờ' + (notices.length ? ' – ' + notices.map((n) => n.title + ': ' + n.text).join(' | ') : ''));
      // kiểm tra
      for (const d of a.docs) {
        const rr = rowByName(d.name);
        if (!rr || !q('input[name="tepDinhKem"]', rr) || !q('input[name="tepDinhKem"]', rr).value) throw new Error('Giấy tờ ' + d.name + ' chưa có tệp');
      }
      // đóng popup
      const close = must(byText(m, 'button, a.btn', 'Đóng'), 'nút Đóng');
      click(close);
      await waitFor(() => !vis(m) && vis(q(QT)), 15000, 200, 'quay về Quy trình xử lý');
      await sleep(500);
      const ticks = await ensureTicks(['GiayToDinhKem'], log);
      return { notices, ticks };
    },

    // ================= Giai đoạn 2: Chuyên viên hoàn tất hồ sơ (bước 4) =================
    async HT_openTask(a, log) {
      const m = must(q(QT), 'popup Quy trình xử lý');
      click(must(q(`a.btnXuLyTacVu[data-actioncode="${a.code}"]`, m), 'Xử lý tác vụ ' + a.code));
      const R = '#mdlRemoteForm';
      const marker = { CapNhatDuLieuPhapLy: '#btnCapNhatDuLieuPhapLy', LuuKhoHoSoQuet: '#btnAddHoSoQuet', KetISO: '#btnLuuKetISO', TraHoSo: '#btnLuuTraHoSo' }[a.code];
      await waitFor(() => vis(q(R)) && vis(q(marker, q(R))), 30000, 300, 'popup ' + a.code);
      await waitIdle(q(R), 'tải popup ' + a.code);
      await sleep(DELAY);
      return {};
    },

    // Cập nhật dữ liệu pháp lý: tab "Thông tin sau biến động" phải có Đơn đăng ký đúng mã đơn → Thực hiện → ĐỒNG Ý
    async HT_phapLy(a, log) {
      const m = must(q('#mdlRemoteForm'), 'popup Cập nhật dữ liệu pháp lý');
      click(must(q('a[href="#paneGiayChungNhanSBD"]', m), 'tab Thông tin sau biến động'));
      const pane = () => q('#paneGiayChungNhanSBD', m);
      try {
        await waitFor(() => { const t = norm(pane() && pane().textContent); return /Đơn đăng ký/i.test(t) && hasSoBN(t, a.soBN); }, 20000, 300, 'Đơn đăng ký trong Thông tin sau biến động');
      } catch (e) {
        throw new Error(`Tab "Thông tin sau biến động" không có Đơn đăng ký mã ${a.soBN} – đang hiện: "${norm(pane() && pane().textContent).slice(0, 150)}"`);
      }
      log.push('Thông tin sau biến động: có Đơn đăng ký ' + a.soBN);
      const ngay = q('input[name="ngayGioCapNhatDuLieuPhapLy"]', m);
      if (ngay && !ngay.value) throw new Error('Ô Ngày giờ cập nhật dữ liệu pháp lý đang trống');
      const notices = [];
      await actAndSettle(must(q('#btnCapNhatDuLieuPhapLy', m), 'nút Thực hiện'), () => !vis(m) && vis(q(QT)), 'Cập nhật dữ liệu pháp lý', notices, { allow: /pháp lý/i, timeout: 40000 });
      notices.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
      return { ticks: await ensureTicks(['CapNhatDuLieuPhapLy'], log) };
    },

    // Lưu kho hồ sơ quét: chọn đơn → kiểm tra có thửa → Thêm mới → thêm 2 dòng tập tin, gán ĐK/TB → Cập nhật → Đóng
    async HT_luuKho(a, log) {
      const m = must(q('#mdlRemoteForm'), 'popup Lưu kho hồ sơ quét');
      const greens = () => qa('#vModuleHoSoQuetChon span.value.green', m).filter(vis).map((x) => norm(x.textContent));
      const allGreen = () => a.docs.every((d) => greens().includes(d.moTa));
      if (!allGreen()) {
        // 1. chọn đơn đăng ký đúng mã đơn
        const item = await waitFor(() => qa('#lstDonDangKy .dondangky-item', m).find((x) => hasSoBN(norm(x.textContent), a.soBN)), 20000, 300, 'đơn đăng ký mã ' + a.soBN + ' trong Danh sách đơn đăng ký');
        if (!item.classList.contains('selected')) { click(item); await waitFor(() => item.classList.contains('selected'), 8000, 150, 'chọn đơn đăng ký'); }
        await waitIdle(m, 'tải thông tin đăng ký');
        await sleep(DELAY);
        if (allGreen()) log.push('Hồ sơ quét đã có đủ tập tin');
      }
      if (!allGreen()) {
        // 2. phải có thửa đất
        const thua = () => qa('#treeThongTinDangKy li.jstree-node', m).map((l) => norm((l.querySelector(':scope > a') || l).textContent)).filter((t) => /^Thửa đất\s/.test(t));
        try { await waitFor(() => thua().length > 0, 15000, 300, 'thửa đất trong Thông tin đăng ký'); }
        catch (e) { return { noParcel: true }; }
        log.push('Thửa đất: ' + thua().map((t) => t.slice(0, 60)).join(' | '));
        if (greens().length) throw new Error('Hồ sơ quét đã có một phần tập tin (' + greens().join(', ') + ') – cần xử lý tay');
        // 3. Thêm mới hồ sơ quét
        click(must(q('#btnAddHoSoQuet', m), 'nút Thêm mới hồ sơ quét'));
        const am = await waitFor(() => topModal('mdlAddHoSoQuet-'), 20000, 200, 'popup Hồ sơ quét');
        await waitIdle(am, 'tải popup Hồ sơ quét');
        await sleep(DELAY);
        const rowsOf = () => qa('#tbDanhSachFile tbody tr', am).filter((r) => r.cells.length > 3);
        const rowOf = (moTa) => rowsOf().find((r) => norm(r.cells[0].textContent) === moTa);
        const hasFile = (r) => !!(r && qa('a[id="btnReviewFileHoSoQuet"]', r).some(vis));
        for (const d of a.docs) {
          // 3a. thêm dòng tập tin
          if (!rowOf(d.moTa)) {
            click(must(q('#btnAddFileHoSoQuet', am), 'nút Thêm tập tin'));
            const cm = await waitFor(() => topModal('mdlChiTietHoSoQuet-'), 15000, 200, 'popup Thông tin hồ sơ quét');
            await sleep(500);
            await sel2(must(q('select[name="loaiHoSoQuet"]', cm), 'Loại giấy tờ'), d.loai);
            setVal(must(q('input[name="moTa"]', cm), 'Mô tả'), d.moTa);
            setVal(must(q('input[name="tenGiayTo"]', cm), 'Tên giấy tờ'), d.tenGiayTo);
            await sleep(200);
            if (q('select[name="loaiHoSoQuet"]', cm).value !== d.loai || norm(q('input[name="moTa"]', cm).value) !== d.moTa) throw new Error('Không ghi được thông tin giấy tờ ' + d.moTa);
            const n1 = [];
            await actAndSettle(must(q('#btnLuuHoSoQuet', cm), 'nút Lưu giấy tờ'), () => !vis(cm) && !!rowOf(d.moTa), 'Lưu giấy tờ ' + d.moTa, n1, { timeout: 20000 });
            n1.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
            log.push(`Thêm tập tin: ${d.moTa} (loại ${d.loai})`);
            await sleep(400);
          }
          // 3b'. Việt Yên: tải file từ máy lên ngay tại dòng này (nút "Tải lên")
          if (a.upload && !hasFile(rowOf(d.moTa))) {
            if (!d.b64) throw new Error('Không có file để tải lên cho ' + d.moTa);
            const row = rowOf(d.moTa);
            const btn = qa('[id="btnUploadFile"]', row).find(vis);
            const how = await pickFileVia(btn || null, b64File(d), () => q('input[type="file"]', rowOf(d.moTa)));
            const up = await waitFor(() => { const al = takeAlert(); if (al) return { al }; const j = openJc(); if (j) return { j }; return hasFile(rowOf(d.moTa)) ? { ok: true } : null; }, 120000, 400, 'tải lên ' + d.fileName);
            if (up.al) throw new Error(`Trang báo lỗi khi tải ${d.fileName}: ${up.al}`);
            if (up.j) {
              const i = jcInfo(up.j);
              if (isErrorNotice(i)) throw new Error(`Tải lên ${d.fileName}: ${i.title} – ${i.text}`);
              log.push(`Thông báo khi tải ${d.moTa}: ${i.title} – ${i.text}`);
              await jcClick(up.j, 'ok');
              await waitFor(() => hasFile(rowOf(d.moTa)), 60000, 400, 'tải lên ' + d.fileName);
            }
            log.push(`Tải lên ${d.fileName} → ${d.moTa} (${how === 'button' ? 'nút Tải lên' : 'ô file'})`);
            await sleep(400);
          }
          // 3b. gán file đã đính kèm (ĐK/TB)
          if (!a.upload && !hasFile(rowOf(d.moTa))) {
            click(must(qa('a[id="btnSelectFile"]', rowOf(d.moTa)).find(vis), 'nút Chọn tập tin dòng ' + d.moTa));
            const fm = await waitFor(() => topModal('mdlChonFileHoSoQuet-'), 15000, 200, 'popup Chọn file hồ sơ quét');
            await waitIdle(fm, 'tải danh sách file');
            const frows = await waitFor(() => { const r = qa('tbody tr', fm).filter((x) => x.cells.length > 2 && q('input[type="checkbox"]', x)); return r.length ? r : null; }, 15000, 200, 'danh sách file đính kèm');
            const nameOf = (r) => norm(r.cells[1].textContent);
            if (!frows.some((r) => nameOf(r) === d.file)) throw new Error(`Popup Chọn file không có giấy tờ "${d.file}" (đang có: ${frows.map(nameOf).join(', ') || 'trống'})`);
            for (const r of frows) {
              const cb = q('input[type="checkbox"]', r); const want = nameOf(r) === d.file;
              if (cb.checked !== want) { click(cb); await waitFor(() => cb.checked === want, 3000, 100, 'tick ' + nameOf(r)); }
            }
            const n2 = [];
            await actAndSettle(must(q('#btnChonFileHoSoQuet', fm), 'nút Chọn'), () => !vis(fm) && hasFile(rowOf(d.moTa)), 'Gán ' + d.file + ' cho ' + d.moTa, n2, { timeout: 20000 });
            n2.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
            log.push(`Gán ${d.file} → ${d.moTa}`);
            await sleep(400);
          }
        }
        const miss = a.docs.filter((d) => !hasFile(rowOf(d.moTa))).map((d) => d.moTa);
        if (miss.length) throw new Error('Chưa có tập tin cho: ' + miss.join(', '));
        // 4. Cập nhật
        const n3 = [];
        await actAndSettle(must(q('#btnCapNhatHoSoQuet', am), 'nút Cập nhật hồ sơ quét'), () => !vis(am), 'Cập nhật hồ sơ quét', n3, { timeout: 40000 });
        n3.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
        try { await waitFor(allGreen, 20000, 300, 'tập tin xanh trong Thông tin hồ sơ quét'); }
        catch (e) { throw new Error('Sau Cập nhật chưa thấy đủ tập tin xanh – đang có: ' + (greens().join(', ') || 'không có')); }
      }
      log.push('Thông tin hồ sơ quét: ' + greens().join(', '));
      // 5. Đóng
      click(must(byText(m, 'button, a.btn', 'Đóng'), 'nút Đóng'));
      await waitFor(() => !vis(m) && vis(q(QT)), 15000, 200, 'quay về Quy trình xử lý');
      await sleep(500);
      return { ticks: await ensureTicks(['LuuKhoHoSoQuet'], log) };
    },

    // Kết ISO: Trạng thái 0 (Đã kết ISO thành công), không tick "Bỏ qua kiểm tra" → Thực hiện → ĐỒNG Ý
    async HT_ketISO(a, log) {
      const m = must(q('#mdlRemoteForm'), 'popup Kết ISO');
      const r0 = must(q('input[type="radio"][name="trangThai"][value="0"]', m), 'Trạng thái Đã kết ISO thành công');
      if (!r0.checked) { click(r0); await waitFor(() => r0.checked, 3000, 100, 'chọn Đã kết ISO thành công'); }
      const skip = qa('input[type="checkbox"]', m).find((x) => /Bỏ qua kiểm tra/i.test(norm((x.closest('label, div') || {}).textContent)));
      if (skip && skip.checked) { click(skip); await sleep(200); }
      const notices = [];
      await actAndSettle(must(q('#btnLuuKetISO', m), 'nút Thực hiện Kết ISO'), () => !vis(m) && vis(q(QT)), 'Kết ISO', notices, { timeout: 40000, allow: /kết iso|\biso\b/i });
      notices.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
      return { ticks: await ensureTicks(['KetISO'], log) };
    },

    // Trả hồ sơ (bước 5): Thực hiện → ĐỒNG Ý → mọi popup tự đóng, hồ sơ rời danh sách
    async HT_traHoSo(a, log) {
      const m = must(q('#mdlRemoteForm'), 'popup Trả hồ sơ');
      const notices = [];
      // Trang thật: sau Đồng ý trang hiện "Đang xử lý..." có khi vài phút → chờ tới 5 phút
      const working = () => !!qa('.blockUI, .blockOverlay, .loading, .dataTables_processing, div, span').find((x) =>
        vis(x) && /^(Đang xử lý|Đang tải|Loading)/i.test(norm(x.textContent)) && norm(x.textContent).length < 40 && ['fixed', 'absolute'].includes(getComputedStyle(x).position));
      click(must(q('#btnLuuTraHoSo', m), 'nút Thực hiện Trả hồ sơ'));
      const t0 = Date.now(); let quietAt = 0;
      while (Date.now() - t0 < 300000) {
        const j = openJc();
        if (j) {
          const info = jcInfo(j); notices.push(info);
          if (isErrorNotice(info)) throw new Error(`Trả hồ sơ: hệ thống báo "${info.title} – ${info.text}"`);
          // chỉ Đồng ý đúng hộp hỏi trả hồ sơ, hoặc Đóng hộp báo thành công; hộp lạ (vd. "Hồ sơ chưa được ký số") → dừng
          if (!/trả hồ sơ|thành công/i.test(info.title + ' ' + info.text)) throw new Error(`Trả hồ sơ: hộp lạ "${info.title} – ${info.text}" – kiểm tra tay`);
          await jcClick(j, 'ok'); quietAt = 0; continue;
        }
        if (!vis(m) && !working()) { if (!quietAt) quietAt = Date.now(); else if (Date.now() - quietAt > 2000) break; }
        else quietAt = 0;
        await sleep(300);
      }
      if (vis(m) || working()) throw new Error('Trả hồ sơ: quá 5 phút trang vẫn đang xử lý – kiểm tra trên VBDLIS');
      notices.forEach((n) => log.push('Thông báo: ' + n.title + ' – ' + n.text));
      await sleep(DELAY);
      if (vis(q(QT))) {
        const cb = q('input[type="checkbox"][data-actioncode="TraHoSo"]', q(QT));
        log.push('Quy trình xử lý vẫn mở – Trả hồ sơ ' + (cb && cb.checked ? 'đã tick' : 'CHƯA tick'));
      }
      return {};
    },

    async HT_ticks() {
      const m = must(q(QT), 'popup Quy trình xử lý');
      return Object.fromEntries(qa('input[type="checkbox"][data-actioncode]', m).map((x) => [x.getAttribute('data-actioncode'), x.checked]));
    },

    async B_ensureTicks(a, log) { return { ticks: await ensureTicks(a.codes, log) }; },

    async notices() { return collectNotices(); },
  };

  window.__vbd = {
    version: VERSION,
    async run(step, args) {
      const log = [];
      if (args && args.__delay != null) DELAY = Number(args.__delay) || 0;
      takeAlert(); hookAlert(true);
      try {
        if (!STEPS[step]) throw new Error('Bước không tồn tại: ' + step);
        const READONLY = new Set(['ping', 'whoAmI', 'HT_ticks', 'notices', 'LD_list', 'B_treeState', 'B_checkChu', 'B_checkTree', 'A_checkThua']);
        { const d = await dupSoBN(0); if (d) throw new Error(d); }
        if (!READONLY.has(step)) {
          // người dùng vừa bấm / gõ trên trang → chờ họ ngừng 3 giây (tối đa 2 phút) rồi mới làm
          const t0 = Date.now(); let said = false;
          while (Date.now() - (window.__vbdUserAt || 0) < 3000 && Date.now() - t0 < 120000) { if (!said) { log.push('Bạn đang thao tác trên trang – chờ bạn ngừng 3 giây'); said = true; } await sleep(300); }
          // hộp thông báo lạ đang mở từ trước (không phải bước này tạo ra) → không làm gì trên trang
          if (!['A_addThua', 'A_save', 'A_fill'].includes(step)) {
            const j = openJc();
            if (j) { const i = jcInfo(j); throw new Error(`Trang đang hiện hộp "${i.title} – ${i.text}" – trả lời / đóng hộp đó trước`); }
          }
        }
        const data = await STEPS[step](args || {}, log);
        { const d = await dupSoBN(/^A_/.test(step) ? 800 : 0); if (d) throw new Error(d); }
        const al = takeAlert(); if (al) log.push('CẢNH BÁO – trang hiện alert: ' + al);
        return { ok: true, data, log };
      } catch (e) {
        if (!/^TRÙNG:/.test(String((e && e.message) || e))) {
          try { const d = await dupSoBN(0); if (d) e = new Error(d); } catch (x) {}
        }
        let notices = [];
        try { notices = collectNotices(); } catch (x) {}
        const al = takeAlert(); if (al) notices.push({ title: 'alert', text: al });
        return { ok: false, error: String((e && e.message) || e), log, notices };
      } finally { hookAlert(false); }
    },
  };
})();
