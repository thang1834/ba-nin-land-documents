// Bản đồ Leaflet của trang Bản đồ — chép gần nguyên văn JS của BanDoTuongTac (ui/views/5_ban_do.py:157–703, 06-ban-do.md mục 3.1.1),
// đổi từ "dựng lại cả iframe mỗi lượt Streamlit" sang MỘT bản đồ sống suốt trang: đổi tờ chỉ thay hai lớp thửa + bảng lớp + ảnh mẫu nền
// (không nháy, giữ toàn màn hình), lưu quy chủ chỉ vá thuộc tính một thửa. Lựa chọn lưu localStorage['gtdd_ban_do'] như cũ (mục 4.4).
// Lớp tất cả tờ (13/11/2026, công tắc "Hiện tất cả tờ" của trang): mọi tờ cùng lúc dưới tờ đang mở, vẽ canvas (datTatCa / xemTatCa).
// Mọi chữ dữ liệu ghép vào chuỗi HTML (tooltip, divIcon, innerHTML) qua esc() — "<img onerror>" hiện thành chữ (T9-101).
// Toàn màn hình là bố cục của trang (lớp bdk-full / bdk-full-cot trên <html>, CSS ở ban-do.css): đổi tờ không thay phần tử nào nên không
// cần Fullscreen API hay chèn CSS vào trang cha như bản iframe. Phím tắt: một bộ nghe ở document, luật "đang gõ" của trang cha cũ (dangGo).
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import './ban-do.css'

/* eslint-disable @typescript-eslint/no-explicit-any */
export type ThuocTinh = Record<string, any>
export interface BoBd { ma: string; ten: string; mau: string }
export interface DuLieuTo {
  to: string
  dia_ban: string
  bo: { chinh: BoBd; phu: BoBd | null }
  khung: [[number, number], [number, number]] | null
  tam: [number, number]
  chinh: { type: 'FeatureCollection'; features: any[] }
  phu: { type: 'FeatureCollection'; features: any[] }
  mau_trang_thai: Record<string, string>
  ds_to: string[]
  cach?: string                          // 'hai_cap': to là tờ 2 cấp (bản vẽ bộ xã cũ); '' / thiếu: tờ theo bộ
  giu_khung?: boolean                    // mở tờ mà không đổi khung nhìn (bấm thửa của tờ đó ở lớp tất cả tờ)
}
/** Một tờ của lớp "tất cả tờ" (GET /api/ban-do/to không bộ so sánh): chỉ lớp chính. */
export type ToTatCa = Pick<DuLieuTo, 'to' | 'dia_ban' | 'bo' | 'khung' | 'chinh' | 'cach'>
/** Định danh tờ đang mở kể cả cách xem — tờ 5 theo bộ và tờ 5 (2 cấp) là hai bản vẽ khác nhau (khung nhìn đã lưu, "vừa đổi tờ"). */
export function khoaTo(d: { to: string; cach?: string }): string { return (d.cach ? d.cach + ':' : '') + String(d.to) }
export interface GoiLai {
  /** bo: 'tat_ca' = thửa của tờ khác ở lớp tất cả tờ (trang mở tờ đó). */
  chonThua: (p: ThuocTinh, bo: 'chinh' | 'phu' | 'tat_ca') => void
  doiTo: (to: string) => void
  full: (full: boolean, cot: boolean) => void
}

