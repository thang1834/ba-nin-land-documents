// Tab của trang Tiến độ ghi trên địa chỉ (?tab=…) — 12/11/2026: F5 hay mở lại trang giữ tab đang xem (trước đó chỉ ?tab=bao_cao_ngay
// được đọc, mọi trường hợp khác về tab đầu).

/** Tab ứng với ?tab= của địa chỉ: một trong `ds` thì dùng; thiếu, lạ hay lặp (?tab=a&tab=b → mảng) → tab đầu. */
export function tabTuUrl(q: unknown, ds: readonly string[]): string {
  return typeof q === 'string' && ds.includes(q) ? q : ds[0] ?? ''
}
