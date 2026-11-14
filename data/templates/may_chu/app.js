// Trang điện thoại — tiếp nhận hồ sơ GCN / GT về máy chủ LAN (scripts/may_chu, cổng 8510).
// ES module thuần, không thư viện. Ba màn: ghép nối → màn chính (thôn, hồ sơ hôm nay) → hồ sơ.
// Màn thứ tư (10/11/2026): CCCD hai mặt + chữ ký cho đơn đang mở trên trang Nhập đơn đăng ký của máy tính (/api/don…) — vào từ mã QR
// của trang đó (?don=1) hoặc nút ở màn chính; hỏi /api/don mỗi 2 giây, máy tính bấm Đơn mới thì tự sang đơn kế tiếp.
// Quy ước: mọi yêu cầu không phải GET kèm header X-GTDD: 1; lỗi máy chủ là JSON {"loi": "…"} và được
// hiện nguyên câu; 401 ở bất kỳ đâu (trừ lúc ghép nối) → về màn ghép nối. Mọi chuỗi động chèn vào
// innerHTML đi qua esc().
// 11/11/2026: hồ sơ máy tính "Mở lại để chụp" (mo_lai) hiện đầu danh sách của MỌI điện thoại đã ghép nối (kể cả hồ sơ ngày trước, máy khác
// chụp) kèm nhãn "chụp lại" — mở ra chụp lại / xóa / thêm trang rồi Hoàn tất như hồ sơ đang chụp.
// 12/11/2026: màn thứ năm — chế độ tripod (cuối file): camera mở ngay trong trang (getUserMedia, cần HTTPS), điện thoại giữ một yêu cầu
// /api/tripod/lenh (long-poll); máy tính bấm Chụp thì nó chụp và gửi ảnh kèm id lệnh — đích do máy chủ quyết theo lệnh. Luồng chạm để
// chụp (input capture) giữ nguyên.
// 13/11/2026: ký toàn màn hình — xoay ngang điện thoại (hoặc nút Ký toàn màn hình) thì khối ký của màn đơn / màn ký bù phủ kín màn hình
// (taoKhungKy).
// 13/11/2026 (nhóm điện thoại, theo trang điện thoại của Bá Nin Quét): nút "Hoàn tất + hồ sơ kế tiếp" (hoàn tất rồi mở luôn hồ sơ
// mới cùng thôn); màn "Chụp bổ sung" — hồ sơ hôm nay đã Hoàn tất chưa chuyển của mọi điện thoại, kèm nhãn thiếu gì, chạm là mở lại
// (/api/ho-so/bo-sung, /api/ho-so/{id}/mo-lai), hồ sơ của máy này đã Hoàn tất cũng có nút "Mở lại để chụp bổ sung"; nhãn chất lượng dưới
// mỗi ảnh nhỏ (máy chủ chấm: ít điểm ảnh, mờ, tối — trang.canh_bao).
// 13/11/2026 (kế hoạch giai đoạn 2, đợt C): dòng bước đầu màn hồ sơ ("Bước 1/2 · Chụp GCN (bìa trước)" → "Bước 2/2 · Chụp GT của <mã>");
// nút "Dùng GT của hồ sơ khác" (một chủ nhiều GCN cùng một CCCD — /api/ho-so/{id}/nguon-gt, /api/ho-so/{id}/gt-tu/{id_khac}); rung + âm
// ngắn khi một ảnh gửi xong (phanHoi); rời trang khi còn ảnh đang gửi / chưa gửi thì trình duyệt hỏi lại (beforeunload).
// 14/11/2026 (học CamScan): bấm nút là khóa ngay (chống bấm đúp), chỉ mờ khi máy chủ trả lời chậm quá 0,2 giây (khoaNut); một trình nghe
// touchstart rỗng để Safari iPhone áp :active (nút lún khi nhấn); ô tích "Chụp nhiều ảnh rồi gửi một lượt" — ảnh vào khay trên điện thoại,
// bấm Gửi ở thanh đáy mới gửi lần lượt theo thứ tự chụp (khay, guiKhay).

const CHO_CHUYEN = ['cho_chuyen', 'trung', 'loi_chuyen'];   // đã Hoàn tất, chưa vào thư mục quét — điện thoại mở lại để chụp bổ sung được
const TEN_TRANG_THAI = {
  dang_chup: 'Đang chụp', cho_chuyen: 'Chờ chuyển', da_chuyen: 'Đã chuyển',
  trung: 'Trùng mã', loi_chuyen: 'Lỗi chuyển', huy: 'Đã hủy',
};
const LOI_MANG = 'Không kết nối được máy chủ';
const KHOA_TEN = 'gtdd_ten_thiet_bi';
const KHOA_THON = 'gtdd_thon';
const KHOA_CHUP_NHIEU = 'gtdd_chup_nhieu';
const CHU_KY_POLL = 2000;

const $ = (s, goc = document) => goc.querySelector(s);
const $$ = (s, goc = document) => [...goc.querySelectorAll(s)];
const enc = encodeURIComponent;

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

// ---------------------------------------------------------------- lưu cục bộ (Safari riêng tư có thể ném lỗi)
function nho(khoa) { try { return localStorage.getItem(khoa) || ''; } catch { return ''; } }
function luu(khoa, gia_tri) { try { localStorage.setItem(khoa, gia_tri); } catch { /* bỏ qua */ } }

// Khóa chống trùng cho mỗi ảnh: sinh một lần, giữ nguyên khi gửi lại. Trang chạy trên HTTP nên
// crypto.randomUUID có thể không có (chỉ secure context) → dự phòng bằng thời gian + ngẫu nhiên.
function sinhOp() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const r = () => Math.random().toString(36).slice(2, 10);
  return `${Date.now().toString(36)}-${r()}-${r()}`;
}

// ---------------------------------------------------------------- gọi API
class LoiApi extends Error {
  constructor(status, loi) { super(loi); this.status = status; }
}

async function goi(duong_dan, { method = 'GET', json, form, giu_401 = false } = {}) {
  const tuy_chon = { method, credentials: 'same-origin', headers: {} };
  if (method !== 'GET') tuy_chon.headers['X-GTDD'] = '1';
  if (json !== undefined) {
    tuy_chon.headers['Content-Type'] = 'application/json';
    tuy_chon.body = JSON.stringify(json);
  }
  if (form) tuy_chon.body = form;
  let res;
  try {
    res = await fetch(duong_dan, tuy_chon);
  } catch {
    throw new LoiApi(0, LOI_MANG);
  }
  let du = null;
  try { du = await res.json(); } catch { du = null; }
  if (res.status === 401 && !giu_401) {
    veGhepNoi();
    throw new LoiApi(401, (du && du.loi) || 'Thiết bị chưa ghép nối với máy chủ.');
  }
  if (!res.ok) throw new LoiApi(res.status, (du && du.loi) || `Máy chủ trả lỗi (${res.status}).`);
  return du || {};
}

// ---------------------------------------------------------------- trạng thái trang
const st = {
  man: '',            // id màn đang hiện
  thiet_bi: null,     // {id, ten}
  ten_dia_ban: '',
  ho_so: null,        // hồ sơ đang mở (GET /api/ho-so/{id})
  cho: [],            // ảnh đang gửi / chờ gửi lại: {op, file, url, loai, thay, ho_so_id, trang_thai: 'gui'|'loi', loi}
  poll: null,
  don: null,          // đơn đang mở (GET /api/don): {id, rev, anh: {loai: {cat, canh_bao?}}, cccd: {so, ho_ten, nguon}}
  vao_don: false,     // mở từ mã QR của trang Nhập đơn: ghép nối xong vào thẳng màn đơn
  poll_don: null,
};
let hang_doi = Promise.resolve();   // gửi ảnh nối tiếp để giữ thứ tự trang

// ---------------------------------------------------------------- thông báo
let hen_thong_bao = null;
function bao(cau, la_loi = false) {
  const o = $('#thong-bao');
  o.textContent = cau;
  o.classList.toggle('thong-bao-loi', la_loi);
  o.hidden = false;
  clearTimeout(hen_thong_bao);
  hen_thong_bao = setTimeout(() => { o.hidden = true; }, la_loi ? 6000 : 3500);
}
function baoLoi(e) {
  if (e instanceof LoiApi && e.status === 401) return;   // đã về màn ghép nối
  bao((e && e.message) || 'Có lỗi không rõ.', true);
}
// Bấm nút: khóa ngay để không bấm đúp, nhưng chỉ làm mờ khi phải chờ máy chủ quá 0,2 giây — thao tác nhanh không nháy (học CamScan).
async function khoaNut(nut, viec) {
  if (!nut || nut.disabled) return undefined;
  nut.disabled = true;
  nut.setAttribute('aria-busy', 'true');
  const cham = setTimeout(() => nut.classList.add('dang-cho'), 200);
  try {
    return await viec();
  } finally {
    clearTimeout(cham);
    nut.disabled = false;
    nut.removeAttribute('aria-busy');
    nut.classList.remove('dang-cho');
  }
}
// Safari trên iPhone chỉ áp trạng thái :active (nút lún khi nhấn) khi trang có lắng nghe touchstart.
document.addEventListener('touchstart', () => {}, { passive: true });

function hienLoi(chon, cau) {
  const o = $(chon);
  o.textContent = cau || '';
  o.hidden = !cau;
}

// Phản hồi khi một ảnh gửi xong (13/11/2026): rung ngắn (Android; iPhone không có navigator.vibrate) + một tiếng "tít" tạo bằng
// WebAudio, không cần file âm thanh. Ảnh máy chủ nhắc nên chụp lại (canh_bao): rung hai nhịp, tiếng trầm hơn. AudioContext mở trong lúc
// người dùng chạm nút Chụp / Album (moAm) — trình duyệt điện thoại chặn âm thanh không do chạm.
let am = null;
function moAm() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    am = am || new AC();
    if (am.state === 'suspended') am.resume().catch(() => {});
  } catch { am = null; }
}
function phanHoi(nen_chup_lai = false) {
  try { if (navigator.vibrate) navigator.vibrate(nen_chup_lai ? [60, 80, 60] : 40); } catch { /* bỏ qua */ }
  if (!am || am.state !== 'running') return;
  try {
    const t = am.currentTime;
    const o = am.createOscillator();
    const g = am.createGain();
    o.type = 'sine';
    o.frequency.value = nen_chup_lai ? 440 : 880;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.2, t + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.15);
    o.connect(g);
    g.connect(am.destination);
    o.start(t);
    o.stop(t + 0.16);
  } catch { /* bỏ qua */ }
}

// ---------------------------------------------------------------- chuyển màn
function hienMan(id) {
  if (id !== 'man-don') ky_don.dong();                        // rời màn có khung ký: thôi ký toàn màn hình
  if (id !== 'man-ky-bu-ky') ky_bu.dong();
  st.man = id;
  for (const m of $$('.man')) m.hidden = m.id !== id;
  $('#nut-ve').hidden = !['man-ho-so', 'man-bo-sung', 'man-don', 'man-tripod', 'man-ky-bu', 'man-ky-bu-ky'].includes(id);
  if (id !== 'man-ho-so') dungPoll();
  if (id !== 'man-don') dungPollDon();
  if (id !== 'man-tripod') dungTripod();
  window.scrollTo(0, 0);
}

function veDau() {
  $('#dau-dia-ban').textContent = st.ten_dia_ban || 'Tiếp nhận hồ sơ';
  $('#dau-thiet-bi').textContent = st.thiet_bi ? st.thiet_bi.ten : '';
}

// ---------------------------------------------------------------- màn ghép nối
function veGhepNoi() {
  st.thiet_bi = null;
  st.ho_so = null;
  veDau();
  if (st.man === 'man-ghep-noi') return;
  hienMan('man-ghep-noi');
  hienLoi('#loi-ghep-noi', '');
  if (!$('#o-ten').value) $('#o-ten').value = nho(KHOA_TEN) || 'Điện thoại của ';
  // Tên địa bàn cho đầu trang (không bắt buộc, lỗi thì thôi)
  goi('/api/suc-khoe').then((s) => {
    if (s && s.ten && !st.thiet_bi) { st.ten_dia_ban = s.ten; veDau(); }
  }).catch(() => {});
  const pin = $('#o-pin');
  (pin.value.length === 6 ? $('#o-ten') : pin).focus();
}

