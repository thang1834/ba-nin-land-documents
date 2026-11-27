// Chữ đứng trước ba ô chọn của ô "Địa bàn làm việc" đầu trang (ChonDiaBan; 11/11/2026, người dùng: "làm lại UI UX chỗ này cho hợp lí hơn — ví
// dụ Bắc Ninh giờ là thành phố rồi"): cấp đơn vị THẬT của địa bàn đang chọn do máy chủ trả (cap_tinh 'Thành phố' / 'Tỉnh', cap_xa 'Xã' /
// 'Phường' / 'Đặc khu' — config.cap_tinh, cap_xa đọc DIA_CHI_2_CAP); '' = máy chủ chưa biết → chữ chung. Tên truy cập (aria-label) của
// ô luôn là tên chung NHAN_* — các câu hướng dẫn ở trang khác gọi "ô Phường / xã", "ô Thôn / TDP".
export const NHAN_TINH = 'Tỉnh / thành phố'
export const NHAN_XA = 'Phường / xã'
export const NHAN_THON = 'Thôn / TDP'

/** Dòng tỉnh: 'Thành phố' / 'Tỉnh'; chưa biết → 'Tỉnh / TP' (cột chữ hẹp, tên đầy đủ ở title). */
export const chuTinh = (cap?: string | null): string => cap || 'Tỉnh / TP'

/** Dòng phường / xã: 'Xã' / 'Phường' / 'Đặc khu'; chưa biết → 'Phường / xã'. */
export const chuXa = (cap?: string | null): string => cap || NHAN_XA

/** Dòng thôn theo cấp của địa bàn: xã có Thôn, phường có TDP (tổ dân phố); cấp khác (đặc khu có thể có cả hai) / chưa biết → 'Thôn / TDP'.
 *  27/11/2026, người dùng: "phường Việt Yên có tổ dân phố Minh Đức chứ không phải thôn Minh Đức" — mọi nhãn / câu trên giao diện nói đến
 *  thôn của địa bàn dùng chữ này (đầu nhãn, tiêu đề cột) hoặc `chuThonNho` (giữa câu). */
export const chuThon = (capXa?: string | null): string => capXa === 'Xã' ? 'Thôn' : capXa === 'Phường' ? 'TDP' : NHAN_THON

/** Như `chuThon` nhưng viết giữa câu: 'thôn' / 'TDP' / 'thôn / TDP' ("Chọn thôn trước", "Chọn TDP trước"). */
export const chuThonNho = (capXa?: string | null): string => chuThon(capXa).toLowerCase().replace('tdp', 'TDP')

/** "cả phường" khi địa bàn là phường, còn lại "cả xã" (28/11/2026 — như config.chu_ca_xa); ô Báo cáo của, ô Xem theo. */
export const chuCaXa = (capXa?: string | null): string => (capXa === 'Phường' ? 'cả phường' : 'cả xã')

/** Bảng nhiều địa bàn (trang Quản trị, Tiến độ): mọi dòng cùng cấp → cấp đó; lẫn xã với phường / không dòng nào → '' (chữ chung
 *  'Thôn / TDP' khi đưa vào `chuThon`). */
export function capXaChung(dsCapXa: readonly (string | null | undefined)[]): string {
  const cap = new Set(dsCapXa)
  return cap.size === 1 ? [...cap][0] ?? '' : ''
}
