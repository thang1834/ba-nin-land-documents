// Điện thoại tripod của địa bàn trên máy chủ trung tâm (29/11/2026, UX-5 — chung cho trang Nhập đơn và Tiếp nhận): hỏi
// GET /api/v1/dia-ban/{id}/tripod mỗi 4 giây khi tab đang hiện; lượt sau là lần thử lại (docTripodTt tắt thử lại của lớp gọi chung),
// lỗi → coi như chưa có điện thoại nào trên giá. Phần thuần (nhãn, phím F8 / F9, câu sau khi chụp) ở tripod.ts.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { docTripodTt, type TripodTt, tripodTuMayChu } from './trung-tam'

export const NHIP_TRIPOD_MS = 4000

/** `ngay`: hỏi luôn lúc gắn trang (Tiếp nhận), không thì lượt đầu sau một nhịp (Nhập đơn). */
export function useTripodTt(diaBan: () => number | null | undefined, ngay = false) {
  const tripodTt = ref<TripodTt | null>(null)
  const tripod = computed(() => tripodTuMayChu(tripodTt.value))
  let hen: ReturnType<typeof setInterval> | undefined
  async function nap() {
    const id = diaBan()
    if (id == null || document.visibilityState === 'hidden') return
    try { tripodTt.value = await docTripodTt(id) } catch { tripodTt.value = null }
  }
  onMounted(() => {
    if (ngay) void nap()
    hen = setInterval(() => { void nap() }, NHIP_TRIPOD_MS)
  })
  onBeforeUnmount(() => clearInterval(hen))
  return { tripodTt, tripod, nap }
}