$('#form-ghep-noi').addEventListener('submit', async (e) => {
  e.preventDefault();
  const pin = $('#o-pin').value.replace(/\D/g, '');
  const ten = $('#o-ten').value.trim();
  // PIN 4 số (10/11/2026); phiên mở từ trước còn PIN 6 số tới khi máy tính Đóng nhận — nhận cả hai
  if (pin.length !== 4 && pin.length !== 6) return hienLoi('#loi-ghep-noi', 'Mã PIN gồm 4 chữ số.');
  if (!ten || ten === 'Điện thoại của') return hienLoi('#loi-ghep-noi', 'Hãy đặt tên cho thiết bị này (ví dụ: Điện thoại của Lan).');
  hienLoi('#loi-ghep-noi', '');
  await khoaNut($('#nut-ghep-noi'), async () => {
    try {
      const r = await goi('/api/ghep-noi', { method: 'POST', json: { pin, ten }, giu_401: true });
      luu(KHOA_TEN, ten);
      $('#o-pin').value = '';
      if (st.vao_don) await vaoDon(r.thiet_bi); else await vaoChinh(r.thiet_bi);
    } catch (err) {
      hienLoi('#loi-ghep-noi', err.message);
    }
  });
});

// ---------------------------------------------------------------- màn chính
async function vaoChinh(thiet_bi) {
  st.thiet_bi = thiet_bi || st.thiet_bi;
  veDau();
  hienMan('man-chinh');
  await taiChinh();
}

async function taiChinh() {
  const [kq_thon, kq_ds] = await Promise.allSettled([goi('/api/thon'), goi('/api/ho-so?ngay=hom-nay')]);
  const chon = $('#chon-thon');
  const nut_moi = $('#nut-ho-so-moi');
  if (kq_thon.status === 'fulfilled') {
    const d = kq_thon.value;
    if (d.ten) { st.ten_dia_ban = d.ten; veDau(); }
    const ds_thon = Array.isArray(d.thon) ? d.thon : [];
    const nho_thon = nho(KHOA_THON);
    chon.innerHTML = '<option value="">— Chọn thôn —</option>'
      + ds_thon.map((t) => `<option value="${esc(t)}"${t === nho_thon ? ' selected' : ''}>${esc(t)}</option>`).join('');
    hienLoi('#loi-thon', ds_thon.length ? '' : 'Địa bàn chưa có danh sách thôn.');
    nut_moi.disabled = !ds_thon.length;
  } else {
    const e = kq_thon.reason;
    if (e.status === 401) return;
    chon.innerHTML = '<option value="">— Chưa có thôn —</option>';
    hienLoi('#loi-thon', e.message);
    nut_moi.disabled = true;
  }
  if (kq_ds.status === 'fulfilled') {
    veDanhSach(Array.isArray(kq_ds.value.ho_so) ? kq_ds.value.ho_so : []);
  } else if (kq_ds.reason.status !== 401) {
    veDanhSach([]);
    baoLoi(kq_ds.reason);
  }
}

function veDanhSach(ds) {
  const ul = $('#ds-ho-so');
  const sap = [...ds].sort((a, b) => (Number(!!b.mo_lai) - Number(!!a.mo_lai))
    || String(b.tao_luc || '').localeCompare(String(a.tao_luc || '')));
  ul.innerHTML = sap.map((h) => mucHoSo(h, 'mo')).join('');
  $('#trong-ho-so').hidden = sap.length > 0;
}

// Một hàng danh sách hồ sơ (màn chính: data-mo; màn Chụp bổ sung: data-bo-sung + tên điện thoại đã chụp). Nhãn "thiếu …" chỉ hiện ở hồ
// sơ đã Hoàn tất — hồ sơ đang chụp thì thiếu là chuyện đương nhiên.
function mucHoSo(h, kieu) {
  const so = h.so_trang || {};
  const ma = h.ma ? esc(h.ma) : '<span class="mo">(chưa đọc được mã)</span>';
  const nhan = (h.mo_lai ? '<span class="vien vien-kiem">chụp lại</span>' : '')
    + (h.can_kiem ? '<span class="vien vien-kiem">cần kiểm mã</span>' : '')
    + (h.thieu && h.trang_thai !== 'dang_chup' ? `<span class="vien vien-thieu">${esc(h.thieu)}</span>` : '');
  const tt = esc(TEN_TRANG_THAI[h.trang_thai] || h.trang_thai || '');
  const may = kieu === 'bo-sung' && h.thiet_bi ? ` · ${esc(h.cua_toi ? 'máy này' : h.thiet_bi)}` : '';
  return `<li><button type="button" class="muc" data-${kieu}="${esc(h.id)}">
    <div class="muc-ma">${ma}${nhan}</div>
    <div class="muc-phu">${esc(h.thon || '')} · GCN ${Number(so.GCN) || 0} · GT ${Number(so.GT) || 0} · <span class="tt tt-${esc(h.trang_thai)}">${tt}</span>${may}</div>
  </button></li>`;
}

$('#chon-thon').addEventListener('change', (e) => luu(KHOA_THON, e.target.value));

$('#nut-ho-so-moi').addEventListener('click', async () => {
  const thon = $('#chon-thon').value;
  if (!thon) return bao('Hãy chọn thôn trước khi tạo hồ sơ.', true);
  luu(KHOA_THON, thon);
  await khoaNut($('#nut-ho-so-moi'), async () => {
    try {
      const r = await goi('/api/ho-so', { method: 'POST', json: { thon } });
      await moHoSo(r.id);
    } catch (e) {
      baoLoi(e);
    }
  });
});

$('#ds-ho-so').addEventListener('click', (e) => {
  const muc = e.target.closest('[data-mo]');
  if (muc) khoaNut(muc, () => moHoSo(muc.dataset.mo)).catch(baoLoi);
});

$('#nut-ve').addEventListener('click', () => {
  if (st.man === 'man-ho-so' && !roiKhay()) return;               // khay còn ảnh chưa gửi: hỏi trước khi bỏ
  (st.man === 'man-ky-bu-ky' ? vaoKyBu() : vaoChinh()).catch(baoLoi);
});

// ---------------------------------------------------------------- màn Chụp bổ sung (13/11/2026)
let ds_bo_sung = [];

async function vaoBoSung() {
  hienMan('man-bo-sung');
  $('#ds-bo-sung').innerHTML = '';
  $('#trong-bo-sung').hidden = true;
  const r = await goi('/api/ho-so/bo-sung');
  if (st.man !== 'man-bo-sung') return;
  ds_bo_sung = Array.isArray(r.ho_so) ? r.ho_so : [];
  $('#ds-bo-sung').innerHTML = ds_bo_sung.map((h) => mucHoSo(h, 'bo-sung')).join('');
  $('#trong-bo-sung').hidden = ds_bo_sung.length > 0;
}

// Mở lại một hồ sơ đã Hoàn tất chưa chuyển rồi vào màn hồ sơ. 409: hồ sơ vừa đổi ở nơi khác (đã chuyển, máy khác vừa mở lại).
async function moLaiDeChup(id, rev, ten) {
  if (!window.confirm(`Mở lại hồ sơ ${ten || 'này'} để chụp bổ sung? Chụp xong bấm Hoàn tất.`)) return;
  await goi(`/api/ho-so/${enc(id)}/mo-lai`, { method: 'POST', json: { rev } });
  await moHoSo(id);
}

$('#nut-vao-bo-sung').addEventListener('click', (e) => { khoaNut(e.currentTarget, vaoBoSung).catch(baoLoi); });
$('#ds-bo-sung').addEventListener('click', (e) => {
  const muc = e.target.closest('[data-bo-sung]');
  const h = muc && ds_bo_sung.find((x) => x.id === muc.dataset.boSung);
  if (!h) return;
  khoaNut(muc, () => moLaiDeChup(h.id, h.rev, h.ma)).catch((err) => {
    baoLoi(err);
    if (err.status === 409 && st.man === 'man-bo-sung') vaoBoSung().catch(() => {});
  });
});

// ---------------------------------------------------------------- màn hồ sơ
async function moHoSo(id) {
  st.ho_so = await goi(`/api/ho-so/${enc(id)}`);
  $('#form-sua-ma').hidden = true;
  $('#khung-gt-khac').hidden = true;
  hienLoi('#loi-ma', '');
  hienLoi('#canh-bao-ma', '');
  hienMan('man-ho-so');
  veHoSo();
}

async function taiLaiHoSo() {
  if (!st.ho_so) return;
  const h = await goi(`/api/ho-so/${enc(st.ho_so.id)}`);
  if (st.ho_so && h.id === st.ho_so.id) {
    const doi = JSON.stringify(h) !== JSON.stringify(st.ho_so);
    st.ho_so = h;
    if (doi && st.man === 'man-ho-so') veHoSo();
  }
}

const dangChup = () => !!st.ho_so && st.ho_so.trang_thai === 'dang_chup';
const trangTheoLoai = (loai) => ((st.ho_so && st.ho_so.trang) || [])
  .filter((t) => t.loai === loai)
  .sort((a, b) => (a.stt || 0) - (b.stt || 0));
const choCuaHoSo = () => st.cho.filter((c) => st.ho_so && c.ho_so_id === st.ho_so.id);

function veHoSo() {
  const h = st.ho_so;
  if (!h) return;
  const chi_doc = !dangChup();
  const co_gcn = trangTheoLoai('GCN').length > 0;
  const cho_sua_ma = h.trang_thai === 'dang_chup' || h.trang_thai === 'cho_chuyen';

  $('#trang-thai-ho-so').textContent = TEN_TRANG_THAI[h.trang_thai] || h.trang_thai || '';
  // Dòng bước: chưa có trang GCN nào → chụp bìa trước; đã có → chụp GT (kèm mã khi máy đã đọc / người đã sửa)
  const buoc = $('#buoc-ho-so');
  buoc.textContent = co_gcn ? `Bước 2/2 · Chụp GT${h.ma ? ` của ${h.ma}` : ''}` : 'Bước 1/2 · Chụp GCN (bìa trước)';
  buoc.hidden = chi_doc;

  // Dòng mã
  let dong;
  const nut_sua = cho_sua_ma ? '<button type="button" class="lien-ket" id="nut-sua-ma">Sửa mã</button>' : '';
  if (h.ma) {
    const kiem = h.can_kiem ? '<span class="vien vien-kiem">cần kiểm mã</span>' : '';
    dong = `<strong>${esc(h.ma)}</strong>${kiem}${nut_sua}`;
  } else if (!co_gcn && h.trang_thai === 'dang_chup') {
    dong = `<span class="mo">Chưa có trang GCN — chụp trang GCN đầu để máy đọc mã.</span>${nut_sua}`;
  } else if (h.trang_thai === 'dang_chup' || h.trang_thai === 'cho_chuyen') {
    dong = `<span class="xoay xoay-nho" aria-hidden="true"></span><span>Đang đọc mã…</span>${nut_sua}`;
  } else {
    dong = '<span class="mo">(chưa đọc được mã)</span>';
  }
  $('#dong-ma').innerHTML = dong;
  const goi_y = [h.mo_lai && h.trang_thai === 'dang_chup' ? 'Hồ sơ đã mở lại để chụp bổ sung: chụp thêm hoặc chụp lại trang cần sửa rồi bấm Hoàn tất' : '',
    h.can_kiem && h.ly_do_kiem ? h.ly_do_kiem : '', h.ma_goi_y && h.ma_goi_y !== h.ma ? `Máy đọc được: ${h.ma_goi_y}` : '']
    .filter(Boolean).join(' · ');
  $('#ma-goi-y').textContent = goi_y;
  $('#ma-goi-y').hidden = !goi_y;

  // Poll khi còn chờ máy đọc mã
  const can_poll = !h.ma && co_gcn && (h.trang_thai === 'dang_chup' || h.trang_thai === 'cho_chuyen');
  if (can_poll) batDauPoll(); else dungPoll();

  // Hai nhóm ảnh
  for (const loai of ['GCN', 'GT']) {
    const trang = trangTheoLoai(loai);
    const chep = loai === 'GT' && h.gt_chep_tu ? ' · chép từ hồ sơ khác' : '';
    $(`[data-dem="${loai}"]`).textContent = trang.length ? `${trang.length} trang${chep}` : '';
    $(`[data-nhom="${loai}"] .hang-chup`).hidden = chi_doc;
    veLuoi(loai, trang, chi_doc);
  }
  const cho_gt_khac = !chi_doc && !trangTheoLoai('GT').length && !choCuaHoSo().some((c) => c.loai === 'GT')
    && !khayCuaHoSo().some((c) => c.loai === 'GT');
  $('#nut-gt-khac').hidden = !cho_gt_khac || !$('#khung-gt-khac').hidden;
  if (!cho_gt_khac) $('#khung-gt-khac').hidden = true;

  // Hồ sơ mở lại để chụp bổ sung: xong là xong, không mời sang hồ sơ kế tiếp
  $('#nut-hoan-tat-ke').hidden = chi_doc || !!h.mo_lai;
  $('#nut-hoan-tat').hidden = chi_doc;
  $('#nut-hoan-tat').classList.toggle('nut-chinh', !!h.mo_lai);
  $('#nut-huy').hidden = chi_doc;
  const cho_mo_lai = CHO_CHUYEN.includes(h.trang_thai);
  $('#chi-doc').textContent = cho_mo_lai
    ? `Hồ sơ đã hoàn tất${h.thieu ? ` — ${h.thieu}` : ''}. Cần chụp thêm hoặc chụp lại thì bấm nút dưới.`
    : 'Hồ sơ đã chuyển vào thư mục quét (hoặc đã hủy), chỉ xem lại được. Cần chụp lại: nhờ người ở máy tính bấm “Thu hồi” ở trang Tiếp nhận hồ sơ.';
  $('#chi-doc').hidden = !chi_doc;
  $('#nut-mo-lai').hidden = !cho_mo_lai;
  $('#dong-chup-nhieu').hidden = chi_doc;
  veKhay();
}

