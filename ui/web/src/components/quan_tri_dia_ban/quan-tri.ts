// Logic thuần của trang Quản trị (13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … có phần quản trị cho thành phố, xã,
// thôn, tờ bản đồ"; cùng ngày: "đổi thành /quan_tri, tích hợp cả phần quản trị kho vào đây"): danh sách mục của thanh bên quản trị (các
// mục địa bàn + nhóm Kho Drive — trước đó là trang Quản trị kho riêng; nhóm LUÔN hiện, kể cả khi máy ở chế độ máy: quản trị viên chạy
// chế độ máy vẫn quản trị kho cho các máy thành viên dùng Drive — người dùng 13/11/2026; máy chủ chặn khi máy không có token kho), gom các địa bàn của GET /tong-quan theo tỉnh / thành phố (tỉnh
// không có file riêng — là thư mục cha của các xã), tổng số liệu cho hàng ô số, và danh sách việc khai báo của một địa bàn (đã khai / còn
// thiếu, mở ở mục nào).

export interface DiaBan {
  ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh: string; cap_xa: string
  so_thon: number; so_to: number; so_ho_so: number; so_phien: number; ma_xa: string; da_lam: string
  quy_doi_to: boolean; dia_chi_2_cap: boolean; xa_cu: string[]; tren_may: boolean
}

export type MaMucKho = 'kho_thanh_vien' | 'kho_viec_nen' | 'kho_khoa' | 'kho_che_do'
export type MaMucTrungTam = 'tt_nguoi_dung' | 'tt_thiet_bi' | 'tt_nhat_ky' | 'tt_may_chu'
export type MaMuc = 'tong_quan' | 'tinh' | 'xa' | 'thon' | 'bo_ban_do' | 'to' | MaMucKho | MaMucTrungTam | 'dong_goi'

export interface Muc { ma: MaMuc; nhan: string; nhom: string; bieu_tuong: string }

/** Các mục của thanh bên quản trị, theo thứ tự hiện; `nhom` là nhãn nhóm đứng trước mục đầu tiên của nhóm. */
export const MUC: Muc[] = [
  { ma: 'tong_quan', nhan: 'Tổng quan', nhom: '', bieu_tuong: 'dashboard' },
  { ma: 'tinh', nhan: 'Tỉnh / thành phố', nhom: 'Đơn vị hành chính', bieu_tuong: 'location_city' },
  { ma: 'xa', nhan: 'Xã / phường', nhom: 'Đơn vị hành chính', bieu_tuong: 'edit_location' },
  { ma: 'thon', nhan: 'Thôn / TDP', nhom: 'Đơn vị hành chính', bieu_tuong: 'holiday_village' },
  { ma: 'bo_ban_do', nhan: 'Bộ bản đồ', nhom: 'Bản đồ', bieu_tuong: 'map' },      // bộ, file .dgn, đọc bản đồ (13/11/2026 — trước là tab của trang Bản đồ)
  { ma: 'to', nhan: 'Tờ bản đồ', nhom: 'Bản đồ', bieu_tuong: 'grid_on' },
  { ma: 'kho_thanh_vien', nhan: 'Địa bàn & thành viên', nhom: 'Kho Drive', bieu_tuong: 'admin_panel_settings' },
  { ma: 'kho_viec_nen', nhan: 'Việc nền', nhom: 'Kho Drive', bieu_tuong: 'autorenew' },
  { ma: 'kho_khoa', nhan: 'Khóa', nhom: 'Kho Drive', bieu_tuong: 'lock_open' },
  { ma: 'kho_che_do', nhan: 'Chế độ kho', nhom: 'Kho Drive', bieu_tuong: 'settings' },
  // máy chủ trung tâm (16/11/2026 — trước là thẻ Quản trị của cửa sổ app; người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính có
  // page của quản trị"): chỉ hiện khi trang chạy trong app Bá Nin (components/quan_tri_trung_tam/)
  { ma: 'tt_nguoi_dung', nhan: 'Người dùng', nhom: 'Máy chủ trung tâm', bieu_tuong: 'admin_panel_settings' },
  { ma: 'tt_thiet_bi', nhan: 'Thiết bị', nhom: 'Máy chủ trung tâm', bieu_tuong: 'smartphone' },
  { ma: 'tt_nhat_ky', nhan: 'Nhật ký', nhom: 'Máy chủ trung tâm', bieu_tuong: 'schedule' },
  { ma: 'tt_may_chu', nhan: 'Địa chỉ máy chủ', nhom: 'Máy chủ trung tâm', bieu_tuong: 'settings' },
  { ma: 'dong_goi', nhan: 'Đóng gói', nhom: 'Phát hành', bieu_tuong: 'inventory_2' },     // dựng gói ZIP cho máy khác (14/11/2026)
]

/** Phần mục của đường dẫn (/quan_tri/<mục>; tham số `muc` của đường dẫn cũ /quan_tri?muc=<mục>) → mã mục (lạ / thiếu → Tổng quan).
 *  `kho` (đường dẫn cũ của trang Quản trị kho chuyển sang) = mục đầu của nhóm Kho Drive. */
