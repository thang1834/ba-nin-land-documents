// Logic thuần của giao diện quản trị địa bàn (13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … có phần quản trị cho
// thành phố, xã, thôn, tờ bản đồ"): danh sách mục của thanh bên quản trị, gom các địa bàn của GET /tong-quan theo tỉnh / thành phố (tỉnh
// không có file riêng — là thư mục cha của các xã), tổng số liệu cho hàng ô số, và danh sách việc khai báo của một địa bàn (đã khai / còn
// thiếu, mở ở mục nào).

export interface DiaBan {
  ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh: string; cap_xa: string
  so_thon: number; so_to: number; so_ho_so: number; so_phien: number; ma_xa: string; da_lam: string
  quy_doi_to: boolean; dia_chi_2_cap: boolean; tren_may: boolean
}

export type MaMuc = 'tong_quan' | 'tinh' | 'xa' | 'thon' | 'to'

export interface Muc { ma: MaMuc; nhan: string; nhom: string; bieu_tuong: string; mo_ta: string }

/** Các mục của thanh bên quản trị, theo thứ tự hiện; `nhom` là nhãn nhóm đứng trước mục đầu tiên của nhóm. */
export const MUC: Muc[] = [
  { ma: 'tong_quan', nhan: 'Tổng quan', nhom: '', bieu_tuong: 'dashboard',
    mo_ta: 'Số liệu của mọi địa bàn trên máy và những khai báo còn thiếu.' },
  { ma: 'tinh', nhan: 'Tỉnh / thành phố', nhom: 'Đơn vị hành chính', bieu_tuong: 'location_city',
    mo_ta: 'Mỗi tỉnh / thành phố là thư mục cha của các xã. Sửa tên có dấu và chữ cấp cho mọi xã của tỉnh.' },
  { ma: 'xa', nhan: 'Xã / phường', nhom: 'Đơn vị hành chính', bieu_tuong: 'edit_location',
    mo_ta: 'Mỗi xã / phường là một địa bàn: thêm, chọn làm, cất; khai tên, mã xã, danh sách đã làm và địa chỉ 2 cấp của địa bàn đang làm.' },
  { ma: 'thon', nhan: 'Thôn / TDP', nhom: 'Đơn vị hành chính', bieu_tuong: 'holiday_village',
    mo_ta: 'Danh sách thôn / tổ dân phố của địa bàn đang làm, tờ bản đồ của từng thôn và các thôn cũ đã gộp vào.' },
  { ma: 'to', nhan: 'Tờ bản đồ', nhom: 'Bản đồ', bieu_tuong: 'grid_on',
    mo_ta: 'Mọi tờ bản đồ của địa bàn đang làm: thuộc thôn nào, đã đọc bản đồ chưa, quy đổi từ tờ ghi trên GCN cũ.' },
]

/** Tham số `muc` của đường dẫn → mã mục (lạ / thiếu → Tổng quan). */
export function mucTu(q: unknown): MaMuc {
  return MUC.find(m => m.ma === q)?.ma ?? 'tong_quan'
}

/** "Xã Cẩm Lý" — tên xã kèm chữ cấp thật; máy chủ chưa biết cấp thì chỉ ghi tên (không ghép chữ chung "Phường / xã"). */
export function tenXa(d: Pick<DiaBan, 'cap_xa' | 'ten_xa'>): string {
  return [d.cap_xa, d.ten_xa].filter(Boolean).join(' ')
}

export interface Tinh {
  ma: string; ten: string; cap: string; xa: DiaBan[]
  /** Tên tỉnh khác mà một số xã cùng thư mục tỉnh đang ghi (mỗi xã tự nhớ tên tỉnh) — lưu ở mục này là thống nhất lại. */
  ten_khac: string[]
  so_thon: number; so_to: number; so_ho_so: number; so_phien: number
}

/** Gom địa bàn theo mã thư mục tỉnh, giữ thứ tự gặp. Tên / cấp lấy theo xã đầu tiên có giá trị. */
export function nhomTinh(ds: DiaBan[]): Tinh[] {
  const out: Tinh[] = []
  for (const d of ds) {
    let t = out.find(x => x.ma === d.tinh)
    if (!t) {
      t = { ma: d.tinh, ten: d.ten_tinh, cap: d.cap_tinh, xa: [], ten_khac: [], so_thon: 0, so_to: 0, so_ho_so: 0, so_phien: 0 }
      out.push(t)
    }
    t.xa.push(d)
    if (!t.cap) t.cap = d.cap_tinh
    if (d.ten_tinh !== t.ten && !t.ten_khac.includes(d.ten_tinh)) t.ten_khac.push(d.ten_tinh)
    t.so_thon += d.so_thon
    t.so_to += d.so_to
    t.so_ho_so += d.so_ho_so
    t.so_phien += d.so_phien
  }
  return out
}

export function tong(ds: DiaBan[]) {
  const cong = (k: 'so_thon' | 'so_to' | 'so_ho_so' | 'so_phien') => ds.reduce((s, d) => s + d[k], 0)
  return { tinh: new Set(ds.map(d => d.tinh)).size, xa: ds.length, thon: cong('so_thon'), to: cong('so_to'), ho_so: cong('so_ho_so'),
    phien: cong('so_phien') }
}

/** `ngan`: nhãn ngắn cho cột Khai báo của bảng các địa bàn. */
export interface ViecKhai { nhan: string; ngan: string; co: boolean; muc: MaMuc; goi_y: string; tuy_chon?: boolean }

/** Các khai báo của một địa bàn: đã có chưa, khai ở mục nào. Danh sách đã làm là tùy chọn (không tính là thiếu). */
export function viecKhai(d: DiaBan): ViecKhai[] {
  return [
    { nhan: 'Mã xã', ngan: 'Mã xã', co: !!d.ma_xa, muc: 'xa', goi_y: d.ma_xa || 'Mã ĐVHC 5 chữ số — vào cột B của báo cáo BIEU 01' },
    { nhan: 'Địa chỉ 2 cấp', ngan: 'Địa chỉ', co: d.dia_chi_2_cap, muc: 'xa', goi_y: 'Tên xã, tỉnh mới kèm chữ cấp — dòng Kính gửi của đơn, cột Q của báo cáo' },
    { nhan: 'Danh sách thôn', ngan: 'Thôn', co: d.so_thon > 0, muc: 'thon', goi_y: d.so_thon ? `${d.so_thon} thôn` : 'Mỗi thôn một thư mục hồ sơ và một phiên OCR' },
    { nhan: 'Tờ bản đồ của thôn', ngan: 'Tờ', co: d.so_to > 0, muc: 'to', goi_y: d.so_to ? `${d.so_to} tờ đã gán thôn` : 'Tiến độ, Báo cáo ngày, tách theo thôn dùng bảng tờ này' },
    { nhan: 'Quy đổi tờ', ngan: 'Quy đổi', co: d.quy_doi_to, muc: 'to', goi_y: 'Tờ ghi trên GCN → tờ bản đồ địa chính (cột V của báo cáo)' },
    { nhan: 'Danh sách đã làm', ngan: 'Đã làm', co: !!d.da_lam, muc: 'xa', goi_y: d.da_lam || 'Báo cáo BIEU 01 của hồ sơ đã nhập trước đây', tuy_chon: true },
  ]
}

/** Số khai báo bắt buộc còn thiếu của địa bàn. */
export function soThieu(d: DiaBan): number {
  return viecKhai(d).filter(v => !v.co && !v.tuy_chon).length
}
