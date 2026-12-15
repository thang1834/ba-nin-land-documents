// Tab TV/kiosk bản đồ cho bà con tự xem (15/12/2026): không chạm đủ lâu thì về màn hình chờ, bỏ thửa đang chọn.
export const HAN_CHO_TV_MS = 3 * 60 * 1000

/** Đã quá hạn không chạm chưa (chamCuoi: mốc chạm/gõ cuối, bayGio: hiện tại — ms). */
export function nenVeChoTv(chamCuoi: number, bayGio: number, han = HAN_CHO_TV_MS): boolean {
  return bayGio - chamCuoi >= han
}