export function mucTu(q: unknown): MaMuc {
  return MUC.find(m => m.ma === (q === 'kho' ? 'kho_thanh_vien' : q))?.ma ?? 'tong_quan'
}

/** Đường dẫn của một mục (13/11/2026, người dùng: "lẽ ra phải kiểu /quan_tri/tinh chứ"): Tổng quan là /quan_tri, mục khác /quan_tri/<mục>. */
export function duongMuc(m: MaMuc): string {
  return m === 'tong_quan' ? '/quan_tri' : `/quan_tri/${m}`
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

/** Tỉnh / thành phố trong GET /tong-quan (`tinh`): mọi tỉnh, kể cả tỉnh chưa có xã (thêm ở mục Tỉnh / thành phố — 13/11/2026); tên / cấp do
 *  máy chủ chọn (bản ghi riêng tinh.json trước, rồi theo xã); `rieng` = đã có bản ghi riêng. */
export interface TinhTq { ma: string; ten: string; cap: string; rieng: boolean }

/** "Thành phố Bắc Ninh" — tên tỉnh kèm chữ cấp khi đã biết. */
export function tenTinh(t: Pick<TinhTq, 'cap' | 'ten'>): string {
  return [t.cap, t.ten].filter(Boolean).join(' ')
}

/** Gom địa bàn theo mã thư mục tỉnh. Có danh sách tỉnh của máy chủ (dsTinh) thì theo đúng danh sách đó — tỉnh chưa có xã vẫn có dòng, tên
 *  / cấp lấy của máy chủ; không thì giữ thứ tự gặp, tên / cấp theo xã đầu tiên có giá trị. */
export function nhomTinh(ds: DiaBan[], dsTinh: TinhTq[] = []): Tinh[] {
  const out: Tinh[] = dsTinh.map(t => ({ ma: t.ma, ten: t.ten, cap: t.cap, xa: [], ten_khac: [], so_thon: 0, so_to: 0, so_ho_so: 0, so_phien: 0 }))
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

/** Hàng ô số của mục Tổng quan; số tỉnh tính cả tỉnh chưa có xã (dsTinh). */
export function tong(ds: DiaBan[], dsTinh: TinhTq[] = []) {
  const cong = (k: 'so_thon' | 'so_to' | 'so_ho_so' | 'so_phien') => ds.reduce((s, d) => s + d[k], 0)
  return { tinh: new Set([...dsTinh.map(t => t.ma), ...ds.map(d => d.tinh)]).size, xa: ds.length, thon: cong('so_thon'), to: cong('so_to'),
    ho_so: cong('so_ho_so'), phien: cong('so_phien') }
}

/** `ngan`: nhãn ngắn cho cột Khai báo của bảng các địa bàn. `duong`: việc khai ở trang khác của chương trình (không phải một mục của
 *  trang Quản trị) — danh sách đã làm chọn ở ô Tổng hợp thửa đã xử lý của Bước 1, trang Chạy bước Excel (13/11/2026). */
export interface ViecKhai { nhan: string; ngan: string; co: boolean; muc: MaMuc; goi_y: string; tuy_chon?: boolean; duong?: string }

/** Các khai báo của một địa bàn: đã có chưa, khai ở mục nào. Danh sách đã làm là tùy chọn (không tính là thiếu). */
export function viecKhai(d: DiaBan): ViecKhai[] {
  return [
    { nhan: 'Mã xã', ngan: 'Mã xã', co: !!d.ma_xa, muc: 'xa', goi_y: d.ma_xa || 'Mã ĐVHC 5 chữ số — vào cột B của báo cáo BIEU 01' },
    { nhan: 'Địa chỉ 2 cấp', ngan: 'Địa chỉ', co: d.dia_chi_2_cap, muc: 'xa', goi_y: 'Cấp xã và các xã cũ ở hộp Sửa xã — dòng Kính gửi của đơn, cột Q của báo cáo' },
    { nhan: 'Danh sách thôn', ngan: 'Thôn', co: d.so_thon > 0, muc: 'thon', goi_y: d.so_thon ? `${d.so_thon} thôn` : 'Mỗi thôn một thư mục hồ sơ và một phiên OCR' },
    { nhan: 'Tờ bản đồ của thôn', ngan: 'Tờ', co: d.so_to > 0, muc: 'to', goi_y: d.so_to ? `${d.so_to} tờ đã gán thôn` : 'Tiến độ, Báo cáo ngày, tách theo thôn dùng bảng tờ này' },
    { nhan: 'Quy đổi tờ', ngan: 'Quy đổi', co: d.quy_doi_to, muc: 'to', goi_y: 'Tờ ghi trên GCN → tờ bản đồ địa chính (cột V của báo cáo)' },
    { nhan: 'Danh sách đã làm', ngan: 'Đã làm', co: !!d.da_lam, muc: 'xa', duong: '/', tuy_chon: true,
      goi_y: d.da_lam || 'Báo cáo BIEU 01 của hồ sơ đã nhập trước đây — chọn ở ô Tổng hợp thửa đã xử lý của Bước 1' },
  ]
}

/** Số khai báo bắt buộc còn thiếu của địa bàn. */
export function soThieu(d: DiaBan): number {
  return viecKhai(d).filter(v => !v.co && !v.tuy_chon).length
}