// Nhãn chất lượng dưới ảnh nhỏ: máy chủ chấm lúc nhận trang (ít điểm ảnh, mờ, tối) — rỗng là đạt.
function nhanChatLuong(t) {
  const canh = Array.isArray(t.canh_bao) ? t.canh_bao : [];
  if (canh.length) return `<span class="chat chat-warn">Nên chụp lại — ${esc(canh.join(', '))}</span>`;
  const mp = (Number(t.rong) || 0) * (Number(t.cao) || 0) / 1e6;
  return mp ? `<span class="chat chat-ok">Đạt · ${esc(mp.toFixed(1).replace('.', ','))} MP</span>` : '';
}

function veLuoi(loai, trang, chi_doc) {
  const cho = choCuaHoSo().filter((c) => c.loai === loai);
  const thay_theo_trang = new Map(cho.filter((c) => c.thay).map((c) => [c.thay, c]));
  const o = trang.map((t) => theTrang(t, thay_theo_trang.get(t.id), chi_doc));
  for (const c of cho.filter((c) => !c.thay)) o.push(theCho(c));
  $(`[data-luoi="${loai}"]`).innerHTML = o.join('') || '<p class="mo trong">Chưa có ảnh.</p>';
}

function phuCho(c) {
  if (c.trang_thai === 'loi') {
    return `<div class="phu phu-loi"><span>${esc(c.loi || LOI_MANG)}</span>
      <button type="button" class="nut nut-chinh" data-gui-lai="${esc(c.op)}">Gửi lại ảnh</button></div>`;
  }
  return '<div class="phu"><span class="xoay" aria-hidden="true"></span><span>Đang gửi…</span></div>';
}

function theTrang(t, cho_thay, chi_doc) {
  const src = `/api/ho-so/${enc(st.ho_so.id)}/trang/${enc(t.id)}/thu-nho`;
  const nut = chi_doc ? '' : `
      <button type="button" class="nut" data-thay="${esc(t.id)}" data-loai="${esc(t.loai)}">Chụp lại</button>
      <button type="button" class="nut nut-nguy" data-xoa="${esc(t.id)}">Xóa</button>`;
  return `<figure class="the" data-tid="${esc(t.id)}">
    <img src="${esc(src)}" alt="" loading="lazy">
    ${cho_thay ? phuCho(cho_thay) : ''}
    <figcaption><span class="stt">Trang ${esc(t.stt)}</span>${nhanChatLuong(t)}${nut}</figcaption>
  </figure>`;
}

function theCho(c) {
  return `<figure class="the the-cho" data-op="${esc(c.op)}">
    <img src="${esc(c.url)}" alt="">
    ${phuCho(c)}
    <figcaption><span class="stt">Chưa gửi</span>
      <button type="button" class="nut nut-nguy" data-bo="${esc(c.op)}">Xóa</button></figcaption>
  </figure>`;
}

// ---- poll mã
function batDauPoll() {
  if (st.poll) return;
  st.poll = setInterval(() => {
    if (st.man !== 'man-ho-so' || !st.ho_so) return dungPoll();
    taiLaiHoSo().catch((e) => { if (e.status === 401 || e.status === 404) dungPoll(); });
  }, CHU_KY_POLL);
}
function dungPoll() {
  if (st.poll) clearInterval(st.poll);
  st.poll = null;
}

// ---- chụp / album / chụp lại / xóa / gửi lại
$('#man-ho-so').addEventListener('click', (e) => {
  const nut = e.target.closest('button');
  if (!nut) return;
  const d = nut.dataset;
  if (d.chup) { moTep(`#tep-chup-${d.chup}`, ''); return; }
  if (d.album) { moTep(`#tep-album-${d.album}`, ''); return; }
  if (d.thay) { moTep(`#tep-chup-${d.loai}`, d.thay); return; }
  if (d.xoa) { khoaNut(nut, () => xoaTrang(d.xoa)).catch(baoLoi); return; }
  if (d.guiLai) { guiLai(d.guiLai); return; }
  if (d.bo) { boCho(d.bo); return; }
  if (d.boKhay) { boKhay(d.boKhay); return; }
  if (nut.id === 'nut-sua-ma') { moSuaMa(); }
});

function moTep(chon, thay) {
  if (!dangChup()) return bao('Hồ sơ không còn ở trạng thái đang chụp.', true);
  moAm();                                   // trong lúc người dùng chạm: iPhone chỉ cho phát âm từ AudioContext mở bằng một lần chạm
  const inp = $(chon);
  inp.dataset.thay = thay;
  inp.value = '';
  inp.click();
}

for (const inp of $$('#man-ho-so input[type="file"]')) {
  inp.addEventListener('change', () => {
    const tep = [...inp.files];
    const thay = inp.dataset.thay || '';
    const loai = inp.id.endsWith('-GT') ? 'GT' : 'GCN';
    inp.value = '';
    inp.dataset.thay = '';
    if (!tep.length || !st.ho_so) return;
    // Chụp nhiều rồi gửi một lượt: ảnh mới vào khay; chụp lại một trang (thay) vẫn gửi ngay như cũ
    tep.forEach((f, i) => (chupNhieu() && !(i === 0 && thay) ? vaoKhay(f, loai) : themAnh(f, loai, i === 0 ? thay : '')));
  });
}

function themAnh(file, loai, thay) {
  const c = {
    op: sinhOp(), file, loai, thay, ho_so_id: st.ho_so.id,
    url: URL.createObjectURL(file), trang_thai: 'gui', loi: '',
  };
  st.cho.push(c);
  veHoSo();
  xepHang(c);
}

function xepHang(c) {
  hang_doi = hang_doi.then(() => guiAnh(c)).catch(() => {});
}

function veNeuDangMo(c) {
  if (st.man === 'man-ho-so' && st.ho_so && st.ho_so.id === c.ho_so_id) veHoSo();
}

function boCho(op) {
  const c = st.cho.find((x) => x.op === op);
  if (!c) return;
  st.cho = st.cho.filter((x) => x !== c);
  try { URL.revokeObjectURL(c.url); } catch { /* bỏ qua */ }
  veNeuDangMo(c);
}

function guiLai(op) {
  const c = st.cho.find((x) => x.op === op);
  if (!c) return;
  c.trang_thai = 'gui';
  c.loi = '';
  veNeuDangMo(c);
  xepHang(c);      // dùng lại cùng op → máy chủ không tạo trang trùng
}

// Thu nhỏ trên điện thoại trước khi gửi (14/11/2026): ảnh gốc 12 MP (3–5 MB) → cạnh dài ≤ CANH_GUI px, JPEG 0.92. Máy chủ vẫn thu
// về đúng cỡ này (config.MAY_CHU_CANH_ANH — test giữ hai số bằng nhau) nên trang lưu lại không kém đi, chỉ bớt 3–6 lần dữ liệu qua mạng.
// Vẽ qua <img> (trình duyệt tự xoay theo EXIF), canvas không mang EXIF (vị trí GPS). Ảnh đã nhỏ, không vẽ được (HEIC…), lỗi hay bản
// thu nhỏ không nhẹ hơn → gửi nguyên ảnh như trước. Chỉ trang GCN / GT; ảnh CCCD (đọc mã QR) và tripod (báo cỡ ảnh gốc) gửi nguyên.
const CANH_GUI = 2500;
async function anhGui(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const ti_le = CANH_GUI / Math.max(img.naturalWidth, img.naturalHeight);
    if (!(ti_le < 1)) return file;
    const cv = document.createElement('canvas');
    cv.width = Math.round(img.naturalWidth * ti_le);
    cv.height = Math.round(img.naturalHeight * ti_le);
    const g = cv.getContext('2d');
    g.imageSmoothingQuality = 'high';
    g.drawImage(img, 0, 0, cv.width, cv.height);
    const blob = await new Promise((xong) => cv.toBlob(xong, 'image/jpeg', 0.92));
    cv.width = 0;                                      // iPhone giữ bộ nhớ canvas tới khi thu về 0
    cv.height = 0;
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], `${(file.name || 'anh').replace(/\.[^.]*$/, '')}.jpg`, { type: 'image/jpeg' });
  } catch {
    return file;
  } finally {
    URL.revokeObjectURL(url);
  }
}

// Một ảnh lên máy chủ (cùng op khi gửi lại → máy chủ không tạo trang trùng) — dùng cho ảnh gửi ngay và ảnh trong khay. Bản thu nhỏ làm
// một lần, gửi lại dùng lại.
async function guiTrang(c) {
  if (!c.gui) c.gui = await anhGui(c.file);
  const fd = new FormData();
  fd.append('anh', c.gui, c.gui.name || 'anh.jpg');
  fd.append('loai', c.loai.toLowerCase());
  fd.append('op', c.op);
  if (c.thay) fd.append('thay', c.thay);
  return goi(`/api/ho-so/${enc(c.ho_so_id)}/trang`, { method: 'POST', form: fd });
}

