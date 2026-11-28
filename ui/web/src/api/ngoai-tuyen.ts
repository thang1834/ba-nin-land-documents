// Bản đồ không cần mạng trong CỬA SỔ APP Bá Nin (19/11/2026, người dùng: "các tờ bản đồ được tải sẵn về … Mặc định luôn nhé để có thể tra
// offline" — "Làm cả app Windows"). Chỉ khi chạy trong app (trongApp); trình duyệt thường không lưu gì.
// - Lời đáp GET của máy chủ trung tâm mà trang Bản đồ (và khung trang lúc mở) cần — DUONG_LUU — được lưu vào Cache Storage của cửa sổ app
//   (KHO_API) mỗi lần đọc được; mất mạng (LoiApi 0) thì trung-tam.ts trả bản đã lưu và ghi `ngoaiTuyen.luc` (vỏ hiện dòng "Không có mạng").
//   Khóa = đường dẫn + tham số khác rỗng xếp theo tên (không theo máy chủ). Không có đúng khóa thì thử bỏ bo_phu / tdp (tờ không so sánh
//   bộ, cả xã) — tải sẵn chỉ lưu bản đó. Nhiều tờ (nhieu-to: lô theo tờ đang mở, mỗi lần một khác) lưu từng tờ, mất mạng thì ghép lại.
// - Khung trang (index.html + assets/*) do service worker public/sw.js trả khi mất mạng; trang ghi vào KHO_VO (luuVo — tài nguyên đã tải
//   + trang Bản đồ), sw.js lưu thêm assets/* đi qua nó. Bản dựng đổi → bỏ KHO_VO, lưu lại.
// - Đăng xuất → xoaNgoaiTuyen (hồ sơ thật: tên chủ, thửa) — trước khi xin app đăng xuất.
// - 28/11/2026 (docs/ke-hoach-cai-thien.md BM-12 — máy dùng chung nhiều người): dữ liệu đã lưu (KHO_API) là của MỘT người. Bỏ dữ liệu
//   (xoaDuLieuNgoaiTuyen — giữ khung trang, nó không mang dữ liệu hồ sơ, để mở app lúc mất mạng vẫn ra câu báo của bản web chứ không
//   ra trang lỗi của WebView2) khi: hết phiên / thiết bị bị thu hồi (401 — web.ts datPhienWeb(null)); lời đáp /api/v1/toi vừa đọc từ
//   máy chủ là người khác người đã lưu (dấu `banin_ngoai_tuyen_nguoi`; chưa có dấu = bản lưu từ trước 28/11/2026, cũng bỏ); bản lưu
//   không được mở quá HAN_NGOAI_TUYEN_NGAY ngày (mốc `banin_ngoai_tuyen_mo`, xét ở lần đầu đụng tới bản lưu của mỗi lần mở trang). Mất
//   mạng thì không biết ai đang đăng nhập (phiên do app giữ) — bản lưu trả cho người mở app; chỗ hở còn lại: người khác vừa đăng nhập
//   ở app mà mạng đứt trước khi trang kịp hỏi /toi. Ghi / xóa KHO_API xếp hàng một: lần xóa xong hẳn rồi lời đáp sau mới được lưu.
// - Lời đáp về MUỘN không làm sống lại dữ liệu đã dọn (rà soát PR #802): mỗi lượt dọn (đăng xuất, 401, đổi người, quá hạn) tăng `theHe`
//   và bỏ dấu người NGAY lúc được gọi (phần xóa Cache Storage mới xếp hàng); mỗi lời gọi được lưu chụp dấu {thế hệ, người} lúc GỬI
//   (dauLuu — trung-tam.ts goiCoLuu), lúc lời đáp về mà thế hệ đã đổi hoặc người đã lưu khác người lúc gửi thì bỏ, không ghi. Chưa biết
//   bản lưu của ai (chưa có lời đáp /toi nào) thì không lưu gì. Lớp hai: mỗi mục mang Gmail người lưu (HEADER_NGUOI), lúc đọc chỉ trả
//   mục của đúng người đang giữ dấu — bản lưu không có dấu người thì không đọc được. Tải sẵn (tai-san-ban-do.ts) và luuVo đang chạy dở
//   thấy thế hệ đổi thì dừng.
import { reactive } from 'vue'
import { donNhoNguoi } from '../components/chung/nho-nguoi'
import { trongApp } from './app-ba-nin'

