// Sửa .py → F5 (Q3): máy chủ dựng lại app khi code đổi; /api/he-thong/khoi-dong trả `nap_lai` = dấu lần nạp lại ('' khi chưa nạp lại).
// Tab vừa tải lại mà dấu khác dấu lần tải trước của CHÍNH tab đó (sessionStorage) → một thông báo nổi, không liệt kê file
// (người dùng chốt 03/11/2026). Tab mở lần đầu không báo.
export const CAU_NAP_LAI = 'Đã cập nhật giao diện bản mới'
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