async function guiAnh(c) {
  if (!st.cho.includes(c)) return;         // người dùng đã bỏ ảnh
  try {
    const r = await guiTrang(c);
    st.cho = st.cho.filter((x) => x !== c);
    try { URL.revokeObjectURL(c.url); } catch { /* bỏ qua */ }
    if (st.ho_so && st.ho_so.id === c.ho_so_id) {
      capNhatTrang(r.trang, c);
      if (r.rev !== undefined) st.ho_so.rev = r.rev;
      veNeuDangMo(c);
    }
    const canh = r.trang && Array.isArray(r.trang.canh_bao) ? r.trang.canh_bao : [];
    phanHoi(canh.length > 0);
    if (canh.length) bao(`${c.loai} trang ${r.trang.stt}: nên chụp lại — ${canh.join(', ')}.`, true);
  } catch (e) {
    if (e.status === 0 || e.status >= 500) {        // mạng / máy chủ tạm lỗi → chờ gửi lại
      c.trang_thai = 'loi';
      c.loi = e.message;
    } else {                                        // 409/413/415/422… → bỏ ảnh, báo lý do
      st.cho = st.cho.filter((x) => x !== c);
      try { URL.revokeObjectURL(c.url); } catch { /* bỏ qua */ }
      baoLoi(e);
      if (e.status === 409 && st.ho_so && st.ho_so.id === c.ho_so_id) taiLaiHoSo().catch(() => {});
    }
    veNeuDangMo(c);
  }
}

function capNhatTrang(trang, c) {
  if (!trang || !st.ho_so) return;
  if (!trang.loai) trang.loai = c.loai;
  const ds = st.ho_so.trang = Array.isArray(st.ho_so.trang) ? st.ho_so.trang : [];
  const i_thay = c.thay ? ds.findIndex((t) => t.id === c.thay) : -1;
  const i_cu = ds.findIndex((t) => t.id === trang.id);
  if (i_thay >= 0) ds[i_thay] = trang;
  else if (i_cu >= 0) ds[i_cu] = trang;
  else ds.push(trang);
}

async function xoaTrang(tid) {
  if (!dangChup()) return bao('Hồ sơ không còn ở trạng thái đang chụp.', true);
  if (!window.confirm('Xóa ảnh này?')) return;
  const r = await goi(`/api/ho-so/${enc(st.ho_so.id)}/trang/${enc(tid)}`, { method: 'DELETE' });
  if (!st.ho_so) return;
  st.ho_so.trang = (st.ho_so.trang || []).filter((t) => t.id !== tid);
  if (r.rev !== undefined) st.ho_so.rev = r.rev;
  st.cho.filter((c) => c.thay === tid).forEach((c) => boCho(c.op));
  veHoSo();
}

// ---- chụp nhiều rồi gửi một lượt (14/11/2026, học CamScan): bật ô tích thì ảnh chụp / chọn từ Album vào khay trên điện thoại (theo nhóm
// GCN / GT, ảnh nhỏ 240 px — không vẽ thẳng ảnh 12 MP, mỗi ảnh có × để bỏ); bấm "Gửi N ảnh" ở thanh dính đáy thì gửi lần lượt theo thứ
// tự chụp qua đúng đường gửi một ảnh (op riêng mỗi ảnh). 409 (hồ sơ vừa đổi ở máy tính) → nạp lại hồ sơ rồi thử ảnh đó thêm một lần; hỏng
// giữa chừng thì ảnh chưa gửi ở lại khay ("Đã gửi x/y ảnh"). Còn ảnh trong khay thì không rời màn / không Hoàn tất khi chưa hỏi.
const khay = { ds: [], dang_gui: false, tt: '' };           // ds: {op, file, loai, ho_so_id, thumb}
const chupNhieu = () => $('#o-chup-nhieu').checked;
const khayCuaHoSo = () => khay.ds.filter((c) => st.ho_so && c.ho_so_id === st.ho_so.id);
$('#o-chup-nhieu').checked = nho(KHOA_CHUP_NHIEU) === '1';
$('#o-chup-nhieu').addEventListener('change', (e) => luu(KHOA_CHUP_NHIEU, e.target.checked ? '1' : '0'));

function vaoKhay(file, loai) {
  const c = { op: sinhOp(), file, loai, ho_so_id: st.ho_so.id, thumb: '' };
  khay.ds.push(c);
  khay.tt = '';
  veHoSo();
  anhNho(c);
}

// Ảnh nhỏ cho khay: ảnh gốc 12 MP vẽ thẳng lên trang thì điện thoại yếu giật. Ảnh trình duyệt không vẽ được (HEIC…) vẫn gửi được.
async function anhNho(c) {
  try {
    const bmp = await createImageBitmap(c.file, { resizeWidth: 240, resizeQuality: 'medium' });
    const cv = document.createElement('canvas');
    cv.width = bmp.width;
    cv.height = bmp.height;
    cv.getContext('2d').drawImage(bmp, 0, 0);
    if (bmp.close) bmp.close();
    const blob = await new Promise((xong) => cv.toBlob(xong, 'image/jpeg', 0.7));
    if (!blob || !khay.ds.includes(c)) return;
    c.thumb = URL.createObjectURL(blob);
    if (st.man === 'man-ho-so' && st.ho_so && st.ho_so.id === c.ho_so_id) veKhay();
  } catch { /* bỏ qua: ô không có ảnh nhỏ */ }
}

function thaAnhNho(c) {
  if (c.thumb) { try { URL.revokeObjectURL(c.thumb); } catch { /* bỏ qua */ } }
}

function boKhay(op) {
  const c = khay.ds.find((x) => x.op === op);
  if (!c || khay.dang_gui) return;
  khay.ds = khay.ds.filter((x) => x !== c);
  thaAnhNho(c);
  if (!khayCuaHoSo().length) khay.tt = '';
  veHoSo();
}

function veKhay() {
  const cua = khayCuaHoSo();
  for (const loai of ['GCN', 'GT']) {
    const o = $(`[data-khay="${loai}"]`);
    const ds = cua.filter((c) => c.loai === loai);
    o.hidden = !ds.length;
    o.innerHTML = !ds.length ? '' : `<p class="khay-dau">Chờ gửi: ${ds.length} ảnh ${loai} (còn trên điện thoại)</p>` + ds.map((c) => {
      const i = cua.indexOf(c) + 1;
      const bo = khay.dang_gui ? '' : `<button type="button" class="khay-bo" data-bo-khay="${esc(c.op)}" aria-label="Bỏ ảnh ${i}"></button>`;
      return `<figure class="khay-anh">${c.thumb ? `<img src="${esc(c.thumb)}" alt="">` : '<i aria-hidden="true"></i>'}<span>${i}</span>${bo}</figure>`;
    }).join('');
  }
  $('#thanh-gui').hidden = !cua.length;
  $('#tt-khay').textContent = khay.tt;
  const nut = $('#nut-gui-khay');
  nut.textContent = khay.dang_gui ? 'Đang gửi…' : `Gửi ${cua.length} ảnh`;
  nut.disabled = khay.dang_gui || !dangChup();
  $('#o-chup-nhieu').disabled = khay.dang_gui;
}

async function guiKhay() {
  if (khay.dang_gui || !st.ho_so || !dangChup()) return;
  const id = st.ho_so.id;
  const tong = khayCuaHoSo().length;
  if (!tong) return;
  moAm();
  khay.dang_gui = true;
  let da = 0;
  let loi = '';
  const nhac = [];
  try {
    for (;;) {
      const c = khay.ds.find((x) => x.ho_so_id === id);
      if (!c) break;
      khay.tt = `Đang gửi ảnh ${da + 1}/${tong}…`;
      if (st.ho_so && st.ho_so.id === id) veKhay();
      let r;
      try {
        r = await guiTrang(c);
      } catch (e) {
        if (e.status !== 409) throw e;
        await taiLaiHoSo();                                     // hồ sơ vừa đổi ở máy tính: lấy bản mới rồi gửi ảnh này thêm một lần
        r = await guiTrang(c);
      }
      khay.ds = khay.ds.filter((x) => x !== c);
      thaAnhNho(c);
      da += 1;
      if (st.ho_so && st.ho_so.id === id) {
        capNhatTrang(r.trang, c);
        if (r.rev !== undefined) st.ho_so.rev = r.rev;
      }
      const canh = r.trang && Array.isArray(r.trang.canh_bao) ? r.trang.canh_bao : [];
      if (canh.length) nhac.push(`${c.loai} trang ${r.trang.stt}: ${canh.join(', ')}`);
      phanHoi(canh.length > 0);
    }
  } catch (e) {
    loi = (e && e.message) || LOI_MANG;
  } finally {
    khay.dang_gui = false;
  }
  khay.tt = loi ? `Đã gửi ${da}/${tong} ảnh. Ảnh kế tiếp chưa gửi được: ${loi}` : '';
  if (st.man === 'man-ho-so' && st.ho_so && st.ho_so.id === id) veHoSo();
  if (loi) bao(khay.tt, true);
  else if (nhac.length) bao(`Đã gửi ${da} ảnh. Nên chụp lại — ${nhac.join('; ')}.`, true);
  else bao(`Đã gửi ${da} ảnh.`);
  taiLaiHoSo().catch(() => {});
}
$('#nut-gui-khay').addEventListener('click', () => { guiKhay(); });

// Rời màn hồ sơ khi khay còn ảnh: hỏi trước, đồng ý thì bỏ các ảnh đó. Đang gửi thì chờ xong. → true khi được rời.
function roiKhay() {
  const cua = khayCuaHoSo();
  if (khay.dang_gui) { bao('Đang gửi ảnh trong khay — chờ gửi xong.', true); return false; }
  if (!cua.length) return true;
  if (!window.confirm(`Còn ${cua.length} ảnh trong khay chưa gửi. Rời màn này sẽ bỏ các ảnh đó?`)) return false;
  cua.forEach(thaAnhNho);
  khay.ds = khay.ds.filter((c) => !cua.includes(c));
  khay.tt = '';
  return true;
}

// ---- sửa mã
function moSuaMa() {
  const f = $('#form-sua-ma');
  $('#o-ma').value = st.ho_so.ma || st.ho_so.ma_goi_y || '';
  hienLoi('#loi-ma', '');
  f.hidden = false;
  $('#o-ma').focus();
}

$('#nut-thoi-sua').addEventListener('click', () => {
  $('#form-sua-ma').hidden = true;
  hienLoi('#loi-ma', '');
});

$('#form-sua-ma').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!st.ho_so) return;
  const ma = $('#o-ma').value.trim();
  if (!ma) return hienLoi('#loi-ma', 'Hãy nhập mã hồ sơ.');
  const nut_luu = $('#form-sua-ma button[type="submit"]');
  if (nut_luu.disabled) return;
  nut_luu.disabled = true;
  try {
    const r = await goi(`/api/ho-so/${enc(st.ho_so.id)}/ma`, { method: 'PUT', json: { ma, rev: st.ho_so.rev } });
    st.ho_so.ma = r.ma;
    st.ho_so.can_kiem = !!r.can_kiem;
    if (r.rev !== undefined) st.ho_so.rev = r.rev;
    $('#form-sua-ma').hidden = true;
    hienLoi('#loi-ma', '');
    hienLoi('#canh-bao-ma', r.canh_bao || '');
    veHoSo();
    bao('Đã lưu mã hồ sơ.');
    taiLaiHoSo().catch(() => {});       // lấy rev mới (máy chủ không trả rev trong PUT)
  } catch (err) {
    if (err.status === 401) return;
    hienLoi('#loi-ma', err.message);
    if (err.status === 409) taiLaiHoSo().catch(() => {});
  } finally {
    nut_luu.disabled = false;
  }
});

