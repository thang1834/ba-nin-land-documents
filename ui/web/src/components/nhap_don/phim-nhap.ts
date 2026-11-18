// Phím nhập nhanh của trang Nhập đơn (18/11/2026, người dùng: "gợi ý cải thiện để công việc thực hiện trơn chu hơn" → làm cả ba đợt):
// - Enter ở một ô gõ của form (Họ và tên, Năm sinh, Số CCCD, Điện thoại, ô của mẫu một thửa…) sang ô kế tiếp, Shift + Enter về ô trước —
//   như form rà soát; ô chọn (OChon, role combobox) giữ Enter cho danh sách xổ, lưới nhiều thửa có phím riêng (pages/nhap_don.vue: phimO);
// - ↑ ↓ giữa các hàng đơn của cột đơn đã lưu (DonDaLuu, DonTrungTam), Enter mở đơn (nút của hàng tự nhận Enter); `/` vào ô tìm.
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

/** Hàng kế khi bấm ↑ / ↓ trong cột đơn đã lưu: `hang` = các nút mở đơn theo thứ tự, `hien` = phần tử đang có tiêu điểm (ô tìm hoặc một
 *  hàng). Ô tìm + ↓ → hàng đầu; hàng đầu + ↑ → ô tìm (`oTim`); hết danh sách → null (đứng yên). */
export function hangKe<T>(hang: readonly T[], hien: T, huong: 1 | -1, oTim: T | null = null): T | null {
  if (hien === oTim) return huong === 1 ? hang[0] ?? null : null
  const i = hang.indexOf(hien)
  if (i < 0) return null
  if (i === 0 && huong === -1) return oTim
  return hang[i + huong] ?? null
}

/** Phím ↑ ↓ của cột đơn đã lưu (nghe ở khung cột): chuyển tiêu điểm giữa ô tìm và các hàng (`.dl-mo`). true khi đã chuyển. */
export function phimCotDon(e: KeyboardEvent, khung: HTMLElement): boolean {
  if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return false
  const hang = [...khung.querySelectorAll<HTMLElement>('.dl-mo')]
  const oTim = khung.querySelector<HTMLElement>('.dl-tim input')
  const den = hangKe<HTMLElement>(hang, e.target as HTMLElement, e.key === 'ArrowDown' ? 1 : -1, oTim)
  if (!den) return false
  e.preventDefault()
  den.focus()
  den.scrollIntoView?.({ block: 'nearest' })
  return true
}
