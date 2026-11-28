// Máy thợ của người đang đăng nhập cho việc gọi 9router (18/11/2026 — người dùng: "chạy ocr thì giao tiếp với 9router ở máy (chỉ admin
// thôi)"): trang Chạy bước OCR / Đổi tên theo mã GCN hỏi GET /may-tho/cua-toi (kèm tên máy đang mở app — lệnh `ten_may` của app; app 0.7.0
// chưa có thì '' và máy chủ chọn máy thợ nào của người đó) lúc mở rồi mỗi NHIP_MAY_THO_MS: người không phải quản trị viên → trang ẩn nút
// chạy OCR / công tắc model OCR; quản trị viên → dòng máy thợ nhận việc + "9router trên máy này: …" (MayThoDich.vue).
import { computed, onBeforeUnmount, ref } from 'vue'
import { tenMay as docTenMay } from '../../api/app-ba-nin'
import { tinhTrangMayTho, type TinhTrangMayTho } from './may-tho'

export const NHIP_MAY_THO_MS = 30_000

export function useMayThoCuaToi(cungMay = false) {
  const tt = ref<TinhTrangMayTho | null>(null)
  const tenMay = ref('')
  let hen: ReturnType<typeof setInterval> | undefined
  let dung = false
  /** `theoNhip`: lượt hỏi theo nhịp — lượt sau là lần thử lại, nên tắt thử lại của lớp gọi chung (không dồn yêu cầu khi máy chủ bận). */
  async function nap(theoNhip = false) {
    try {
      tt.value = await tinhTrangMayTho(tenMay.value, cungMay, theoNhip ? { thuLai: false } : undefined)
    } catch { /* mất mạng: giữ lần trước, lượt sau hỏi lại */ }
  }
  void (async () => {
    tenMay.value = await docTenMay()
    await nap()
    if (!dung) hen = setInterval(() => { void nap(true) }, NHIP_MAY_THO_MS)
  })()
  onBeforeUnmount(() => {
    dung = true
    clearInterval(hen)
  })
  return {
    tt, tenMay, nap,
    /** null khi chưa biết (đang hỏi máy chủ). */
    quanTri: computed(() => (tt.value ? tt.value.quan_tri : null)),
    /** App có lệnh mới (ten_may trả tên) → cũng có chon_thu_muc: hiện nút Chọn thư mục. */
    coHopChon: computed(() => !!tenMay.value),
  }
}