// ---- hoàn tất / hủy
// ke = true (nút Hoàn tất + hồ sơ kế tiếp): hoàn tất xong mở luôn hồ sơ mới CÙNG THÔN và vào màn hồ sơ đó — chụp liền nhiều hồ sơ
// không qua màn danh sách. Tạo hồ sơ kế tiếp không được (mất mạng, thôn vừa bị bỏ) thì về màn danh sách như nút Hoàn tất.
async function hoanTat(ke) {
  if (!st.ho_so) return;
  const cho = choCuaHoSo();
  if (cho.length) {
    const loi = cho.filter((c) => c.trang_thai === 'loi').length;
    return bao(loi
      ? `Còn ${loi} ảnh chưa gửi được — bấm "Gửi lại ảnh" hoặc xóa ảnh đó trước khi hoàn tất.`
      : `Còn ${cho.length} ảnh đang gửi, chờ xong rồi hoàn tất.`, true);
  }
  const trong_khay = khayCuaHoSo().length;
  if (trong_khay) return bao(`Còn ${trong_khay} ảnh trong khay chưa gửi — bấm "Gửi ${trong_khay} ảnh" ở cuối màn hình trước khi hoàn tất.`, true);
  if (!trangTheoLoai('GCN').length) return bao('Chưa có trang GCN — hãy chụp ít nhất một trang GCN.', true);
  const nut = [$('#nut-hoan-tat'), $('#nut-hoan-tat-ke')];
  const thon = st.ho_so.thon;
  if (nut.some((n) => n.disabled)) return;
  const bam = $(ke ? '#nut-hoan-tat-ke' : '#nut-hoan-tat');      // nút vừa bấm: chỉ mờ khi chờ quá 0,2 giây (như khoaNut)
  nut.forEach((n) => { n.disabled = true; });
  bam.setAttribute('aria-busy', 'true');
  const cham = setTimeout(() => bam.classList.add('dang-cho'), 200);
  try {
    const r = await goi(`/api/ho-so/${enc(st.ho_so.id)}/hoan-tat`, { method: 'POST', json: { rev: st.ho_so.rev } });
    const xong = r.ma ? `Đã hoàn tất hồ sơ ${r.ma}` : 'Đã hoàn tất hồ sơ, máy chủ chưa đọc được mã — kiểm lại trên máy tính';
    if (!ke) {
      bao(`${xong}.`);
      await vaoChinh();
      return;
    }
    try {
      const moi = await goi('/api/ho-so', { method: 'POST', json: { thon } });
      await moHoSo(moi.id);
      bao(`${xong}. Hồ sơ kế tiếp (${thon}): chụp trang bìa GCN.`);
    } catch (e) {
      bao(`${xong}.`);
      await vaoChinh();
      baoLoi(e);
    }
  } catch (e) {
    baoLoi(e);
    if (e.status === 409) taiLaiHoSo().catch(() => {});
  } finally {
    clearTimeout(cham);
    bam.removeAttribute('aria-busy');
    bam.classList.remove('dang-cho');
    nut.forEach((n) => { n.disabled = false; });
  }
}
$('#nut-hoan-tat').addEventListener('click', () => { hoanTat(false); });
$('#nut-hoan-tat-ke').addEventListener('click', () => { hoanTat(true); });

$('#nut-mo-lai').addEventListener('click', (ev) => {
  const h = st.ho_so;
  if (!h) return;
  khoaNut(ev.currentTarget, () => moLaiDeChup(h.id, h.rev, h.ma)).catch((e) => {
    baoLoi(e);
    if (e.status === 409) taiLaiHoSo().catch(() => {});
  });
});

// ---- dùng GT của hồ sơ khác (13/11/2026): một chủ nhiều GCN cùng một CCCD — danh sách hồ sơ hôm nay (cùng địa bàn, chưa hủy) đã có GT
// của mọi điện thoại; chọn một, hỏi lại kèm lời nhắc kiểm đúng người, máy chủ chép các trang GT đó thành ảnh riêng của hồ sơ này.
let ds_gt_khac = [];

async function moGtKhac() {
  if (!dangChup()) return bao('Hồ sơ không còn ở trạng thái đang chụp.', true);
  const id = st.ho_so.id;
  const r = await goi(`/api/ho-so/${enc(id)}/nguon-gt`);
  if (!st.ho_so || st.ho_so.id !== id || st.man !== 'man-ho-so') return;
  ds_gt_khac = Array.isArray(r.ho_so) ? r.ho_so : [];
  $('#ds-gt-khac').innerHTML = ds_gt_khac.map((h) => `<li><button type="button" class="muc" data-gt-tu="${esc(h.id)}">
    <div class="muc-ma">${h.ma ? esc(h.ma) : '<span class="mo">(chưa có mã)</span>'}</div>
    <div class="muc-phu">${esc(h.thon || '')} · GT ${Number(h.so_gt) || 0} trang${h.cua_toi ? '' : ` · ${esc(h.thiet_bi || 'máy khác')}`}</div>
  </button></li>`).join('');
  $('#trong-gt-khac').hidden = ds_gt_khac.length > 0;
  $('#khung-gt-khac').hidden = false;
  $('#nut-gt-khac').hidden = true;
}

async function chepGt(nguon) {
  const ten = nguon.ma || 'chưa có mã';
  if (!window.confirm(`Dùng ${Number(nguon.so_gt) || 0} trang GT của hồ sơ ${ten} (${nguon.thon || ''}) cho hồ sơ này?\n\n`
    + 'Kiểm đúng người: GT phải là giấy tờ của chính chủ GCN đang chụp.')) return;
  const id = st.ho_so.id;
  const h = await goi(`/api/ho-so/${enc(id)}/gt-tu/${enc(nguon.id)}`, { method: 'POST', json: { rev: st.ho_so.rev } });
  if (!st.ho_so || st.ho_so.id !== id) return;
  st.ho_so = h;
  $('#khung-gt-khac').hidden = true;
  veHoSo();
  bao(`Đã chép ${Number(nguon.so_gt) || 0} trang GT từ hồ sơ ${ten}.`);
}

$('#nut-gt-khac').addEventListener('click', (e) => { khoaNut(e.currentTarget, moGtKhac).catch(baoLoi); });
$('#nut-thoi-gt-khac').addEventListener('click', () => { $('#khung-gt-khac').hidden = true; veHoSo(); });
$('#ds-gt-khac').addEventListener('click', (e) => {
  const muc = e.target.closest('[data-gt-tu]');
  const h = muc && ds_gt_khac.find((x) => x.id === muc.dataset.gtTu);
  if (!h) return;
  khoaNut(muc, () => chepGt(h)).catch((err) => {
    baoLoi(err);
    if (err.status === 409) taiLaiHoSo().catch(() => {});
  });
});

$('#nut-huy').addEventListener('click', (ev) => {
  if (!st.ho_so || khay.dang_gui) return;
  if (!window.confirm('Hủy hồ sơ này? Các ảnh đã chụp sẽ bị bỏ.')) return;
  const id = st.ho_so.id;
  khoaNut(ev.currentTarget, async () => {
    try {
      await goi(`/api/ho-so/${enc(id)}`, { method: 'DELETE' });
      st.cho.filter((c) => c.ho_so_id === id).forEach((c) => boCho(c.op));
      khay.ds.filter((c) => c.ho_so_id === id).forEach(thaAnhNho);
      khay.ds = khay.ds.filter((c) => c.ho_so_id !== id);
      khay.tt = '';
      bao('Đã hủy hồ sơ.');
      await vaoChinh();
    } catch (e) {
      baoLoi(e);
    }
  });
});

// ---------------------------------------------------------------- màn CCCD + chữ ký cho đơn
// Theo trang điện thoại của Bá Nin Quét (PhoneLinkPage.swift, người dùng 10/11/2026: "phần chụp QR thì gửi lại ảnh sau khi scan qua
// lại điện thoại để check luôn, nếu lỗi còn chụp lại luôn"): khung xem ở trên — ảnh vừa chụp mờ + "Đang quét…", rồi bản máy đã cắt và
// nắn (/api/don/<id>/anh/<mặt>) + nhãn Đạt / Nên chụp lại (không thấy viền thẻ; mặt trước chưa đọc được tên, số) + Chụp lại · Bỏ ảnh
// này; gửi lỗi thì giữ ảnh, Gửi lại · Bỏ qua. Nút chụp lớn từng mặt ghi trạng thái mặt đó.
const LOAI_DON = ['truoc', 'sau', 'chu_ky'];
const MAT = ['truoc', 'sau'];
const TEN_LOAI_DON = { truoc: 'mặt trước', sau: 'mặt sau', chu_ky: 'chữ ký' };
const GOI_Y_MAT = { truoc: 'ảnh chân dung, mã QR', sau: 'chip, vân tay' };
const MO_DON = 'Chụp từng mặt CCCD rồi cho người dân ký. Máy tính bấm Đơn mới thì trang này tự sang đơn kế tiếp.';
// Khung xem: loai = mặt đang xem; tam = objectURL ảnh đang gửi / gửi lỗi; gui = đang gửi; loi = {loai, file, cau} khi gửi lỗi.
const xem = { loai: '', tam: '', gui: false, loi: null };

async function vaoDon(thiet_bi) {
  st.thiet_bi = thiet_bi || st.thiet_bi;
  st.vao_don = false;
  veDau();
  hienMan('man-don');
  khoiTaoKy();
  await taiDon();
  dungPollDon();
  st.poll_don = setInterval(() => { taiDon().catch(() => {}); }, CHU_KY_POLL);
}

function dungPollDon() {
  if (st.poll_don) clearInterval(st.poll_don);
  st.poll_don = null;
}

function boTam() {
  if (xem.tam) { try { URL.revokeObjectURL(xem.tam); } catch { /* bỏ qua */ } }
  xem.tam = '';
}

async function taiDon() {
  if (xem.gui) return;                                    // đang gửi: đợi trả lời của chính lần gửi
  const r = await goi('/api/don');
  if (st.man !== 'man-don' || xem.gui) return;
  const cu = st.don;
  if (cu && cu.id && r.id && r.id !== cu.id) {
    bao('Máy tính đã sang đơn mới — chụp CCCD người kế tiếp.');
    xoaKy();
    boTam();
    xem.loai = '';
    xem.loi = null;
  }
  if (!cu || cu.id !== r.id || cu.rev !== r.rev) { st.don = r; veDon(); }
}

// Kết quả quét một mặt → {muc: 'ok' | 'warn', nhan, doc} hoặc null khi mặt đó chưa có ảnh.
function ketQuaMat(loai, d) {
  const a = (d.anh || {})[loai];
  if (!a) return null;
  const canh = [];
  if (!a.cat) canh.push('không thấy viền thẻ');
  for (const c of a.canh_bao || []) canh.push(c);       // máy chủ chấm ảnh: mờ, lóa đèn, thẻ nhỏ, sát mép, tối
  let doc = '';
  if (loai === 'truoc') {
    const c = d.cccd || {};
    if (c.ho_ten || c.so) doc = `${c.ho_ten || '…'} · ${c.so || '…'} (${c.nguon === 'qr' ? 'mã QR' : 'chữ in'}, đã điền vào đơn)`;
    else canh.push('chưa đọc được tên, số');
  }
  return { muc: canh.length ? 'warn' : 'ok', nhan: canh.length ? `Nên chụp lại — ${canh.join(', ')}` : 'Đạt — đã cắt và nắn thẻ', doc };
}

function hien(o, chu) { o.hidden = !chu; o.textContent = chu || ''; }

