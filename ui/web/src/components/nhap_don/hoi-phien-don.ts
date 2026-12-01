// Nhịp hỏi phiên đơn điện thoại của trang Nhập đơn (pages/nhap_don.vue; tách ra 29/11/2026, UX-5): hỏi khi tab đang hiện (rev đổi →
// bản xem trước tự lấy lại); tab được bấm vào → lấy lại quyền đơn đang mở của máy nếu tab khác đã giữ. 18/11/2026: nhịp theo
// don.nhipHoiPhien — 2 giây khi đang chờ ảnh (có tiêu điểm, phiên chưa đủ ảnh, vừa có động: đơn / rev đổi, gõ, bấm, quay lại tab), còn
// lại 20 giây, tab ẩn thì thôi; hiện lại / có tiêu điểm → hỏi ngay. Mỗi lượt hẹn sau khi lượt trước xong (không chồng lời hỏi).
import { onBeforeUnmount, onMounted, watch } from 'vue'
import { HOI_DAY_MS, nhipHoiPhien, type taoDon } from './don'

type Don = ReturnType<typeof taoDon>

export function useHoiPhienDon({ don, hoiPhien }: Pick<Don, 'don' | 'hoiPhien'>) {
  let hen: ReturnType<typeof setTimeout> | undefined
  let henDen = 0
  let dangHoi = false
  let thoiHoi = false
  let lanDong = Date.now()
  function henHoi(ngay = false) {
    clearTimeout(hen)
    hen = undefined
    const cho = nhipHoiPhien({ an: document.visibilityState !== 'visible', tieuDiem: document.hasFocus(), du: !!don.tt?.du,
      tuLanDong: Date.now() - lanDong })
    if (thoiHoi || cho == null) return
    const tre = ngay ? 0 : cho
    henDen = Date.now() + tre
    hen = setTimeout(() => {
      hen = undefined
      dangHoi = true
      void hoiPhien(document.hasFocus()).finally(() => { dangHoi = false; henHoi() })
    }, tre)
  }
  /** Có động trên trang: đang hẹn thưa thì hẹn lại theo nhịp dày (không hỏi ngay mỗi phím gõ). */
  function coDong() {
    lanDong = Date.now()
    if (!dangHoi && hen !== undefined && henDen - Date.now() > HOI_DAY_MS) henHoi()
  }
  watch(() => [don.id, don.rev], coDong)
  const khiTieuDiem = () => { lanDong = Date.now(); if (!dangHoi) henHoi(true) }
  const khiHienAn = () => { if (!dangHoi) henHoi(document.visibilityState === 'visible') }
  onMounted(() => {
    henHoi()
    window.addEventListener('focus', khiTieuDiem)
    document.addEventListener('visibilitychange', khiHienAn)
    window.addEventListener('keydown', coDong, { passive: true })
    window.addEventListener('pointerdown', coDong, { passive: true })
  })
  onBeforeUnmount(() => {
    thoiHoi = true
    clearTimeout(hen)
    window.removeEventListener('focus', khiTieuDiem)
    document.removeEventListener('visibilitychange', khiHienAn)
    window.removeEventListener('keydown', coDong)
    window.removeEventListener('pointerdown', coDong)
  })
}
