// Câu trạng thái "Nhận từ điện thoại" của trang Tiếp nhận khi chưa đang nhận (như cau_tat của ui/views/10_tiep_nhan.py). PR #160/#164:
// máy chủ tiếp nhận bị nhập sai PIN tổng 30 lần (mọi IP) thì tự đóng phiên với cờ khoa_vi_sai_pin — ghi lý do thay "Chưa mở nhận hồ sơ".
export const CAU_KHOA_VI_SAI_PIN = 'Đã tạm ngừng — nhập sai PIN nhiều lần, bấm Mở nhận hồ sơ để tạo PIN mới'

export function cauChuaNhan(trang: string, khoaViSaiPin = false): string {
  if (trang === 'tat') return 'Máy chủ tiếp nhận chưa chạy'
  if (trang === 'ban') return 'Máy chủ tiếp nhận đang bận'
  if (trang === 'khac') return 'Máy chủ ở cổng tiếp nhận thuộc thư mục dữ liệu khác'
  return khoaViSaiPin ? CAU_KHOA_VI_SAI_PIN : 'Chưa mở nhận hồ sơ'
}
