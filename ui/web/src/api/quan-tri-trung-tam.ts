// Trang Quản trị máy chủ trung tâm của BẢN ĐÓNG GÓI (16/11/2026, người dùng chọn "Có, kèm (b)": gói gửi người dùng vẫn có trang Quản trị
// nhưng chỉ các mục máy chủ trung tâm — người dùng / thiết bị / nhật ký / địa chỉ máy chủ — và chỉ hiện khi Gmail đang đăng nhập app là
// quản trị viên của máy chủ trung tâm; phần quản trị địa bàn / kho / đóng gói vẫn bỏ khỏi gói).
// - Bản mã nguồn có trang Quản trị đầy đủ (pages/quan_tri.vue, nhóm Máy chủ trung tâm ở thanh bên quản trị) → không thêm trang này.
// - Bản đóng gói: máy chủ giao diện không liệt kê trang quan_tri (ui/api/trang.py TRANG_QUAN_TRI) và dong_goi.py thay chunk của nó bằng vỏ
//   rỗng → vỏ thêm trang này phía trình duyệt (như trang Cài đặt — api/noi-lam.ts) khi app trao phiên và người đó là quản trị viên.
//   Trang ở pages/quan_tri_trung_tam.vue, chunk riêng không bị bỏ (dong_goi.TRANG_QUAN_TRI_WEB chỉ có quan_tri).
import { trangThai, type Trang } from './trang-thai'
import { layPhien, trungTam } from './trung-tam'

export const TRANG_QUAN_TRI_TT: Trang = { ma: 'quan_tri_trung_tam', tieu_de: 'Quản trị', nhom: 'Quản trị', bieu_tuong: 'admin_panel_settings',
  duong_dan: '/quan_tri_trung_tam', mac_dinh: false, can_dia_ban: false, can_kho: false }

/** Gọi một lần lúc vỏ khởi động (sau khi có danh sách trang). Không có phiên, không phải quản trị viên hay máy chủ không trả lời → thôi. */
export async function themTrangQuanTriTrungTam() {
  const ds = trangThai.khoiDong?.trang
  if (!ds || ds.some(t => t.ma === 'quan_tri' || t.ma === TRANG_QUAN_TRI_TT.ma)) return
  if (!(await layPhien())) return
  try {
    const toi = await trungTam.get<{ nguoi: { vai: string } }>('/api/v1/toi')
    if (toi.nguoi.vai === 'admin' && !ds.some(t => t.ma === TRANG_QUAN_TRI_TT.ma)) ds.push({ ...TRANG_QUAN_TRI_TT })
  } catch { /* mất mạng / hết phiên: không có trang, mở lại app thì thử lại */ }
}
