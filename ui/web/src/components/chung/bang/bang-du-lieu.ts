// Logic thuần của bảng dùng chung BangDuLieu.vue (13/11/2026, người dùng: "tất cả table phải có cột stt" + dùng các tính năng bảng của
// Nuxt UI cho toàn dự án): chữ hiện trong ô, giá trị để sắp xếp (ô trống luôn xuống cuối), so sánh chữ theo tiếng Việt / số theo giá
// trị, tìm không phân biệt dấu, số thứ tự theo trang, câu số dòng và nội dung CSV. Có test: tests/bang-du-lieu.test.ts.
import type { Cot } from '../bang'
import { chu as chuI18n, ngonNgu } from '../../../ngon-ngu'

export type Dong = Record<string, unknown>

/** Cỡ trang chọn được; mặc định CO_TRANG_MAC_DINH. Bảng ít dòng hơn cỡ nhỏ nhất thì không hiện thanh phân trang. */
export const CO_TRANG = [15, 30, 50, 100] as const
export const CO_TRANG_MAC_DINH = 15

/** Cỡ trang lúc đầu từ prop `coTrang` (#1049): 0 = không chia trang (bảng ngắn có chủ đích / đã chia ở máy chủ), cỡ thuộc CO_TRANG giữ
 *  nguyên, mọi cỡ khác (vd 20 của quy ước cũ) về mặc định 15 — ô chọn cỡ trang không bao giờ hiện giá trị ngoài danh sách. */
export function coTrangChuan(coTrang: number): number {
  return coTrang === 0 ? 0 : (CO_TRANG as readonly number[]).includes(coTrang) ? coTrang : CO_TRANG_MAC_DINH
}
/** Bảng có hơn chừng này dòng thì hiện ô Tìm trong bảng; hơn chừng này cột thì hiện menu Ẩn / hiện cột. */
export const NGUONG_TIM = 10
export const NGUONG_AN_COT = 5
export const ID_STT = '__stt'
export const ID_CHON = '__chon'
export const ID_KEO = '__keo'
export const ID_MO = '__mo'

export function chu(v: unknown): string {
  return v === null || v === undefined ? '' : String(v)
}

/** Giá trị của một cột ở một dòng: `Cot.giaTri` nếu có (cột ghép / khóa không phải trường), không thì trường `khoa` của dòng. */
export function giaTriCot<T>(d: T, c: Cot<T>): unknown {
  return c.giaTri ? c.giaTri(d) : (d as Record<string, unknown>)[c.khoa]
}

/** Giá trị để sắp xếp: ô trống → undefined (TanStack để cuối với sortUndefined: 'last'); cột số đọc "1.234" / "1,5" / "12 tờ" ra số. */
export function giaTriSap(v: unknown, so = false): string | number | undefined {
  const s = chu(v).trim()
  if (!s) return undefined
  if (!so) return s
  if (typeof v === 'number') return v
  const m = s.replace(/\s/g, '').match(/^-?[\d.,]+/)
  if (!m) return s
  const t = m[0]
  // "1.234" / "1.234.567" là phân cách hàng nghìn kiểu Việt; "1,5" là thập phân
  const n = Number(/^-?\d{1,3}(\.\d{3})+$/.test(t) ? t.replace(/\./g, '') : t.replace(/\./g, '').replace(',', '.'))
  return Number.isFinite(n) ? n : s
}

const VI = new Intl.Collator('vi', { numeric: true, sensitivity: 'base' })

/** So hai giá trị đã qua giaTriSap (không undefined): số trước chữ nếu lẫn, chữ theo thứ tự tiếng Việt, "Tờ 2" trước "Tờ 10". */
export function soSanh(a: string | number, b: string | number): number {
  if (typeof a === 'number' && typeof b === 'number') return a - b
  if (typeof a === 'number') return -1
  if (typeof b === 'number') return 1
  return VI.compare(a, b)
}

/** Chữ thường, bỏ dấu tiếng Việt (đ → d), gộp khoảng trắng — để "cam ly" tìm ra "Cẩm Lý". */
export function boDau(s: string): string {
  return s.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[đĐ]/g, 'd').toLowerCase().replace(/\s+/g, ' ').trim()
}

/** Ô có khớp chữ tìm không (không phân biệt hoa thường, có dấu hay không). Chữ tìm trống → khớp. */
export function khop(v: unknown, tim: string): boolean {
  const t = boDau(tim)
  return !t || boDau(chu(v)).includes(t)
}

/** Dời một phần tử của mảng từ vị trí `tu` sang `den` (kéo thả dòng) → mảng mới; vị trí ngoài mảng thì trả bản sao nguyên thứ tự. */
export function doiCho<T>(ds: readonly T[], tu: number, den: number): T[] {
  const a = [...ds]
  if (tu < 0 || tu >= a.length || den < 0 || den >= a.length || tu === den) return a
  a.splice(den, 0, a.splice(tu, 1)[0]!)
  return a
}

