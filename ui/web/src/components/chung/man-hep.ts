// Màn hẹp (UX-6, 29/11/2026 — người dùng chốt 28/11: "có thể sẽ có người dùng máy tính bảng"): dưới 860 px (cùng mốc 859 px của
// các @media sẵn có — SplitPane, CotTheoNgay, Nhập đơn, Tiếp nhận) dải thanh bên 60 px ẩn, danh sách trang thành ngăn trượt
// (USlideover bên trái, ThanhBen.vue) mở bằng nút ☰ ở hàng đầu vùng trang (AppShell.vue).
// Ngăn trượt đóng khi: chọn một trang (đường dẫn đổi), Esc, chạm ra ngoài (hai việc sau do USlideover tự làm) và khi cửa sổ đổi bề
// rộng qua mốc (thanh bên đang mở ở màn rộng không tự thành ngăn trượt phủ trang, và ngược lại). Màn rộng giữ như cũ: chuyển trang
// không thu thanh bên đang mở.
import { onBeforeUnmount, ref, watch, type Ref } from 'vue'

export const MOC_HEP = '(max-width: 859px)'
/** Nút chỉ biểu tượng trên màn cảm ứng (`pointer: coarse`): cao / rộng 40 px, biểu tượng giữa nút (01/12/2026 — trang nhập liệu). */
export const NUT_CHAM = 'pointer-coarse:size-10 pointer-coarse:justify-center'

/** true khi cửa sổ hẹp hơn 860 px; theo dõi đổi bề rộng (xoay máy tính bảng, kéo cửa sổ). Không có matchMedia (test cũ) → false. */
export function useManHep(): Ref<boolean> {
  const mq = typeof window !== 'undefined' && typeof window.matchMedia === 'function' ? window.matchMedia(MOC_HEP) : null
  const hep = ref(!!mq?.matches)
  if (!mq) return hep
  const doi = (e: MediaQueryListEvent) => { hep.value = e.matches }
  mq.addEventListener('change', doi)
  onBeforeUnmount(() => mq.removeEventListener('change', doi))
  return hep
}

/** Đóng ngăn trượt / thanh bên `mo` khi đổi bề rộng qua mốc và khi đường dẫn đổi lúc đang ở màn hẹp. */
export function ganDongNganTruot(mo: Ref<boolean>, hep: Ref<boolean>, duong: () => string) {
  watch(hep, () => { mo.value = false })
  watch(duong, () => { if (hep.value) mo.value = false })
}
