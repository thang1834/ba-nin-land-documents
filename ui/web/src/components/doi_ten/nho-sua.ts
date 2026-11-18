// Trang Đổi tên theo mã GCN — nhập nhanh (18/11/2026, người dùng: "gợi ý cải thiện để công việc thực hiện trơn chu hơn" → làm cả ba đợt):
// - ô Mã GCN của bảng như cột Excel: Enter / ↓ sang ô mã dòng dưới (bôi đen sẵn, gõ là thay), Shift + Enter / ↑ ô mã dòng trên
//   (components/chung/luoi-phim.ts: huongDong — cùng quy ước lưới nhiều thửa trang Nhập đơn, bảng sửa được);
// - các ô đã sửa chưa đổi tên nhớ trong sessionStorage theo thư mục + kế hoạch nền: F5 / lỡ tay đóng trang rồi mở lại đúng thư mục, kế
//   hoạch chưa đổi (chưa đọc thêm, chưa đổi tên) thì các ô về lại. Kế hoạch nền đổi → bỏ (như `sua` bị bỏ mỗi khi nền đổi — DT-03).
import { huongDong, type PhimO } from '../chung/luoi-phim'
import type { SuaDong } from './sua'

export const KHOA_NHO_SUA = 'gtdd_doi_ten_sua'
type Kho = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
function khoPhien(): Kho | null {
  try { return sessionStorage } catch { return null }
}
type BangNho = Record<string, { nen: string; sua: Record<string, SuaDong> }>
function docBang(kho: Kho | null): BangNho {
  try {
    const v = JSON.parse(kho?.getItem(KHOA_NHO_SUA) ?? 'null') as unknown
    return v && typeof v === 'object' && !Array.isArray(v) ? v as BangNho : {}
  } catch { return {} }
}

/** Ghi các ô đã sửa của thư mục `noi` (kế hoạch nền `nen`); không còn ô nào → bỏ mục của thư mục đó. */
export function ghiNhoSua(noi: string, nen: string, sua: Record<string, SuaDong>, kho: Kho | null = khoPhien()): void {
  if (!noi) return
  const b = docBang(kho)
  if (Object.keys(sua).length) b[noi] = { nen, sua: JSON.parse(JSON.stringify(sua)) as Record<string, SuaDong> }
  else delete b[noi]
  try {
    if (Object.keys(b).length) kho?.setItem(KHOA_NHO_SUA, JSON.stringify(b))
    else kho?.removeItem(KHOA_NHO_SUA)
  } catch { /* trình duyệt chặn lưu / đầy: thôi */ }
}

/** Ô đã sửa đã nhớ của thư mục `noi` khi kế hoạch nền còn là `nen`, chỉ giữ dòng còn trong bảng (`khoa` — khóa dòng hiện có); không
 *  có / nền đã đổi → null. Ô `ma` chỉ nhận chuỗi, `doi` chỉ nhận true / false. */
export function docNhoSua(noi: string, nen: string, khoa: readonly string[], kho: Kho | null = khoPhien()): Record<string, SuaDong> | null {
  const m = docBang(kho)[noi]
  if (!m || m.nen !== nen || !m.sua || typeof m.sua !== 'object') return null
  const co = new Set(khoa)
  const out: Record<string, SuaDong> = {}
  for (const [k, v] of Object.entries(m.sua)) {
    if (!co.has(k) || !v || typeof v !== 'object') continue
    const s: SuaDong = {}
    if (typeof v.ma === 'string') s.ma = v.ma
    if (typeof v.doi === 'boolean') s.doi = v.doi
    if (Object.keys(s).length) out[k] = s
  }
  return Object.keys(out).length ? out : null
}

/** Ô mã kế ô `hien` theo `huong` trong danh sách ô mã của bảng (bỏ ô bị khóa); hết bảng → null. */
export function oMaKe<T extends { disabled?: boolean }>(ds: readonly T[], hien: T, huong: 1 | -1): T | null {
  const con = ds.filter(o => o === hien || !o.disabled)
  const i = con.indexOf(hien)
  return i < 0 ? null : con[i + huong] ?? null
}

/** Enter / ↓ / Shift + Enter / ↑ ở ô Mã GCN (`.dt-o-ma input`): sang ô mã dòng dưới / trên của cùng bảng, bôi đen chữ. true khi đã
 *  chuyển. Dòng cuối của trang bảng → đứng yên. */
export function phimOMa(e: KeyboardEvent & PhimO): boolean {
  const h = huongDong(e)
  const o = e.target as HTMLInputElement | null
  if (!h || !o || o.tagName !== 'INPUT') return false
  const bang = o.closest('table') ?? document
  const ke = oMaKe([...bang.querySelectorAll<HTMLInputElement>('.dt-o-ma input')], o, h)
  if (!ke) return false
  e.preventDefault()
  ke.focus()
  ke.select()
  ke.scrollIntoView?.({ block: 'nearest' })
  return true
}
