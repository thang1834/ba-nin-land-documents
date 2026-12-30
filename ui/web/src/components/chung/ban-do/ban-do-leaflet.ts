// Bản đồ Leaflet của trang Bản đồ — chép gần nguyên văn JS của BanDoTuongTac (ui/views/5_ban_do.py:157–703, 06-ban-do.md mục 3.1.1, đã xoá 17/12/2026),
// đổi từ "dựng lại cả iframe mỗi lượt Streamlit" sang MỘT bản đồ sống suốt trang: đổi tờ chỉ thay hai lớp thửa + bảng lớp + ảnh mẫu nền
// (không nháy, giữ toàn màn hình), lưu quy chủ chỉ vá thuộc tính một thửa. Lựa chọn lưu localStorage['gtdd_ban_do'] như cũ (mục 4.4).
// Lớp tất cả tờ (13/11/2026; từ 18/11/2026 bật bằng ô Phạm vi Cả xã / thôn của trang): mọi tờ cùng lúc dưới tờ đang mở, một canvas tự vẽ gộp theo nhóm
// màu (datTatCa / xemTatCa) — không dựng đối tượng Leaflet cho từng thửa.
// Mọi chữ dữ liệu ghép vào chuỗi HTML (tooltip, divIcon, innerHTML) qua esc() — "<img onerror>" hiện thành chữ (T9-101).
// Toàn màn hình là bố cục của trang (lớp bdk-full / bdk-full-cot trên <html>, CSS ở ban-do.css): đổi tờ không thay phần tử nào nên không
// cần Fullscreen API hay chèn CSS vào trang cha như bản iframe. Phím tắt: một bộ nghe ở document, luật "đang gõ" của trang cha cũ (dangGo).
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import './ban-do.css'
import { dangToi } from '../../../sang-toi'
import {
  MAU_BO_CHINH, MAU_BO_PHU_MAC_DINH, MAU_BO_PHU_THIEU, MAU_DEN, MAU_KHONG_HOP_LE, MAU_NEN_NHAN_TO,
  MAU_NOI_BAT, MAU_RANH_XU_DONG, MAU_RE, MAU_TDP_KHAC, MAU_TDP_KHAC_TOI, MAU_TRANG,
  MAU_VIEN_NHAN_SANG, MAU_VIEN_NHAN_TOI, MAU_VIEN_THUA, MAU_VIEN_THUA_TOI,
} from '../../../mau-du-lieu'
import { chuTrenMau } from '../mau-chip'
import { chu, type KhoaChu } from '../../../ngon-ngu'
import { nhanInLai, nhanTrangThaiDon, nhanKhacBo, nhanTrangThaiThua } from '../nhan-trang-thai'
import { watch } from 'vue'
import { TRE_CAP_NHAT_BAN_DO_MS, TRE_HIEN_DANG_NAP_MS, TRE_QUET_BAN_DO_MS, TRE_TIM_TEN_MS } from '../../../thoi-gian'
import { TI_LE_DIEM_ANH_TOI_DA, VUOT_SO_SANH_TOI_DA, VUOT_SO_SANH_TOI_THIEU } from '../../../kich-thuoc'

/* eslint-disable @typescript-eslint/no-explicit-any -- thuộc tính thửa GeoJSON và đối tượng Leaflet không có kiểu đủ trường */
export type ThuocTinh = Record<string, any>
export interface BoBd { ma: string; ten: string; mau: string }
/** Một xứ đồng của tờ (GET /api/ban-do/to): tên vùng, tâm nhãn và đa giác ranh (nếu có nét ranh) — tọa độ [kinh độ, vĩ độ] như wgs84 của thửa. */
export interface XuDong { ten: string; tam: [number, number]; ranh: [number, number][] | null }
export interface DuLieuTo {
  to: string
  dia_ban: string
  bo: { chinh: BoBd; phu: BoBd | null }
  khung: [[number, number], [number, number]] | null
  tam: [number, number]
  chinh: { type: 'FeatureCollection'; features: any[] }
  phu: { type: 'FeatureCollection'; features: any[] }
  xu_dong?: XuDong[]
  mau_trang_thai: Record<string, string>
  ds_to: string[]
  cach?: string                          // 'hai_cap': to là tờ 2 cấp (bản vẽ bộ xã cũ); '' / thiếu: tờ theo bộ
  giu_khung?: boolean                    // mở tờ mà không đổi khung nhìn (bấm thửa của tờ đó ở lớp tất cả tờ)
}
/** Một tờ của lớp "tất cả tờ" (GET /api/ban-do/nhieu-to): chỉ lớp chính, thuộc tính gọn; xu_dong chỉ tên + tâm (ranh null, #1079). */
export type ToTatCa = Pick<DuLieuTo, 'to' | 'dia_ban' | 'bo' | 'chinh' | 'cach' | 'xu_dong'>
/** Bản đồ trang đưa sang in tờ (in-to.ts dựng trang in từ đây): tờ đang mở, nền đang chọn, thửa đang hiện
 *  kèm kiểu vẽ + dòng nhãn (đã esc); xuDong: nhãn xứ đồng khi đang bật trên màn hình (#1079), rỗng khi tắt.
 *  Kiểu khai ở đây — nơi sinh dữ liệu — để ban-do-leaflet không import in-to tạo vòng module (#1672). */
export interface DuLieuIn {
  d: DuLieuTo
  nen: { ten: string; khoa?: KhoaChu; url: string; native: number; gui_goc?: boolean }
  veTinh: boolean
  thua: { f: any; kieu: L.PathOptions; dong: string[] }[]
  xuDong?: XuDong[]
}

/** Nhãn xứ đồng không chồng nhau ở khung nhìn hiện tại (#1079 tờ rộng / cả xã): mỗi nhãn là hộp ước lượng theo cỡ chữ
 *  (rộng ≈ 0,6 × cỡ chữ × số ký tự, cao = cỡ chữ + 6 px) tại điểm màn hình (x, y); giữ nhãn đầu, bỏ nhãn chồng hộp đã giữ
 *  hoặc hộp `choTruoc` (nhãn "Tờ N", nhãn tờ đang mở). Phóng gần thì hộp tách nhau, nhãn hiện lại đủ. */
export function locNhanXuDong<T extends { ten: string; x: number; y: number }>(
  ds: T[], coChu = 12, choTruoc: { x: number; y: number; w: number; h: number }[] = [],
): T[] {
  const hop = [...choTruoc]
  const ra: T[] = []
  for (const e of ds) {
    const w = e.ten.length * coChu * 0.6 + 8, h = coChu + 6
    if (hop.some(k => Math.abs(k.x - e.x) < (k.w + w) / 2 && Math.abs(k.y - e.y) < (k.h + h) / 2)) continue
    hop.push({ x: e.x, y: e.y, w, h })
    ra.push(e)
  }
  return ra
}
/** Định danh tờ đang mở kể cả cách xem — tờ 5 theo bộ và tờ 5 (2 cấp) là hai bản vẽ khác nhau (khung nhìn đã lưu, "vừa đổi tờ"). */
export function khoaTo(d: { to: string; cach?: string }): string { return (d.cach ? d.cach + ':' : '') + String(d.to) }
export interface GoiLai {
  /** bo: 'tat_ca' = thửa của tờ khác ở lớp tất cả tờ (trang mở tờ đó). */
  chonThua: (p: ThuocTinh, bo: 'chinh' | 'phu' | 'tat_ca') => void
  doiTo: (to: string) => void
  full: (full: boolean, cot: boolean) => void
  /** Ô tìm gõ tên chủ: GET /api/ban-do/tim-chu của trang. */
  timChu: (q: string) => Promise<KetQuaTimChu>
  /** Bấm một dòng của danh sách tìm theo tên: trang mở tờ, chọn thửa, tô đỏ + phóng tới (như Cần quy chủ). */
  moThua: (to: string, ma: string) => void
  /** Nút In tờ trên bản đồ: trang mở hộp chọn khổ giấy rồi gọi duLieuIn() + inTo (in-to.ts). */
  moIn: () => void
}
/** GET /api/ban-do/tim-chu: thửa Bước 1 có tên chủ khớp (tối đa 200 dòng theo tờ, thửa; tong = tổng số khớp). */
export interface KetQuaTimChu {
  co_buoc_1: boolean; loi: string; tong: number
  ds: { ma: string; to: string; thua: string; chu: string; loai_dat: string; dien_tich: string; tdp: string
    trang_thai_don?: string; in_lai?: string; ghi_chu_don?: string }[]
  xu_dong?: { ten: string; to: string; tam: [number, number] }[]
}