export const NEN = [
  { ten: 'Vệ tinh (Google)', url: 'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}', native: 20, ve_tinh: true },
  { ten: 'Vệ tinh (Esri)', url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', native: 18, ve_tinh: true },
  { ten: 'Đường phố (Google)', url: 'https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}', native: 20, ve_tinh: false },
  { ten: 'Đường phố (OpenStreetMap)', url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', native: 19, ve_tinh: false },
  { ten: 'Không nền', url: '', native: 19, ve_tinh: false },
]

export const PHIM: [string, string][] = [
  ['Space', 'Về trọn tờ đang mở'], ['T', 'Về thửa vừa bấm (bấm chỗ trống: thửa gần nhất)'], ['F', 'Toàn màn hình'], ['P', 'Ẩn / hiện bảng thửa bên phải (khi toàn màn hình)'],
  ['/', 'Nhập ô tìm thửa'], ['L', 'Bảng lớp: bật/tắt từng bộ bản đồ, chỉ thửa khác nhau'], ['W', 'Bật / tắt gạt so sánh hai bộ'],
  ['B', 'Chọn nền bản đồ'], ['M', 'Đổi cách tô màu trạng thái'],
  ['N', 'Bật / tắt số thửa'], ['H', 'Bật / tắt tên chủ'], ['U', 'Chỉ thửa chưa cập nhật'],
  ['S', 'Bật / tắt bảng cài đặt'], ['?', 'Bảng hướng dẫn này'], ['Esc', 'Đóng hộp đang mở, bỏ tô đỏ thửa tìm'],
  ['+ / −', 'Phóng to / thu nhỏ (Leaflet)'], ['← ↑ → ↓', 'Dịch bản đồ (Leaflet)'],
]

const SVG = {
  full: '<svg viewBox="0 0 24 24"><path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5"/></svg>',
  to: '<svg viewBox="0 0 24 24"><path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z M9 3v15 M15 6v15"/></svg>',
  thua: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><circle cx="12" cy="12" r="8"/></svg>',
  caiDat: '<svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2" fill="#fff"/><circle cx="15" cy="12" r="2" fill="#fff"/><circle cx="8" cy="18" r="2" fill="#fff"/></svg>',
  kinhLup: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
  lop: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5z M3 13l9 5 9-5 M3 17l9 5 9-5"/></svg>',
  bang: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/></svg>',
  lopBo: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="11" height="11" rx="2"/><rect x="10" y="10" width="11" height="11" rx="2"/></svg>',
  mat: '<svg viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>',
  matTat: '<svg viewBox="0 0 24 24"><path d="M3 3l18 18M10.6 10.6A3 3 0 0 0 13.4 13.4M9.9 5.2A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.6 6.6A17 17 0 0 0 2 12s4 7 10 7a10 10 0 0 0 4.2-.9"/></svg>',
}

const NUT: [string, string][] = [
  [SVG.full, 'Toàn màn hình (phủ kín cửa sổ; Esc để thoát)'], [SVG.bang, 'Ẩn / hiện bảng thửa bên phải khi toàn màn hình (bấm thửa thì tự hiện)'], [SVG.to, 'Về trọn tờ'], [SVG.thua, 'Về thửa vừa bấm'],
  [SVG.lopBo, 'Lớp: mắt bật/tắt từng bộ bản đồ, số thửa bộ phụ, chỉ thửa khác nhau, gạt so sánh'],
  [SVG.lop, 'Chọn nền bản đồ'],
  [SVG.kinhLup, 'Tìm thửa: gõ số thửa (tờ đang mở) hoặc tờ_thửa như 145_74 (tự mở tờ 145), Enter'], [SVG.caiDat, 'Bảng cài đặt: màu trạng thái, chú giải, nhãn'],
]
export const CAU_HUONG_DAN = 'Phím tắt dùng được cả khi chưa bấm vào bản đồ, trừ lúc đang gõ trong ô nhập. '
  + 'Bộ phụ chỉ vẽ viền (nét đứt dài); bộ chính tô màu trạng thái.'

// Lớp tất cả tờ: cả xã hàng chục nghìn thửa (Cẩm Lý ~58 nghìn) — nhãn chỉ dựng cho phần đang nhìn và chỉ khi đủ chỗ (theo mật độ, không
// theo mức phóng: tờ thửa to hiện số sớm hơn tờ thửa nhỏ)
export const O_SO_THUA = 28 * 16         // px² màn hình mỗi thửa (khung tờ chia đều) cần có để hiện số thửa; ít hơn thì ghi "Tờ N"
export const O_SO_TO: [number, number] = [56, 20]   // khung tờ trên màn hình (rộng, cao px) tối thiểu để ghi "Tờ N"
export const TOI_DA_NHAN_TAT_CA = 1500   // khung nhìn có hơn ngần này thửa của tờ khác thì không dựng số thửa của chúng
export const Z_VIEN_MANH = 16            // lớp tất cả tờ: dưới mức này viền thửa mang màu trạng thái (nhìn xa viền trắng phủ kín màu, mà
export const Z_VIEN_DU = 17              // thửa vài px bị rút gọn thành nét không còn diện tích để tô), mức này viền mảnh, từ mức này như lớp chính

export interface Cai {
  nen: string; mau: string; nhan: boolean; ten: boolean; an: string[]; view: { lat: number; lng: number; z: number; to: string } | null
  bang: boolean; chuaCN: boolean; lop: { chinh: boolean; phu: boolean }; nhanPhu: boolean; chiKhac: boolean; swipe: boolean
  swipeX: number; full: boolean; cot: boolean; timSau?: string
}
const KHOA_LUU = 'gtdd_ban_do'

export function caiMacDinh(): Cai {
  return { nen: NEN[0]!.ten, mau: 'to', nhan: true, ten: false, an: [], view: null, bang: false, chuaCN: false, lop: { chinh: true, phu: true },
    nhanPhu: true, chiKhac: false, swipe: false, swipeX: 50, full: false, cot: true }
}

/** Lựa chọn đã lưu (hỏng / không có localStorage → mặc định); bang chỉ nhận đúng true (V:183). */
export function docCai(): Cai {
  const c = caiMacDinh()
  try {
    const luu = JSON.parse(localStorage.getItem(KHOA_LUU) || 'null')
    if (luu && typeof luu === 'object') {
      Object.assign(c, luu)
      c.lop = Object.assign({ chinh: true, phu: true }, luu.lop || {})
      if (!Array.isArray(c.an)) c.an = []
    }
  } catch { /* bỏ qua */ }
  c.bang = c.bang === true
  return c
}

export function esc(s: unknown): string {
  return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, ch => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' } as Record<string, string>)[ch]!)
}

/** "145_74" | "145-74" | "145 74" | "tờ 145 thửa 74" → [tờ, thửa]; chỉ một số → [null, số] (V:302–306). */
export function tachToThua(s: string): [string | null, string] {
  const so = (s || '').match(/\d+/g) || []
  return so.length >= 2 ? [so[0]!, so[1]!] : [null, so[0] || '']
}

/** Space là phím bật ô đánh dấu / chọn radio / bấm nút / mở khối gập / chọn tab: tiêu điểm ở đó thì Space thuộc phần tử (T9-105). */
export function spaceCuaPhanTu(el: any): boolean {
  const tag = (el && el.tagName || '').toLowerCase()
  if (tag === 'button' || tag === 'summary') return true
  if (tag === 'input' && /^(checkbox|radio|button|submit|reset|file|color)$/i.test(el.type)) return true
  const vai = el && el.getAttribute ? el.getAttribute('role') : null
  return /^(button|checkbox|radio|switch|tab|menuitem|option)$/.test(vai || '')
}

/** Đang gõ: ô nhập chữ, vùng soạn thảo, ô chọn đang mở danh sách (luật trang cha cũ, V:575–581 — 06 B.34). */
export function dangGo(el: any): boolean {
  const tag = (el && el.tagName || '').toLowerCase()
  if (tag === 'textarea' || tag === 'select' || (el && el.isContentEditable)) return true
  if (tag !== 'input') return false
  if (el.getAttribute('role') === 'combobox') return el.getAttribute('aria-expanded') === 'true'
  return !/^(checkbox|radio|button|submit|reset|range|color|file)$/i.test(el.type)
}

export function moTa(p: ThuocTinh, tenBo: string, bo: DuLieuTo['bo']): string {
  return '<b>Thửa ' + esc(p.so_thua || '?') + '</b> · tờ ' + esc(p.to) + (tenBo ? ' · <span style="color:' + esc(bo.phu ? bo.phu.mau : '#999') + '">' + esc(tenBo) + '</span>' : '')
    + '<br>' + esc(p.chu || '(chưa có chủ)') + '<br>' + esc(p.loai_dat || '') + ' ' + esc(p.dien_tich || p.dien_tich_tinh || '') + ' m²'
    + (tenBo ? (p.doi_ung ? (p.khac ? '<br>Khác ' + esc(bo.chinh.ten) + ': ' + esc(p.khac) : '<br>Giống ' + esc(bo.chinh.ten)) : '<br>Không có ở ' + esc(bo.chinh.ten))
      : ' · ' + esc(p.trang_thai) + (p.tdp ? ' · TDP ' + esc(p.tdp) : '') + (p.da_cap_nhat ? ' · đã cập nhật ' + esc(p.cap_nhat_luc) : '')
        + (bo.phu ? (p.doi_ung ? (p.khac ? '<br>Khác ' + esc(bo.phu.ten) + ': ' + esc(p.khac) : '') : '<br>Không có ở ' + esc(bo.phu.ten)) : ''))
}

function khac(p: ThuocTinh) { return p.doi_ung === null || p.doi_ung === undefined || !!p.khac }   // không có ở bộ kia, hoặc có mà khác

export interface BanDo {
  datDuLieu: (d: DuLieuTo) => void
  /** Lớp tất cả tờ: thêm tờ mới, bỏ tờ không còn trong danh sách ([] = tắt). Tờ đang mở (datDuLieu) không vẽ lại ở lớp này. */
  datTatCa: (ds: ToTatCa[]) => void
  /** Phóng vừa mọi tờ của lớp tất cả tờ — trừ khi người dùng đã kéo / phóng / bấm từ lúc lớp bắt đầu nạp. */
  xemTatCa: () => void
  /** Dòng giữa khung trong lúc chờ máy chủ trả tờ ("Đang đọc tờ 1…"); '' = ẩn. */
  datDangNap: (cau: string) => void
  /** Tô đỏ + phóng tới thửa so_thua của tờ `to` (Cần quy chủ): ngay nếu đang ở tờ đó, không thì khi tờ đó được nạp. */
  timKhiMo: (to: string, thua: string) => void
  vaThua: (ma: string, p: ThuocTinh) => void
  datCot: (hien: boolean) => void
  thoatFull: () => void
  cai: () => Cai
  huy: () => void
}

export function taoBanDo(el: HTMLElement, goi: GoiLai): BanDo {
  const map = L.map(el, { center: [21.27, 106.1], zoom: 17, maxZoom: 22, attributionControl: false, zoomControl: true })
  let D: DuLieuTo | null = null
  let BOI: DuLieuTo['bo'] = { chinh: { ma: '', ten: '', mau: '#333' }, phu: null }
  let MAU: Record<string, string> = {}
  let CAI = docCai()
  let timCho: { to: string; thua: string } | null = null
  function ghi() { try { localStorage.setItem(KHOA_LUU, JSON.stringify(CAI)) } catch { /* bỏ qua */ } }

  // ---- nền
  let lopNen: L.TileLayer | null = null
  function veTinh() { const n = NEN.find(x => x.ten === CAI.nen); return !!(n && n.ve_tinh) }
  function datNen() {
    if (lopNen) { map.removeLayer(lopNen); lopNen = null }
    const n = NEN.find(x => x.ten === CAI.nen) || NEN[0]!
    if (n.url) lopNen = L.tileLayer(n.url, { maxZoom: 22, maxNativeZoom: n.native }).addTo(map)
    veLai()
  }

  // ---- pane + renderer riêng cho từng bộ (để bật/tắt và gạt so sánh cắt được); lớp tất cả tờ nằm dưới cùng
  map.createPane('pTatCa').style.zIndex = '402'
  map.createPane('pPhu').style.zIndex = '405'
  map.createPane('pChinh').style.zIndex = '410'
  const rPhu = L.svg({ pane: 'pPhu' }), rChinh = L.svg({ pane: 'pChinh' })
  let chon: any = null, diemBam: L.LatLng | null = null, noiBat: any = null
  const nhanLop = L.layerGroup().addTo(map), nhanLopPhu = L.layerGroup().addTo(map)
  function kieu(f: any): L.PathOptions {
    const vt = veTinh(), p = f.properties, m = p.mau, d = p.da_cap_nhat ? '6 4' : undefined   // nét đứt = đã cập nhật từ bản đồ
    if (p.trang_thai === 'TDP khác') return { color: vt ? '#e0e0e0' : '#b0bec5', weight: 1, fillColor: m, fillOpacity: CAI.mau === 'to' ? 0.12 : 0.04, dashArray: undefined }
    if (CAI.mau === 'to') return { color: vt ? '#ffffff' : '#333333', weight: 1.5, fillColor: m, fillOpacity: 0.35, dashArray: d }
    if (CAI.mau === 'vien') return { color: m, weight: 2.5, fillColor: m, fillOpacity: 0.08, dashArray: d }
    return { color: vt ? '#ffffff' : '#333333', weight: 1.5, fillColor: '#ffffff', fillOpacity: 0.05, dashArray: d }
  }
  function kieuPhu(): L.PathOptions {
    const c = BOI.phu ? BOI.phu.mau : '#e53935'
    return { color: c, weight: 2.2, dashArray: '9 5', fillColor: c, fillOpacity: CAI.swipe ? 0.18 : 0, fill: true }
  }
  let lopPhu: L.GeoJSON = L.geoJSON(undefined, { pane: 'pPhu', renderer: rPhu } as any).addTo(map)
  let lop: L.GeoJSON = L.geoJSON(undefined, { pane: 'pChinh', renderer: rChinh } as any).addTo(map)
  function dungLop() {
    map.removeLayer(lopPhu)
    map.removeLayer(lop)
    chon = null
    noiBat = null
    lopPhu = L.geoJSON(D!.phu as any, {
      pane: 'pPhu', renderer: rPhu, style: kieuPhu,
      onEachFeature: (f: any, l: any) => {
        l.bindTooltip(moTa(f.properties, BOI.phu ? BOI.phu.ten : '', BOI), { sticky: true })
        l.on('mouseover', () => l.setStyle({ weight: 4 }))
        l.on('mouseout', () => l.setStyle(kieuPhu()))
        l.on('click', () => { chon = l; hienCotKhiBam(); goi.chonThua(f.properties, 'phu') })
      },
    } as any).addTo(map)
    lop = L.geoJSON(D!.chinh as any, {
      pane: 'pChinh', renderer: rChinh, style: kieuChinh,
      onEachFeature: (f: any, l: any) => {
        l.bindTooltip(moTa(f.properties, '', BOI), { sticky: true })
        l.on('mouseover', () => { if (l !== noiBat) l.setStyle({ weight: 4, color: '#ffeb3b' }) })
        l.on('mouseout', () => { if (l !== noiBat) l.setStyle(kieuChinh(l.feature)) })
        l.on('click', () => { chon = l; hienCotKhiBam(); goi.chonThua(f.properties, 'chinh') })
      },
    } as any).addTo(map)
  }
  function hienCotKhiBam() { if (CAI.full && !CAI.cot) { CAI.cot = true; ghi(); datFull(true) } }
  function hienThi(l: any) {
    const p = l.feature.properties
    return CAI.lop.chinh && CAI.an.indexOf(p.trang_thai) < 0 && !(CAI.chuaCN && p.da_cap_nhat) && !(CAI.chiKhac && BOI.phu && !khac(p))
  }
  function hienThiPhu(l: any) { return !!BOI.phu && CAI.lop.phu && !(CAI.chiKhac && !khac(l.feature.properties)) }
  function nhan(p: ThuocTinh, mau: string, bong: string, lech: number, dong: string[]) {
    return L.marker([p.tam_lat, p.tam_lon], { interactive: false, keyboard: false, icon: L.divIcon({
      className: 'nhan-thua', iconSize: [120, 28], iconAnchor: [60, 7 * dong.length - lech],
      html: '<div style="color:' + esc(mau) + ';text-shadow:0 0 3px ' + esc(bong) + '">' + dong.join('<br>') + '</div>',   // dong đã esc
    }) })
  }
  /** Dòng nhãn trên thửa bộ chính (đã esc): số thửa, tên chủ — theo hai ô của bảng cài đặt. */
  function dongNhan(p: ThuocTinh): string[] {
    const dong: string[] = []
    if (CAI.nhan && p.so_thua !== '' && p.so_thua !== null) dong.push(esc(p.so_thua))
    if (CAI.ten && p.chu && p.trang_thai !== 'TDP khác') dong.push('<span style="font-weight:normal;font-size:10px">' + esc(p.chu) + '</span>')
    return dong
  }
  function veLai() {
    apTatCa()
    if (!D) return
    const vt = veTinh(), dem: Record<string, number> = {}
    let demKhac = 0
    // tất cả tờ đang bật: nhãn tờ đang mở cũng chỉ hiện khi đủ chỗ (nhìn cả xã thì vài trăm nhãn dồn thành một đốm; lớp kia ghi "Tờ N")
    const coNhan = !cacTo.size || duChoSoThua(D.khung ? L.latLngBounds(D.khung) : null, lop.getLayers().length)
    nhanLop.clearLayers(); nhanLopPhu.clearLayers()
    lop.eachLayer((l: any) => {
      const p = l.feature.properties
      dem[p.trang_thai] = (dem[p.trang_thai] || 0) + 1
      if (BOI.phu && khac(p)) demKhac++
      if (hienThi(l)) {
        if (!map.hasLayer(l)) l.addTo(map)
        l.setStyle(l === noiBat ? { color: '#ff1744', weight: 4, fillColor: '#ff1744', fillOpacity: 0.3 } : kieuChinh(l.feature))
        const dong = coNhan ? dongNhan(p) : []
        if (dong.length) nhan(p, vt ? '#fff' : '#000', vt ? '#000' : '#fff', 0, dong).addTo(nhanLop)
      } else if (map.hasLayer(l)) map.removeLayer(l)
    })
    lopPhu.eachLayer((l: any) => {
      const p = l.feature.properties
      if (!p.doi_ung) demKhac++
      if (hienThiPhu(l)) {
        if (!map.hasLayer(l)) l.addTo(map)
        l.setStyle(kieuPhu())
        if (coNhan && CAI.nhanPhu && p.so_thua !== '' && p.so_thua !== null) nhan(p, BOI.phu!.mau, vt ? '#000' : '#fff', -12, [esc(p.so_thua)]).addTo(nhanLopPhu)
      } else if (map.hasLayer(l)) map.removeLayer(l)
    })
    const cg = el.querySelector<HTMLElement>('.bdk-chugiai')
    if (cg) {
      cg.innerHTML = ''
      Object.keys(MAU).forEach(tt => {
        const s = document.createElement('span')
        s.className = 'chip' + (CAI.an.indexOf(tt) >= 0 ? ' an' : ''); s.style.background = MAU[tt]!
        s.textContent = tt + ': ' + (dem[tt] || 0); s.title = 'Bấm để ẩn / hiện'
        s.onclick = () => { const i = CAI.an.indexOf(tt); if (i >= 0) CAI.an.splice(i, 1); else CAI.an.push(tt); ghi(); veLai() }
        cg.appendChild(s)
      })
    }
    const dk = el.querySelector('.lop-demkhac'); if (dk) dk.textContent = String(demKhac)
    capNhatSwipe()
  }
  function veTo() { if (D?.khung) map.fitBounds(D.khung, { padding: [20, 20] }) }
  function timThua(soVao: string) {
    const tb = el.querySelector<HTMLElement>('.bdk-tb')!
    let so = (soVao || '').trim()
    if (noiBat) { const cu = noiBat; noiBat = null; if (map.hasLayer(cu)) cu.setStyle(kieuChinh(cu.feature)) }
    if (!so) { tb.textContent = ''; return }
    const tt = tachToThua(so), to = tt[0]; so = tt[1]
    if (to && D && String(to) !== String(D.to)) {                      // tờ khác → đổi tờ, tìm tiếp khi tờ mới mở (CAI.timSau)
      if (!D.ds_to.some(t => String(t) === String(to))) { tb.textContent = 'Không có tờ ' + to; return }
      CAI.timSau = so; ghi(); tb.textContent = 'Đang mở tờ ' + to + '…'; goi.doiTo(String(to)); return
    }
    if (!so) { tb.textContent = ''; return }
    let tim: any = null
    lop.eachLayer((l: any) => { if (!tim && hienThi(l) && String(l.feature.properties.so_thua) === so) tim = l })
    if (!tim) {
      let timP: any = null
      lopPhu.eachLayer((l: any) => { if (!timP && hienThiPhu(l) && String(l.feature.properties.so_thua) === so) timP = l })
      if (timP) { map.fitBounds(timP.getBounds(), { padding: [40, 40], maxZoom: 20 }); tb.textContent = 'Thửa ' + so + ' chỉ có ở ' + BOI.phu!.ten; return }
      tb.textContent = 'Không thấy thửa ' + so + ' trên tờ này'; return
    }
    noiBat = tim; tim.setStyle({ color: '#ff1744', weight: 4, fillColor: '#ff1744', fillOpacity: 0.3 }); tim.bringToFront()
    map.fitBounds(tim.getBounds(), { padding: [40, 40], maxZoom: 20 })
    const p = tim.feature.properties; tb.textContent = 'Thửa ' + so + ': ' + (p.chu || '(chưa có chủ)') + ' · ' + p.trang_thai
  }

  // ---- lớp TẤT CẢ TỜ (công tắc "Hiện tất cả tờ" ở cột phải): mọi tờ của cách xem đang chọn, nằm dưới tờ đang mở (bản của tờ đang mở ở
  // lớp này ẩn đi). Vẽ canvas — cả xã hàng chục nghìn thửa, SVG mỗi thửa một phần tử thì ì; nghe sự kiện theo tờ (không theo thửa) và một
  // chú thích nổi dùng chung. Tô màu, ẩn trạng thái, "chỉ thửa chưa cập nhật" như lớp chính; nhìn xa thì viền mảnh rồi viền mang màu
  // trạng thái (vẫn thấy vùng màu cả xã). Nhãn chỉ dựng cho phần đang nhìn: tờ đủ chỗ thì số thửa / tên chủ, không thì "Tờ N" giữa tờ.
  // Bấm thửa → trang mở tờ đó (giữ khung nhìn) và chọn thửa.
  interface ToVe { d: ToTatCa; lop: L.GeoJSON; khung: L.LatLngBounds; tam: L.LatLng | null }
  const rTatCa = L.canvas({ pane: 'pTatCa' })
  // Leaflet 1.9: lần vẽ lại đồng bộ (đổi mức phóng) xóa mã của yêu cầu vẽ lại đang chờ khung hình mà không hủy nó; bản đồ hủy ngay sau
  // đó (rời trang) thì yêu cầu ấy chạy trên canvas đã gỡ và ném lỗi — bỏ qua khi canvas không còn
  const veLaiCanvas = (L.Canvas.prototype as any)._redraw
  ;(rTatCa as any)._redraw = function (this: any) { if (this._ctx) veLaiCanvas.call(this) }
  const cacTo = new Map<string, ToVe>()                  // khóa: địa bàn|cách xem:tờ
  const nhanTatCa = L.layerGroup().addTo(map)
  const chuThichTc = L.tooltip({ direction: 'auto' })
  let toMo = ''                                           // khóa tờ đang mở (D)
  let khoaKieuTc = '', khoaLocTc = ''
  let roTc: any = null                                    // thửa đang rê chuột (tô vàng)
  let daTuongTac = false                                  // kéo / phóng / bấm từ lúc lớp bắt đầu nạp → xemTatCa không đổi khung nhìn
  let henNhanTc = 0
  const khoaTc = (d: { dia_ban: string; to: string; cach?: string }) => d.dia_ban + '|' + khoaTo(d)
  map.on('movestart click', () => { daTuongTac = true })
  map.on('zoomend', () => { if (cacTo.size) veLai() })   // viền theo mức phóng, nhãn tờ đang mở theo chỗ trống
  const bacVien = () => { const z = map.getZoom(); return z >= Z_VIEN_DU ? 2 : z >= Z_VIEN_MANH ? 1 : 0 }
  /** Kiểu của lớp chính (kieu) theo mức phóng — luôn ghi đủ opacity / dashArray vì setStyle gộp vào kiểu cũ. */
  function kieuTc(f: any): L.PathOptions {
    const k = kieu(f), b = bacVien()
    return b === 2 ? { ...k, opacity: 1 } : b === 1 ? { ...k, opacity: 1, weight: 0.6 }
      : { ...k, color: k.fillColor, opacity: 0.85, weight: 1, dashArray: undefined }
  }
  /** Kiểu thửa của tờ đang mở: tất cả tờ đang bật thì viền theo mức phóng như lớp kia (nhìn cả xã tờ đang mở không thành ô trắng). */
  function kieuChinh(f: any): L.PathOptions { return cacTo.size ? kieuTc(f) : { ...kieu(f), opacity: 1 } }
  function boRo() {
    if (roTc) { roTc.setStyle(kieuTc(roTc.feature)); roTc = null }
    map.closeTooltip(chuThichTc)
  }
  function pxKhung(k: L.LatLngBounds): [number, number] {
    const a = map.latLngToContainerPoint(k.getNorthWest()), b = map.latLngToContainerPoint(k.getSouthEast())
    return [Math.abs(b.x - a.x), Math.abs(b.y - a.y)]
  }
  /** Khung tờ trên màn hình chia đều cho n thửa còn ≥ O_SO_THUA px² mỗi thửa (số thửa không chồng nhau). */
  function duChoSoThua(k: L.LatLngBounds | null, n: number) {
    if (!k || !n) return true
    const [w, h] = pxKhung(k)
    return w * h >= n * O_SO_THUA
  }
  function dungToTc(d: ToTatCa): ToVe {
    const boi: DuLieuTo['bo'] = { chinh: d.bo.chinh, phu: null }
    const g = L.geoJSON(d.chinh as any, { pane: 'pTatCa', renderer: rTatCa, style: kieuTc } as any)
    g.on('mouseover', (e: any) => {
      boRo()
      roTc = e.propagatedFrom
      roTc.setStyle({ weight: 4, color: '#ffeb3b', opacity: 1 })
      map.openTooltip(chuThichTc.setContent(moTa(roTc.feature.properties, '', boi)).setLatLng(e.latlng))
    })
    g.on('mousemove', (e: any) => { chuThichTc.setLatLng(e.latlng) })
    g.on('mouseout', boRo)
    g.on('click', (e: any) => { diemBam = e.latlng; goi.chonThua(e.propagatedFrom.feature.properties, 'tat_ca') })
    let n = 0, la = 0, lo = 0
    for (const f of d.chinh.features) {
      const p = f.properties
      if (typeof p.tam_lat === 'number' && typeof p.tam_lon === 'number') { n++; la += p.tam_lat; lo += p.tam_lon }
    }
    const khung = d.khung ? L.latLngBounds(d.khung) : g.getBounds()
    return { d, lop: g, khung, tam: n ? L.latLng(la / n, lo / n) : khung.isValid() ? khung.getCenter() : null }
  }
  function hienTc(p: ThuocTinh) { return CAI.an.indexOf(p.trang_thai) < 0 && !(CAI.chuaCN && p.da_cap_nhat) }
  function locTc(g: L.GeoJSON) {
    g.eachLayer((l: any) => {
      if (hienTc(l.feature.properties)) { if (!map.hasLayer(l)) l.addTo(map) } else if (map.hasLayer(l)) map.removeLayer(l)
    })
  }
  /** Đồng bộ lớp tất cả tờ với lựa chọn: ẩn bản của tờ đang mở, tô lại khi đổi cách tô / nền, lọc lại khi đổi trạng thái ẩn / chỉ chưa
   *  cập nhật — chỉ làm khi khóa đổi (veLai gọi sau mỗi lần bấm, lặp hàng chục nghìn thửa mỗi lần thì ì). */
  function apTatCa() {
    const kieuMoi = CAI.mau + '|' + veTinh() + '|' + bacVien(), locMoi = CAI.an.join('\u0001') + '|' + CAI.chuaCN
    for (const [k, v] of cacTo) {
      if (kieuMoi !== khoaKieuTc) v.lop.setStyle(kieuTc as any)
      if (k === toMo) {
        if (map.hasLayer(v.lop)) { if (roTc && v.lop.hasLayer(roTc)) boRo(); map.removeLayer(v.lop) }
        continue
      }
      const moi = !map.hasLayer(v.lop)
      if (moi) v.lop.addTo(map)                            // thêm cả nhóm thì mọi thửa lên lại: lọc lại
      if (moi || locMoi !== khoaLocTc) locTc(v.lop)
    }
    khoaKieuTc = kieuMoi
    khoaLocTc = locMoi
    henVeNhanTc()
  }
  function henVeNhanTc() { window.clearTimeout(henNhanTc); henNhanTc = window.setTimeout(veNhanTc, 100) }
  map.on('moveend', henVeNhanTc)
  function nhanTo(v: ToVe) {
    return L.marker(v.tam!, { interactive: false, keyboard: false, icon: L.divIcon({
      className: 'nhan-to', iconSize: [72, 20], iconAnchor: [36, 10], html: '<span>Tờ ' + esc(v.d.to) + '</span>' }) })
  }
  function veNhanTc() {
    nhanTatCa.clearLayers()
    if (!cacTo.size) return
    const b = map.getBounds(), vt = veTinh(), ds: ThuocTinh[] = []
    let quaNhieu = false
    for (const [k, v] of cacTo) {
      if (!v.khung.intersects(b)) continue
      if (duChoSoThua(v.khung, v.d.chinh.features.length)) {
        if (k === toMo || quaNhieu) continue                 // tờ đang mở có nhãn riêng (veLai)
        v.lop.eachLayer((l: any) => { const p = l.feature.properties; if (map.hasLayer(l) && b.contains([p.tam_lat, p.tam_lon])) ds.push(p) })
        quaNhieu = ds.length > TOI_DA_NHAN_TAT_CA
      } else {
        const [w, h] = pxKhung(v.khung)
        if (v.tam && b.contains(v.tam) && w >= O_SO_TO[0] && h >= O_SO_TO[1]) nhanTo(v).addTo(nhanTatCa)
      }
    }
    if (quaNhieu) return
    for (const p of ds) {
      const dong = dongNhan(p)
      if (dong.length) nhan(p, vt ? '#fff' : '#000', vt ? '#000' : '#fff', 0, dong).addTo(nhanTatCa)
    }
  }

  // ---- gạt so sánh: trái = bộ phụ, phải = bộ chính; cắt SVG của từng renderer theo px, nhãn ẩn theo bên
  let swipeDiv: HTMLElement | null = null
  function capNhatSwipe() {
    const sc = (rChinh as any)._container as HTMLElement | undefined, sp = (rPhu as any)._container as HTMLElement | undefined
    if (!CAI.swipe || !BOI.phu) {
      if (sc) sc.style.clipPath = ''
      if (sp) sp.style.clipPath = ''
      if (swipeDiv) swipeDiv.style.display = 'none'
      return
    }
    const mc = map.getContainer().getBoundingClientRect(), xg = mc.width * CAI.swipeX / 100
    if (swipeDiv) { swipeDiv.style.display = 'block'; swipeDiv.style.left = xg + 'px' }
    ;([[sc, true], [sp, false]] as [HTMLElement | undefined, boolean][]).forEach(([svg, laChinh]) => {
      if (!svg) return
      const r = svg.getBoundingClientRect(), x = mc.left + xg - r.left
      svg.style.clipPath = laChinh ? 'inset(0 0 0 ' + Math.max(0, x) + 'px)' : 'inset(0 ' + Math.max(0, r.width - x) + 'px 0 0)'
    })
    ;([[nhanLop, true], [nhanLopPhu, false]] as [L.LayerGroup, boolean][]).forEach(([g, laChinh]) => {
      g.eachLayer((m: any) => {
        const e = m.getElement(); if (!e) return
        const px = map.latLngToContainerPoint(m.getLatLng()).x
        e.style.display = (laChinh ? px >= xg : px < xg) ? '' : 'none'
      })
    })
  }
  let keo = false
  function datSwipe(ev: any) {
    const c = map.getContainer(), mc = c.getBoundingClientRect(), x = (ev.touches ? ev.touches[0].clientX : ev.clientX) - mc.left
    CAI.swipeX = Math.min(98, Math.max(2, x / mc.width * 100)); capNhatSwipe()
  }
  const diChuot = (ev: any) => { if (keo) datSwipe(ev) }
  const thaChuot = () => { if (keo) { keo = false; map.dragging.enable(); ghi() } }
  function taoSwipe() {
    const c = map.getContainer()
    if (swipeDiv) swipeDiv.remove()
    swipeDiv = document.createElement('div'); swipeDiv.className = 'swipe'; swipeDiv.style.display = 'none'
    swipeDiv.innerHTML = '<div class="thanh-keo"></div><div class="num">⇔</div>'
      + '<div class="nhan trai" style="background:' + esc(BOI.phu ? BOI.phu.mau : '#999') + '">' + esc(BOI.phu ? BOI.phu.ten : '') + '</div>'
      + '<div class="nhan phai" style="background:#333">' + esc(BOI.chinh.ten) + '</div>'
    c.appendChild(swipeDiv)
    ;['.thanh-keo', '.num'].forEach(q => {
      const e = swipeDiv!.querySelector<HTMLElement>(q)!
      L.DomEvent.disableClickPropagation(e)
      e.addEventListener('mousedown', ev => { keo = true; map.dragging.disable(); ev.preventDefault() })
      e.addEventListener('touchstart', () => { keo = true; map.dragging.disable() }, { passive: true })
    })
  }
  document.addEventListener('mousemove', diChuot)
  document.addEventListener('touchmove', diChuot, { passive: true })
  document.addEventListener('mouseup', thaChuot)
  document.addEventListener('touchend', thaChuot)
  map.on('move zoom zoomend moveend viewreset resize', capNhatSwipe)

  // ---- góc trên-phải: thanh tìm thửa gọn (kính mờ riêng) + nút cài đặt bật/tắt bảng nâng cao (mặc định ẩn)
  let bangDiv: HTMLElement | null = null
  function veBang() {
    bangDiv!.querySelector('.bang')!.classList.toggle('mo', !!CAI.bang)
    bangDiv!.querySelector('.nut-caidat')!.classList.toggle('bat', !!CAI.bang)
  }
  const Bang = L.Control.extend({
    options: { position: 'topright' },
    onAdd() {
      const d = L.DomUtil.create('div', 'bdk')
      d.innerHTML = '<div class="thanh">'
        + '<div class="tim kinh"><input type="text" class="bdk-tim" placeholder="Số thửa hoặc tờ_thửa (145_74)">' + SVG.kinhLup + '</div>'
        + '<button class="nut-tron kinh nut-caidat" title="Cài đặt bản đồ (S)">' + SVG.caiDat + '</button></div>'
        + '<div class="tb bdk-tb"></div>'
        + '<div class="bang kinh">'
        + '<label style="margin-top:0" class="bdk-nhan-mau"></label><select class="bdk-mau"><option value="to">Tô trong thửa</option><option value="vien">Viền thửa</option><option value="tat">Tắt</option></select>'
        + '<div class="bdk-chugiai" style="margin-top:4px"></div>'
        + '<label class="hang" style="margin-top:8px"><input type="checkbox" class="bdk-nhan"> Hiện số thửa</label>'
        + '<label class="hang" style="margin-top:4px"><input type="checkbox" class="bdk-ten"> Hiện tên chủ</label>'
        + '<label class="hang" style="margin-top:4px"><input type="checkbox" class="bdk-chuacn"> Chỉ thửa chưa cập nhật</label>'
        + '<div style="margin-top:6px;color:#555">Viền nét đứt: thửa đã cập nhật từ bản đồ.</div>'
        + '</div>'
      L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d)
      ;(d.querySelector('.nut-caidat') as HTMLElement).onclick = () => { CAI.bang = !CAI.bang; ghi(); veBang() }
      bangDiv = d
      return d
    },
  })
  map.addControl(new Bang())
  veBang()

  // ---- bảng LỚP: mắt bật/tắt từng bộ, nhãn bộ phụ, chỉ thửa khác nhau, gạt so sánh (dựng lại mỗi lần đổi tờ: số thửa, bộ phụ)
  let hopLop: HTMLElement | null = null
  let nutLop: HTMLElement | null = null
  function veLop() {
    if (!hopLop) return
    hopLop.querySelectorAll<HTMLElement>('.lop-dong[data-bo]').forEach(d => {
      const bat = !!(CAI.lop as any)[d.dataset.bo!]
      d.classList.toggle('tat', !bat)
      d.querySelector('.mat')!.innerHTML = bat ? SVG.mat : SVG.matTat
    })
    const a = hopLop.querySelector<HTMLInputElement>('.lop-nhanphu'); if (a) a.checked = !!CAI.nhanPhu
    const b = hopLop.querySelector<HTMLInputElement>('.lop-chikhac'); if (b) b.checked = !!CAI.chiKhac
    const c = hopLop.querySelector<HTMLInputElement>('.lop-swipe'); if (c) c.checked = !!CAI.swipe
    if (nutLop) nutLop.classList.toggle('bat', !!(BOI.phu && (CAI.swipe || CAI.chiKhac || !CAI.lop.phu || !CAI.lop.chinh)))
  }
  const LopBo = L.Control.extend({
    options: { position: 'topleft' },
    onAdd() {
      const d = L.DomUtil.create('div', 'lop')
      const dong = (ma: string, ten: string, mau: string, n: number, ghiChu: string) =>
        '<div class="lop-dong" data-bo="' + ma + '"><button class="mat" title="Ẩn / hiện"></button>'
        + '<span class="o-mau" style="background:' + esc(mau) + '"></span><span class="ten">' + esc(ten) + '</span><span class="dem">' + n + ' thửa' + ghiChu + '</span></div>'
      d.innerHTML = '<div class="leaflet-bar"><a href="#" class="lop-nut" title="Lớp bản đồ (L)">' + SVG.lopBo + '</a></div>'
        + '<div class="lop-hop">'
        + '<div style="font-weight:600;margin-bottom:2px">Bộ bản đồ</div>'
        + dong('chinh', BOI.chinh.ten, '#333', D ? D.chinh.features.length : 0, ' · bộ chính')
        + (BOI.phu ? dong('phu', BOI.phu.ten, BOI.phu.mau, D ? D.phu.features.length : 0, ' · chỉ viền')
          + '<label class="hang"><input type="checkbox" class="lop-nhanphu"> Số thửa của ' + esc(BOI.phu.ten) + '</label><hr>'
          + '<label class="hang"><input type="checkbox" class="lop-chikhac"> Chỉ thửa khác nhau (<span class="lop-demkhac">0</span>)</label>'
          + '<label class="hang"><input type="checkbox" class="lop-swipe"> Gạt so sánh: trái ' + esc(BOI.phu.ten) + ', phải ' + esc(BOI.chinh.ten) + ' (W)</label>'
          : '<div style="color:#555;margin-top:4px">Chưa có bộ bản đồ thứ hai của tờ này để so sánh.<br>Quản trị viên thêm bộ ở trang Quản trị, mục Bộ bản đồ.</div>')
        + '</div>'
      L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d)
      hopLop = d.querySelector('.lop-hop')
      nutLop = d.querySelector('.lop-nut')
      L.DomEvent.on(nutLop!, 'click', ev => { L.DomEvent.stop(ev); hopLop!.classList.toggle('mo') })
      d.querySelectorAll<HTMLElement>('.lop-dong[data-bo] .mat').forEach(b => {
        b.onclick = () => { const ma = (b.parentNode as HTMLElement).dataset.bo as 'chinh' | 'phu'; CAI.lop[ma] = !CAI.lop[ma]; ghi(); veLop(); veLai() }
      })
      const a = d.querySelector<HTMLInputElement>('.lop-nhanphu'); if (a) a.onchange = () => { CAI.nhanPhu = a.checked; ghi(); veLai() }
      const k = d.querySelector<HTMLInputElement>('.lop-chikhac'); if (k) k.onchange = () => { CAI.chiKhac = k.checked; ghi(); veLop(); veLai() }
      const w = d.querySelector<HTMLInputElement>('.lop-swipe'); if (w) w.onchange = () => { CAI.swipe = w.checked; ghi(); veLop(); veLai() }
      return d
    },
  })

  // ---- chọn loại bản đồ kiểu Google Maps: nút biểu tượng lớp ở góc trên-trái, bấm hiện các nền kèm ảnh mẫu (tile mức 15 tại tâm tờ)
  function tileMau(n: (typeof NEN)[number]) {
    if (!n.url || !D) return ''
    const z = 15, lat = D.tam[0] * Math.PI / 180, nTile = Math.pow(2, z)
    const x = Math.floor((D.tam[1] + 180) / 360 * nTile)
    const y = Math.floor((1 - Math.log(Math.tan(lat) + 1 / Math.cos(lat)) / Math.PI) / 2 * nTile)
    return n.url.replace('{z}', String(z)).replace('{x}', String(x)).replace('{y}', String(y))
  }
  let hopNen: HTMLElement | null = null
  const LoaiBanDo = L.Control.extend({
    options: { position: 'topleft' },
    onAdd() {
      const d = L.DomUtil.create('div', 'lbd')
      d.innerHTML = '<div class="leaflet-bar"><a href="#" class="lbd-nut" title="Loại bản đồ (B)">' + SVG.lop + '</a></div>'
        + '<div class="lbd-hop">' + NEN.map(n => {
          const anh = tileMau(n)
          return '<div class="lbd-muc" data-ten="' + esc(n.ten) + '"><div class="lbd-anh"' + (anh ? ' style="background-image:url(' + esc(anh) + ')"' : '')
            + '></div><div>' + esc(n.ten) + '</div></div>'
        }).join('') + '</div>'
      L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d)
      const hop = d.querySelector<HTMLElement>('.lbd-hop')!
      hopNen = hop
      L.DomEvent.on(d.querySelector('.lbd-nut')!, 'click', ev => { L.DomEvent.stop(ev); hop.classList.toggle('mo') })
      d.querySelectorAll<HTMLElement>('.lbd-muc').forEach(m => {
        m.onclick = () => { CAI.nen = m.dataset.ten!; ghi(); datNen(); hop.classList.remove('mo'); danhDauNen() }
      })
      return d
    },
  })
  function danhDauNen() {
    el.querySelectorAll<HTMLElement>('.lbd-muc').forEach(m => m.classList.toggle('chon', m.dataset.ten === CAI.nen))
  }

  // ---- nút "?" góc dưới-phải mở bảng hướng dẫn
  let hopHd: HTMLElement | null = null
  const HuongDan = L.Control.extend({
    options: { position: 'bottomright' },
    onAdd() {
      const d = L.DomUtil.create('div', 'hd')
      // hai cột: nút bên trái, phím tắt bên phải (một cột thì cao quá khung bản đồ, mất phần đầu)
      d.innerHTML = '<div class="hd-hop kinh"><div><h4>Nút trên bản đồ</h4><table>'
        + NUT.map(n => '<tr><td style="width:26px">' + n[0] + '</td><td>' + n[1] + '</td></tr>').join('')
        + '</table><div style="margin-top:6px;color:#555">' + CAU_HUONG_DAN + '</div></div>'
        + '<div><h4>Phím tắt</h4><table>'
        + PHIM.map(p => '<tr><td style="white-space:nowrap"><kbd>' + p[0] + '</kbd></td><td>' + p[1] + '</td></tr>').join('')
        + '</table></div></div>'
        + '<button class="hd-nut kinh" title="Hướng dẫn (?)">?</button>'
      L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d)
      hopHd = d.querySelector('.hd-hop')
      ;(d.querySelector('.hd-nut') as HTMLElement).onclick = () => hopHd!.classList.toggle('mo')
      return d
    },
  })
  function dongHop() {
    if (hopHd) hopHd.classList.remove('mo')
    if (hopNen) hopNen.classList.remove('mo')
    if (hopLop) hopLop.classList.remove('mo')
  }
  map.on('click', (e: L.LeafletMouseEvent) => { dongHop(); diemBam = e.latlng })

  // ---- thanh 4 nút dưới nút zoom
  const nutBar: Record<string, HTMLElement> = {}
  function veThuaVuaBam() {
    let muc: L.LatLngBounds | null = null
    if (chon && map.hasLayer(chon)) muc = chon.getBounds()
    else if (diemBam) {
      let tot: any = null, dMin = Infinity
      lop.eachLayer((l: any) => {
        if (!map.hasLayer(l)) return
        const dd = diemBam!.distanceTo(l.getBounds().getCenter())
        if (dd < dMin) { dMin = dd; tot = l }
      })
      if (tot) muc = tot.getBounds()
    }
    if (muc) map.fitBounds(muc, { padding: [40, 40], maxZoom: 20 })
  }
  const Nut = L.Control.extend({
    options: { position: 'topleft' },
    onAdd() {
      const bar = L.DomUtil.create('div', 'leaflet-bar')
      function nut(khoa: string, svg: string, tieuDe: string, hanh: () => void) {
        const a = L.DomUtil.create('a', '', bar) as HTMLAnchorElement
        a.href = '#'; a.title = tieuDe; a.innerHTML = svg
        a.style.cssText = 'width:30px;height:30px'
        L.DomEvent.on(a, 'click', ev => { L.DomEvent.stop(ev); hanh() })
        nutBar[khoa] = a
      }
      nut('full', SVG.full, 'Toàn màn hình (F, Esc để thoát)', () => datFull(!CAI.full))
      nut('cot', SVG.bang, 'Bảng thửa bên phải khi toàn màn hình (P): ẩn để xem trọn bản đồ, bấm thửa thì tự hiện', () => { CAI.cot = !CAI.cot; ghi(); if (CAI.full) datFull(true) })
      nut('to', SVG.to, 'Về trọn tờ đang mở', veTo)
      nut('thua', SVG.thua, 'Về thửa vừa bấm (bấm chỗ trống: thửa gần nhất)', veThuaVuaBam)
      return bar
    },
  })
  map.addControl(new Nut())
  let ctlLop = new LopBo()
  let ctlNen = new LoaiBanDo()
  map.addControl(ctlLop)
  map.addControl(ctlNen)
  map.addControl(new HuongDan())
  L.control.scale({ imperial: false, metric: true }).addTo(map)

  // ---- toàn màn hình: lớp bdk-full / bdk-full-cot trên <html>; trang ghim bản đồ + cột phải (ban-do.css), hiện nút × của cột
  function datFull(bat: boolean) {
    CAI.full = !!bat; ghi()
    const goc = document.documentElement
    goc.classList.toggle('bdk-full', !!bat); goc.classList.toggle('bdk-full-cot', !!(bat && CAI.cot))
    nutBar.full?.classList.toggle('bat', !!bat)
    nutBar.cot?.classList.toggle('bat', !!(bat && CAI.cot))
    goi.full(!!bat, !!(bat && CAI.cot))
    setTimeout(() => { map.invalidateSize(); capNhatSwipe() }, 50)
  }

  // ---- phím tắt (chỉ khi bản đồ đang hiện và không gõ trong ô nhập)
  function phim(ev: KeyboardEvent, trongO: boolean): boolean {
    if (ev.key === 'Escape') {
      dongHop()
      if (trongO) (ev.target as HTMLElement).blur(); else if (CAI.full) datFull(false); else timThua('')
      return false
    }
    if (trongO || ev.ctrlKey || ev.altKey || ev.metaKey) return false
    const k = ev.key
    if (k === ' ' && spaceCuaPhanTu(ev.target)) return false
    const q = <T extends HTMLElement>(s: string) => el.querySelector<T>(s)
    if (k === ' ') veTo()
    else if (k === 't' || k === 'T') veThuaVuaBam()
    else if (k === 'f' || k === 'F') datFull(!CAI.full)
    else if (k === 'p' || k === 'P') { CAI.cot = !CAI.cot; ghi(); if (CAI.full) datFull(true) }
    else if (k === '/') q<HTMLInputElement>('.bdk-tim')?.focus()
    else if (k === 'b' || k === 'B') hopNen?.classList.toggle('mo')
    else if (k === 'l' || k === 'L') hopLop?.classList.toggle('mo')
    else if (k === 'w' || k === 'W') { if (BOI.phu) { CAI.swipe = !CAI.swipe; ghi(); veLop(); veLai() } }
    else if (k === 'm' || k === 'M') { CAI.mau = ({ to: 'vien', vien: 'tat', tat: 'to' } as Record<string, string>)[CAI.mau] || 'to'; q<HTMLSelectElement>('.bdk-mau')!.value = CAI.mau; ghi(); veLai() }
    else if (k === 'n' || k === 'N') { CAI.nhan = !CAI.nhan; q<HTMLInputElement>('.bdk-nhan')!.checked = CAI.nhan; ghi(); veLai() }
    else if (k === 'h' || k === 'H') { CAI.ten = !CAI.ten; q<HTMLInputElement>('.bdk-ten')!.checked = CAI.ten; ghi(); veLai() }
    else if (k === 'u' || k === 'U') { CAI.chuaCN = !CAI.chuaCN; q<HTMLInputElement>('.bdk-chuacn')!.checked = CAI.chuaCN; ghi(); veLai() }
    else if (k === 's' || k === 'S') { CAI.bang = !CAI.bang; ghi(); veBang() }
    else if (k === '?') hopHd?.classList.toggle('mo')
    else return false
    ev.preventDefault()
    return true
  }
  const ngheFim = (ev: KeyboardEvent) => {
    if (!el.isConnected || !el.getClientRects().length) return      // tab Quản lý đang hiện: phím không thuộc bản đồ
    if (phim(ev, dangGo(ev.target))) ev.stopPropagation()
  }
  document.addEventListener('keydown', ngheFim, true)
  // khung chưa có cỡ (tab vừa hiện, bố cục chưa xong) thì Leaflet đo 0 và fitBounds ra mức phóng sai: hoãn đặt khung nhìn tới lần đo
  // cỡ kế tiếp (ResizeObserver), như invalidateSize của bản iframe (V:679)
  let choVe: (() => void) | null = null
  function veKhiCoCo(ve: () => void) {
    map.invalidateSize()
    const c = map.getSize()
    if (c.x > 50 && c.y > 50) ve(); else choVe = ve
  }
  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => {
    map.invalidateSize()
    const c = map.getSize()
    if (choVe && c.x > 50 && c.y > 50) { const v = choVe; choVe = null; v() }
  }) : null
  ro?.observe(el)
  function ghiKhung() {
    if (!D) return
    const c = map.getCenter(); CAI.view = { lat: c.lat, lng: c.lng, z: map.getZoom(), to: khoaTo(D) }; ghi()
  }
  map.on('moveend', ghiKhung)

  // ---- khởi tạo theo lựa chọn đã lưu
  const selMau = el.querySelector<HTMLSelectElement>('.bdk-mau')!, cbNhan = el.querySelector<HTMLInputElement>('.bdk-nhan')!
  const oTim = el.querySelector<HTMLInputElement>('.bdk-tim')!, cbTen = el.querySelector<HTMLInputElement>('.bdk-ten')!
  const cbChuaCN = el.querySelector<HTMLInputElement>('.bdk-chuacn')!
  selMau.value = CAI.mau; cbNhan.checked = !!CAI.nhan; cbTen.checked = !!CAI.ten; cbChuaCN.checked = !!CAI.chuaCN
  selMau.onchange = () => { CAI.mau = selMau.value; ghi(); veLai() }
  cbNhan.onchange = () => { CAI.nhan = cbNhan.checked; ghi(); veLai() }
  cbTen.onchange = () => { CAI.ten = cbTen.checked; ghi(); veLai() }
  cbChuaCN.onchange = () => { CAI.chuaCN = cbChuaCN.checked; ghi(); veLai() }
  oTim.onkeydown = ev => { if (ev.key === 'Enter') timThua(oTim.value) }
  oTim.oninput = () => { if (!oTim.value) timThua('') }
  if (CAI.full) datFull(true); else document.documentElement.classList.remove('bdk-full', 'bdk-full-cot')

  function datDuLieu(d: DuLieuTo) {
    const toCu = D ? `${D.dia_ban}|${khoaTo(D)}` : ''
    D = d
    toMo = khoaTc(d)                                                // lớp tất cả tờ ẩn bản của tờ này (veLai → apTatCa)
    // màu bộ đọc từ bo_ban_do.json (sửa tay được) vào thuộc tính style / CSS: chỉ nhận #rrggbb
    const mau = (m: string) => (/^#[0-9a-fA-F]{6}$/.test(m) ? m : '#999999')
    BOI = { chinh: { ...d.bo.chinh, mau: mau(d.bo.chinh.mau) }, phu: d.bo.phu ? { ...d.bo.phu, mau: mau(d.bo.phu.mau) } : null }
    MAU = d.mau_trang_thai
    // tờ không có bộ phụ: gạt / lọc khác nhau không tác dụng (mọi chỗ dùng đều xét BOI.phu) nhưng KHÔNG ghi tắt vào lựa chọn đã lưu —
    // bản Streamlit ép tắt rồi lưu luôn, quay lại tờ có bộ phụ thì đã mất (06 B.33)
    el.querySelector('.bdk-nhan-mau')!.textContent = 'Màu trạng thái (' + BOI.chinh.ten + ')'
    dungLop()
    map.removeControl(ctlLop); ctlLop = new LopBo(); map.addControl(ctlLop)
    map.removeControl(ctlNen); ctlNen = new LoaiBanDo(); map.addControl(ctlNen)
    danhDauNen(); veLop(); taoSwipe()
    if (!lopNen && !toCu) datNen(); else veLai()
    const toMoi = `${d.dia_ban}|${khoaTo(d)}` !== toCu
    veKhiCoCo(() => {
      if (CAI.timSau && toMoi) {                                   // vừa đổi tờ từ ô tìm "tờ_thửa" → tìm tiếp thửa đó
        const ts = CAI.timSau; delete CAI.timSau; ghi(); oTim.value = d.to + '_' + ts; timThua(ts)
      } else if (timCho && String(timCho.to) === String(d.to)) {
        const t = timCho.thua; timCho = null; oTim.value = d.to + '_' + t; timThua(t)
      } else if (toMoi) {
        oTim.value = ''; el.querySelector<HTMLElement>('.bdk-tb')!.textContent = ''
        if (d.giu_khung) ghiKhung()                                // bấm thửa của tờ này ở lớp tất cả tờ: đứng yên, nhớ khung cho tờ mới
        else if (CAI.view && String(CAI.view.to) === khoaTo(d)) map.setView([CAI.view.lat, CAI.view.lng], CAI.view.z)
        else veTo()
      }
    })
    setTimeout(capNhatSwipe, 300)
  }

  // ---- dòng "Đang đọc tờ…" giữa khung: lần mở đầu sau khi khởi động máy chủ phải đọc file phân loại Bước 1 (vài giây), nền chỉ gắn khi
  // có tờ — không có dòng này thì khung trắng trơn, tưởng hỏng. Hiện trễ 0,3 giây (hẹn giờ) để đổi tờ nhanh không nháy.
  const dangNap = L.DomUtil.create('div', 'bdk-dang-nap kinh', el)
  dangNap.setAttribute('role', 'status')
  dangNap.hidden = true
  let henNap = 0

  return {
    datDuLieu,
    datTatCa(ds) {
      const batTruoc = cacTo.size > 0
      const moi = new Map(ds.map(d => [khoaTc(d), d] as [string, ToTatCa]))
      for (const [k, v] of cacTo) {
        if (moi.get(k) === v.d) continue
        if (roTc && v.lop.hasLayer(roTc)) boRo()
        map.removeLayer(v.lop)
        cacTo.delete(k)
      }
      if (!cacTo.size && moi.size) daTuongTac = false                // lớp bắt đầu nạp (lại): tính tương tác từ đây
      for (const [k, d] of moi) if (!cacTo.has(k)) cacTo.set(k, dungToTc(d))
      if ((cacTo.size > 0) !== batTruoc) veLai()                    // bật / tắt lớp: nhãn tờ đang mở theo luật chỗ trống / như cũ
      else apTatCa()                                                // thêm tờ trong lúc nạp: chỉ lớp này
    },
    xemTatCa() {
      if (daTuongTac) return
      const b = L.latLngBounds([])
      cacTo.forEach(v => { if (v.khung.isValid()) b.extend(v.khung) })
      if (b.isValid()) veKhiCoCo(() => map.fitBounds(b, { padding: [20, 20] }))
    },
    datDangNap(cau) {
      window.clearTimeout(henNap)
      dangNap.textContent = cau
      if (!cau) dangNap.hidden = true
      else henNap = window.setTimeout(() => { dangNap.hidden = false }, 300)
    },
    timKhiMo(to, thua) {
      if (D && String(D.to) === String(to)) veKhiCoCo(() => { oTim.value = to + '_' + thua; timThua(thua) }); else timCho = { to, thua }
    },
    vaThua(ma, p) {
      lop.eachLayer((l: any) => {
        if (l.feature.properties.ma_to_thua !== ma) return
        const cu = l.feature.properties
        l.feature.properties = { ...cu, ...p, doi_ung: cu.doi_ung, khac: cu.khac, bo: cu.bo }
        l.setTooltipContent(moTa(l.feature.properties, '', BOI))
      })
      cacTo.forEach(v => v.lop.eachLayer((l: any) => {                // bản ở lớp tất cả tờ: hiện lại đúng khi chuyển sang tờ khác
        if (l.feature.properties.ma_to_thua !== ma) return
        const cu = l.feature.properties
        l.feature.properties = { ...cu, ...p, doi_ung: cu.doi_ung, khac: cu.khac, bo: cu.bo }
        l.setStyle(kieuTc(l.feature))
      }))
      khoaLocTc = ''                                                // "chỉ thửa chưa cập nhật": thửa vừa lưu có thể phải ẩn
      veLai()
    },
    datCot(hien) { CAI.cot = hien; ghi(); if (CAI.full) datFull(true) },
    thoatFull() { if (CAI.full) datFull(false) },
    cai: () => CAI,
    huy() {
      window.clearTimeout(henNap)
      window.clearTimeout(henNhanTc)
      document.removeEventListener('keydown', ngheFim, true)
      document.removeEventListener('mousemove', diChuot)
      document.removeEventListener('touchmove', diChuot)
      document.removeEventListener('mouseup', thaChuot)
      document.removeEventListener('touchend', thaChuot)
      ro?.disconnect()
      document.documentElement.classList.remove('bdk-full', 'bdk-full-cot')
      map.remove()
    },
  }
}