export const KHO_API = 'banin-ngoai-tuyen-api'
export const KHO_VO = 'banin-ngoai-tuyen-vo'
export const HEADER_LUC = 'X-BaNin-Luu-Luc'
/** Gmail người lưu mục này (encodeURIComponent) — lúc đọc phải khớp dấu người của cả bản lưu. */
export const HEADER_NGUOI = 'X-BaNin-Luu-Nguoi'
/** Bản lưu không được mở quá chừng này ngày thì bỏ ở lần mở kế. */
export const HAN_NGOAI_TUYEN_NGAY = 30
const GOC_KHOA = 'https://luu.banin.local'
const KHOA_BAN = 'banin_ngoai_tuyen_ban'
export const KHOA_NGUOI_LUU = 'banin_ngoai_tuyen_nguoi'
export const KHOA_MO_LUU = 'banin_ngoai_tuyen_mo'
const DUONG_TOI = '/api/v1/toi'

/** luc: '' = dữ liệu vừa đọc từ máy chủ; khác '' = trang đang xem bản lưu (ISO, lúc lưu bản cũ nhất vừa trả) vì mất mạng. */
export const ngoaiTuyen = reactive({ luc: '' })

/** Đường dẫn GET được lưu để mở khi mất mạng: khung trang (tôi, địa bàn, thôn) + trang Bản đồ. */
const DUONG_LUU = [
  /^\/api\/v1\/toi$/,
  /^\/api\/v1\/dia-ban$/,
  /^\/api\/v1\/dia-ban\/\d+\/thon$/,
  /^\/api\/v1\/dia-ban\/\d+\/ban-do\/(tong-quan|to|nhieu-to|can-quy-chu|thua)$/,
]
const NHIEU_TO = /\/ban-do\/nhieu-to$/
const BO_THU = [['bo_phu'], ['tdp'], ['bo_phu', 'tdp']]

type Tham = Record<string, string | number | boolean | undefined | null>
type KhoTep = Pick<Cache, 'match' | 'put' | 'keys' | 'delete'>
type Kho = { open(ten: string): Promise<KhoTep>; delete(ten: string): Promise<boolean> }

let khoHam: () => Kho | null = () => (typeof caches === 'undefined' ? null : caches)
let batHam: () => boolean = () => trongApp()
let bayHam: () => number = () => Date.now()
/** Chỉ cho test: thay Cache Storage, điều kiện bật và đồng hồ; coi như trang vừa mở (xét hạn lại). */
export function _datMoiTruongNgoaiTuyen(kho: Kho | null, bat: boolean, bay: () => number = () => Date.now()) {
  khoHam = () => kho
  batHam = () => bat
  bayHam = bay
  hang = Promise.resolve()
  daKiemHan = false
}

const docMay = (k: string) => { try { return localStorage.getItem(k) ?? '' } catch { return '' } }
const ghiMay = (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* bỏ qua */ } }

// ---- hàng ghi / xóa dữ liệu đã lưu, hạn, người
let hang: Promise<void> = Promise.resolve()
/** Xếp một việc ghi / xóa KHO_API sau các việc đang chờ; việc lỗi không làm đứt hàng. */
function xep(viec: () => Promise<void>): Promise<void> {
  return (hang = hang.then(viec).catch(() => undefined))
}

// Thế hệ của bản lưu: tăng ở mỗi lượt dọn. Lời đáp / lượt tải sẵn bắt đầu ở thế hệ trước về sau lượt dọn thì không được ghi.
let theHe = 0
/** Thế hệ hiện tại của bản lưu (tải sẵn chụp lúc bắt đầu, đổi thì dừng). */
export const theHeLuu = (): number => theHe