// gui_goc: máy chủ ảnh nền đòi biết trang nào gọi (OpenStreetMap trả ảnh "Access blocked" khi yêu cầu không có Referer — 28/11/2026;
// trang đặt Referrer-Policy: same-origin nên mặc định không gửi) → riêng lớp đó gửi TÊN MIỀN của trang (không kèm đường dẫn).
const GUI_GOC = 'strict-origin-when-cross-origin'
// Màu trạng thái bản đồ ở mau-du-lieu.ts (#1049 đợt 43): Leaflet / canvas nhận chuỗi màu trực tiếp.
// Token canvas/đo chữ đợt 30 (#1049): canvas không đọc var() CSS nên phông/kích thước nhãn lớp tất cả tờ
// là hằng số JS đúng giá trị cũ; breakpoint @media/@container giữ literal vì điều kiện CSS không nhận var().
const PHONG_SO_THUA = 'bold 11px sans-serif'
const PHONG_TEN_CHU = '10px sans-serif'
const PHONG_NHAN_TO = '600 11px "Segoe UI", sans-serif'
const PHONG_XU_DONG = 'italic 600 12px sans-serif'
const DO_VIEN_NHAN = 3
const LECH_SO_THUA = 6
const LECH_TEN_CHU = 7
const LE_NHAN_TO = 7
const CAO_NHAN = 18
const BO_GOC_NHAN_TO = 8
export const CO_CHU_XU_DONG = 12
// Kiểu nét / hình học nhãn Leaflet đợt 68 (#1049): Leaflet nhận số trực tiếp (không đọc var() CSS)
// nên độ dày viền, độ mờ tô, nét đứt, ô nhãn, tầng pane và lề khung nhìn là hằng số JS đúng giá
// trị cũ, dùng chung với bản in (in-to.ts nhân hệ số nét in). Màu đã ở mau-du-lieu.ts (đợt 43).
export const DO_VIEN_THUA = 1.5
export const DO_VIEN_CHE_DO_VIEN = 2.5
export const DO_VIEN_TDP_KHAC = 1
export const DO_VIEN_BO_PHU = 2.2
export const DO_VIEN_NOI_BAT = 4
export const DO_VIEN_TAT_CA_MANH = 0.6
export const DO_VIEN_RANH_XU_DONG = 1
export const MO_TO_TDP_KHAC = 0.12
export const MO_TDP_KHAC = 0.04
export const MO_TO_MAU = 0.35
export const MO_CHE_DO_VIEN = 0.08
export const MO_MAC_DINH = 0.05
export const MO_BO_PHU_GAT = 0.18
export const MO_NOI_BAT = 0.3
export const MO_TANG_TAT_CA = 0.4
export const NET_DUT_DA_CAP_NHAT = '6 4'
export const NET_DUT_BO_PHU = '9 5'
export const DUT_RANH_XU_DONG: [number, number] = [4, 3]
export const O_NHAN_THUA: [number, number] = [120, 28]
export const CAO_DONG_NHAN_THUA = 7
export const O_NHAN_XU_DONG: [number, number] = [160, 20]
export const O_NHAN_TO: [number, number] = [72, 20]
export const CO_CHU_NHAN_THUA = 11
export const BONG_CHU_NHAN = 3
const LECH_NHAN_PHU = -12
const TANG_PANE_TAT_CA = '402'
const TANG_PANE_PHU = '405'
const TANG_PANE_CHINH = '410'
const LE_KHUNG_TO = 20
const LE_KHUNG_THUA = 40
const Z_TOI_DA_THUA = 20
// Mức phóng bản đồ đợt 70 (#1049): Leaflet nhận số trực tiếp nên mức phóng mặc định / tối đa
// (bản đồ + lớp nền) và mức phóng tối thiểu khi nhảy tới xứ đồng là hằng số JS đúng giá trị cũ.
const Z_MAC_DINH = 17
export const Z_TOI_DA = 22
const TI_LE_RONG_XU_DONG = 0.6
const LE_XU_DONG = 8
// nguon: dòng ghi nguồn bắt buộc của lớp nền (chính sách ảnh nền OSM) — hiện ở góc dưới phải khi đang dùng nền đó.
// ten: giá trị đã lưu trong lựa chọn bản đồ (localStorage) — giữ nguyên; khoa: nhãn hiện theo ngôn ngữ (#1046 đợt 50)
export const NEN: { ten: string; khoa: KhoaChu; url: string; native: number; ve_tinh: boolean; gui_goc?: boolean; nguon?: string }[] = [
  { ten: 'Vệ tinh (Google)', khoa: 'bdo.nen_ve_tinh_google', url: 'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}', native: 20, ve_tinh: true },
  { ten: 'Vệ tinh (Esri)', khoa: 'bdo.nen_ve_tinh_esri', url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', native: 18, ve_tinh: true },
  { ten: 'Đường phố (Google)', khoa: 'bdo.nen_duong_pho_google', url: 'https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}', native: 20, ve_tinh: false },
  { ten: 'Đường phố (OpenStreetMap)', khoa: 'bdo.nen_duong_pho_osm', url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', native: 19, ve_tinh: false, gui_goc: true,
    nguon: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors' },
  { ten: 'Không nền', khoa: 'bdo.nen_khong', url: '', native: 19, ve_tinh: false },
]

// nhãn phím là khóa i18n (MapView chu() khi dựng hộp Phím tắt — đổi ngôn ngữ vẽ lại)
export const PHIM: [string, KhoaChu][] = [
  ['Space', 'bdo.phim_ve_to'], ['T', 'bdo.phim_ve_thua'], ['F', 'bdo.phim_toan_man'], ['P', 'bdo.phim_bang_thua'],
  ['/', 'bdo.phim_tim'], ['L', 'bdo.phim_lop'], ['W', 'bdo.phim_gat'],
  ['B', 'bdo.phim_nen'], ['M', 'bdo.phim_mau'],
  ['N', 'bdo.phim_so_thua'], ['H', 'bdo.phim_ten_chu'], ['X', 'bdo.phim_xu_dong'],
  ['S', 'bdo.phim_cai_dat'], ['Esc', 'bdo.phim_esc'],
  ['+ / −', 'bdo.phim_phong'], ['← ↑ → ↓', 'bdo.phim_dich'],
]

const SVG = {
  full: '<svg viewBox="0 0 24 24"><path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5"/></svg>',
  to: '<svg viewBox="0 0 24 24"><path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z M9 3v15 M15 6v15"/></svg>',
  thua: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><circle cx="12" cy="12" r="8"/></svg>',
  caiDat: `<svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2" fill="${MAU_TRANG}"/><circle cx="15" cy="12" r="2" fill="${MAU_TRANG}"/><circle cx="8" cy="18" r="2" fill="${MAU_TRANG}"/></svg>`,
  kinhLup: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
  lop: '<svg viewBox="0 0 24 24"><path d="M12 3l9 5-9 5-9-5z M3 13l9 5 9-5 M3 17l9 5 9-5"/></svg>',
  bang: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/></svg>',
  may_in: '<svg viewBox="0 0 24 24"><path d="M6 9V3h12v6M6 18H4a1 1 0 0 1-1-1v-6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v6a1 1 0 0 1-1 1h-2"/><rect x="6" y="14" width="12" height="7"/></svg>',
  lopBo: '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="11" height="11" rx="2"/><rect x="10" y="10" width="11" height="11" rx="2"/></svg>',
  mat: '<svg viewBox="0 0 24 24"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>',
  matTat: '<svg viewBox="0 0 24 24"><path d="M3 3l18 18M10.6 10.6A3 3 0 0 0 13.4 13.4M9.9 5.2A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.6 6.6A17 17 0 0 0 2 12s4 7 10 7a10 10 0 0 0 4.2-.9"/></svg>',
}


// Lớp tất cả tờ: cả xã hàng chục nghìn thửa (Cẩm Lý ~58 nghìn) — nhãn chỉ dựng cho phần đang nhìn và chỉ khi đủ chỗ (theo mật độ, không
// theo mức phóng: tờ thửa to hiện số sớm hơn tờ thửa nhỏ)
export const O_SO_THUA = 28 * 16         // px² màn hình mỗi thửa (khung tờ chia đều) cần có để hiện số thửa; ít hơn thì ghi "Tờ N"
export const O_SO_TO: [number, number] = [56, 20]   // khung tờ trên màn hình (rộng, cao px) tối thiểu để ghi "Tờ N"
export const Z_VIEN_MANH = 16            // lớp tất cả tờ: dưới mức này thửa chỉ tô (đậm hơn), không viền; mức này viền mảnh,
export const Z_VIEN_DU = 17              // từ mức này viền như lớp chính
export const LE_TAT_CA = 0.3             // canvas của lớp tất cả tờ rộng thêm ngần này lần khung nhìn mỗi phía: kéo trong lề không vẽ lại

export interface Cai {
  nen: string; mau: string; nhan: boolean; ten: boolean; xuDong: boolean; an: string[]; view: { lat: number; lng: number; z: number; to: string } | null
  bang: boolean; lop: { chinh: boolean; phu: boolean }; nhanPhu: boolean; chiKhac: boolean; swipe: boolean
  swipeX: number; full: boolean; cot: boolean; timSau?: string
}
const KHOA_LUU = 'gtdd_ban_do'

export function caiMacDinh(): Cai {
  return { nen: NEN[0]!.ten, mau: 'to', nhan: true, ten: false, xuDong: false, an: [], view: null, bang: false, lop: { chinh: true, phu: true },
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

/** Ô tìm có chữ (ngoài từ khóa tờ / thửa) → tìm theo tên chủ; chỉ số ("74", "145_74", "tờ 145 thửa 74") → tìm thửa như cũ. */
export function laTimTen(s: string): boolean {
  const tu = (s || '').normalize('NFC').toLowerCase().match(/\p{L}+/gu) || []
  return tu.some(t => !TU_TO_THUA.has(t))
}
const TU_TO_THUA = new Set(['tờ', 'to', 'thửa', 'thua', 't'])

/** Diện tích Bước 1 "310.6" → "310,6". */
function soVn(v: string): string { return /^\d+\.\d+$/.test(v) ? v.replace('.', ',') : v }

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

// Xứ đồng của một thửa (12/12/2026 — hiện trong tooltip / thẻ thửa, cùng tên với nhãn đang vẽ): ranh vùng chứa tâm thửa thì
// lấy tên đó (tờ đã xuất lại, nguồn A); không có ranh thì khớp tên trong thửa với tên trong danh sách (tờ cũ, nguồn B) theo
// đúng quy tắc máy chủ (ui/core/ban_do.py: _la_xu_dong / _khoa_xu_dong). Không khớp thì '' — khung thông tin không hiện dòng.
const HO_XD = ['nguyễn', 'trần', 'lê', 'phạm', 'vũ', 'đỗ', 'đặng', 'bùi', 'hoàng', 'ngô', 'dương', 'đinh', 'lý']
function laXuDong(v: string): boolean {
  const s = v.trim()
  if (!s) return false
  const low = s.toLowerCase()
  if (HO_XD.some(h => low.startsWith(h))) return false
  return /^(xứ đồng|đồng|xứ)\b/i.test(low) || low === 'giữa đồng'
}
function khoaXuDong(ten: string): string {
  return ten.normalize('NFC').toLowerCase().replace(/^(xứ đồng|đồng|xứ)\b\s*/i, '').split(/\s+/).join(' ').trim()
}
/** Điểm [kinh độ, vĩ độ] có trong vòng đa giác không (tia ngang — như hinh_hoc.diem_trong_da_giac bên Python). */
export function diemTrongDaGiac(x: number, y: number, vong: number[][]): boolean {
  let trong = false
  for (let i = 0, j = vong.length - 1; i < vong.length; j = i++) {
    const xi = vong[i]![0]!, yi = vong[i]![1]!, xj = vong[j]![0]!, yj = vong[j]![1]!
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) trong = !trong
  }
  return trong
}
export function xuDongCuaThua(p: ThuocTinh, xuDong: XuDong[]): string {
  if (!xuDong || !xuDong.length) return ''
  const x = p.tam_lon, y = p.tam_lat
  if (typeof x === 'number' && typeof y === 'number') {
    for (const e of xuDong) if (e.ranh && e.ranh.length >= 3 && diemTrongDaGiac(x, y, e.ranh)) return e.ten
  }
  const khoa = new Map(xuDong.map(e => [khoaXuDong(e.ten), e.ten]))
  const vals: string[] = []
  for (const v of String(p.ghi_chu || '').split(';')) if (v.trim()) vals.push(v.trim())
  for (const k of ['chu_ban_do', 'dia_chi']) if (String(p[k] || '').trim()) vals.push(String(p[k]).trim())
  for (const v of vals) {
    if (!laXuDong(v)) continue
    const ten = khoa.get(khoaXuDong(v))
    if (ten) return ten
  }
  return ''
}

export function moTa(p: ThuocTinh, tenBo: string, bo: DuLieuTo['bo'], xuDong = ''): string {
  return '<b>' + chu('bdo.thua_to', { thua: esc(p.so_thua || '?'), to: esc(p.to) }) + '</b>' + (tenBo ? ' · <span style="color:' + esc(bo.phu ? bo.phu.mau : MAU_BO_PHU_THIEU) + '">' + esc(tenBo) + '</span>' : '')
    + '<br>' + esc(p.chu || chu('bdo.chua_co_chu')) + '<br>' + esc(p.loai_dat || '') + ' ' + esc(p.dien_tich || p.dien_tich_tinh || '') + ' m²'
    + (xuDong ? '<br>' + chu('bdo.xu_dong_ten', { ten: esc(xuDong) }) : '')
    + (p.trang_thai_don ? '<br>' + chu('bdo.don_trang_thai', { trang_thai: esc(nhanTrangThaiDon(p.trang_thai_don)) }) + (p.in_lai ? ' · ' + esc(nhanInLai(p.in_lai)) : '') : '')
    + (tenBo ? (p.doi_ung ? (p.khac ? '<br>' + chu('bdo.khac_bo', { bo: esc(bo.chinh.ten), khac: esc(nhanKhacBo(p.khac)) }) : '<br>' + chu('bdo.giong_bo', { bo: esc(bo.chinh.ten) })) : '<br>' + chu('bdo.khong_co_o_bo', { bo: esc(bo.chinh.ten) }))
      : ' · ' + esc(nhanTrangThaiThua(p.trang_thai)) + (p.tdp ? ' · TDP ' + esc(p.tdp) : '') + (p.da_cap_nhat ? ' · ' + chu('bdo.da_cap_nhat', { luc: esc(p.cap_nhat_luc) }) : '')
        + (bo.phu ? (p.doi_ung ? (p.khac ? '<br>' + chu('bdo.khac_bo', { bo: esc(bo.phu.ten), khac: esc(nhanKhacBo(p.khac)) }) : '') : '<br>' + chu('bdo.khong_co_o_bo', { bo: esc(bo.phu.ten) })) : ''))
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
  /** Tờ đang mở để in (in-to.ts): nền đang chọn, thửa bộ chính đang hiện kèm kiểu + nhãn như trên màn hình; null = chưa có tờ. */
  duLieuIn: () => DuLieuIn | null
  huy: () => void
}

export function taoBanDo(el: HTMLElement, goi: GoiLai): BanDo {
  const map = L.map(el, { center: [21.27, 106.1], zoom: Z_MAC_DINH, maxZoom: Z_TOI_DA, attributionControl: false, zoomControl: false })
  let D: DuLieuTo | null = null
  let BOI: DuLieuTo['bo'] = { chinh: { ma: '', ten: '', mau: MAU_BO_CHINH }, phu: null }
  let MAU: Record<string, string> = {}
  const CAI = docCai()
  let timCho: { to: string; thua: string } | null = null
  function ghi() { try { localStorage.setItem(KHOA_LUU, JSON.stringify(CAI)) } catch { /* bỏ qua */ } }
  const dungNgheToi = watch(dangToi, () => { veLai(); xinVeTc() })

  // ---- nền
  let lopNen: L.TileLayer | null = null
  const ghiNguon = L.control.attribution({ prefix: false, position: 'bottomright' })      // chỉ gắn vào bản đồ khi nền đang dùng có `nguon`
  function veTinh() { const n = NEN.find(x => x.ten === CAI.nen); return !!(n && n.ve_tinh) }
  // Nền tối để chọn chữ/viền sáng: ảnh vệ tinh luôn tối; chế độ tối lọc giảm sáng mọi ảnh nền (#1047).
  function nenToi() { return veTinh() || dangToi.value }
  function datNen() {
    if (lopNen) { map.removeLayer(lopNen); lopNen = null }
    const n = NEN.find(x => x.ten === CAI.nen) || NEN[0]!
    if (n.nguon) ghiNguon.addTo(map); else ghiNguon.remove()
    if (n.url) lopNen = L.tileLayer(n.url, { maxZoom: Z_TOI_DA, maxNativeZoom: n.native, referrerPolicy: n.gui_goc ? GUI_GOC : false, attribution: n.nguon, className: 'lop-nen-ban-do' })
      .addTo(map)
    veLai()
  }

  // ---- pane + renderer riêng cho từng bộ (để bật/tắt và gạt so sánh cắt được); lớp tất cả tờ nằm dưới cùng
  map.createPane('pTatCa').style.zIndex = TANG_PANE_TAT_CA
  map.createPane('pPhu').style.zIndex = TANG_PANE_PHU
  map.createPane('pChinh').style.zIndex = TANG_PANE_CHINH
  const rPhu = L.svg({ pane: 'pPhu' }), rChinh = L.svg({ pane: 'pChinh' })
  let chon: any = null, diemBam: L.LatLng | null = null, noiBat: any = null
  const nhanLop = L.layerGroup().addTo(map), nhanLopPhu = L.layerGroup().addTo(map)
  const xuDongLop = L.layerGroup().addTo(map)   // nhãn + ranh xứ đồng: lớp riêng không tương tác, vẽ lại cùng veLai
  function kieu(f: any): L.PathOptions {
    const vt = nenToi(), p = f.properties, m = p.mau, d = p.da_cap_nhat ? NET_DUT_DA_CAP_NHAT : undefined   // nét đứt = đã cập nhật từ bản đồ
    if (p.trang_thai === 'TDP khác') return { color: vt ? MAU_TDP_KHAC_TOI : MAU_TDP_KHAC, weight: DO_VIEN_TDP_KHAC, fillColor: m, fillOpacity: CAI.mau === 'to' ? MO_TO_TDP_KHAC : MO_TDP_KHAC, dashArray: undefined }
    if (CAI.mau === 'to') return { color: vt ? MAU_VIEN_THUA_TOI : MAU_VIEN_THUA, weight: DO_VIEN_THUA, fillColor: m, fillOpacity: MO_TO_MAU, dashArray: d }
    if (CAI.mau === 'vien') return { color: m, weight: DO_VIEN_CHE_DO_VIEN, fillColor: m, fillOpacity: MO_CHE_DO_VIEN, dashArray: d }
    return { color: vt ? MAU_VIEN_THUA_TOI : MAU_VIEN_THUA, weight: DO_VIEN_THUA, fillColor: MAU_VIEN_THUA_TOI, fillOpacity: MO_MAC_DINH, dashArray: d }
  }
  function kieuPhu(): L.PathOptions {
    const c = BOI.phu ? BOI.phu.mau : MAU_BO_PHU_MAC_DINH
    return { color: c, weight: DO_VIEN_BO_PHU, dashArray: NET_DUT_BO_PHU, fillColor: c, fillOpacity: CAI.swipe ? MO_BO_PHU_GAT : 0, fill: true }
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
        l.bindTooltip(moTa(f.properties, BOI.phu ? BOI.phu.ten : '', BOI, xuDongCuaThua(f.properties, D?.xu_dong || [])), { sticky: true })
        l.on('mouseover', () => l.setStyle({ weight: DO_VIEN_NOI_BAT }))
        l.on('mouseout', () => l.setStyle(kieuPhu()))
        l.on('click', () => { chon = l; hienCotKhiBam(); goi.chonThua(f.properties, 'phu') })
      },
    } as any).addTo(map)
    lop = L.geoJSON(D!.chinh as any, {
      pane: 'pChinh', renderer: rChinh, style: kieuChinh,
      onEachFeature: (f: any, l: any) => {
        l.bindTooltip(moTa(f.properties, '', BOI, xuDongCuaThua(f.properties, D?.xu_dong || [])), { sticky: true })
        l.on('mouseover', () => { if (l !== noiBat) l.setStyle({ stroke: true, weight: DO_VIEN_NOI_BAT, color: MAU_RE }) })
        l.on('mouseout', () => { if (l !== noiBat) l.setStyle(kieuChinh(l.feature)) })
        l.on('click', () => { chon = l; hienCotKhiBam(); goi.chonThua(f.properties, 'chinh') })
      },
    } as any).addTo(map)
  }
  function hienCotKhiBam() { if (CAI.full && !CAI.cot) { CAI.cot = true; ghi(); datFull(true) } }
  function hienThi(l: any) {
    const p = l.feature.properties
    return CAI.lop.chinh && CAI.an.indexOf(p.trang_thai) < 0 && !(CAI.chiKhac && BOI.phu && !khac(p))
  }
  function hienThiPhu(l: any) { return !!BOI.phu && CAI.lop.phu && !(CAI.chiKhac && !khac(l.feature.properties)) }
  function nhan(p: ThuocTinh, mau: string, bong: string, lech: number, dong: string[]) {
    return L.marker([p.tam_lat, p.tam_lon], { interactive: false, keyboard: false, icon: L.divIcon({
      className: 'nhan-thua', iconSize: O_NHAN_THUA, iconAnchor: [O_NHAN_THUA[0] / 2, CAO_DONG_NHAN_THUA * dong.length - lech],
      html: '<div style="color:' + esc(mau) + ';text-shadow:0 0 var(--gtdd-khoang-3) ' + esc(bong) + '">' + dong.join('<br>') + '</div>',   // dong đã esc
    }) })
  }
  /** Dòng nhãn trên thửa bộ chính (đã esc): số thửa, tên chủ — theo hai ô của bảng cài đặt. */
  function dongNhan(p: ThuocTinh): string[] {
    const dong: string[] = []
    if (CAI.nhan && p.so_thua !== '' && p.so_thua !== null) dong.push(esc(p.so_thua))
    if (CAI.ten && p.chu && p.trang_thai !== 'TDP khác') dong.push('<span style="font-weight:normal;font-size:var(--gtdd-co-chu-0-91-em)">' + esc(p.chu) + '</span>')
    return dong
  }
  /** Nhãn xứ đồng của tờ đang mở (đã esc): tên vùng ở tâm, chữ nghiêng khác nhãn thửa; ranh vùng vẽ mờ nếu có đa giác.
   *  Tờ rộng / nhìn xa: nhãn chồng nhau thì chỉ giữ nhãn đầu (locNhanXuDong theo px màn hình), ranh vẫn vẽ đủ. */
  function veXuDong(mau: string, bong: string) {
    xuDongLop.clearLayers()
    if (!D || !CAI.xuDong) return
    const ds = D.xu_dong || []
    for (const e of ds) {
      if (e.ranh && e.ranh.length >= 3) {
        L.polygon(e.ranh.map(p => [p[1], p[0]] as [number, number]), { interactive: false, color: MAU_RANH_XU_DONG, weight: DO_VIEN_RANH_XU_DONG, dashArray: DUT_RANH_XU_DONG.join(' '), fill: false }).addTo(xuDongLop)
      }
    }
    const diem = ds.map(e => { const p = map.latLngToContainerPoint([e.tam[1], e.tam[0]]); return { e, ten: e.ten, x: p.x, y: p.y } })
    for (const { e } of locNhanXuDong(diem, CO_CHU_XU_DONG)) {
      L.marker([e.tam[1], e.tam[0]], { interactive: false, keyboard: false, icon: L.divIcon({
        className: 'nhan-xu-dong', iconSize: O_NHAN_XU_DONG, iconAnchor: [O_NHAN_XU_DONG[0] / 2, O_NHAN_XU_DONG[1] / 2],
        html: '<div style="color:' + esc(mau) + ';text-shadow:0 0 var(--gtdd-khoang-3) ' + esc(bong) + '">' + esc(e.ten) + '</div>',
      }) }).addTo(xuDongLop)
    }
  }
  function veLai() {
    xinVeTc()
    if (!D) return
    const vt = nenToi(), dem: Record<string, number> = {}
    let demKhac = 0
    // tất cả tờ đang bật: nhãn tờ đang mở cũng chỉ hiện khi đủ chỗ (nhìn cả xã thì vài trăm nhãn dồn thành một đốm; lớp kia ghi "Tờ N")
    const coNhan = !cacTo.size || duChoSoThua(D.khung ? L.latLngBounds(D.khung) : null, lop.getLayers().length)
    nhanLop.clearLayers(); nhanLopPhu.clearLayers()
    veXuDong(vt ? MAU_TRANG : MAU_DEN, vt ? MAU_DEN : MAU_TRANG)
    lop.eachLayer((l: any) => {
      const p = l.feature.properties
      dem[p.trang_thai] = (dem[p.trang_thai] || 0) + 1
      if (BOI.phu && khac(p)) demKhac++
      if (hienThi(l)) {
        if (!map.hasLayer(l)) l.addTo(map)
        l.setStyle(l === noiBat ? { stroke: true, color: MAU_NOI_BAT, weight: DO_VIEN_NOI_BAT, fillColor: MAU_NOI_BAT, fillOpacity: MO_NOI_BAT } : kieuChinh(l.feature))
        const dong = coNhan ? dongNhan(p) : []
        if (dong.length) nhan(p, vt ? MAU_TRANG : MAU_DEN, vt ? MAU_DEN : MAU_TRANG, 0, dong).addTo(nhanLop)
      } else if (map.hasLayer(l)) map.removeLayer(l)
    })
    lopPhu.eachLayer((l: any) => {
      const p = l.feature.properties
      if (!p.doi_ung) demKhac++
      if (hienThiPhu(l)) {
        if (!map.hasLayer(l)) l.addTo(map)
        l.setStyle(kieuPhu())
        if (coNhan && CAI.nhanPhu && p.so_thua !== '' && p.so_thua !== null) nhan(p, BOI.phu!.mau, vt ? MAU_DEN : MAU_TRANG, LECH_NHAN_PHU, [esc(p.so_thua)]).addTo(nhanLopPhu)
      } else if (map.hasLayer(l)) map.removeLayer(l)
    })
    const cg = el.querySelector<HTMLElement>('.bdk-chugiai')
    if (cg) {
      cg.innerHTML = ''
      Object.keys(MAU).forEach(tt => {
        if (tt === 'Đã xác minh' || tt === 'TDP khác') return        // chú giải không hiện 2 trạng thái này (12/12/2026, theo yêu cầu)
        const s = document.createElement('span')
        s.className = 'chip' + (CAI.an.indexOf(tt) >= 0 ? ' an' : ''); s.style.background = MAU[tt]!; s.style.color = chuTrenMau(MAU[tt]!)
        s.textContent = nhanTrangThaiThua(tt) + ': ' + (dem[tt] || 0); s.title = chu('bdo.bam_an_hien')
        s.onclick = () => { const i = CAI.an.indexOf(tt); if (i >= 0) CAI.an.splice(i, 1); else CAI.an.push(tt); ghi(); veLai() }
        cg.appendChild(s)
      })
    }
    // tất cả tờ đang bật mà tờ đang mở chưa đủ chỗ cho số thửa: ghi "Tờ N" giữa tờ như các tờ khác — phần tử DOM vì canvas của lớp tất
    // cả tờ nằm dưới lớp thửa của tờ đang mở
    if (!coNhan && D.khung) {
      const k = L.latLngBounds(D.khung), [w, h] = pxKhung(k)
      if (w >= O_SO_TO[0] && h >= O_SO_TO[1]) {
        L.marker(cacTo.get(toMo)?.tam ?? k.getCenter(), { interactive: false, keyboard: false, icon: L.divIcon({
          className: 'nhan-to', iconSize: O_NHAN_TO, iconAnchor: [O_NHAN_TO[0] / 2, O_NHAN_TO[1] / 2], html: '<span>' + esc(chu('bdo.to_so', { to: D.to })) + '</span>' }) }).addTo(nhanLop)
      }
    }
    const dk = el.querySelector('.lop-demkhac'); if (dk) dk.textContent = String(demKhac)
    capNhatSwipe()
  }
  function veTo() { if (D?.khung) map.fitBounds(D.khung, { padding: [LE_KHUNG_TO, LE_KHUNG_TO] }) }
  function timThua(soVao: string) {
    const tb = el.querySelector<HTMLElement>('.bdk-tb')!
    let so = (soVao || '').trim()
    if (noiBat) { const cu = noiBat; noiBat = null; if (map.hasLayer(cu)) cu.setStyle(kieuChinh(cu.feature)) }
    if (!so) { tb.textContent = ''; return }
    const tt = tachToThua(so), to = tt[0]; so = tt[1]
    if (to && D && String(to) !== String(D.to)) {                      // tờ khác → đổi tờ, tìm tiếp khi tờ mới mở (CAI.timSau)
      if (!D.ds_to.some(t => String(t) === String(to))) { tb.textContent = chu('bdo.khong_co_to', { to }); return }
      CAI.timSau = so; ghi(); tb.textContent = chu('bdo.dang_mo_to', { to }); goi.doiTo(String(to)); return
    }
    if (!so) { tb.textContent = ''; return }
    let tim: any = null
    lop.eachLayer((l: any) => { if (!tim && hienThi(l) && String(l.feature.properties.so_thua) === so) tim = l })
    if (!tim) {
      let timP: any = null
      lopPhu.eachLayer((l: any) => { if (!timP && hienThiPhu(l) && String(l.feature.properties.so_thua) === so) timP = l })
      if (timP) { map.fitBounds(timP.getBounds(), { padding: [LE_KHUNG_THUA, LE_KHUNG_THUA], maxZoom: Z_TOI_DA_THUA }); tb.textContent = chu('bdo.thua_chi_co_o', { thua: so, bo: BOI.phu!.ten }); return }
      tb.textContent = chu('bdo.khong_thay_thua', { thua: so }); return
    }
    noiBat = tim; tim.setStyle({ stroke: true, color: MAU_NOI_BAT, weight: DO_VIEN_NOI_BAT, fillColor: MAU_NOI_BAT, fillOpacity: MO_NOI_BAT }); tim.bringToFront()
    map.fitBounds(tim.getBounds(), { padding: [LE_KHUNG_THUA, LE_KHUNG_THUA], maxZoom: Z_TOI_DA_THUA })
    const p = tim.feature.properties; tb.textContent = chu('bdo.thua_chu_tt', { thua: so, chu: p.chu || chu('bdo.chua_co_chu'), trang_thai: nhanTrangThaiThua(p.trang_thai) })
  }

  // ---- lớp TẤT CẢ TỜ (ô Phạm vi Cả xã / thôn ở cột phải): mọi tờ của cách xem đang chọn, nằm dưới tờ đang mở (bản của tờ đang mở ở
  // lớp này không vẽ). Cả xã hàng chục nghìn thửa nên KHÔNG dựng đối tượng Leaflet cho từng thửa (bản đầu 13/11/2026 làm vậy: Cẩm Lý 56
  // nghìn L.Polygon — nạp lâu, mỗi lần phóng chiếu lại + vẽ từng thửa nên giật): một canvas tự vẽ, thửa của mỗi tờ gộp theo nhóm cùng
  // kiểu (trạng thái + màu + đã cập nhật) thành một Path2D ở hệ tọa độ cố định (px mức Z_GOC quanh gốc `goc`) — vẽ lại chỉ là đặt phép
  // biến đổi rồi tô / viền vài trăm đường, không chiếu lại đỉnh nào. Chuột tự dò (khung tờ → khung thửa → điểm trong đa giác), nhãn vẽ
  // thẳng lên canvas. Tô màu, ẩn trạng thái như lớp chính; nhìn xa thì viền mảnh rồi viền mang màu trạng thái
  // (vẫn thấy vùng màu cả xã). Nhãn theo chỗ trống: tờ đủ chỗ thì số thửa / tên chủ, không thì "Tờ N" giữa tờ. Bấm thửa → trang mở tờ
  // đó (giữ khung nhìn) và chọn thửa.
  interface ThuaVe { f: any; b: [number, number, number, number] }      // feature + khung kinh / vĩ độ (dò chuột)
  interface NhomVe { mau: string; tt: string; daCn: boolean; duong: Path2D }
  interface ToVe { d: ToTatCa; khung: L.LatLngBounds; tam: L.LatLng | null; thua: ThuaVe[]; nhom: NhomVe[] }
  const Z_GOC = 20, PX_GOC = 256 * 2 ** Z_GOC
  const cacTo = new Map<string, ToVe>()                  // khóa: địa bàn|cách xem:tờ
  const chuThichTc = L.tooltip({ direction: 'auto' })
  let goc: [number, number] | null = null                 // px thế giới mức Z_GOC của đỉnh đầu tiên: tọa độ đường vẽ nhỏ, đủ chính xác
  let gocLL: L.LatLng | null = null
  let toMo = ''                                           // khóa tờ đang mở (D)
  let roTc: { v: ToVe; t: ThuaVe } | null = null          // thửa đang rê chuột (viền vàng)
  let daTuongTac = false                                  // kéo / phóng / bấm từ lúc lớp bắt đầu nạp → xemTatCa không đổi khung nhìn
  let henVeTc = 0
  const khoaTc = (d: { dia_ban: string; to: string; cach?: string }) => d.dia_ban + '|' + khoaTo(d)
  map.on('movestart click', () => { daTuongTac = true })
  // viền theo mức phóng, nhãn tờ đang mở theo chỗ trống; tờ lẻ: phóng xong lọc lại nhãn xứ đồng theo px màn hình
  // (datDuLieu vẽ trước khi fitBounds tới tờ mới — không vẽ lại ở đây thì tờ rộng giữ bộ nhãn lọc theo khung cũ)
  map.on('zoomend', () => {
    if (cacTo.size) veLai()
    else if (CAI.xuDong) { const vt = nenToi(); veXuDong(vt ? MAU_TRANG : MAU_DEN, vt ? MAU_DEN : MAU_TRANG) }
  })
  const bacVien = () => { const z = map.getZoom(); return z >= Z_VIEN_DU ? 2 : z >= Z_VIEN_MANH ? 1 : 0 }
  /** Kiểu của lớp chính (kieu) theo mức phóng — luôn ghi đủ stroke vì setStyle gộp vào kiểu cũ. Nhìn xa (thửa vài px): chỉ tô, đậm
   *  hơn, không viền — viền trắng phủ kín màu, và viền hàng trăm nghìn cạnh là phần vẽ đắt nhất. */
  function kieuTc(f: any): L.PathOptions {
    const k = kieu(f), b = bacVien()
    return b === 2 ? { ...k, stroke: true } : b === 1 ? { ...k, stroke: true, weight: DO_VIEN_TAT_CA_MANH }
      : { ...k, stroke: false, fillOpacity: Math.min(1, (k.fillOpacity ?? 0) + MO_TANG_TAT_CA) }
  }
  /** Kiểu thửa của tờ đang mở: tất cả tờ đang bật thì viền theo mức phóng như lớp kia (nhìn cả xã tờ đang mở không thành ô trắng). */
  function kieuChinh(f: any): L.PathOptions { return cacTo.size ? kieuTc(f) : { ...kieu(f), stroke: true } }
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
  // Mercator của Leaflet (EPSG:3857) ở mức Z_GOC, trừ gốc — viết thẳng, không cấp phát đối tượng cho từng đỉnh
  const toaX = (lon: number) => PX_GOC * (lon / 360 + 0.5) - goc![0]
  const toaY = (lat: number) => PX_GOC * (0.5 - Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) / (2 * Math.PI)) - goc![1]
  function duongVong(d: Path2D, vong: number[][]) {
    for (let i = 0; i < vong.length; i++) {
      const q = vong[i]!
      if (i) d.lineTo(toaX(q[0]!), toaY(q[1]!)); else d.moveTo(toaX(q[0]!), toaY(q[1]!))
    }
    d.closePath()
  }
  function dungNhom(v: ToVe) {
    const theo = new Map<string, NhomVe>()
    for (const t of v.thua) {
      const p = t.f.properties, k = p.trang_thai + '\u0001' + p.mau + '\u0001' + (p.da_cap_nhat ? 1 : 0)
      let g = theo.get(k)
      if (!g) theo.set(k, g = { mau: p.mau, tt: p.trang_thai, daCn: !!p.da_cap_nhat, duong: new Path2D() })
      for (const vong of t.f.geometry.coordinates) duongVong(g.duong, vong)
    }
    v.nhom = [...theo.values()]
  }
  function dungToTc(d: ToTatCa): ToVe {
    const thua: ThuaVe[] = []
    let n = 0, la = 0, lo = 0, x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
    for (const f of d.chinh.features) {
      const vong: number[][] = f.geometry?.type === 'Polygon' ? f.geometry.coordinates[0] ?? [] : []
      if (!vong.length) continue
      if (!goc) { gocLL = L.latLng(vong[0]![1]!, vong[0]![0]!); goc = [0, 0]; goc = [Math.round(toaX(gocLL.lng)), Math.round(toaY(gocLL.lat))] }
      let a0 = Infinity, b0 = Infinity, a1 = -Infinity, b1 = -Infinity
      for (const q of vong) {
        if (q[0]! < a0) a0 = q[0]!
        if (q[0]! > a1) a1 = q[0]!
        if (q[1]! < b0) b0 = q[1]!
        if (q[1]! > b1) b1 = q[1]!
      }
      thua.push({ f, b: [a0, b0, a1, b1] })
      x0 = Math.min(x0, a0); y0 = Math.min(y0, b0); x1 = Math.max(x1, a1); y1 = Math.max(y1, b1)
      const p = f.properties
      if (typeof p.tam_lat === 'number' && typeof p.tam_lon === 'number') { n++; la += p.tam_lat; lo += p.tam_lon }
    }
    const khung = thua.length ? L.latLngBounds([y0, x0], [y1, x1]) : L.latLngBounds([])
    const v: ToVe = { d, khung, tam: n ? L.latLng(la / n, lo / n) : khung.isValid() ? khung.getCenter() : null, thua, nhom: [] }
    dungNhom(v)
    return v
  }
  function hienTc(p: ThuocTinh) { return CAI.an.indexOf(p.trang_thai) < 0 }

  // canvas của lớp: mượn khung của L.Renderer (đặt chỗ theo khung nhìn + lề, co giãn theo lúc phóng có hoạt ảnh), phần vẽ tự làm
  const lopTc: any = new ((L.Renderer as any).extend({
    options: { padding: LE_TAT_CA },
    _initContainer(this: any) {
      const c = this._container = document.createElement('canvas')
      c.style.pointerEvents = 'none'                       // chuột dò ở sự kiện của bản đồ (reTc / bamTc)
      this._ctx = c.getContext('2d')
    },
    _destroyContainer(this: any) { L.DomUtil.remove(this._container); delete this._container; delete this._ctx },
    _updatePaths() { /* không có đường nào của Leaflet */ },
    _update(this: any) {
      if (this._map._animatingZoom && this._bounds) return
      // kéo bản đồ mà khung nhìn còn nằm trọn trong phần đã vẽ (cùng mức phóng): giữ nguyên canvas — nhìn cả xã mỗi lần vẽ là hàng chục
      // nghìn thửa, không vẽ lại sau từng lần kéo ngắn
      const b = this._bounds, kt0 = this._map.getSize(), g0 = this._map.containerPointToLayerPoint([0, 0])
      if (b && this._zoom === this._map.getZoom() && g0.x >= b.min.x && g0.y >= b.min.y && g0.x + kt0.x <= b.max.x && g0.y + kt0.y <= b.max.y) return
      ;(L.Renderer.prototype as any)._update.call(this)
      const kt = this._bounds.getSize(), c = this._container as HTMLCanvasElement, m = tiLeTc()
      L.DomUtil.setPosition(c, this._bounds.min)
      c.width = Math.round(m * kt.x); c.height = Math.round(m * kt.y)
      c.style.width = kt.x + 'px'; c.style.height = kt.y + 'px'
      veTc()
    },
  }))({ pane: 'pTatCa' })
  const tiLeTc = () => Math.min(window.devicePixelRatio || 1, TI_LE_DIEM_ANH_TOI_DA)
  function xinVeTc() { if (!henVeTc) henVeTc = requestAnimationFrame(() => { henVeTc = 0; veTc() }) }
  function chuTc(ctx: CanvasRenderingContext2D, chu: string, x: number, y: number) { ctx.strokeText(chu, x, y); ctx.fillText(chu, x, y) }
  function veTc() {
    const ctx: CanvasRenderingContext2D | null | undefined = lopTc._ctx, kh = lopTc._bounds, c: HTMLCanvasElement | undefined = lopTc._container
    if (henVeTc) { cancelAnimationFrame(henVeTc); henVeTc = 0 }   // lần vẽ này thay cho lần đang hẹn (phóng: zoomend hẹn, moveend vẽ)
    if (!ctx || !kh || !c || !lopTc._map) return
    const m = tiLeTc()
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, c.width, c.height)
    if (!cacTo.size || !goc || !gocLL) return
    const s = 2 ** (map.getZoom() - Z_GOC), o = map.latLngToLayerPoint(gocLL), dx = o.x - kh.min.x, dy = o.y - kh.min.y
    const vung = L.latLngBounds(map.layerPointToLatLng(kh.min), map.layerPointToLatLng(kh.max))
    const hien: [string, ToVe][] = []
    ctx.setTransform(m * s, 0, 0, m * s, m * dx, m * dy)
    ctx.lineJoin = 'round'
    for (const kv of cacTo) {
      const [k, v] = kv
      if (!v.khung.isValid() || !v.khung.intersects(vung)) continue
      hien.push(kv)
      if (k === toMo) continue                              // tờ đang mở vẽ ở lớp chính
      for (const g of v.nhom) {
        if (CAI.an.indexOf(g.tt) >= 0) continue
        const kg = kieuTc({ properties: { mau: g.mau, trang_thai: g.tt, da_cap_nhat: g.daCn } })
        ctx.globalAlpha = kg.fillOpacity ?? 0
        ctx.fillStyle = kg.fillColor ?? MAU_TRANG
        ctx.fill(g.duong)
        if (kg.stroke === false) continue
        ctx.globalAlpha = 1
        ctx.strokeStyle = kg.color ?? MAU_BO_CHINH
        ctx.lineWidth = (kg.weight ?? 1) / s
        ctx.setLineDash(kg.dashArray ? String(kg.dashArray).split(/[ ,]+/).map(x => Number(x) / s) : [])
        ctx.stroke(g.duong)
      }
    }
    ctx.globalAlpha = 1
    ctx.setLineDash([])
    // nhãn: px màn hình (cỡ chữ không theo mức phóng)
    ctx.setTransform(m, 0, 0, m, 0, 0)
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    const vt = nenToi(), tay = vung.getWest(), dong = vung.getEast(), nam = vung.getSouth(), bac = vung.getNorth()
    const choTruoc: { x: number; y: number; w: number; h: number }[] = []   // hộp nhãn "Tờ N" + xứ đồng tờ đang mở: nhãn xứ đồng tờ khác không chồng lên
    for (const [k, v] of hien) {
      if (duChoSoThua(v.khung, v.thua.length)) {
        if (k === toMo || (!CAI.nhan && !CAI.ten)) continue  // tờ đang mở có nhãn riêng (veLai)
        ctx.lineWidth = DO_VIEN_NHAN
        ctx.strokeStyle = vt ? MAU_VIEN_NHAN_TOI : MAU_VIEN_NHAN_SANG
        ctx.fillStyle = vt ? MAU_TRANG : MAU_DEN
        for (const t of v.thua) {
          const p = t.f.properties
          if (p.tam_lon < tay || p.tam_lon > dong || p.tam_lat < nam || p.tam_lat > bac || !hienTc(p)) continue
          const so = CAI.nhan && p.so_thua !== '' && p.so_thua !== null ? String(p.so_thua) : ''
          const ten = CAI.ten && p.chu && p.trang_thai !== 'TDP khác' ? String(p.chu) : ''
          if (!so && !ten) continue
          const x = toaX(p.tam_lon) * s + dx, y = toaY(p.tam_lat) * s + dy
          if (so) { ctx.font = PHONG_SO_THUA; chuTc(ctx, so, x, ten ? y - LECH_SO_THUA : y) }
          if (ten) { ctx.font = PHONG_TEN_CHU; chuTc(ctx, ten, x, so ? y + LECH_TEN_CHU : y) }
        }
      } else if (k !== toMo && v.tam && v.tam.lng >= tay && v.tam.lng <= dong && v.tam.lat >= nam && v.tam.lat <= bac) {
        const [w, h] = pxKhung(v.khung)
        if (w < O_SO_TO[0] || h < O_SO_TO[1]) continue
        const nhanTo = chu('bdo.to_so', { to: v.d.to }), x = toaX(v.tam.lng) * s + dx, y = toaY(v.tam.lat) * s + dy
        ctx.font = PHONG_NHAN_TO
        const r = ctx.measureText(nhanTo).width / 2 + LE_NHAN_TO
        ctx.fillStyle = MAU_NEN_NHAN_TO
        ctx.beginPath()
        if (ctx.roundRect) ctx.roundRect(x - r, y - CAO_NHAN / 2, 2 * r, CAO_NHAN, BO_GOC_NHAN_TO); else ctx.rect(x - r, y - CAO_NHAN / 2, 2 * r, CAO_NHAN)
        ctx.fill()
        ctx.fillStyle = MAU_TRANG
        ctx.fillText(nhanTo, x, y)
        choTruoc.push({ x, y, w: 2 * r, h: CAO_NHAN })
      }
    }
    // nhãn xứ đồng của các tờ khác (#1079): trước đây bật "Hiện xứ đồng" ở phạm vi Cả xã/thôn/bộ chỉ tờ đang mở có nhãn.
    // Vẽ cả khi tờ chưa đủ chỗ cho số thửa (nhìn xa tên xứ đồng là mốc định hướng), lọc chồng nhau + tránh "Tờ N" (locNhanXuDong).
    if (CAI.xuDong) {
      for (const e of D?.xu_dong || []) {
        choTruoc.push({ x: toaX(e.tam[0]) * s + dx, y: toaY(e.tam[1]) * s + dy, w: e.ten.length * CO_CHU_XU_DONG * TI_LE_RONG_XU_DONG + LE_XU_DONG, h: CAO_NHAN })
      }
      const ung: { ten: string; x: number; y: number }[] = []
      for (const [k, v] of hien) {
        if (k === toMo) continue                          // tờ đang mở: nhãn DOM riêng (veXuDong)
        for (const e of v.d.xu_dong || []) {
          if (e.tam[0] < tay || e.tam[0] > dong || e.tam[1] < nam || e.tam[1] > bac) continue
          ung.push({ ten: e.ten, x: toaX(e.tam[0]) * s + dx, y: toaY(e.tam[1]) * s + dy })
        }
      }
      ctx.lineWidth = DO_VIEN_NHAN
      ctx.strokeStyle = vt ? MAU_VIEN_NHAN_TOI : MAU_VIEN_NHAN_SANG
      ctx.fillStyle = vt ? MAU_TRANG : MAU_DEN
      ctx.font = PHONG_XU_DONG
      for (const e of locNhanXuDong(ung, CO_CHU_XU_DONG, choTruoc)) chuTc(ctx, e.ten, e.x, e.y)
    }
  }
  // ---- chuột trên lớp tất cả tờ: sự kiện của bản đồ (canvas không nhận chuột); phần tử tương tác khác (thửa tờ đang mở, bộ phụ, nút) đi trước
  function timTc(ll: L.LatLng) {
    const x = ll.lng, y = ll.lat
    let kq: { v: ToVe; t: ThuaVe } | null = null
    for (const [k, v] of cacTo) {
      if (k === toMo || !v.khung.isValid() || !v.khung.contains(ll)) continue
      for (const t of v.thua) {
        const b = t.b
        if (x < b[0] || x > b[2] || y < b[1] || y > b[3] || !hienTc(t.f.properties)) continue
        if (diemTrongDaGiac(x, y, t.f.geometry.coordinates[0])) kq = { v, t }
      }
    }
    return kq
  }
  function ngoaiLopTc(e: L.LeafletMouseEvent) {
    const dich = e.originalEvent?.target as Element | null
    return !!dich?.closest?.('.leaflet-interactive, .leaflet-control')
  }
  // viền vàng của thửa đang rê: một đa giác SVG riêng (pane bộ phụ — trên canvas) nên rê chuột không phải vẽ lại cả canvas
  const vienRo = L.polygon([], { renderer: L.svg({ pane: 'pPhu' }), pane: 'pPhu', interactive: false, fill: false, color: MAU_RE, weight: DO_VIEN_NOI_BAT } as any)
  function boRo() {
    if (roTc) { roTc = null; el.style.cursor = ''; map.removeLayer(vienRo) }
    map.closeTooltip(chuThichTc)
  }
  map.on('mousemove', (e: L.LeafletMouseEvent) => {
    if (!cacTo.size) return
    const moi = !(map.dragging as any).moving() && !ngoaiLopTc(e) ? timTc(e.latlng) : null
    if (!moi) { boRo(); return }
    if (moi.t !== roTc?.t) {
      roTc = moi
      el.style.cursor = 'pointer'
      chuThichTc.setContent(moTa(moi.t.f.properties, '', { chinh: moi.v.d.bo.chinh, phu: null }))
      vienRo.setLatLngs(L.GeoJSON.coordsToLatLngs(moi.t.f.geometry.coordinates, 1) as L.LatLng[][]).addTo(map)
    }
    chuThichTc.setLatLng(e.latlng)
    if (!map.hasLayer(chuThichTc)) map.openTooltip(chuThichTc)
  })
  map.on('mouseout', boRo)
  map.on('click', (e: L.LeafletMouseEvent) => {
    if (!cacTo.size || ngoaiLopTc(e)) return
    const k = timTc(e.latlng)
    if (k) goi.chonThua(k.t.f.properties, 'tat_ca')
  })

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
    CAI.swipeX = Math.min(VUOT_SO_SANH_TOI_DA, Math.max(VUOT_SO_SANH_TOI_THIEU, x / mc.width * 100)); capNhatSwipe()
  }
  const diChuot = (ev: any) => { if (keo) datSwipe(ev) }
  const thaChuot = () => { if (keo) { keo = false; map.dragging.enable(); ghi() } }
  function taoSwipe() {
    const c = map.getContainer()
    if (swipeDiv) swipeDiv.remove()
    swipeDiv = document.createElement('div'); swipeDiv.className = 'swipe'; swipeDiv.style.display = 'none'
    swipeDiv.innerHTML = '<div class="thanh-keo"></div><div class="num">⇔</div>'
      + '<div class="nhan trai" style="background:' + esc(BOI.phu ? BOI.phu.mau : MAU_BO_PHU_THIEU) + '">' + esc(BOI.phu ? BOI.phu.ten : '') + '</div>'
      + '<div class="nhan phai" style="background:' + MAU_BO_CHINH + '">' + esc(BOI.chinh.ten) + '</div>'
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
  }
  const Bang = L.Control.extend({
    options: { position: 'topright' },
    onAdd() {
      const d = L.DomUtil.create('div', 'bdk')
      d.innerHTML = '<div class="thanh">'
        + '<div class="tim kinh"><input type="text" class="bdk-tim" aria-label="' + esc(chu('bdo.tim_thua')) + '" placeholder="' + esc(chu('bdo.tim_goi_y')) + '">' + SVG.kinhLup + '</div>'
        + '<button class="nut-tron kinh nut-caidat" title="' + esc(chu('bdo.cai_dat_ban_do')) + '">' + SVG.caiDat + '</button></div>'
        + '<div class="tb bdk-tb"></div>'
        + '<div class="ds-ten kinh bdk-ds" hidden></div>'
        + '<div class="bang kinh">'
        + '<label style="margin-top:0" class="bdk-nhan-mau"></label><select class="bdk-mau" aria-label="' + esc(chu('bdo.mau_trang_thai')) + '"><option value="to">' + esc(chu('bdo.to_trong_thua')) + '</option><option value="vien">' + esc(chu('bdo.vien_thua')) + '</option><option value="tat">' + esc(chu('bdo.tat')) + '</option></select>'
        + '<div class="bdk-chugiai" style="margin-top:var(--gtdd-khoang-4)"></div>'
        + '<label class="hang" style="margin-top:var(--gtdd-khoang-8)"><input type="checkbox" class="bdk-nhan"> ' + esc(chu('bdo.hien_so_thua')) + '</label>'
        + '<label class="hang" style="margin-top:var(--gtdd-khoang-4)"><input type="checkbox" class="bdk-ten"> ' + esc(chu('bdo.hien_ten_chu')) + '</label>'
        + '<label class="hang" style="margin-top:var(--gtdd-khoang-4)"><input type="checkbox" class="bdk-xudong"> ' + esc(chu('bdo.hien_xu_dong')) + '</label>'
        + '<div class="chu-phu-ban-do" style="margin-top:var(--gtdd-khoang-6)">' + esc(chu('bdo.vien_dut')) + '</div>'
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
        '<div class="lop-dong" data-bo="' + ma + '"><button class="mat" title="' + esc(chu('bdo.an_hien')) + '"></button>'
        + '<span class="o-mau" style="background:' + esc(mau) + '"></span><span class="ten">' + esc(ten) + '</span><span class="dem">' + esc(chu('bdo.n_thua', { n })) + ghiChu + '</span></div>'
      d.innerHTML = '<div class="leaflet-bar"><a href="#" class="lop-nut" title="' + esc(chu('bdo.lop_ban_do')) + '">' + SVG.lopBo + '</a></div>'
        + '<div class="lop-hop">'
        + '<div style="font-weight:var(--gtdd-dam-600);margin-bottom:var(--gtdd-khoang-2)">' + esc(chu('bdo.bo_ban_do')) + '</div>'
        + dong('chinh', BOI.chinh.ten, MAU_BO_CHINH, D ? D.chinh.features.length : 0, esc(chu('bdo.bo_chinh_ghi')))
        + (BOI.phu ? dong('phu', BOI.phu.ten, BOI.phu.mau, D ? D.phu.features.length : 0, esc(chu('bdo.chi_vien')))
          + '<label class="hang"><input type="checkbox" class="lop-nhanphu"> ' + esc(chu('bdo.so_thua_cua_bo', { bo: BOI.phu.ten })) + '</label><hr>'
          + '<label class="hang"><input type="checkbox" class="lop-chikhac"> ' + esc(chu('bdo.chi_thua_khac')) + ' (<span class="lop-demkhac">0</span>)</label>'
          + '<label class="hang"><input type="checkbox" class="lop-swipe"> ' + esc(chu('bdo.gat_so_sanh', { phu: BOI.phu.ten, chinh: BOI.chinh.ten })) + '</label>'
          : '<div class="chu-phu-ban-do" style="margin-top:var(--gtdd-khoang-4)">' + esc(chu('bdo.chua_bo_hai_so')) + '<br>' + esc(chu('bdo.them_bo_o_quan_tri')) + '</div>')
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
      d.innerHTML = '<div class="leaflet-bar"><a href="#" class="lbd-nut" title="' + esc(chu('bdo.loai_ban_do')) + '">' + SVG.lop + '</a></div>'
        + '<div class="lbd-hop">' + NEN.map(n => {
          const anh = tileMau(n)
          // ảnh mẫu của lớp gui_goc là thẻ img (ảnh nền CSS không đặt được referrerpolicy)
          const trong = anh && n.gui_goc ? '<img src="' + esc(anh) + '" referrerpolicy="' + GUI_GOC + '" alt="">' : ''
          return '<div class="lbd-muc" data-ten="' + esc(n.ten) + '"><div class="lbd-anh"' + (anh && !n.gui_goc ? ' style="background-image:url(' + esc(anh) + ')"' : '')
            + '>' + trong + '</div><div>' + esc(chu(n.khoa)) + '</div></div>'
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

  function dongHop() {
    if (hopNen) hopNen.classList.remove('mo')
    if (hopLop) hopLop.classList.remove('mo')
  }
  map.on('click', (e: L.LeafletMouseEvent) => { dongHop(); diemBam = e.latlng })

  // ---- la bàn góc trên-trái (17/12/2026, người dùng: "thêm 1 cái la bàn chỉ hướng vào góc trái"): Leaflet không xoay bản đồ nên
  // hướng Bắc luôn ở trên — mũi tên + chữ B như bản in tờ (in-to.ts .in-bac), đặt trên cùng cột trái, trước thanh nút
  const LaBan = L.Control.extend({
    options: { position: 'topleft' },
    onAdd() {
      const d = L.DomUtil.create('div', 'bdk-la-ban kinh')
      d.title = chu('bdo.huong_bac')
      d.setAttribute('role', 'img')
      d.setAttribute('aria-label', chu('bdo.la_ban'))
      d.innerHTML = '<svg viewBox="0 0 24 36" aria-hidden="true"><path d="M12 2 L20 26 L12 21 L4 26 Z"/>'
        + '<text x="12" y="35" text-anchor="middle">' + esc(chu('bdo.chu_bac')) + '</text></svg>'
      L.DomEvent.disableClickPropagation(d)
      return d
    },
  })
  map.addControl(new LaBan())

  // ---- thanh 4 nút góc trên-trái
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
    if (muc) map.fitBounds(muc, { padding: [LE_KHUNG_THUA, LE_KHUNG_THUA], maxZoom: Z_TOI_DA_THUA })
  }
  const Nut = L.Control.extend({
    options: { position: 'topleft' },
    onAdd() {
      const bar = L.DomUtil.create('div', 'leaflet-bar')
      function nut(khoa: string, svg: string, tieuDe: string, hanh: () => void) {
        const a = L.DomUtil.create('a', '', bar) as HTMLAnchorElement
        a.href = '#'; a.title = tieuDe; a.innerHTML = svg
        a.style.cssText = 'width:var(--gtdd-khoang-30);height:var(--gtdd-khoang-30)'
        L.DomEvent.on(a, 'click', ev => { L.DomEvent.stop(ev); hanh() })
        nutBar[khoa] = a
      }
      nut('full', SVG.full, chu('bdo.nut_toan_man'), () => datFull(!CAI.full))
      nut('cot', SVG.bang, chu('bdo.nut_bang_thua'), () => { CAI.cot = !CAI.cot; ghi(); if (CAI.full) datFull(true) })
      nut('to', SVG.to, chu('bdo.phim_ve_to'), veTo)
      nut('thua', SVG.thua, chu('bdo.phim_ve_thua'), veThuaVuaBam)
      nut('in', SVG.may_in, chu('bdo.nut_in_to'), () => goi.moIn())
      return bar
    },
  })
  map.addControl(new Nut())
  let ctlLop = new LopBo()
  let ctlNen = new LoaiBanDo()
  map.addControl(ctlLop)
  map.addControl(ctlNen)
  L.control.scale({ imperial: false, metric: true }).addTo(map)

  // ---- toàn màn hình: lớp bdk-full / bdk-full-cot trên <html>; trang ghim bản đồ + cột phải (ban-do.css), hiện nút × của cột
  function datFull(bat: boolean) {
    CAI.full = !!bat; ghi()
    const goc = document.documentElement
    goc.classList.toggle('bdk-full', !!bat); goc.classList.toggle('bdk-full-cot', !!(bat && CAI.cot))
    nutBar.full?.classList.toggle('bat', !!bat)
    nutBar.cot?.classList.toggle('bat', !!(bat && CAI.cot))
    goi.full(!!bat, !!(bat && CAI.cot))
    setTimeout(() => { map.invalidateSize(); capNhatSwipe() }, TRE_CAP_NHAT_BAN_DO_MS)
  }

  // ---- phím tắt (chỉ khi bản đồ đang hiện và không gõ trong ô nhập)
  function phim(ev: KeyboardEvent, trongO: boolean): boolean {
    if (ev.key === 'Escape') {
      dongHop(); anDs()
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
    else if (k === 'x' || k === 'X') { CAI.xuDong = !CAI.xuDong; q<HTMLInputElement>('.bdk-xudong')!.checked = CAI.xuDong; ghi(); veLai() }
    else if (k === 's' || k === 'S') { CAI.bang = !CAI.bang; ghi(); veBang() }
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
  const cbXuDong = el.querySelector<HTMLInputElement>('.bdk-xudong')!
  selMau.value = CAI.mau; cbNhan.checked = !!CAI.nhan; cbTen.checked = !!CAI.ten; cbXuDong.checked = !!CAI.xuDong
  selMau.onchange = () => { CAI.mau = selMau.value; ghi(); veLai() }
  cbNhan.onchange = () => { CAI.nhan = cbNhan.checked; ghi(); veLai() }
  cbTen.onchange = () => { CAI.ten = cbTen.checked; ghi(); veLai() }
  cbXuDong.onchange = () => { CAI.xuDong = cbXuDong.checked; ghi(); veLai() }
  // ---- tìm theo tên chủ (14/11/2026): gõ chữ → danh sách thửa của chủ đó ở cả xã (máy chủ, Bước 1 + tên đã quy chủ), bấm dòng → mở thửa
  const dsDiv = el.querySelector<HTMLElement>('.bdk-ds')!
  let kqTen: KetQuaTimChu['ds'] = [], kqXd: NonNullable<KetQuaTimChu['xu_dong']> = [], dongChon = -1, lanTen = 0, henTen = 0
  let xdCho: { to: string; tam: [number, number] } | null = null
  function datO(v: string) { if (dsDiv.hidden) oTim.value = v }               // danh sách tên đang mở: giữ chữ người dùng gõ
  function anDs() { lanTen++; window.clearTimeout(henTen); dsDiv.hidden = true; dsDiv.innerHTML = ''; kqTen = []; kqXd = []; dongChon = -1 }
  function moDuoc(t: string) { return !!D && D.ds_to.some(x => String(x) === String(t)) }
  function veDs(dau: string) {
    dsDiv.innerHTML = '<div class="ds-dau">' + esc(dau) + '</div>' + kqXd.map((r, i) => '<button type="button" class="ds-dong'
      + (i === dongChon ? ' chon' : '') + (moDuoc(r.to) ? '' : ' khong') + '" data-i="' + i + '"><b>' + esc(r.ten)
      + '</b><span>' + esc(chu('bdo.xu_dong_to', { to: r.to })) + (moDuoc(r.to) ? '' : esc(chu('bdo.to_chua_co_ban_do'))) + '</span></button>').join('')
      + kqTen.map((r, j) => { const i = j + kqXd.length; return '<button type="button" class="ds-dong'
      + (i === dongChon ? ' chon' : '') + (moDuoc(r.to) ? '' : ' khong') + '" data-i="' + i + '"><b>' + esc(chu('bdo.to_thua', { to: r.to, thua: r.thua }))
      + '</b><span>' + esc([r.chu || chu('rs.chua_co_ten'), r.dien_tich ? soVn(String(r.dien_tich)) + ' m²' : '', r.loai_dat].filter(Boolean).join(' · '))
      + (moDuoc(r.to) ? '' : esc(chu('bdo.to_chua_co_ban_do'))) + '</span></button>' }).join('')
    dsDiv.hidden = false
    dsDiv.querySelector('.ds-dong.chon')?.scrollIntoView({ block: 'nearest' })
  }
  function chonDong(i: number) {
    const xd = kqXd[i], r = kqTen[i - kqXd.length]
    if (!xd && !r) return
    dongChon = i
    dsDiv.querySelectorAll('.ds-dong').forEach((b, j) => b.classList.toggle('chon', j === i))
    const tb = el.querySelector<HTMLElement>('.bdk-tb')!
    const to = String((xd || r).to)
    if (!moDuoc(to)) { tb.textContent = chu('bdo.to_chua_co_ban_do2', { to }); return }
    tb.textContent = ''
    if (xd) {
      if (!CAI.xuDong) { CAI.xuDong = true; cbXuDong.checked = true; ghi() }
      if (D && String(D.to) === to) { veLai(); map.setView([xd.tam[1], xd.tam[0]], Math.max(map.getZoom(), Z_MAC_DINH)) }
      else { xdCho = { to, tam: xd.tam }; goi.doiTo(to) }
      return
    }
    goi.moThua(to, r.ma)
  }
  dsDiv.onclick = ev => { const b = (ev.target as HTMLElement).closest<HTMLElement>('.ds-dong'); if (b) chonDong(Number(b.dataset.i)) }
  async function timTen(q: string) {
    const lan = ++lanTen
    window.clearTimeout(henTen)
    const tb = el.querySelector<HTMLElement>('.bdk-tb')!
    if (noiBat) timThua('')
    tb.textContent = chu('vo.dang_tim')
    let kq: KetQuaTimChu
    try { kq = await goi.timChu(q) } catch { if (lan === lanTen) tb.textContent = chu('bdo.khong_tim_duoc'); return }
    if (lan !== lanTen) return
    tb.textContent = kq.loi || (!kq.co_buoc_1 ? chu('bdo.chua_ket_qua_buoc1') : '')
    kqTen = kq.ds; kqXd = kq.xu_dong || []; dongChon = -1
    if (!kq.ds.length && !kqXd.length) { dsDiv.hidden = true; dsDiv.innerHTML = ''; if (!tb.textContent) tb.textContent = chu('bdo.khong_thay_chu', { ten: q.trim() }); return }
    veDs([kqXd.length ? chu('bdo.n_xu_dong', { n: kqXd.length }) : '', kq.tong > kq.ds.length ? chu('bdo.thua_dau', { n: kq.ds.length, tong: kq.tong }) : chu('bdo.n_thua', { n: kq.tong })].filter(Boolean).join(' · '))
  }
  oTim.onkeydown = ev => {
    if (!dsDiv.hidden && (kqTen.length + kqXd.length) && (ev.key === 'ArrowDown' || ev.key === 'ArrowUp')) {
      ev.preventDefault()
      chonDong(Math.max(0, Math.min(kqTen.length + kqXd.length - 1, dongChon + (ev.key === 'ArrowDown' ? 1 : -1))))
      return
    }
    if (ev.key !== 'Enter') return
    if (laTimTen(oTim.value)) { if (!dsDiv.hidden && dongChon >= 0) chonDong(dongChon); else void timTen(oTim.value) } else { anDs(); timThua(oTim.value) }
  }
  oTim.oninput = () => {
    if (laTimTen(oTim.value)) { window.clearTimeout(henTen); const q = oTim.value; henTen = window.setTimeout(() => { if (q.trim().length >= 2) void timTen(q) }, TRE_TIM_TEN_MS); return }
    anDs()
    if (!oTim.value) timThua('')
  }
  if (CAI.full) datFull(true); else document.documentElement.classList.remove('bdk-full', 'bdk-full-cot')

  function datDuLieu(d: DuLieuTo) {
    const toCu = D ? `${D.dia_ban}|${khoaTo(D)}` : ''
    D = d
    toMo = khoaTc(d)                                                // lớp tất cả tờ không vẽ bản của tờ này (veLai → xinVeTc)
    if (roTc && khoaTc(roTc.v.d) === toMo) boRo()                   // thửa đang rê thuộc tờ vừa mở: giờ là thửa của lớp chính
    // màu bộ đọc từ bo_ban_do.json (sửa tay được) vào thuộc tính style / CSS: chỉ nhận #rrggbb
    const mau = (m: string) => (/^#[0-9a-fA-F]{6}$/.test(m) ? m : MAU_KHONG_HOP_LE)
    BOI = { chinh: { ...d.bo.chinh, mau: mau(d.bo.chinh.mau) }, phu: d.bo.phu ? { ...d.bo.phu, mau: mau(d.bo.phu.mau) } : null }
    MAU = d.mau_trang_thai
    // tờ không có bộ phụ: gạt / lọc khác nhau không tác dụng (mọi chỗ dùng đều xét BOI.phu) nhưng KHÔNG ghi tắt vào lựa chọn đã lưu —
    // bản Streamlit ép tắt rồi lưu luôn, quay lại tờ có bộ phụ thì đã mất (06 B.33)
    el.querySelector('.bdk-nhan-mau')!.textContent = chu('bdo.mau_trang_thai_bo', { bo: BOI.chinh.ten })
    dungLop()
    map.removeControl(ctlLop); ctlLop = new LopBo(); map.addControl(ctlLop)
    map.removeControl(ctlNen); ctlNen = new LoaiBanDo(); map.addControl(ctlNen)
    danhDauNen(); veLop(); taoSwipe()
    if (!lopNen && !toCu) datNen(); else veLai()
    const toMoi = `${d.dia_ban}|${khoaTo(d)}` !== toCu
    veKhiCoCo(() => {
      if (CAI.timSau && toMoi) {                                   // vừa đổi tờ từ ô tìm "tờ_thửa" → tìm tiếp thửa đó
        const ts = CAI.timSau; delete CAI.timSau; ghi(); datO(d.to + '_' + ts); timThua(ts)
      } else if (xdCho && String(xdCho.to) === String(d.to)) {
        const tam = xdCho.tam; xdCho = null; map.setView([tam[1], tam[0]], Math.max(map.getZoom(), Z_MAC_DINH))
      } else if (timCho && String(timCho.to) === String(d.to)) {
        const t = timCho.thua; timCho = null; datO(d.to + '_' + t); timThua(t)
      } else if (toMoi) {
        if (dsDiv.hidden) { oTim.value = ''; el.querySelector<HTMLElement>('.bdk-tb')!.textContent = '' }
        if (d.giu_khung) ghiKhung()                                // bấm thửa của tờ này ở lớp tất cả tờ: đứng yên, nhớ khung cho tờ mới
        else if (CAI.view && String(CAI.view.to) === khoaTo(d)) map.setView([CAI.view.lat, CAI.view.lng], CAI.view.z)
        else veTo()
      }
    })
    setTimeout(capNhatSwipe, TRE_QUET_BAN_DO_MS)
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
        if (roTc?.v === v) boRo()
        cacTo.delete(k)
      }
      if (!cacTo.size) {                                            // lớp bắt đầu nạp (lại): gốc tọa độ mới, tính tương tác từ đây
        goc = null
        if (moi.size) daTuongTac = false
      }
      for (const [k, d] of moi) if (!cacTo.has(k)) cacTo.set(k, dungToTc(d))
      const bat = cacTo.size > 0
      if (bat && !map.hasLayer(lopTc)) map.addLayer(lopTc)
      if (!bat && map.hasLayer(lopTc)) { boRo(); map.removeLayer(lopTc) }
      if (bat !== batTruoc) veLai()                                 // bật / tắt lớp: nhãn tờ đang mở theo luật chỗ trống / như cũ
      else xinVeTc()                                                // thêm tờ trong lúc nạp: chỉ lớp này
    },
    xemTatCa() {
      if (daTuongTac) return
      const b = L.latLngBounds([])
      cacTo.forEach(v => { if (v.khung.isValid()) b.extend(v.khung) })
      if (b.isValid()) veKhiCoCo(() => map.fitBounds(b, { padding: [LE_KHUNG_TO, LE_KHUNG_TO] }))
    },
    datDangNap(cau) {
      window.clearTimeout(henNap)
      dangNap.textContent = cau
      if (!cau) dangNap.hidden = true
      else henNap = window.setTimeout(() => { dangNap.hidden = false }, TRE_HIEN_DANG_NAP_MS)
    },
    timKhiMo(to, thua) {
      if (D && String(D.to) === String(to)) veKhiCoCo(() => { datO(to + '_' + thua); timThua(thua) }); else timCho = { to, thua }
    },
    vaThua(ma, p) {
      lop.eachLayer((l: any) => {
        if (l.feature.properties.ma_to_thua !== ma) return
        const cu = l.feature.properties
        l.feature.properties = { ...cu, ...p, doi_ung: cu.doi_ung, khac: cu.khac, bo: cu.bo }
        l.setTooltipContent(moTa(l.feature.properties, '', BOI, xuDongCuaThua(l.feature.properties, D?.xu_dong || [])))
      })
      cacTo.forEach(v => {                                          // bản ở lớp tất cả tờ: hiện lại đúng khi chuyển sang tờ khác
        const t = v.thua.find(x => x.f.properties.ma_to_thua === ma)
        if (!t) return
        t.f.properties = { ...t.f.properties, ...p }
        dungNhom(v)                                                 // màu / đã cập nhật đổi: thửa sang nhóm khác
      })
      veLai()
    },
    datCot(hien) { CAI.cot = hien; ghi(); if (CAI.full) datFull(true) },
    thoatFull() { if (CAI.full) datFull(false) },
    cai: () => CAI,
    duLieuIn() {
      if (!D) return null
      const thua: DuLieuIn['thua'] = []
      lop.eachLayer((l: any) => { if (hienThi(l)) thua.push({ f: l.feature, kieu: { ...kieu(l.feature), stroke: true }, dong: dongNhan(l.feature.properties) }) })
      return { d: D, nen: NEN.find(x => x.ten === CAI.nen) || NEN[0]!, veTinh: veTinh(), thua,
        xuDong: CAI.xuDong ? (D.xu_dong || []) : [] }   // in kèm nhãn xứ đồng khi đang bật trên màn hình (#1079)
    },
    huy() {
      window.clearTimeout(henNap); window.clearTimeout(henTen)
      cancelAnimationFrame(henVeTc)
      document.removeEventListener('keydown', ngheFim, true)
      document.removeEventListener('mousemove', diChuot)
      document.removeEventListener('touchmove', diChuot)
      document.removeEventListener('mouseup', thaChuot)
      document.removeEventListener('touchend', thaChuot)
      ro?.disconnect(); dungNgheToi()
      document.documentElement.classList.remove('bdk-full', 'bdk-full-cot')
      map.remove()
    },
  }
}