/** Số thứ tự hiện ở cột STT: vị trí trong trang đang xem (0-based) + các trang trước. */
export function soThuTu(viTri: number, trang = 0, coTrang = 0): number {
  return viTri + 1 + (coTrang > 0 ? trang * coTrang : 0)
}

/** Câu số dòng dưới bảng: "Dòng 51–100 / 230", kèm "(lọc từ N)" khi đang lọc. */
export function cauSoDong(trang: number, coTrang: number, soLoc: number, tong: number): string {
  const f = (n: number) => n.toLocaleString(ngonNgu.value === 'en' ? 'en-US' : 'vi-VN')
  if (!soLoc) return tong ? chuI18n('bang.khong_khop', { tong: f(tong) }) : ''
  const dau = coTrang > 0 ? trang * coTrang + 1 : 1
  const cuoi = coTrang > 0 ? Math.min(soLoc, (trang + 1) * coTrang) : soLoc
  return chuI18n('bang.cau_dong', { dau: f(dau), cuoi: f(cuoi), so_loc: f(soLoc) })
    + (soLoc < tong ? chuI18n('bang.loc_tu', { tong: f(tong) }) : '')
}

/** Các giá trị khác nhau của một cột (bỏ ô trống), xếp như khi sắp tăng — danh sách cho ô lọc 'chon'. */
export function giaTriKhac<T>(dong: readonly T[], c: Cot<T>): string[] {
  const s = new Set<string>()
  for (const d of dong) {
    const v = chu(giaTriCot(d, c)).trim()
    if (v) s.add(v)
  }
  return [...s].sort((a, b) => soSanh(giaTriSap(a, c.so) as string | number, giaTriSap(b, c.so) as string | number))
}

/** Ô CSV bắt đầu (sau khoảng trắng / tab / xuống dòng đầu) bằng `= + - @` → thêm tiền tố `'` để Excel đọc là chữ,
 *  không chạy công thức / DDE khi mở file (CSV formula injection, #1030); số âm hợp lệ (`-5`, `-1,5`) giữ nguyên. */
export function trungHoaOCsv(v: unknown): string {
  const s = chu(v)
  const cat = s.replace(/^[ \t\r\n]+/, '')
  return /^[=+\-@]/.test(cat) && !/^-\d+([.,]\d+)?$/.test(cat) ? `'${s}` : s
}

/** Nội dung CSV (UTF-8 có BOM để Excel mở thẳng, CRLF): cột STT + các cột đang hiện, theo đúng thứ tự dòng đang hiện (đã lọc, đã sắp);
 *  mọi ô qua trungHoaOCsv (#1030). */
export function noiDungCsv<T>(cot: Cot<T>[], dong: readonly T[]): string {
  const o = (v: unknown) => `"${trungHoaOCsv(v).replace(/"/g, '""')}"`
  const dau = ['STT', ...cot.map(c => c.nhan)].map(o).join(',')
  return '﻿' + [dau, ...dong.map((d, i) => [i + 1, ...cot.map(c => giaTriCot(d, c))].map(o).join(','))].join('\r\n')
}

/** Bản nhớ tìm / lọc / trang của bảng (prop `nhoLoc`, sessionStorage — 18/11/2026) → giá trị dùng được: lọc chỉ giữ cột có `loc` (`cotLoc`)
 *  với giá trị chữ / mảng chữ; trang là số nguyên ≥ 0; cỡ trang phải thuộc CO_TRANG. Hỏng / không có → null. */
export function docNhoLoc(x: unknown, cotLoc: readonly string[]):
  { tim: string; loc: { id: string; value: string | string[] }[]; trang: number; coTrang?: number } | null {
  if (!x || typeof x !== 'object' || Array.isArray(x)) return null
  const v = x as Record<string, unknown>
  const loc = (Array.isArray(v.loc) ? v.loc : []).flatMap((f: unknown): { id: string; value: string | string[] }[] => {
    const o = f as { id?: unknown; value?: unknown } | null
    if (!o || typeof o.id !== 'string' || !cotLoc.includes(o.id)) return []
    const gt = o.value
    if (typeof gt === 'string' && gt) return [{ id: o.id, value: gt }]
    if (Array.isArray(gt) && gt.length && gt.every(s => typeof s === 'string')) return [{ id: o.id, value: gt as string[] }]
    return []
  })
  const trang = typeof v.trang === 'number' && Number.isInteger(v.trang) && v.trang >= 0 ? v.trang : 0
  const coTrang = (CO_TRANG as readonly number[]).includes(v.co_trang as number) ? v.co_trang as number : undefined
  return { tim: typeof v.tim === 'string' ? v.tim : '', loc, trang, ...(coTrang ? { coTrang } : {}) }
}
