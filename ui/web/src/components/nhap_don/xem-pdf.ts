// Xem PDF trong khung bên phải của trang Nhập đơn (18/11/2026 — người dùng: "click vào đơn thì hiển thị nội dung đơn chứ sao lại mở
// trang mới xem pdf ?"; tách khỏi pages/nhap_don.vue 29/11/2026, UX-5): đơn đã lưu (chuột phải → Xem PDF đơn / CCCD; đơn trên máy chủ
// không sửa được thì bấm) hiện ở khung xem trước, URL blob thu lại khi đóng / đổi; In = hộp in của trình xem PDF trong khung.
import { onBeforeUnmount, ref, type Ref } from 'vue'
import { LoiApi } from '../../api/client'
import { thongBao } from '../../api/thong-bao'
import type { XemPdf } from './da-luu'

import type { KhoaChu } from '../../ngon-ngu'

export const NUT_DONG_PDF: KhoaChu = 'nd.nut_dong_pdf'

/** `khungPdf`: ref của <iframe> xem PDF (template ref đặt ở trang). */
export function useXemPdf(khungPdf: Ref<HTMLIFrameElement | null>) {
  const xemPdf = ref<{ tieu_de: string; url: string } | null>(null)
  let lanXem = 0
  function dongPdf() {
    lanXem++
    if (xemPdf.value) URL.revokeObjectURL(xemPdf.value.url)
    xemPdf.value = null
  }
  async function hienPdf(x: XemPdf) {
    dongPdf()
    const l = lanXem
    try {
      const url = URL.createObjectURL(await x.lay())
      if (l !== lanXem) { URL.revokeObjectURL(url); return }
      xemPdf.value = { tieu_de: x.tieu_de, url }
    } catch (e) {
      if (l === lanXem) thongBao(e instanceof LoiApi ? e.loi : 'Không mở được file.', 'error')
    }
  }
  function inPdf() {
    try {
      khungPdf.value?.contentWindow?.focus()
      khungPdf.value?.contentWindow?.print()
    } catch {
      thongBao('Trình duyệt không in được khung PDF — chuột phải vào đơn → Xuất PDF rồi in file.', 'warning')
    }
  }
  onBeforeUnmount(dongPdf)
  return { xemPdf, dongPdf, hienPdf, inPdf }
}
