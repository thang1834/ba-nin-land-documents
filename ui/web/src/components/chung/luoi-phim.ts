// Phím lên / xuống dòng trong ô gõ của bảng sửa được (EditableGrid) — cùng quy ước với lưới nhiều thửa của trang Nhập đơn
// (pages/nhap_don.vue: phimO): Enter / ↓ sang ô cùng cột ở dòng kế, Shift+Enter / ↑ sang dòng trước (12/11/2026).

export interface PhimO { key: string; shiftKey: boolean; ctrlKey: boolean; metaKey: boolean; altKey: boolean; isComposing: boolean }

/** 1 = xuống dòng kế, −1 = lên dòng trước, 0 = không phải phím đổi dòng. Đang gõ dấu tiếng Việt (Enter là chốt chữ) hoặc kèm
 *  Ctrl / ⌘ / Alt (Ctrl+Enter là phím Lưu của trang) → 0. */
export function huongDong(e: PhimO): 0 | 1 | -1 {
  if (e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return 0
  if (e.key === 'Enter') return e.shiftKey ? -1 : 1
  if (e.shiftKey) return 0
  return e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0
}