function veDon() {
  const d = st.don || { id: null };
  const co = !!d.id;
  const anh = d.anh || {};
  $('#don-mo').textContent = co ? MO_DON : 'Máy tính chưa mở trang Nhập đơn đăng ký — mở trang đó trên máy tính, trang này tự nhận đơn.';
  for (const n of $$('#man-don button')) n.disabled = !co || xem.gui;
  if (!(xem.loai && (anh[xem.loai] || xem.gui || xem.loi))) xem.loai = anh.truoc ? 'truoc' : (anh.sau ? 'sau' : '');
  const L = xem.loai;
  const loi = xem.loi && xem.loi.loai === L ? xem.loi : null;
  const src = xem.gui || loi ? xem.tam : (L && anh[L] ? `/api/don/${enc(d.id)}/anh/${L}?v=${d.rev}` : '');
  const shot = $('#don-shot');
  if (shot.dataset.src !== src) { shot.dataset.src = src; if (src) shot.src = src; else shot.removeAttribute('src'); }
  $('#don-xem').hidden = !src;
  $('#don-mat').textContent = L ? (L === 'truoc' ? 'Mặt trước' : 'Mặt sau') : '';
  const doi = $('#don-doi');
  doi.hidden = !(anh.truoc && anh.sau) || xem.gui || !!loi;
  doi.textContent = L === 'truoc' ? 'Xem mặt sau ›' : 'Xem mặt trước ›';
  $('#don-veil').hidden = !xem.gui;
  const kq = !xem.gui && !loi && L ? ketQuaMat(L, d) : null;
  const chip = $('#don-chip');
  hien(chip, loi ? loi.cau : (kq ? kq.nhan : ''));
  chip.className = `chip ${loi ? 'bad' : (kq ? kq.muc : '')}`;
  hien($('#don-doc'), kq && kq.doc ? `Đọc được: ${kq.doc}` : '');
  $('#don-acts').hidden = !kq;
  $('#don-eacts').hidden = !loi;
  for (const m of MAT) {
    const k = ketQuaMat(m, d);
    $(`[data-don-nhan="${m}"]`).textContent = `${k ? 'Chụp lại' : 'Chụp'} ${TEN_LOAI_DON[m]}`;
    $(`[data-don-tt="${m}"]`).textContent = !k ? GOI_Y_MAT[m] : (k.muc === 'ok' ? '✓ đã quét' : '⚠ nên chụp lại');
    $(`[data-don-chup="${m}"]`).classList.toggle('nut-chinh', !k || k.muc !== 'ok');
  }
  const a = anh.chu_ky;
  $('#ky-don-ten').textContent = (d.cccd && d.cccd.ho_ten) || '';       // tên người ký ở thanh trên của màn ký toàn màn hình
  $('[data-don-tt="chu_ky"]').textContent = a ? '✓ Đã gửi' : '';
  const ky = $('[data-don-anh="chu_ky"]');
  const src_ky = a ? `/api/don/${enc(d.id)}/anh/chu_ky?v=${d.rev}` : '';
  if (ky.dataset.src !== src_ky) { ky.dataset.src = src_ky; if (src_ky) ky.src = src_ky; else ky.removeAttribute('src'); }
  ky.hidden = !a;
}

// Gửi một mặt thẻ: hiện ngay ảnh vừa chụp (mờ, "Đang quét…") ở khung xem trên cùng, đợi máy chủ cắt + đọc rồi hiện bản quét.
async function guiMat(loai, file) {
  const d = st.don;
  if (!d || !d.id) return bao('Máy tính chưa mở trang Nhập đơn đăng ký.', true);
  boTam();
  xem.loai = loai;
  xem.loi = null;
  xem.tam = URL.createObjectURL(file);
  xem.gui = true;
  veDon();
  window.scrollTo({ top: 0, behavior: 'smooth' });
  const fd = new FormData();
  fd.append('anh', file, file.name || 'anh.jpg');
  fd.append('loai', loai);
  try {
    const r = await goi(`/api/don/${enc(d.id)}/anh`, { method: 'POST', form: fd });
    xem.gui = false;
    boTam();
    if (st.don && st.don.id === r.id) st.don = r;
    veDon();
    const k = ketQuaMat(loai, st.don);
    const ten = TEN_LOAI_DON[loai];
    bao(k && k.muc === 'ok' ? `Đã quét ${ten} — kiểm ảnh ở trên.` : `${ten[0].toUpperCase()}${ten.slice(1)}: nên chụp lại — xem ghi chú dưới ảnh.`,
      !!(k && k.muc !== 'ok'));
  } catch (e) {
    xem.gui = false;
    if (e instanceof LoiApi && e.status === 401) { boTam(); return; }
    xem.loi = { loai, file, cau: e.message || 'Không gửi được ảnh.' };
    veDon();
  }
}

async function guiChuKy(file) {
  const d = st.don;
  if (!d || !d.id) return bao('Máy tính chưa mở trang Nhập đơn đăng ký.', true);
  const khoi = $('[data-don="chu_ky"]');
  khoi.classList.add('dang-gui');
  const fd = new FormData();
  fd.append('anh', file, 'chu_ky.png');
  fd.append('loai', 'chu_ky');
  try {
    const r = await goi(`/api/don/${enc(d.id)}/anh`, { method: 'POST', form: fd });
    if (st.don && st.don.id === r.id) { st.don = r; veDon(); }
    ky_don.dong();                                            // đang ký toàn màn hình: về màn đơn xem chữ ký đã gửi
    bao('Đã gửi chữ ký.');
  } catch (e) {
    baoLoi(e);
  } finally {
    khoi.classList.remove('dang-gui');
  }
}

function moMay(loai, album) {
  const inp = $(album ? '#tep-don-album' : '#tep-don-chup');
  inp.dataset.loai = loai;
  inp.value = '';
  nghi_tu_mo = Infinity;                                      // xoay ngang để chụp thẻ: không tự vào ký toàn màn hình
  inp.click();
}

$('#nut-vao-don').addEventListener('click', () => { vaoDon().catch(baoLoi); });
for (const nut of $$('[data-don-chup]')) nut.addEventListener('click', () => moMay(nut.dataset.donChup, false));
for (const nut of $$('[data-don-album]')) nut.addEventListener('click', () => moMay(nut.dataset.donAlbum, true));
for (const inp of [$('#tep-don-chup'), $('#tep-don-album')]) {
  inp.addEventListener('change', () => {
    const f = inp.files && inp.files[0];
    const loai = inp.dataset.loai;
    inp.value = '';
    choTuMoLai();
    if (f && loai) guiMat(loai, f);
  });
  inp.addEventListener('cancel', choTuMoLai);                 // đóng máy ảnh / hộp chọn ảnh mà không lấy ảnh
}
$('#nut-chup-lai').addEventListener('click', () => { if (xem.loai) moMay(xem.loai, false); });
$('#nut-bo-anh').addEventListener('click', async () => {
  const d = st.don;
  const L = xem.loai;
  if (!d || !d.id || !L || !confirm(`Bỏ ảnh ${TEN_LOAI_DON[L]} khỏi đơn?`)) return;
  try {
    st.don = await goi(`/api/don/${enc(d.id)}/anh/${L}`, { method: 'DELETE' });
    xem.loai = '';
    veDon();
  } catch (e) {
    baoLoi(e);
  }
});
$('#nut-gui-lai').addEventListener('click', () => { if (xem.loi) guiMat(xem.loi.loai, xem.loi.file); });
$('#nut-bo-qua').addEventListener('click', () => { xem.loi = null; boTam(); veDon(); });
$('#don-doi').addEventListener('click', () => { xem.loai = xem.loai === 'truoc' ? 'sau' : 'truoc'; veDon(); });
$('#don-shot').addEventListener('error', function () { this.removeAttribute('src'); });

// Khung ký: vẽ bằng ngón tay / bút (pointer events), nét đen trên nền trong suốt; canvas theo devicePixelRatio cho nét mịn.
// Một khung cho màn đơn đang nhập (#o-ky), một khung cho màn ký bù (#o-ky-bu) — man: màn chứa khung.
// Ký toàn màn hình (13/11/2026 — người dùng: "khi xoay ngang màn hình thì vào chế độ toàn màn hình của ký, để cho người dùng ký thoải
// mái"): khối ký (.khoi-ky) phủ kín màn hình (lớp ky-toan-man) khi điện thoại xoay ngang lúc khung ký đang trong tầm nhìn (xoay ngang
// để chụp thẻ ở đầu màn đơn thì không bật); xoay dọc lại thì thu nhỏ. Nút Ký toàn màn hình mở tay — màn hình còn dọc (điện thoại khóa
// xoay) thì khối tự quay 90° bằng CSS (lớp ky-xoay), người ký cầm ngang máy. Nét ký giữ dạng điểm (ds_net) nên đổi cỡ khung — vào / ra
// toàn màn hình, xoay máy — vẽ lại vừa khung mới, không mất và không nhòe. Ngón thứ hai / gan bàn tay chạm lúc đang ký bị bỏ qua.
const MAN_NGANG = window.matchMedia('(orientation: landscape) and (max-height: 540px)');      // điện thoại cầm ngang
const MAN_DOC = window.matchMedia('(orientation: portrait)');
// Xoay máy để chụp thẻ (máy ảnh mở từ nút Chụp của màn đơn) không phải xoay để ký: từ lúc mở máy ảnh tới 1,5 giây sau khi có ảnh /
// đóng máy ảnh / trang hiện lại, xoay ngang không tự vào ký toàn màn hình (nút Ký toàn màn hình vẫn mở được).
let nghi_tu_mo = 0;                   // trước mốc thời gian này (ms) không tự mở
function choTuMoLai() { nghi_tu_mo = Date.now() + 1500; }
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') choTuMoLai(); });

