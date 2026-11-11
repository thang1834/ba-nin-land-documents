// Đơn đã lưu theo ngày của trang Nhập đơn (11/11/2026): kiểu dữ liệu GET /api/nhap-don/da-luu + nhãn một dòng. Tách khỏi DonDaLuu.vue
// để test không cần Nuxt UI.

/** Một đơn đã Lưu vào hồ sơ (máy chủ: nhap_don._dong_da_luu). to / thua: thửa đầu của đơn; ngay / nhan_ngay chỉ có ở kết quả tìm. */
export interface DongDaLuu {
  id: string; ma: string; ho_ten: string; thon: string; mau: string; gio: string; so_thua: number; to: string; thua: string
  co_chu_ky: boolean; co_gt: boolean; da_sua: boolean; ngay: string; nhan_ngay: string
}
export interface TrangDaLuu {
  hom_nay: string; ngay: string; nhan_ngay: string; cac_ngay: { ngay: string; nhan: string; so: number }[]; ds: DongDaLuu[]
  tong: { don: number; thua: number; thieu_cccd: number; thieu_chu_ky: number }
}

/** "Tờ 23 · thửa 67" (+ "· +2 thửa" khi đơn nhiều thửa); thiếu tờ / thửa (bản ghi cũ) → mã hồ sơ. */
export function nhanThua(r: Pick<DongDaLuu, 'ma' | 'to' | 'thua' | 'so_thua'>): string {
  if (!r.to || !r.thua) return r.ma
  return `Tờ ${r.to} · thửa ${r.thua}` + (r.so_thua > 1 ? ` · +${r.so_thua - 1} thửa` : '')
}
