// Hỏi lại trước khi chuyển trang trong ứng dụng khi trang còn việc chưa lưu: hộp UModal của Nuxt UI (HopHoiRoiTrang) thay
// window.confirm (13/11/2026). `cau()` trả câu mô tả thứ sẽ mất, rỗng = không còn gì dở, đi luôn. Tải lại / đóng tab vẫn là hộp của
// trình duyệt (`beforeunload` ở từng trang — trình duyệt không cho thay hộp đó).
// 17/11/2026 — đổi ĐỊA BÀN ở ô Địa bàn làm việc cũng làm mất việc dở của trang dựng lại theo địa bàn (Đổi tên theo mã GCN trên máy chủ
// trung tâm — KhungDiaBanTt dựng lại khe theo địa bàn): trang gọi useHoiRoiTrang(cau, { doiDiaBan: câu }) để đăng ký câu hỏi; ô chọn địa
// bàn (ChonDiaBan, ChonDiaBanWeb) gọi hàm của useHoiDoiDiaBan() trước khi đổi — cùng hộp, tiêu đề "Đổi địa bàn?".
// 18/11/2026 — mọi câu của useHoiRoiTrang cũng ghi vào cauRoiTrang: vỏ hỏi conViecDo() trước khi tự tải lại trang vì có bản mới
// (api/ban-web.ts) — còn việc dở thì chỉ hiện thông báo, không tự tải.
import { useOverlay } from '@nuxt/ui/composables'
import { onBeforeUnmount } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import HopHoiRoiTrang from './HopHoiRoiTrang.vue'
import { chu } from '../../ngon-ngu'

const cauDoiDiaBan = new Set<() => string>()        // câu của các trang đang mở mà đổi địa bàn là mất việc dở
const cauRoiTrang = new Set<() => string>()         // câu của các trang đang mở (useHoiRoiTrang)

/** Trang đang mở còn việc chưa lưu (một câu của useHoiRoiTrang khác rỗng). */
export function conViecDo(): boolean {
  return [...cauRoiTrang].some(f => !!f())
}

/** Ô chọn địa bàn gọi trong setup → hàm hỏi trước khi đổi địa bàn: true = đổi được (không trang nào còn việc dở, hoặc người dùng bấm
 *  Đổi địa bàn), false = ở lại. */
export function useHoiDoiDiaBan() {
  const overlay = useOverlay()
  return async (): Promise<boolean> => {
    const c = [...cauDoiDiaBan].map(f => f()).find(Boolean)
    if (!c) return true
    const hop = overlay.create(HopHoiRoiTrang, { destroyOnClose: true })
    return (await hop.open({ cau: c, tieuDe: chu('chung.doi_dia_ban_hoi'), nhanRoi: chu('chung.doi_dia_ban') })) === true
  }
}

export function useHoiRoiTrang(cau: () => string, them?: { doiDiaBan?: () => string }) {
  const overlay = useOverlay()
  let dangMo: { close: (roi: boolean) => void } | null = null
  const doi = them?.doiDiaBan
  cauRoiTrang.add(cau)
  if (doi) cauDoiDiaBan.add(doi)
  onBeforeUnmount(() => {
    cauRoiTrang.delete(cau)
    if (doi) cauDoiDiaBan.delete(doi)
  })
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