function taoKhungKy(c, man) {
  const khoi = c.closest('.khoi-ky');
  const nut_mo = $('[data-ky-mo]', khoi);
  const tl = () => window.devicePixelRatio || 1;
  let ds_net = [];                    // mỗi nét: {r: bề dày, d: [[x, y], …]} theo điểm ảnh của canvas hiện tại
  let net = null, tro = null;         // nét đang vẽ, id con trỏ đang vẽ
  let x0 = 0, y0 = 0, mx = 0, my = 0; // điểm cuối và trung điểm cuối của nét đang vẽ (làm trơn bằng đường cong bậc hai)
  let toan = false, tu_dong = false;  // đang toàn màn hình; mở do xoay ngang (xoay dọc lại thì tự thu nhỏ)
  let trong_tam = false;              // khung ký đang hiện quá nửa trên màn hình — biết TRƯỚC lúc xoay (xoay xong bố cục đã khác)
  if ('IntersectionObserver' in window) {
    new IntersectionObserver((ds) => { trong_tam = ds[ds.length - 1].intersectionRatio >= 0.5; }, { threshold: 0.5 }).observe(c);
  }
  const coNet = () => ds_net.length > 0;
  const but = (r) => {
    const g = c.getContext('2d');
    g.fillStyle = '#000'; g.strokeStyle = '#000'; g.lineWidth = r; g.lineCap = 'round'; g.lineJoin = 'round';
    return g;
  };
  function veLai() {
    c.getContext('2d').clearRect(0, 0, c.width, c.height);
    for (const n of ds_net) {
      const g = but(n.r);
      let [a, b] = n.d[0], ma = a, mb = b;
      g.beginPath(); g.arc(a, b, n.r / 2, 0, Math.PI * 2); g.fill();
      g.beginPath(); g.moveTo(a, b);
      for (const [x, y] of n.d.slice(1)) {
        ma = (a + x) / 2; mb = (b + y) / 2;
        g.quadraticCurveTo(a, b, ma, mb);
        a = x; b = y;
      }
      g.lineTo(a, b); g.stroke();
    }
  }
  // Cỡ canvas theo cỡ khung trên màn hình (clientWidth: không tính phép quay của lớp ky-xoay); nét đã ký co giãn vừa khung mới, ở giữa.
  function khoiTao() {
    const w = Math.round(c.clientWidth * tl()), h = Math.round(c.clientHeight * tl());
    if (!w || !h || (c.width === w && c.height === h)) return;
    const k = Math.min(w / c.width, h / c.height), dx = (w - c.width * k) / 2, dy = (h - c.height * k) / 2;
    c.width = w; c.height = h;
    for (const n of ds_net) { n.r *= k; n.d = n.d.map(([x, y]) => [x * k + dx, y * k + dy]); }
    x0 = x0 * k + dx; y0 = y0 * k + dy; mx = mx * k + dx; my = my * k + dy;
    veLai();
  }
  function xoa() {
    ds_net = [];
    net = null; tro = null;
    khoi.classList.remove('co-net');
    veLai();
  }
  // Vị trí chạm → điểm ảnh canvas; khối đang quay 90° (ky-xoay): trục ngang của canvas chạy dọc màn hình, gốc ở góc trên phải.
  const diem = (e) => {
    const r = c.getBoundingClientRect();
    const xoay = khoi.classList.contains('ky-xoay');
    const u = xoay ? (e.clientY - r.top) / r.height : (e.clientX - r.left) / r.width;
    const v = xoay ? (r.right - e.clientX) / r.width : (e.clientY - r.top) / r.height;
    return [u * c.width, v * c.height];
  };
  c.addEventListener('pointerdown', (e) => {
    if (net) return;
    khoiTao();
    [x0, y0] = diem(e); mx = x0; my = y0;
    tro = e.pointerId;
    try { c.setPointerCapture(tro); } catch { /* con trỏ đã nhả */ }
    net = { r: Math.min(4.2, Math.max(2.8, c.clientHeight / 75)) * tl(), d: [[x0, y0]] };      // khung lớn thì nét dày hơn đôi chút
    ds_net.push(net);
    khoi.classList.add('co-net');
    const g = but(net.r);
    g.beginPath(); g.arc(x0, y0, net.r / 2, 0, Math.PI * 2); g.fill();
  });
  c.addEventListener('pointermove', (e) => {
    if (!net || e.pointerId !== tro) return;
    const g = but(net.r);
    const gop = typeof e.getCoalescedEvents === 'function' ? e.getCoalescedEvents() : [];       // đủ mọi điểm giữa hai khung hình
    for (const p of (gop.length ? gop : [e])) {
      const [x, y] = diem(p);
      const nx = (x0 + x) / 2, ny = (y0 + y) / 2;
      g.beginPath(); g.moveTo(mx, my); g.quadraticCurveTo(x0, y0, nx, ny); g.stroke();
      net.d.push([x, y]);
      x0 = x; y0 = y; mx = nx; my = ny;
    }
  });
  const thoi = (e) => {
    if (!net || e.pointerId !== tro) return;
    const g = but(net.r);
    g.beginPath(); g.moveTo(mx, my); g.lineTo(x0, y0); g.stroke();
    net = null; tro = null;
  };
  c.addEventListener('pointerup', thoi);
  c.addEventListener('pointercancel', thoi);

  const datXoay = () => khoi.classList.toggle('ky-xoay', toan && MAN_DOC.matches);
  function mo(do_xoay = false) {
    if (toan) return;
    toan = true; tu_dong = do_xoay;
    khoi.classList.add('ky-toan-man');
    document.documentElement.classList.add('dang-ky-toan-man');
    nut_mo.textContent = 'Thu nhỏ';
    datXoay(); khoiTao();
  }
  function dong() {
    if (!toan) return;
    toan = false;
    khoi.classList.remove('ky-toan-man', 'ky-xoay');
    document.documentElement.classList.remove('dang-ky-toan-man');
    nut_mo.textContent = 'Ký toàn màn hình';
    khoiTao();
  }
  // Cửa sổ đổi cỡ; vua_xoay: điện thoại vừa đổi giữa cầm dọc và cầm ngang.
  function doiCo(vua_xoay) {
    if (st.man !== man) return;
    if (vua_xoay && MAN_NGANG.matches && !toan && trong_tam && Date.now() >= nghi_tu_mo) return mo(true);
    if (vua_xoay && !MAN_NGANG.matches && toan && tu_dong) return dong();
    datXoay(); khoiTao();
  }
  nut_mo.addEventListener('click', () => { if (toan) dong(); else mo(); });
  // PNG của nét ký → goi_gui(file); chưa có nét thì báo, không gửi
  function gui(goi_gui) {
    if (!coNet()) return bao('Chưa có nét ký — ký vào khung rồi gửi.', true);
    c.toBlob((b) => { if (b) goi_gui(new File([b], 'chu_ky.png', { type: 'image/png' })); }, 'image/png');
  }
  return { khoiTao, xoa, gui, mo, dong, doiCo };
}
const ky_don = taoKhungKy($('#o-ky'), 'man-don');
const khoiTaoKy = ky_don.khoiTao;
const xoaKy = ky_don.xoa;
$('#nut-ky-lai').addEventListener('click', xoaKy);
$('#nut-ky-gui').addEventListener('click', () => ky_don.gui(guiChuKy));

// ---------------------------------------------------------------- ký bù đơn đã lưu (12/11/2026)
// Đơn đã Lưu vào hồ sơ ở trang Nhập đơn đăng ký mà chưa có chữ ký: GET /api/ky-bu → danh sách (mới trước), chạm một đơn → khung ký →
// POST /api/ky-bu/<id>: máy chủ ghép chữ ký vào đơn đã lưu (giữ ngày lưu đơn). Xong về danh sách, đơn vừa ký không còn trong đó.
const kb = { ds: [], don: null, gui: false };
const ky_bu = taoKhungKy($('#o-ky-bu'), 'man-ky-bu-ky');
let man_ngang_cu = MAN_NGANG.matches;
window.addEventListener('resize', () => {
  const vua_xoay = MAN_NGANG.matches !== man_ngang_cu;
  man_ngang_cu = MAN_NGANG.matches;
  ky_don.doiCo(vua_xoay);
  ky_bu.doiCo(vua_xoay);
});
const khongDau = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/gi, 'd').toLowerCase().replace(/\s+/g, '');

async function vaoKyBu() {
  kb.don = null;
  hienMan('man-ky-bu');
  veKyBu();
  kb.ds = (await goi('/api/ky-bu')).ds || [];
  if (st.man === 'man-ky-bu') veKyBu();
}

function veKyBu() {
  const tu = khongDau($('#o-tim-ky-bu').value);
  const ds = kb.ds.filter((d) => !tu || khongDau(d.ho_ten).includes(tu) || khongDau(d.ma).includes(tu));
  $('#ds-ky-bu').innerHTML = ds.map((d) => `<li><button type="button" class="muc" data-ky-bu="${esc(d.id)}">
      <div class="muc-ma">${d.ho_ten ? esc(d.ho_ten) : '<span class="mo">(chưa có họ tên)</span>'}</div>
      <div class="muc-phu">${esc(d.ma)} · ${Number(d.so_thua) || 0} thửa · lưu ${esc(d.ngay)}</div>
    </button></li>`).join('');
  const trong = $('#trong-ky-bu');
  trong.hidden = ds.length > 0;
  trong.textContent = kb.ds.length ? 'Không có đơn chưa ký nào khớp chữ đang tìm.' : 'Không còn đơn đã lưu nào chưa ký.';
}

function moKyBu(id) {
  const d = kb.ds.find((x) => x.id === id);
  if (!d) return;
  kb.don = d;
  $('#ky-bu-ten').textContent = d.ho_ten || '(chưa có họ tên)';
  $('#ky-bu-phu').textContent = `${d.ma} · ${Number(d.so_thua) || 0} thửa · thôn ${d.thon} · lưu ${d.ngay}`;
  $('#ky-bu-ten-ky').textContent = d.ho_ten || '';
  hienMan('man-ky-bu-ky');
  ky_bu.khoiTao();
  ky_bu.xoa();
  if (MAN_NGANG.matches) ky_bu.mo(true);                      // điện thoại đang cầm ngang (ký người kế tiếp): vào thẳng toàn màn hình
}

async function guiKyBu(file) {
  const d = kb.don;
  if (!d || kb.gui) return;
  kb.gui = true;
  const nut = $('#nut-ky-bu-gui');
  nut.disabled = true;
  nut.textContent = 'Đang ghép chữ ký…';
  const fd = new FormData();
  fd.append('anh', file, 'chu_ky.png');
  try {
    const r = await goi(`/api/ky-bu/${enc(d.id)}`, { method: 'POST', form: fd });
    bao(r.loi_phien || `Đã ký bù đơn của ${r.ho_ten || d.ho_ten}.`, !!r.loi_phien);
    $('#o-tim-ky-bu').value = '';                             // người kế tiếp: danh sách đủ, không còn chữ tìm của người vừa ký
    if (st.man === 'man-ky-bu-ky') await vaoKyBu();
  } catch (e) {
    baoLoi(e);
    if ((e.status === 404 || e.status === 409) && st.man === 'man-ky-bu-ky') vaoKyBu().catch(baoLoi);
  } finally {
    kb.gui = false;
    nut.disabled = false;
    nut.textContent = 'Gửi chữ ký';
  }
}

$('#nut-vao-ky-bu').addEventListener('click', (e) => { khoaNut(e.currentTarget, vaoKyBu).catch(baoLoi); });
$('#o-tim-ky-bu').addEventListener('input', veKyBu);
$('#ds-ky-bu').addEventListener('click', (e) => {
  const nut = e.target.closest('[data-ky-bu]');
  if (nut) moKyBu(nut.dataset.kyBu);
});
$('#nut-ky-bu-lai').addEventListener('click', ky_bu.xoa);
$('#nut-ky-bu-gui').addEventListener('click', () => ky_bu.gui(guiKyBu));

// ---------------------------------------------------------------- chế độ tripod
// Android Chrome có ImageCapture.takePhoto → ảnh tĩnh đủ độ phân giải cảm biến (kieu 'anh'); Safari iPhone không có → lấy khung hình
// của luồng video ở độ phân giải cao nhất nó cho (kieu 'khung'). Cỡ ảnh thật hiện dưới khung ngắm và gửi về máy tính.
const CAU_CHO_LENH = 'Sẵn sàng — chờ máy tính bấm Chụp';
const CAU_CAN_HTTPS = 'Chế độ tripod cần trang HTTPS (địa chỉ bắt đầu bằng https://) để mở camera trong trang — nhờ người ở máy tính khởi '
  + 'động lại chay_giao_dien.bat rồi quét lại mã QR. Chạm để chụp vẫn dùng được.';
const CANH_TRIPOD_TOI_THIEU = 2000;     // cạnh dài ảnh dưới mức này: cảnh báo chữ nhỏ / mã QR có thể không đọc được
const tripod = { bat: false, lan: 0, stream: null, track: null, ic: null, toi_da: null, hong: 0, khoa: null, ve: 'man-chinh' };
const ngu = (ms) => new Promise((r) => setTimeout(r, ms));

const coTheTripod = () => !!(window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);

function ttTripod(cau, la_loi = false) {
  const o = $('#tripod-tt');
  o.textContent = cau;
  o.classList.toggle('tt-loi', la_loi);
}

function cauLoiCamera(e) {
  const ten = (e && e.name) || '';
  if (ten === 'NotAllowedError' || ten === 'SecurityError') return 'Chưa được phép dùng camera — cho phép Camera cho trang này trong cài đặt của trình duyệt rồi bấm lại.';
  if (ten === 'NotFoundError' || ten === 'OverconstrainedError') return 'Không tìm thấy camera sau của điện thoại.';
  if (ten === 'NotReadableError' || ten === 'AbortError') return 'Camera đang bị ứng dụng khác dùng — đóng ứng dụng đó rồi bấm lại.';
  return `Không mở được camera: ${(e && e.message) || 'không rõ lý do'}`;
}

async function moCamera() {
  const md = navigator.mediaDevices;
  let stream;
  try {
    stream = await md.getUserMedia({ audio: false, video: { facingMode: { ideal: 'environment' }, width: { ideal: 4032 }, height: { ideal: 3024 } } });
  } catch (e) {
    if (!e || (e.name !== 'OverconstrainedError' && e.name !== 'ConstraintNotSatisfiedError')) throw e;
    stream = await md.getUserMedia({ audio: false, video: { facingMode: 'environment' } });
  }
  dongCamera();
  tripod.stream = stream;
  tripod.track = stream.getVideoTracks()[0] || null;
  tripod.ic = null;
  tripod.toi_da = null;
  tripod.hong = 0;
  if (tripod.track && typeof window.ImageCapture === 'function') {
    try {
      tripod.ic = new window.ImageCapture(tripod.track);
      const kn = await tripod.ic.getPhotoCapabilities();
      if (kn && kn.imageWidth && kn.imageHeight && kn.imageWidth.max && kn.imageHeight.max) {
        tripod.toi_da = { imageWidth: kn.imageWidth.max, imageHeight: kn.imageHeight.max };
      }
    } catch { /* không hỏi được khả năng chụp: vẫn thử takePhoto mặc định lúc chụp */ }
  }
  if (tripod.track) tripod.track.addEventListener('ended', () => { if (tripod.bat) moLaiCamera(); });
  const v = $('#tripod-video');
  v.srcObject = stream;
  try { await v.play(); } catch { /* autoplay bị chặn: thuộc tính autoplay + muted vẫn phát */ }
  for (let i = 0; i < 40 && !v.videoWidth; i += 1) await ngu(50);     // chờ khung hình đầu để biết cỡ luồng
  // Ảnh tĩnh không nhiều điểm ảnh hơn khung hình video thì lấy khung hình (nhanh hơn, không trễ màn trập)
  if (tripod.ic && tripod.toi_da && v.videoWidth * v.videoHeight >= tripod.toi_da.imageWidth * tripod.toi_da.imageHeight) tripod.ic = null;
  veThongSoTripod();
}

