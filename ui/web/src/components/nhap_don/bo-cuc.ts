// Bố cục hai khung của trang Nhập đơn (port KEO_DOI_JS của trang Streamlit, PR #158): kéo khe / đổi chỗ hai khung dùng SplitPane
// (nhớ KHOA_TRAI / KHOA_DOI); cụm − % + phóng bản xem trước — mức z nhân với mức vừa khung của script trong bản xem trước
// (don_dang_ky._JS: window.ndZoom(z), đọc lại KHOA_ZOOM mỗi lần khung nạp, lăn chuột (có hay không Ctrl/⌘) ghi KHOA_ZOOM rồi báo parent.__ndZoomNhan).
// Chỉ đổi hiển thị: In đơn / Xuất file vẫn khổ A4 (@media print của bản xem trước bỏ thu phóng).

/** Độ rộng khung đầu (%, SplitPane). Khóa mới — trang Streamlit nhớ 'gtdd_nd_trai' theo px, đọc lại thành % sẽ sai. */
export const KHOA_TRAI = 'gtdd_nd_trai_pt'
/** Đổi chỗ hai khung: '1' / '0' (như trang Streamlit). */
export const KHOA_DOI = 'gtdd_nd_doi'
/** Mức phóng bản xem trước (như trang Streamlit; script trong khung đọc / ghi cùng khóa). */
export const KHOA_ZOOM = 'gtdd_nd_zoom'

export const ZOOM_MIN = 0.5
export const ZOOM_MAX = 3
/** Các nấc của nút − / + (như ZS của KEO_DOI_JS). */
export const MUC_ZOOM = [0.5, 0.67, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3] as const

/** Kẹp vào 0,5–3; không phải số dương → 1 (vừa khung). */
export function kepZoom(z: number): number {
  return Number.isFinite(z) && z > 0 ? Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z)) : 1
}

/** Nút +: nấc kế tiếp lớn hơn mức hiện tại (mức lẻ do Ctrl + lăn chuột thì lên nấc gần nhất phía trên). */
export function zoomTo(z: number): number {
  return MUC_ZOOM.find(v => v > z + 0.001) ?? ZOOM_MAX
}

/** Nút −: nấc kế tiếp nhỏ hơn mức hiện tại. */
export function zoomNho(z: number): number {
  return [...MUC_ZOOM].reverse().find(v => v < z - 0.001) ?? ZOOM_MIN
}

/** Chữ của nút giữa: 1 → '100%'. */
export function nhanZoom(z: number): string {
  return `${Math.round(z * 100)}%`
}

// ---- Lật trang bản xem trước từ trang chính (như KEO_DOI_JS): ← PageUp trang trước, → PageDown trang sau — khi con trỏ không ở ô
// nhập / ô chọn / nhóm nút chọn (phím mũi tên của chính ô đó) và không có hộp thoại / bảng nổi nào đang mở. Bấm vào tờ thì phím do script
// trong khung xử lý (cả ↑ ↓), trang chính không nhận.
export const PHIM_LAT: Readonly<Record<string, 1 | -1>> = { ArrowRight: 1, PageDown: 1, ArrowLeft: -1, PageUp: -1 }
/** Phần tử tự dùng phím mũi tên / PageUp PageDown: không chuyển phím khi con trỏ nằm trong (cả ô trong popover / hộp thoại Nuxt UI). */
export const KHONG_CHUYEN_PHIM = 'input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="combobox"], '
  + '[role="listbox"], [role="slider"], [role="radiogroup"], [role="menu"], [role="dialog"], [role="alertdialog"]'

export interface SuKienPhim {
  key: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean; defaultPrevented: boolean; target: EventTarget | null
}

/** Hướng lật trang (1 / −1) nếu trang chính nên chuyển phím này sang bản xem trước, 0 nếu không. */
export function huongLat(e: SuKienPhim, hopDangMo = false): 0 | 1 | -1 {
  const d = PHIM_LAT[e.key]
  if (!d || hopDangMo || e.altKey || e.ctrlKey || e.metaKey || e.defaultPrevented) return 0
  const t = e.target as Element | null
  if (t && typeof t.closest === 'function' && t.closest(KHONG_CHUYEN_PHIM)) return 0
  return d
}

type KhoDoc = Pick<Storage, 'getItem'>
type KhoGhi = Pick<Storage, 'setItem'>

function khoMacDinh(): Storage | null {
  try { return localStorage } catch { return null }
}

/** Mức đã nhớ (trình duyệt chặn lưu / chưa có → 1). */
export function docZoom(kho: KhoDoc | null = khoMacDinh()): number {
  try { return kepZoom(parseFloat(kho?.getItem(KHOA_ZOOM) ?? '')) } catch { return 1 }
}

/** Kẹp rồi nhớ; trả mức đã kẹp. */
export function ghiZoom(z: number, kho: KhoGhi | null = khoMacDinh()): number {
  const v = kepZoom(z)
  try { kho?.setItem(KHOA_ZOOM, String(v)) } catch { /* trình duyệt chặn lưu */ }
  return v
}
