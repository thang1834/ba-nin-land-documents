// Cột đơn đã lưu theo ngày của trang Nhập đơn (11/11/2026 — DonTrungTam.vue): mục menu chuột phải, tiêu đề khung xem PDF, độ rộng cột
// (dùng chung với chung/CotTheoNgay.vue). Tách khỏi .vue để test không cần Nuxt UI.

// ---- Menu chuột phải của từng đơn ở cột Theo ngày (18/11/2026 — người dùng: "chuột phải vào từng đơn để xuất file thủ công, bỏ nút
// xuất file ở trên này đi"; "chuột phải vào đơn để preview đơn, không hiển thị ở đây"): xem / xuất đúng đơn đó, thay nút Xuất file trên
// hàng nút và nút PDF cuối hàng đơn (DonTrungTam.vue).
// nhãn menu qua khóa ndt.* (#1046) — hàm để đổi ngôn ngữ vẽ lại
import { chu } from '../../ngon-ngu'

export const MUC_XEM_PDF = () => chu('ndt.xem_pdf')
export const MUC_XEM_CCCD = () => chu('ndt.xem_cccd')
export const MUC_XUAT_WORD = () => chu('ndt.xuat_word')
export const MUC_XUAT_PDF = () => chu('ndt.xuat_pdf')

/** Một PDF để trang hiện ngay trong khung bên phải (18/11/2026 — người dùng: "click vào đơn thì hiển thị nội dung đơn chứ sao lại mở
 *  trang mới xem pdf ?"): cột Theo ngày phát `xem` với tiêu đề + cách tải (tuyến cần header ngữ cảnh / Authorization nên tải bằng fetch). */
export interface XemPdf { tieu_de: string; lay: () => Promise<Blob> }
/** Tiêu đề khung xem PDF: họ tên (không có thì mã) — loại giấy. */
export function tieuDeXem(ho_ten: string, ma: string, loai: 'don' | 'cccd'): string {
  return `${ho_ten.trim() || ma} — ${chu(loai === 'don' ? 'ndt.pdf_don' : 'ndt.pdf_cccd')}`
}

// ---- Danh sách của cột theo ngày là UListbox của Nuxt UI v4 (29/11/2026 — DonTrungTam, TiepNhanTrungTam; trước là hàng nút tự dựng).
/** Lớp `ui` của UListbox trong cột: bỏ khung + cuộn riêng của danh sách (cột đã cuộn ở `.dl-ds`), hàng không đệm (đệm ở `.dl-mo`, nền
 *  hàng ở `.dl-hang` của CotTheoNgay.vue); `dl-listbox` để phím của trang (← → lật trang, R xoay…) vẫn nhận khi con trỏ ở một hàng.
 *  Nền "hàng được tô" của UListbox chỉ hiện khi hàng có con trỏ bàn phím (focus-visible): Reka tô sẵn hàng đầu lúc dựng danh sách, trông
 *  như đang chọn đơn / hồ sơ đầu dù chưa bấm (thử tay 29/11/2026). */
export const UI_DS_COT = {
  root: 'ring-[length:var(--gtdd-vong-0)] rounded-none overflow-visible', content: 'dl-listbox max-h-none overflow-visible', group: 'p-0',
  item: 'p-0 gap-1 items-stretch cursor-pointer data-highlighted:not-data-disabled:before:bg-transparent '
    + 'data-highlighted:not-data-disabled:focus-visible:before:bg-elevated/50',
}
/** Thêm vào mỗi mục của UListbox (kiểm chéo #879): typeahead của Reka (gõ một chữ khi con trỏ ở hàng → nhảy tới hàng có chữ đầu đó) đọc
 *  `textValue` của giá trị hàng trước nội dung hàng — để rỗng thì không hàng nào khớp, phím một chữ chỉ còn là phím tắt của trang (R xoay,
 *  `/` vào ô tìm, g-chữ sang trang). Mục phải là giá trị của hàng: UListbox không đặt `value-key`, so hàng bằng `by="id"`. */
export const KHONG_TYPEAHEAD = { textValue: '' } as const
/** Mục UListbox của từng hàng, giữ nguyên đối tượng khi dữ liệu và lớp của hàng không đổi (đo 29/11/2026, một ngày 2.000 hồ sơ ở Tiếp
 *  nhận: dựng mục mới cho mọi hàng mỗi lần đổi hồ sơ đang chọn làm mỗi phím ↓ mất khoảng 0,6 giây — mọi hàng UListbox vẽ lại; giữ đối
 *  tượng thì chỉ hai hàng đổi lớp vẽ lại). `nho` là bộ nhớ của danh sách đó (Map id → mục), chỉ còn giữ hàng đang có. */
export function mucGiu<T extends { id: number }, M extends { id: number; class: string }>(
  ds: readonly T[], lop: (x: T) => string, tao: (x: T, lop: string) => M, nho: Map<number, { x: T; m: M }>,
): M[] {
  const cu = new Map(nho)
  nho.clear()
  return ds.map(x => {
    const l = lop(x), c = cu.get(x.id)
    const m = c && c.x === x && c.m.class === l ? c.m : tao(x, l)
    nho.set(x.id, { x, m })
    return m
  })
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
/** Khóa dựng lại UListbox = dãy id các hàng (kiểm chéo #879): UListbox đặt khóa hàng theo VỊ TRÍ, Reka nhớ hàng được tô theo phần tử DOM
 *  → danh sách đổi (luồng sự kiện thêm đơn lên đầu, danh sách co lại) thì hàng được tô hiện đơn khác (Enter mở nhầm) hoặc là phần tử đã gỡ
 *  (mọi hàng tabindex -1, Tab không vào được). Đổi khóa = dựng lại cả danh sách, Reka về trạng thái đầu. */
export const khoaDs = (ds: readonly { id: number }[]): string => ds.map(d => d.id).join(',')
/** Sau khi danh sách dựng lại: đưa con trỏ về hàng `id` qua phím của UListbox (vào danh sách = tô hàng đầu, rồi ↓ tới hàng đó) — để hàng
 *  được tô của Reka (Enter bấm hàng này) trùng hàng có con trỏ. Không còn hàng đó → false. Gọi bằng setTimeout 0, không nextTick: lúc dựng,
 *  ListboxRoot tự tô hàng đầu sau hai lượt nextTick (highlightSelected) — gọi sớm hơn thì hàng được tô bị kéo về hàng đầu, Enter mở nhầm. */
export function veHang(khung: ParentNode | null | undefined, id: number): boolean {
  const ds = khung?.querySelector<HTMLElement>('.dl-listbox')
  const i = ds ? [...ds.querySelectorAll('[role="option"]')].findIndex(h => idHang(h) === id) : -1
  if (!ds || i < 0) return false
  ds.focus()
  for (let k = 0; k < i; k++) ds.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', cancelable: true }))
  return true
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
