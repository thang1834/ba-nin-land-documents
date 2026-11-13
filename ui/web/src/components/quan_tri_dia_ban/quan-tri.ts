// Logic thuần của trang Quản trị (13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … có phần quản trị cho thành phố, xã,
// thôn, tờ bản đồ"; cùng ngày: "đổi thành /quan_tri, tích hợp cả phần quản trị kho vào đây"): danh sách mục của thanh bên quản trị (các
// mục địa bàn + nhóm Kho Drive — chỉ khi máy ở chế độ kho; trước đó là trang Quản trị kho riêng), gom các địa bàn của GET /tong-quan theo tỉnh / thành phố (tỉnh
// không có file riêng — là thư mục cha của các xã), tổng số liệu cho hàng ô số, và danh sách việc khai báo của một địa bàn (đã khai / còn
// thiếu, mở ở mục nào).

export interface DiaBan {
  ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh: string; cap_xa: string
  so_thon: number; so_to: number; so_ho_so: number; so_phien: number; ma_xa: string; da_lam: string
  quy_doi_to: boolean; dia_chi_2_cap: boolean; tren_may: boolean
}

export type MaMucKho = 'kho_thanh_vien' | 'kho_viec_nen' | 'kho_khoa' | 'kho_che_do'
export type MaMuc = 'tong_quan' | 'tinh' | 'xa' | 'thon' | 'bo_ban_do' | 'to' | MaMucKho

/** `chi_kho`: mục của nhóm Kho Drive — chỉ hiện khi máy ở chế độ kho. */
export interface Muc { ma: MaMuc; nhan: string; nhom: string; bieu_tuong: string; mo_ta: string; chi_kho?: boolean }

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
  { ma: 'bo_ban_do', nhan: 'Bộ bản đồ', nhom: 'Bản đồ', bieu_tuong: 'map',
    mo_ta: 'Các bộ bản đồ của địa bàn đang làm (mỗi xã cũ một bộ), file .dgn của từng bộ và việc đọc bản đồ bằng MicroStation.' },
  { ma: 'to', nhan: 'Tờ bản đồ', nhom: 'Bản đồ', bieu_tuong: 'grid_on',
    mo_ta: 'Mọi tờ bản đồ của địa bàn đang làm: thuộc thôn nào, đã đọc bản đồ chưa, quy đổi từ tờ ghi trên GCN cũ.' },
  { ma: 'kho_thanh_vien', nhan: 'Địa bàn & thành viên', nhom: 'Kho Drive', bieu_tuong: 'admin_panel_settings', chi_kho: true,
    mo_ta: 'Yêu cầu địa bàn mới của thành viên, các địa bàn trên kho và ai có quyền với từng địa bàn.' },
  { ma: 'kho_viec_nen', nhan: 'Việc nền', nhom: 'Kho Drive', bieu_tuong: 'autorenew', chi_kho: true,
    mo_ta: 'Việc nền của máy quản trị (nhận sở hữu file, dọn khóa), lịch chạy, dung lượng tài khoản kho và file chưa thuộc kho.' },
  { ma: 'kho_khoa', nhan: 'Khóa', nhom: 'Kho Drive', bieu_tuong: 'lock_open', chi_kho: true,
    mo_ta: 'Khóa đang giữ và khóa hết hạn trên toàn kho.' },
  { ma: 'kho_che_do', nhan: 'Chế độ kho', nhom: 'Kho Drive', bieu_tuong: 'settings', chi_kho: true,
    mo_ta: 'Máy này đang ở chế độ kho hay chế độ máy, và đổi ở đâu.' },
]

/** Các mục hiện ở thanh bên: nhóm Kho Drive chỉ khi máy ở chế độ kho. */
export function mucHien(coKho: boolean): Muc[] {
  return MUC.filter(m => coKho || !m.chi_kho)
}

/** Tham số `muc` của đường dẫn → mã mục (lạ / thiếu, hay mục Kho Drive khi máy ở chế độ máy → Tổng quan). `kho` (đường dẫn cũ của
 *  trang Quản trị kho chuyển sang) = mục đầu của nhóm Kho Drive. */
export function mucTu(q: unknown, coKho = false): MaMuc {
  return mucHien(coKho).find(m => m.ma === (q === 'kho' ? 'kho_thanh_vien' : q))?.ma ?? 'tong_quan'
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
