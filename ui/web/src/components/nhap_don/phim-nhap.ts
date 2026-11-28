// Phím nhập nhanh của trang Nhập đơn (18/11/2026, người dùng: "gợi ý cải thiện để công việc thực hiện trơn chu hơn" → làm cả ba đợt):
// - Enter ở một ô gõ của form (Họ và tên, Năm sinh, Số CCCD, Điện thoại, ô của mẫu một thửa…) sang ô kế tiếp, Shift + Enter về ô trước —
//   như form rà soát; ô chọn (OChon, role combobox) giữ Enter cho danh sách xổ, lưới nhiều thửa có phím riêng (pages/nhap_don.vue: phimO);
// - ↑ ↓ giữa ô tìm và các hàng đơn của cột đơn đã lưu (DonTrungTam — UListbox tự đi giữa các hàng và nhận Enter), Enter mở đơn; `/` vào
//   ô tìm.
// Phần thuần ở đây để Vitest thử không cần trang.

export interface SuKienEnter {
  key: string; shiftKey: boolean; ctrlKey: boolean; metaKey: boolean; altKey: boolean; isComposing: boolean; defaultPrevented: boolean
}

/** Ô (thẻ input) không chuyển bằng Enter: ô chọn tự dùng Enter, ô tích / nút gạt / chọn file, ô trong lưới nhiều thửa hay hộp thoại. */
const KHONG_SANG = '[role="combobox"], .gtdd-bang-thua, [role="dialog"], [role="alertdialog"]'
const KIEU_BO = new Set(['checkbox', 'radio', 'file', 'button', 'submit', 'reset', 'range', 'color'])

/** Hướng sang ô khi bấm Enter ở ô `o` của form: 1 = ô kế tiếp, −1 = ô trước (Shift + Enter), 0 = để ô tự xử lý. Đang gõ dấu tiếng Việt
 *  (Enter là chốt chữ), kèm Ctrl / ⌘ / Alt (Ctrl + Enter là phím Lưu), phím đã có nơi xử lý → 0. Chỉ ô nhập chữ một dòng (không
 *  textarea — Enter là xuống dòng). */
export function huongEnter(e: SuKienEnter, o: Element | null): 0 | 1 | -1 {
  if (e.key !== 'Enter' || e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || !o) return 0
  if (o.tagName !== 'INPUT' || KIEU_BO.has(((o as HTMLInputElement).type || 'text').toLowerCase())) return 0
  if (o.closest(KHONG_SANG)) return 0
  return e.shiftKey ? -1 : 1
}

/** Các ô Enter đi qua, theo thứ tự trên form (ô bị khóa / không là điểm dừng Tab bỏ qua). */
export const O_FORM = 'input:not([type="hidden"]):not([type="file"]):not([type="radio"]):not([type="checkbox"]):not([disabled])'
  + ':not([tabindex="-1"]), textarea:not([disabled])'

/** Ô kế ô `hien` theo `huong` trong danh sách `ds` (thứ tự DOM); hết danh sách / không có trong danh sách → null. */
export function oKe<T>(ds: readonly T[], hien: T, huong: 1 | -1): T | null {
  const i = ds.indexOf(hien)
  return i < 0 ? null : ds[i + huong] ?? null
}

/** Đưa tiêu điểm vào ô và bôi đen chữ (gõ là thay, như ô lưới); ô không bôi đen được (ô lịch) thì chỉ vào ô. */
export function vaoVaBoiDen(o: HTMLElement) {
  o.focus()
  try { (o as HTMLInputElement).select?.() } catch { /* ô lịch… */ }
}

/** Enter ở form Nhập đơn: sang ô kế / ô trước trong khung `khung`. true khi đã chuyển (đã preventDefault). */
export function enterSangO(e: KeyboardEvent, khung: HTMLElement): boolean {
  const h = huongEnter(e, e.target as Element | null)
  if (!h) return false
  const ds = [...khung.querySelectorAll<HTMLElement>(O_FORM)]
  const o = oKe(ds, e.target as HTMLElement, h)
  if (!o) return false
  e.preventDefault()
  vaoVaBoiDen(o)
  return true
}

/** Phím ↑ ↓ của cột đơn đã lưu (nghe ở khung cột). Từ 29/11/2026 các hàng là `UListbox` (role listbox / option): ↑ ↓ giữa các hàng do
 *  danh sách tự làm (tô + đưa tiêu điểm, hết danh sách đứng yên); ở đây chỉ hai mép — ô tìm + ↓ → hàng đầu (gửi phím Home cho danh sách để
 *  nó tô đúng hàng đầu, Enter mở đúng hàng đó), hàng đầu + ↑ → ô tìm. true khi đã chuyển. */
export function phimCotDon(e: KeyboardEvent, khung: HTMLElement): boolean {
  if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return false
  const oTim = khung.querySelector<HTMLElement>('.dl-tim input')
  const ds = khung.querySelector<HTMLElement>('[role="listbox"]')
  const dau = ds?.querySelector<HTMLElement>('[role="option"]')
  if (!oTim || !ds || !dau) return false
  if (e.key === 'ArrowDown' && e.target === oTim) {
    e.preventDefault()
    ds.dispatchEvent(new KeyboardEvent('keydown', { key: 'Home', cancelable: true }))
    return true
  }
  if (e.key === 'ArrowUp' && e.target === dau) {
    e.preventDefault()
    oTim.focus()
    return true
  }
  return false
}
