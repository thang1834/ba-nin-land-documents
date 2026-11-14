// Bảng "Đối chiếu chủ" của trang Nhập đơn (14/11/2026): kiểu dữ liệu GET /api/nhap-don/doi-chieu-chu và logic thuần của hộp
// DoiChieuChu.vue — dòng chọn được Dùng tên trên đơn (mỗi thửa một tên), các dòng áp một lần được (mọi thửa chỉ có một đơn).

export type KieuLech = 'khac_cach_viet' | 'chua_nhau' | 'khac_nguoi' | 'nhieu_don'

export interface DongLech {
  id: string; ma_thua: string; to: string; thua: string; sheet: string; tdp: string; chu_hien: string; ten_don: string
  kieu: KieuLech; nhan_kieu: string; don_id: string; ma_don: string; thon: string; ngay: string; ten_khac: string[]
}
export interface BangLech { dong: DongLech[]; dem: Record<KieuLech, number>; da_giu: number; kieu: Record<KieuLech, string> }

/** Thửa có hai tên khác nhau trong các dòng đang chọn — máy chủ từ chối (422); trang báo trước, không gửi. */
export function thuaTrungTen(dong: DongLech[], chon: string[]): string[] {
  const co = new Set(chon)
  const ten = new Map<string, Set<string>>()
  for (const d of dong) {
    if (!co.has(d.id)) continue
    const s = ten.get(d.ma_thua) ?? new Set<string>()
    s.add(d.ten_don.normalize('NFC').trim().toLocaleLowerCase('vi'))
    ten.set(d.ma_thua, s)
  }
  return [...ten].filter(([, s]) => s.size > 1).map(([m]) => m).sort()
}

/** Khóa các dòng áp tên trên đơn một lần được (14/11/2026, người dùng chốt Thông tin chủ = người đang sử dụng — người khai đơn): mọi kiểu
 *  lệch trừ "nhiều đơn cùng thửa" (thửa đó có nhiều tên trên đơn khác nhau — chọn tay một). */
export function dongApMotLan(dong: DongLech[]): string[] {
  return dong.filter(d => d.kieu !== 'nhieu_don').map(d => d.id)
}

/** "09.11.26" từ ngày ISO lưu đơn. */
export function nhanNgay(iso: string): string {
  return iso ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(2, 4)}` : ''
}

/** Câu toast sau khi lưu đơn có thửa lệch tên (trước 14/11/2026 im lặng). */
export function cauLechChu(n: number): string {
  return n ? `${n} thửa khác tên với danh sách phân loại — xem bảng Đối chiếu chủ (nút ở cột Theo ngày)` : ''
}