/** Dấu chụp lúc GỬI một lời gọi được lưu: thế hệ + người đang giữ bản lưu. */
export interface DauLuu { theHe: number; nguoi: string }
export function dauLuu(): DauLuu {
  kiemHan()
  return { theHe, nguoi: docMay(KHOA_NGUOI_LUU) }
}
/** Lời đáp của lời gọi mang dấu `dau` còn được ghi không: chưa có lượt dọn nào từ lúc gửi, bản lưu đang có chủ và vẫn là người đó. */
const conLuu = (dau: DauLuu) => dau.theHe === theHe && !!dau.nguoi && dau.nguoi === docMay(KHOA_NGUOI_LUU)

/** Bỏ dữ liệu đã lưu + phiên bản tờ đã tải + dấu người; khung trang giữ lại. Thế hệ mới và bỏ dấu làm NGAY (lời đáp đang bay về sau
 *  không được ghi, bản lưu thôi đọc được); xóa Cache Storage xếp hàng sau các lần ghi đang chờ. */
function boDuLieu(): Promise<void> {
  theHe++
  try {
    for (const k of Object.keys(localStorage)) if (k.startsWith('banin_ngoai_tuyen_to_') || k === KHOA_NGUOI_LUU) localStorage.removeItem(k)
  } catch { /* bỏ qua */ }
  return xep(async () => {
    try {
      await khoHam()?.delete(KHO_API)
    } catch { /* bỏ qua */ }
  })
}

/** Hết phiên / thiết bị bị thu hồi (401): bỏ dữ liệu đã lưu của người vừa hết phiên. */
export const xoaDuLieuNgoaiTuyen = (): Promise<void> => boDuLieu()

let daKiemHan = false
/** Lần đầu đụng tới bản lưu của mỗi lần mở trang: quá HAN_NGOAI_TUYEN_NGAY ngày không mở thì bỏ dữ liệu; ghi mốc lần mở này. */
function kiemHan(): void {
  if (daKiemHan) return
  daKiemHan = true
  const bay = bayHam(), mo = Number(docMay(KHOA_MO_LUU)) || 0
  if (mo && bay - mo > HAN_NGOAI_TUYEN_NGAY * 86_400_000) void boDuLieu()
  ghiMay(KHOA_MO_LUU, String(bay))
}

/** Lời đáp /api/v1/toi vừa đọc từ máy chủ = người đang đăng nhập: khác người đã lưu (hay bản lưu chưa ghi của ai) → bỏ dữ liệu của
 *  người trước rồi ghi dấu người này. */
function nhanNguoi(than: string): void {
  let nguoi = ''
  try {
    nguoi = String((JSON.parse(than) as { nguoi?: { email?: unknown } }).nguoi?.email ?? '')
  } catch { /* lời đáp lạ: không đổi gì */ }
  if (!nguoi || docMay(KHOA_NGUOI_LUU) === nguoi) return
  void boDuLieu()
  ghiMay(KHOA_NGUOI_LUU, nguoi)
}

/** Đang lưu / đọc bản lưu được không (cửa sổ app, có Cache Storage). */
export const coNgoaiTuyen = () => batHam() && !!khoHam()
/** Lời gọi GET này được lưu không. */
export const duongLuu = (duong: string) => coNgoaiTuyen() && DUONG_LUU.some(r => r.test(duong.split('?')[0]!))

/** Khóa lưu: đường dẫn + tham số khác rỗng (bỏ `bo`), xếp theo tên. */
export function khoaLuu(duong: string, tham: Tham = {}, bo: string[] = []): string {
  const q = new URLSearchParams()
  for (const k of Object.keys(tham).sort()) {
    const v = tham[k]
    if (v !== undefined && v !== null && v !== '' && !bo.includes(k)) q.set(k, String(v))
  }
  const s = q.toString()
  return GOC_KHOA + duong + (s ? `?${s}` : '')
}

const dsTo = (tham: Tham) => String(tham.so_to ?? '').split(',').map(t => t.trim()).filter(Boolean)
const khoaMotTo = (duong: string, tham: Tham, to: string, bo: string[] = []) => khoaLuu(`${duong}#to`, { ...tham, so_to: to }, bo)

const maNguoi = (nguoi: string) => encodeURIComponent(nguoi)
function banLuu(than: string, luc: string, nguoi: string) {
  return new Response(than, { headers: { 'Content-Type': 'application/json', [HEADER_LUC]: luc, [HEADER_NGUOI]: maNguoi(nguoi) } })
}

