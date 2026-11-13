// Hỏi lại trước khi chuyển trang trong ứng dụng khi trang còn việc chưa lưu: hộp UModal của Nuxt UI (HopHoiRoiTrang) thay
// window.confirm (13/11/2026). `cau()` trả câu mô tả thứ sẽ mất, rỗng = không còn gì dở, đi luôn. Tải lại / đóng tab vẫn là hộp của
// trình duyệt (`beforeunload` ở từng trang — trình duyệt không cho thay hộp đó).
import { useOverlay } from '@nuxt/ui/composables'
import { onBeforeRouteLeave } from 'vue-router'
import HopHoiRoiTrang from './HopHoiRoiTrang.vue'

export function useHoiRoiTrang(cau: () => string) {
  const overlay = useOverlay()
  let dangMo: { close: (roi: boolean) => void } | null = null
  onBeforeRouteLeave(async () => {
    const c = cau()
    if (!c) return true
    // lượt chuyển trang mới khi hộp còn mở (nút Back của trình duyệt): hộp cũ coi như Ở lại, hỏi lại cho lượt mới
    dangMo?.close(false)
    const hop = overlay.create(HopHoiRoiTrang, { destroyOnClose: true })
    dangMo = hop
    const roi = await hop.open({ cau: c })
    if (dangMo === hop) dangMo = null
    return roi === true
  })
}
