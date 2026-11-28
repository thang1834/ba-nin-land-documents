// Cột đơn đã lưu theo ngày của trang Nhập đơn (11/11/2026 — DonTrungTam.vue): mục menu chuột phải, tiêu đề khung xem PDF, độ rộng cột
// (dùng chung với chung/CotTheoNgay.vue). Tách khỏi .vue để test không cần Nuxt UI.

// ---- Menu chuột phải của từng đơn ở cột Theo ngày (18/11/2026 — người dùng: "chuột phải vào từng đơn để xuất file thủ công, bỏ nút
// xuất file ở trên này đi"; "chuột phải vào đơn để preview đơn, không hiển thị ở đây"): xem / xuất đúng đơn đó, thay nút Xuất file trên
// hàng nút và nút PDF cuối hàng đơn (DonTrungTam.vue).
export const MUC_XEM_PDF = 'Xem PDF đơn'
export const MUC_XEM_CCCD = 'Xem PDF CCCD'
export const MUC_XUAT_WORD = 'Xuất Word (.docx)'
export const MUC_XUAT_PDF = 'Xuất PDF'

/** Một PDF để trang hiện ngay trong khung bên phải (18/11/2026 — người dùng: "click vào đơn thì hiển thị nội dung đơn chứ sao lại mở
 *  trang mới xem pdf ?"): cột Theo ngày phát `xem` với tiêu đề + cách tải (tuyến cần header ngữ cảnh / Authorization nên tải bằng fetch). */
export interface XemPdf { tieu_de: string; lay: () => Promise<Blob> }
/** Tiêu đề khung xem PDF: họ tên (không có thì mã) — loại giấy. */
export function tieuDeXem(ho_ten: string, ma: string, loai: 'don' | 'cccd'): string {
  return `${ho_ten.trim() || ma} — ${{ don: 'PDF đơn', cccd: 'PDF CCCD' }[loai]}`
}

// ---- Danh sách của cột theo ngày là UListbox của Nuxt UI v4 (29/11/2026 — DonTrungTam, TiepNhanTrungTam; trước là hàng nút tự dựng).
/** Lớp `ui` của UListbox trong cột: bỏ khung + cuộn riêng của danh sách (cột đã cuộn ở `.dl-ds`), hàng không đệm (đệm ở `.dl-mo`, nền
 *  hàng ở `.dl-hang` của CotTheoNgay.vue); `dl-listbox` để phím của trang (← → lật trang, R xoay…) vẫn nhận khi con trỏ ở một hàng.
 *  Nền "hàng được tô" của UListbox chỉ hiện khi hàng có con trỏ bàn phím (focus-visible): Reka tô sẵn hàng đầu lúc dựng danh sách, trông
 *  như đang chọn đơn / hồ sơ đầu dù chưa bấm (thử tay 29/11/2026). */
export const UI_DS_COT = {
  root: 'ring-0 rounded-none overflow-visible', content: 'dl-listbox max-h-none overflow-visible', group: 'p-0',
  item: 'p-0 gap-1 items-stretch cursor-pointer data-highlighted:not-data-disabled:before:bg-transparent '
    + 'data-highlighted:not-data-disabled:focus-visible:before:bg-elevated/50',
}
/** Id của hàng UListbox chứa `el` (UListbox không nhận thuộc tính riêng cho từng hàng → nội dung hàng mang `data-hang="<id>"`); không ở
 *  hàng nào → null. */
export function idHang(el: EventTarget | null): number | null {
  const v = (el as Element | null)?.closest?.('[role="option"]')?.querySelector('[data-hang]')?.getAttribute('data-hang')
  return v ? Number(v) : null
}
/** Hàng (role option) của id `id` trong `khung`; không có → null. */
export function hangCua(khung: ParentNode | null | undefined, id: number): HTMLElement | null {
  return khung?.querySelector(`[data-hang="${id}"]`)?.closest<HTMLElement>('[role="option"]') ?? null
}

// ---- Độ rộng cột Theo ngày (12/11/2026): kéo khe ở mép phải cột để đổi, nhấp đúp về mặc định, nhớ theo trình duyệt — như cột của trang
// Tiếp nhận. Cột thu gọn (44 px) và bố cục cửa sổ hẹp (cột nằm trên, rộng hết hàng) không dùng độ rộng này.
export const RONG_COT_MAC_DINH = 250
export const RONG_COT_MIN = 200
export const RONG_COT_MAX = 480
export const KHOA_RONG_COT = 'gtdd_nd_da_luu_rong'

/** Kẹp độ rộng cột (px, làm tròn) vào RONG_COT_MIN–RONG_COT_MAX; không phải số dương → mặc định (`macDinh`). */
export function kepRongCot(px: number, macDinh = RONG_COT_MAC_DINH): number {
  return Number.isFinite(px) && px > 0 ? Math.min(RONG_COT_MAX, Math.max(RONG_COT_MIN, Math.round(px))) : macDinh
}

function khoMacDinh(): Storage | null {
  try { return localStorage } catch { return null }
}

/** Độ rộng đã nhớ (chưa có / hỏng / trình duyệt chặn lưu → mặc định; giá trị ngoài giới hạn đọc lại vẫn kẹp). `khoa` / `macDinh`:
 *  cột của trang khác (Tiếp nhận — components/chung/CotTheoNgay.vue, 20/11/2026) nhớ riêng, mặc định riêng. */
export function docRongCot(kho: Pick<Storage, 'getItem'> | null = khoMacDinh(), khoa = KHOA_RONG_COT, macDinh = RONG_COT_MAC_DINH): number {
  try { return kepRongCot(parseFloat(kho?.getItem(khoa) ?? ''), macDinh) } catch { return macDinh }
}

/** Kẹp rồi nhớ; trả độ rộng đã kẹp. */
export function ghiRongCot(px: number, kho: Pick<Storage, 'setItem'> | null = khoMacDinh(), khoa = KHOA_RONG_COT, macDinh = RONG_COT_MAC_DINH): number {
  const v = kepRongCot(px, macDinh)
  try { kho?.setItem(khoa, String(v)) } catch { /* trình duyệt chặn lưu */ }
  return v
}