/** Lưu lời đáp vừa đọc được (đã kiểm duongLuu). `dau`: dấu chụp lúc GỬI lời gọi (dauLuu) — từ đó tới giờ đã có lượt dọn, hay bản lưu
 *  đã về người khác / chưa có chủ, thì bỏ. Lời đáp /toi tự định người (nhanNguoi) rồi lưu theo dấu mới. Lỗi Cache Storage (đầy đĩa…)
 *  bỏ qua — chỉ mất bản lưu. */
export function luuLoiDap(duong: string, tham: Tham, than: string, luc = new Date().toISOString(), dau: DauLuu = dauLuu()): Promise<void> {
  const kho = khoHam()
  if (!kho || dau.theHe !== theHe) return Promise.resolve()
  if (duong === DUONG_TOI) {
    nhanNguoi(than)
    dau = dauLuu()
  }
  if (!conLuu(dau)) return Promise.resolve()
  return xep(() => luuMot(kho, duong, tham, than, luc, dau))
}

async function luuMot(kho: Kho, duong: string, tham: Tham, than: string, luc: string, dau: DauLuu) {
  try {
    if (!conLuu(dau)) return                             // dọn trong lúc chờ tới lượt
    const c = await kho.open(KHO_API)
    if (!NHIEU_TO.test(duong)) {
      await c.put(khoaLuu(duong, tham), banLuu(than, luc, dau.nguoi))
      return
    }
    const { to = [] } = JSON.parse(than) as { to?: { to: unknown }[] }
    for (const d of to) await c.put(khoaMotTo(duong, tham, String(d.to)), banLuu(JSON.stringify(d), luc, dau.nguoi))
  } catch { /* bỏ qua */ }
}

/** Mục đầu tiên trong `khoa` do đúng `nguoi` lưu (mục của người khác / không ghi người coi như không có). */
async function timMot(c: KhoTep, khoa: string[], nguoi: string): Promise<Response | null> {
  for (const k of khoa) {
    const r = await c.match(k)
    if (r && r.headers.get(HEADER_NGUOI) === maNguoi(nguoi)) return r
  }
  return null
}
async function docMot(c: KhoTep, khoa: string[], nguoi: string): Promise<{ du_lieu: unknown; luc: string } | null> {
  const r = await timMot(c, khoa, nguoi)
  return r ? { du_lieu: await r.json(), luc: r.headers.get(HEADER_LUC) ?? '' } : null
}

/** Bản lưu của lời gọi này → {du_lieu, luc} (luc: lúc lưu, cũ nhất khi ghép nhiều tờ); không có → null. */
export async function docBanLuu(duong: string, tham: Tham = {}): Promise<{ du_lieu: unknown; luc: string } | null> {
  const kho = khoHam()
  if (!kho) return null
  kiemHan()
  await hang                                             // lần xóa đang chờ (quá hạn, đổi người, hết phiên) xong rồi mới đọc
  const nguoi = docMay(KHOA_NGUOI_LUU)
  if (!nguoi) return null                                // bản lưu chưa có chủ (vừa dọn, hay lưu từ trước 28/11/2026): không đọc
  try {
    const c = await kho.open(KHO_API)
    if (!NHIEU_TO.test(duong)) return await docMot(c, [khoaLuu(duong, tham), ...BO_THU.map(b => khoaLuu(duong, tham, b))], nguoi)
    const to: unknown[] = []
    let luc = ''
    for (const t of dsTo(tham)) {
      const d = await docMot(c, [khoaMotTo(duong, tham, t), ...BO_THU.map(b => khoaMotTo(duong, tham, t, b))], nguoi)
      if (!d) continue
      to.push(d.du_lieu)
      if (!luc || (d.luc && d.luc < luc)) luc = d.luc
    }
    return to.length ? { du_lieu: { to }, luc } : null
  } catch {                                              // kho đệm hỏng / bản lưu không đọc được: coi như chưa lưu
    return null
  }
}