function dongCamera() {
  if (tripod.stream) for (const t of tripod.stream.getTracks()) { try { t.stop(); } catch { /* bỏ qua */ } }
  tripod.stream = null;
  tripod.track = null;
  tripod.ic = null;
  const v = $('#tripod-video');
  if (v) v.srcObject = null;
}

// Báo máy chủ cỡ / loại ảnh máy này đang gửi (trang máy tính hiện cạnh tên máy tripod); bật lại cho cùng máy chỉ cập nhật thông số.
function baoThongSoTripod() {
  if (tripod.bat) goi('/api/tripod/bat', { method: 'POST', json: thongSoTripod() }).catch(() => {});
}

async function moLaiCamera() {
  try {
    await moCamera();
    baoThongSoTripod();
    ttTripod(CAU_CHO_LENH);
  } catch (e) {
    ttTripod(cauLoiCamera(e), true);
  }
}

// Cỡ ảnh máy này sẽ gửi: ảnh tĩnh (cỡ tối đa takePhoto báo) hoặc khung hình video.
function thongSoTripod() {
  const v = $('#tripod-video');
  if (tripod.ic && tripod.toi_da) return { kieu: 'anh', rong: tripod.toi_da.imageWidth, cao: tripod.toi_da.imageHeight };
  return { kieu: tripod.ic ? 'anh' : 'khung', rong: v.videoWidth || 0, cao: v.videoHeight || 0 };
}

function veThongSoTripod() {
  const t = thongSoTripod();
  $('#tripod-anh').textContent = t.rong ? `${t.kieu === 'anh' ? 'Ảnh chụp' : 'Khung hình video'} ${t.rong}×${t.cao} điểm ảnh` : '';
  const nho = t.rong > 0 && Math.max(t.rong, t.cao) < CANH_TRIPOD_TOI_THIEU;
  hienLoi('#tripod-canh-bao', nho
    ? `Trình duyệt của điện thoại này chỉ cho ${t.rong}×${t.cao} điểm ảnh ở chế độ tripod — chữ nhỏ và mã QR có thể không đọc được. Đặt giấy tờ gần camera hơn, hoặc chạm nút Chụp như bình thường.`
    : '');
}

async function giuSang() {
  try {
    if ('wakeLock' in navigator && document.visibilityState === 'visible') tripod.khoa = await navigator.wakeLock.request('screen');
  } catch { /* trình duyệt không cho giữ màn hình: người dùng tự tắt tự khóa màn hình */ }
}

async function batTripod() {
  if (!coTheTripod()) return bao(CAU_CAN_HTTPS, true);
  tripod.ve = st.man === 'man-don' ? 'man-don' : 'man-chinh';
  hienMan('man-tripod');
  $("#tripod-nhat-ky").replaceChildren();
  ttTripod('Đang mở camera…');
  try {
    await moCamera();
  } catch (e) {
    await roiTripod();
    return bao(cauLoiCamera(e), true);
  }
  if (st.man !== 'man-tripod') return dongCamera();          // người dùng đã bấm quay lại trong lúc camera mở
  try {
    const r = await goi('/api/tripod/bat', { method: 'POST', json: thongSoTripod() });
    if (r.thay) bao(`Điện thoại này thay "${r.thay}" làm máy tripod.`);
  } catch (e) {
    const cu = e.status === 404 || e.status === 405;
    await roiTripod();
    return cu ? bao('Máy chủ là bản cũ, chưa có chế độ tripod — nhờ người ở máy tính khởi động lại chay_giao_dien.bat.', true) : baoLoi(e);
  }
  if (st.man !== 'man-tripod') return dungTripod(true);
  tripod.bat = true;
  tripod.lan += 1;
  giuSang();
  ttTripod(CAU_CHO_LENH);
  vongTripod(tripod.lan);
}

// Tắt camera + báo máy chủ (khi đang bật). Gọi từ hienMan mỗi lần rời màn tripod nên phải chạy được khi chưa bật gì.
function dungTripod(bao_may_chu = tripod.bat) {
  tripod.bat = false;
  tripod.lan += 1;
  dongCamera();
  if (tripod.khoa) { try { tripod.khoa.release(); } catch { /* bỏ qua */ } tripod.khoa = null; }
  if (bao_may_chu && st.thiet_bi) goi('/api/tripod/tat', { method: 'POST', json: {} }).catch(() => {});
}

async function roiTripod() {
  dungTripod();
  if (!st.thiet_bi) return;                                   // đã về màn ghép nối
  try {
    if (tripod.ve === 'man-don') await vaoDon(); else await vaoChinh();
  } catch (e) {
    baoLoi(e);
  }
}

async function vongTripod(lan) {
  const con = () => tripod.bat && tripod.lan === lan;
  while (con()) {
    let r;
    try {
      r = await goi('/api/tripod/lenh');
    } catch (e) {
      if (!con() || e.status === 401) return;                 // 401: goi() đã đưa về màn ghép nối
      if (e.status === 409 || e.status === 404 || e.status === 405) {     // điện thoại khác thay / máy chủ bản cũ
        await roiTripod();
        return bao(e.message, true);
      }
      ttTripod('Mất kết nối máy chủ — đang thử lại…', true);
      await ngu(1500);
      continue;
    }
    if (!con()) return;
    if (r.lenh) await lamLenhTripod(r.lenh);
    if (con()) ttTripod(CAU_CHO_LENH);
  }
}

function coHan(viec, ms) {
  return Promise.race([viec, new Promise((_, tu_choi) => setTimeout(() => tu_choi(new Error('quá thời gian')), ms))]);
}

async function chupTripod() {
  // Trang bị ẩn (màn hình tắt, đang mở ứng dụng khác) hay camera đã dừng: khung ngắm đứng ở hình cũ — báo lỗi về máy tính, không gửi ảnh cũ
  if (document.visibilityState !== 'visible') throw new Error('trang chế độ tripod trên điện thoại đang bị ẩn (màn hình tắt hoặc đang mở ứng dụng khác)');
  if (!tripod.track || tripod.track.readyState !== 'live') throw new Error('camera của điện thoại đã dừng — tắt rồi bật lại chế độ tripod');
  if (tripod.ic) {
    try {
      let blob;
      try {
        blob = await coHan(tripod.ic.takePhoto(tripod.toi_da || undefined), 10000);
      } catch (e) {
        if (!tripod.toi_da) throw e;
        tripod.toi_da = null;                                  // máy không nhận cỡ tối đa: chụp cỡ mặc định
        blob = await coHan(tripod.ic.takePhoto(), 10000);
      }
      if (blob && blob.size) {
        tripod.hong = 0;
        return { blob, kieu: 'anh' };
      }
    } catch { /* ảnh này lấy khung hình */ }
    tripod.hong += 1;
    if (tripod.hong >= 2) {                                    // hai lần liền takePhoto không dùng được trên máy này: từ nay lấy khung hình
      tripod.ic = null;
      veThongSoTripod();
      baoThongSoTripod();
    }
  }
  const v = $('#tripod-video');
  if (!v.videoWidth) throw new Error('camera chưa có hình');
  const c = document.createElement('canvas');
  c.width = v.videoWidth;
  c.height = v.videoHeight;
  c.getContext('2d').drawImage(v, 0, 0);
  const blob = await new Promise((r) => c.toBlob(r, 'image/jpeg', 0.92));
  if (!blob) throw new Error('không lấy được khung hình');
  return { blob, kieu: 'khung' };
}

function ghiTripod(cau, hong = false) {
  const ul = $('#tripod-nhat-ky');
  const li = document.createElement('li');
  li.textContent = cau;
  if (hong) li.className = 'hong';
  ul.prepend(li);
  while (ul.children.length > 30) ul.lastChild.remove();
}

async function lamLenhTripod(l) {
  ttTripod(`Đang chụp: ${l.nhan}…`);
  const chop = $('#tripod-chop');
  chop.hidden = false;
  setTimeout(() => { chop.hidden = true; }, 160);
  let a;
  try {
    a = await chupTripod();
  } catch (e) {
    const cau = (e && e.message) || 'không rõ lý do';
    ghiTripod(`✗ ${l.nhan} — không chụp được: ${cau}`, true);
    goi(`/api/tripod/lenh/${enc(l.id)}/loi`, { method: 'POST', json: { loi: cau } }).catch(() => {});
    return;
  }
  ttTripod(`Đang gửi: ${l.nhan}…`);
  const fd = new FormData();
  fd.append('anh', a.blob, 'tripod.jpg');
  fd.append('kieu', a.kieu);
  try {
    const r = await goi(`/api/tripod/lenh/${enc(l.id)}/anh`, { method: 'POST', form: fd });
    const g = r.anh_goc || {};
    ghiTripod(`✓ ${l.nhan} — ${g.rong || '?'}×${g.cao || '?'}${g.kieu === 'anh' ? '' : ' (khung hình)'}`);
  } catch (e) {
    if (e.status !== 401) ghiTripod(`✗ ${l.nhan} — ${e.message}`, true);
  }
}

for (const nut of $$('[data-tripod]')) nut.addEventListener('click', () => { batTripod().catch(baoLoi); });
$('#nut-tripod-tat').addEventListener('click', () => { roiTripod(); });
document.addEventListener('visibilitychange', () => {
  if (!tripod.bat || document.visibilityState !== 'visible') return;
  giuSang();                                                  // khóa giữ màn hình mất khi trang bị ẩn
  if (!tripod.track || tripod.track.readyState !== 'live') moLaiCamera();
});

// Còn ảnh đang gửi / gửi lỗi chưa gửi lại (st.cho) hay ảnh trong khay chưa gửi (khay.ds) mà đóng tab, tải lại hay bấm quay lại của trình duyệt → trình duyệt hỏi lại (câu của
// trình duyệt, trang không đặt được chữ riêng); không còn ảnh nào thì rời trang bình thường.
window.addEventListener('beforeunload', (e) => {
  if (!st.cho.length && !khay.ds.length) return;                // 14/11/2026: cả ảnh còn trong khay "chụp nhiều rồi gửi một lượt"
  e.preventDefault();
  e.returnValue = '';
});

// ---------------------------------------------------------------- khởi động
async function khoiDong() {
  const url = new URL(location.href);
  const pin = url.searchParams.get('pin');
  st.vao_don = url.searchParams.get('don') === '1';
  if (pin || url.searchParams.has('don')) {
    if (pin) $('#o-pin').value = pin.replace(/\D/g, '').slice(0, 6);
    url.searchParams.delete('pin');
    url.searchParams.delete('don');
    url.searchParams.delete('fp');                     // vân tay CA cho app Bá Nin Quét (mang.url_dien_thoai); trang web không dùng
    history.replaceState(null, '', url.pathname + (url.searchParams.toString() ? `?${url.searchParams}` : ''));
  }
  $('#o-ten').value = nho(KHOA_TEN) || 'Điện thoại của ';
  try {
    const t = await goi('/api/toi', { giu_401: true });
    st.ten_dia_ban = t.ten || st.ten_dia_ban;          // /api/toi: {thiet_bi, dia_ban: '<tỉnh>/<xã>', ten: '<Xã>, <Tỉnh>'}
    if (st.vao_don) await vaoDon(t.thiet_bi); else await vaoChinh(t.thiet_bi);
  } catch (e) {
    veGhepNoi();
    if (e.status !== 401) hienLoi('#loi-ghep-noi', e.message);
  }
}

khoiDong();
