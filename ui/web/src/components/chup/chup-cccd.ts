// Một nút "Chụp CCCD" dùng chung (29/12/2026 — Walter: hai nút mặt trước / mặt sau hơi thừa, chụp xong phải chờ load mới chụp tiếp
// được): nút chính chụp mặt kế tiếp còn thiếu, xử lý mặt vừa chụp (cắt thẻ, đọc QR/OCR ở máy chủ) chạy nền theo hàng đợi tuần tự
// nên chụp liên tiếp hai mặt không chờ nhau. Trang Điện thoại (MucDon.vue), Nhập đơn tripod + chọn file (pages/nhap_don.vue) cùng
// dùng hai phần thuần này; tính năng "Chỉ in CCCD" khi làm nối vào đây thay vì viết luồng chụp riêng.
// Không đổi API máy chủ: hàng đợi chỉ xếp thứ tự gọi các tuyến sẵn có trong trình duyệt (máy chủ vẫn khóa hàng đơn /
// _CARD_READ_LOCK như trước, kết quả cũ bị bỏ theo sha256).

export type MatCccd = 'truoc' | 'sau'

/** Mặt nút chính chụp kế tiếp: mặt còn thiếu đầu tiên (đã có trên máy chủ hoặc đã chụp đang chờ xử lý nền đều tính là có);
 *  đủ hai mặt → null (chụp lại từng mặt ở thẻ ảnh / phím riêng). */
export function matKeTiep(co: Record<MatCccd, boolean>): MatCccd | null {
  if (!co.truoc) return 'truoc'
  if (!co.sau) return 'sau'
  return null
}

export interface HangDoiNen {
  /** Xếp một việc nền: chạy sau các việc đã xếp, trả lời ngay (không khóa nút chụp mặt kế tiếp). Việc hỏng không chặn việc sau;
   *  nơi gọi tự bắt lỗi trong việc của mình để hiện đúng mặt đó. Trả lời hứa của chính việc đó cho nơi nào cần chờ (test). */
  them(viec: () => Promise<void>): Promise<void>
}

/** Hàng đợi nền tuần tự trong trang: cắt/gửi từng mặt lần lượt theo thứ tự chụp, không gửi chồng lên nhau. */
export function taoHangDoiNen(): HangDoiNen {
  let chuoi: Promise<void> = Promise.resolve()
  return {
    them(viec) {
      const chay = chuoi.catch(() => undefined).then(viec)
      chuoi = chay
      return chay
    },
  }
}
