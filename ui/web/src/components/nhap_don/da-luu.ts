// Đơn đã lưu theo ngày của trang Nhập đơn (11/11/2026): kiểu dữ liệu GET /api/nhap-don/da-luu + nhãn một dòng. Tách khỏi DonDaLuu.vue
// để test không cần Nuxt UI.

/** Một đơn đã Lưu vào hồ sơ (máy chủ: nhap_don._dong_da_luu). to / thua: thửa đầu của đơn; ngay / nhan_ngay chỉ có ở kết quả tìm;
 * khop / khong_khop: số thửa có / không có trong danh sách phân loại Bước 1 (địa bàn chưa có Bước 1 → null). */
export interface DongDaLuu {
  id: string; ma: string; ho_ten: string; thon: string; mau: string; gio: string; so_thua: number; to: string; thua: string
  khop: number | null; khong_khop: number | null
  co_chu_ky: boolean; co_gt: boolean; da_sua: boolean; ngay: string; nhan_ngay: string
}
export interface TrangDaLuu {
  hom_nay: string; ngay: string; nhan_ngay: string; cac_ngay: { ngay: string; nhan: string; so: number }[]; ds: DongDaLuu[]
  tong: { don: number; thua: number; thieu_cccd: number; thieu_chu_ky: number }
}

/** Đơn một thửa: "Tờ 23 · thửa 67"; đơn nhiều thửa: '' — không có dòng này (12/11/2026, người dùng: không ghi tờ / thửa đầu vì không
 * ghi đủ được, rồi "không cần hiển thị tổng số thửa" — số thửa đã có ở dòng khớp / không khớp); thiếu tờ / thửa (bản ghi cũ) → mã hồ sơ. */
export function nhanThua(r: Pick<DongDaLuu, 'ma' | 'to' | 'thua' | 'so_thua'>): string {
  if (r.so_thua > 1) return ''
  if (!r.to || !r.thua) return r.ma
  return `Tờ ${r.to} · thửa ${r.thua}`
}

/** Loại đơn của một hàng, viết tắt (12/11/2026, người dùng: "hiển thị loại đơn nữa, có thể viết tắt (Đất Ở, NN, NNNT)"); `day_du` là
 * tên tab mẫu đơn (rê chuột). Bản ghi không ghi mẫu / mẫu lạ → null (không hiện). */
const LOAI_DON: Record<string, { ngan: string; day_du: string }> = {
  dat_o: { ngan: 'Đất ở', day_du: 'Đất ở' },
  nn1: { ngan: 'NN', day_du: 'Nông nghiệp 1 thửa' },
  nnN: { ngan: 'NNNT', day_du: 'Nông nghiệp nhiều thửa' },
}
export function nhanLoaiDon(mau: string): { ngan: string; day_du: string } | null {
  return LOAI_DON[mau] ?? null
}

/** Điều đơn còn thiếu: 'chưa ký' (đơn lưu chưa có chữ ký), 'thiếu CCCD' (hồ sơ chưa có ảnh thẻ) — có thì hàng đơn đổi màu họ tên. */
export function conThieu(r: Pick<DongDaLuu, 'co_chu_ky' | 'co_gt'>): string[] {
  return [r.co_chu_ky ? '' : 'chưa ký', r.co_gt ? '' : 'thiếu CCCD'].filter(Boolean)
}

/** Chữ hiện khi rê chuột vào hàng đơn (12/11/2026, người dùng: rê chuột không hiện câu "bấm để nạp vào form…"; đơn chưa ký, thiếu CCCD
 * đổi màu, "hover vào thì thấy là thiếu gì"; giờ lưu "không cần hiển thị trên ui"): giờ lưu + điều còn thiếu, ví dụ
 * "Lưu lúc 09:05 — chưa ký, thiếu CCCD". Không có giờ và không thiếu gì → '' (không có chữ rê chuột). */
export function cauReChuot(r: Pick<DongDaLuu, 'gio' | 'co_chu_ky' | 'co_gt'>): string {
  const thieu = conThieu(r).join(', ')
  const luu = r.gio ? `Lưu lúc ${r.gio}` : ''
  if (!thieu) return luu
  return luu ? `${luu} — ${thieu}` : thieu.charAt(0).toUpperCase() + thieu.slice(1)
}

/** Dòng "khớp danh sách phân loại" của một đơn: nhiều thửa → { co: '12 khớp', khong: '3 không khớp' }; khớp hết thì khong = '' — không
 * ghi "0 không khớp" (12/11/2026, người dùng: "nếu khớp hết thì không cần hiển thị 0 Không khớp"); một thửa → một trong hai câu
 * "Khớp phân loại" / "Không khớp phân loại"; chưa có Bước 1 (null) hay đơn không có thửa → null (không hiện). */
export function nhanKhop(r: Pick<DongDaLuu, 'so_thua' | 'khop' | 'khong_khop'>): { co: string; khong: string; cau: string } | null {
  if (r.khop === null || r.khong_khop === null || !r.so_thua) return null
  const cau = `So với danh sách phân loại (Bước 1): ${r.khop} thửa có trong danh sách, ${r.khong_khop} thửa không có`
    + (r.khong_khop ? ' — còn phải xử lý' : '')
  if (r.so_thua === 1) return { co: r.khop ? 'Khớp phân loại' : '', khong: r.khong_khop ? 'Không khớp phân loại' : '', cau }
  return { co: `${r.khop} khớp`, khong: r.khong_khop ? `${r.khong_khop} không khớp` : '', cau }
}
