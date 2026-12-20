// Phím tắt dùng chung cả ứng dụng (18/11/2026, người dùng: "gợi ý cải thiện để công việc thực hiện trơn chu hơn, ví dụ như thêm các Kbd…"
// → "Làm cả 3 đợt"). Một sổ đăng ký: mỗi trang khai các phím / lệnh của nó bằng `usePhimTrang` (tự gỡ khi rời trang); vỏ ứng dụng
// (AppShell) đọc sổ để:
//   - hộp "Phím tắt" (`?`, HopPhimTat.vue) liệt kê phím chung + phím của trang đang mở, theo nhóm;
//   - Ctrl/⌘ K có thêm nhóm "Trang này" — các lệnh có `chay` (bấm là chạy, như bấm nút);
//   - Ctrl/⌘ S chạy lệnh `luu` của trang (trang không có thì chỉ chặn hộp "Lưu trang" của trình duyệt).
// 29/11/2026 (UX-4): chữ phím của mọi lệnh lấy từ bảng api/bang-phim.ts (Vitest soát trùng / đè phím trình duyệt); trang bắt phím ở
// cửa sổ qua `useBatPhim` (không tự addEventListener('keydown') — Vitest soát), hoặc defineShortcuts với khóa dựng từ bảng. Phím trong ô
// lưới / khung ảnh do chính thành phần bắt (@keydown) — trang vẫn khai ở sổ để hộp `?` liệt kê đủ.
import { computed, onBeforeUnmount, onMounted, ref, shallowReactive } from 'vue'
import { PHIM_CHUNG_K } from './bang-phim'
import { chu } from '../ngon-ngu'

export interface PhimTrang {
  nhan: string                  // "Lưu cả hồ sơ"
  kbds?: string[]               // ['meta', 'enter'] — cách viết của UKbd / defineShortcuts
  nhom?: string                 // nhóm trong hộp Phím tắt (mặc định "Trang này")
  chay?: () => void             // có → hiện trong Ctrl K, bấm là chạy
  luu?: boolean                 // lệnh Ctrl/⌘ S chạy
  icon?: string
}

const so = shallowReactive(new Map<symbol, () => PhimTrang[]>())

/** Hộp Phím tắt đang mở — AppShell vẽ hộp; phím `?` và nút ở trang Hỏi đáp mở (19/11/2026 bỏ nút bàn phím ở đầu trang). */
export const moHopPhim = ref(false)

/** Phím `?` mở / đóng hộp Phím tắt — cả khi đang gõ trong ô nhập một dòng (19/11/2026, người dùng "ấn ? chưa mở lên cái show phím tắt":
 *  trang Rà soát OCR gần như luôn giữ con trỏ trong một ô, defineShortcuts bỏ qua phím khi đang gõ). Ô nhiều dòng (textarea), chỗ sửa
 *  chữ tự do (contenteditable) vẫn gõ được dấu ?; Ctrl / ⌘ / Alt + ?, đang gõ dấu tiếng Việt thì không tính.
 *  20/11/2026 thêm Ctrl / ⌘ + / (người dùng: "Thêm Ctrl + /"): bộ gõ tiếng Việt (Telex của Windows) giữ phím ? khi đang gõ trong ô, tổ hợp
 *  có Ctrl thì không — mở được ở mọi chỗ, kể cả ô nhiều dòng (Ctrl + / không gõ ra chữ). */
export function laPhimHoi(e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'altKey' | 'isComposing' | 'defaultPrevented'>,
  dang: Element | null): boolean {
  if (e.defaultPrevented || e.altKey) return false
  if (e.key === '/' && (e.ctrlKey || e.metaKey)) return true
  if (e.key !== '?' || e.ctrlKey || e.metaKey || e.isComposing) return false
  const el = dang as HTMLElement | null
  return !(el && (el.tagName === 'TEXTAREA' || el.isContentEditable))
}

/** Trang khai phím / lệnh của nó; `lay` đọc lại mỗi lần hiện (nhãn, điều kiện đổi theo trạng thái trang). */
export function usePhimTrang(lay: () => PhimTrang[]) {
  const k = Symbol('phim')
  onMounted(() => so.set(k, lay))
  onBeforeUnmount(() => so.delete(k))
}

/** Bắt phím ở cửa sổ (keydown, pha nổi bọt) suốt lúc thành phần còn gắn — như addEventListener lúc onMounted / removeEventListener lúc
 *  onBeforeUnmount trước đây (giữ nguyên thứ tự gọi giữa các trang); hàm tự xét điều kiện bỏ qua (đang gõ, hộp đang mở…). */
export function useBatPhim(bam: (e: KeyboardEvent) => void) {
  onMounted(() => window.addEventListener('keydown', bam))
  onBeforeUnmount(() => window.removeEventListener('keydown', bam))
}

export const phimTrang = computed(() => [...so.values()].flatMap(f => f()))

/** Chạy lệnh Lưu của trang (Ctrl/⌘ S); false khi trang không có lệnh Lưu. */
export function chayLuu(): boolean {
  const l = phimTrang.value.find(p => p.luu && p.chay)
  l?.chay!()
  return !!l
}

/** Phím chung (vỏ ứng dụng) — hiện đầu hộp Phím tắt. Nhãn theo khóa i18n chung.phim_* (#1046) nên là computed:
 *  đổi ngôn ngữ thì hộp Phím tắt vẽ lại nhãn; phím (kbds) giữ nguyên từ bảng bang-phim.ts. */
export const PHIM_CHUNG = computed<PhimTrang[]>(() => [
  { nhan: chu('chung.phim_tim'), kbds: PHIM_CHUNG_K.tim, nhom: chu('chung.chung') },
  { nhan: chu('chung.phim_xem'), kbds: PHIM_CHUNG_K.hoi, nhom: chu('chung.chung') },
  { nhan: chu('chung.phim_xem_go'), kbds: PHIM_CHUNG_K.hoi_go, nhom: chu('chung.chung') },
  { nhan: chu('chung.phim_luu'), kbds: PHIM_CHUNG_K.luu, nhom: chu('chung.chung') },
])