/** Có bản lưu đúng tờ này (tải sẵn dùng để biết tờ đã có chưa). */
export async function coBanLuu(duong: string, tham: Tham): Promise<boolean> {
  const kho = khoHam()
  if (!kho) return false
  await hang
  const nguoi = docMay(KHOA_NGUOI_LUU)
  if (!nguoi) return false
  try {
    return !!(await timMot(await kho.open(KHO_API), [khoaLuu(duong, tham)], nguoi))
  } catch {                                              // kho đệm hỏng: coi như chưa có, tải sẵn tải lại tờ này
    return false
  }
}

/** Bỏ mọi bản lưu trên máy (đăng xuất): dữ liệu bản đồ, khung trang, phiên bản tờ đã tải; cả các bản nhớ mang dữ liệu hồ sơ của trình
 *  duyệt (chung/nho-nguoi.ts — trong app không qua datPhienWeb). */
export async function xoaNgoaiTuyen() {
  ngoaiTuyen.luc = ''
  donNhoNguoi()
  theHe++
  try {
    for (const k of Object.keys(localStorage)) if (k.startsWith('banin_ngoai_tuyen_')) localStorage.removeItem(k)
  } catch { /* bỏ qua */ }
  await xep(async () => {
    try {
      const kho = khoHam()
      await kho?.delete(KHO_API)
      await kho?.delete(KHO_VO)
    } catch { /* bỏ qua */ }
  })
}

// ------------------------------------------------------------------------------------------------ khung trang
// Bộ đệm mặc định 250 mục: trang gọi API nhiều thì tài nguyên assets/* tải lúc đầu bị đẩy ra trước khi luuVo đọc.
try {
  performance.setResourceTimingBufferSize?.(3000)
} catch { /* bỏ qua */ }

/** Đăng ký service worker (sw.js cạnh index.html, phạm vi /lam-viec/). Chỉ trong cửa sổ app. */
export async function dangKySw(): Promise<boolean> {
  if (!coNgoaiTuyen() || !('serviceWorker' in navigator)) return false
  try {
    await navigator.serviceWorker.register('sw.js')
    return true
  } catch {                                              // không đăng ký được: trang vẫn chạy, chỉ không mở được khi mất mạng
    return false
  }
}

/** Lưu khung trang: index.html (khóa = gốc bản web) + assets/* đã tải. `ban`: mã bản dựng của trang — đổi thì bỏ bản lưu cũ trước. */
export async function luuVo(ban: string, goc: string, tep: string[]) {
  const kho = khoHam()
  if (!kho) return
  const he = theHe                                       // đăng xuất giữa chừng: thôi, không dựng lại khung trang vừa xóa
  try {
    let cu = ''
    try { cu = localStorage.getItem(KHOA_BAN) ?? '' } catch { /* bỏ qua */ }
    if (cu !== ban) await kho.delete(KHO_VO)
    const c = await kho.open(KHO_VO)
    const trang = await fetch(goc, { cache: 'no-store' })
    if (!trang.ok || he !== theHe) return
    await c.put(goc, trang)
    for (const u of tep) {
      if (await c.match(u)) continue
      const r = await fetch(u)
      if (he !== theHe) return
      if (r.ok) await c.put(u, r)
    }
    try { localStorage.setItem(KHOA_BAN, ban) } catch { /* bỏ qua */ }
  } catch { /* mất mạng giữa chừng: lần sau lưu tiếp */ }
}

/** Bỏ khung trang đã lưu (tải lại để dùng bản mới — ban-web.ts taiLaiBanMoi, 28/11/2026 UX-8); dữ liệu đã lưu (KHO_API — bản đồ) giữ.
 *  Trang mở lại có mạng thì lưu khung của bản mới (luuVo). */
export async function boKhungTrang() {
  try {
    await khoHam()?.delete(KHO_VO)
  } catch { /* bỏ qua: luuVo vẫn bỏ khung cũ khi mã bản đổi */ }
}

/** assets/* của bản web đã tải trong trang này (theo Resource Timing). */
export function tepDaTai(goc: string): string[] {
  const tien = goc.replace(/\/?$/, '/') + 'assets/'
  try {
    return [...new Set(performance.getEntriesByType('resource').map(e => e.name.split('#')[0]!.split('?')[0]!)
      .filter(u => new URL(u).pathname.startsWith(tien)))]
  } catch {                                              // trình duyệt không có Resource Timing: không biết tệp nào đã tải
    return []
  }
}
