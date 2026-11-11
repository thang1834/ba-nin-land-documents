// Sửa .py → F5 (Q3): máy chủ dựng lại app khi code đổi; /api/he-thong/khoi-dong trả `nap_lai` = dấu lần nạp lại ('' khi chưa nạp lại).
// Tab vừa tải lại mà dấu khác dấu lần tải trước của CHÍNH tab đó (sessionStorage) → một thông báo nổi, không liệt kê file
// (người dùng chốt 03/11/2026). Tab mở lần đầu không báo.
export const CAU_NAP_LAI = 'Đã cập nhật giao diện bản mới'
export const CAU_NAP_LAI_LOI =
  'Mã vừa sửa có lỗi — giao diện đang chạy bản trước. Xem cửa sổ lệnh (chạy ở khay: chuột phải biểu tượng → Mở nhật ký), sửa xong tải lại trang (F5).'
export const CAU_CAN_KHOI_DONG_LAI =
  'Đã sửa phần mã chỉ có tác dụng sau khi khởi động lại giao diện: tắt rồi mở lại chay_giao_dien.bat.'
const KHOA = 'gtdd_nap_lai'

type Kho = Pick<Storage, 'getItem' | 'setItem'>

function khoMacDinh(): Kho | null {
  try {
    return typeof sessionStorage === 'undefined' ? null : sessionStorage
  } catch {
    return null
  }
}

export function vuaNapLai(ma: string, kho: Kho | null = khoMacDinh()): boolean {
  if (!kho) return false
  try {
    const cu = kho.getItem(KHOA)
    kho.setItem(KHOA, ma)
    return !!ma && cu !== null && cu !== ma
  } catch {
    return false
  }
}
