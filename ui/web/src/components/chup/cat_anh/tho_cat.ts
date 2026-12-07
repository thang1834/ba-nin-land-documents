// Web Worker chạy cat_trang.ts ngoài luồng giao diện (gui_anh.ts tạo mỗi ảnh một lần rồi bỏ): tìm + nắn ảnh 4000 px mất ~0,5–0,9 s trên máy
// bàn, điện thoại chậm hơn — chạy ở luồng chính thì trang đứng hình lúc đang cắt. Nhận ảnh RGBA (chuyển quyền bộ đệm, không chép), trả ảnh
// đã cắt (chuyển quyền) hoặc { anh: null } khi không thấy, { loi } khi hỏng.
import { catTrang, type LoaiTrang } from './cat_trang'

interface Vao { width: number; height: number; data: Uint8ClampedArray; loai: LoaiTrang; kemQr?: boolean }
const pham = self as unknown as {
  onmessage: ((e: MessageEvent<Vao>) => void) | null
  postMessage(m: unknown, chuyen?: Transferable[]): void
}

pham.onmessage = e => {
  const { width, height, data, loai, kemQr } = e.data
  try {
    const r = catTrang({ width, height, data }, loai, kemQr)
    if (r.anh) {
      const qr = r.qr ?? []
      pham.postMessage({ anh: r.anh, chatLuong: r.chatLuong, qr }, [r.anh.data.buffer, ...qr.map(x => x.data.buffer)])
    }
    else pham.postMessage({ anh: null })
  } catch (loi) {
    pham.postMessage({ loi: String(loi) })
  }
}
