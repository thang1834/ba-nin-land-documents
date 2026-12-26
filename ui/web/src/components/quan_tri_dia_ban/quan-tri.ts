// Logic thuần của trang Quản trị (13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … có phần quản trị cho thành phố, xã,
// thôn, tờ bản đồ"): danh sách mục của thanh bên quản trị (nhóm Kho Drive gỡ 22/11/2026), gom các địa bàn của GET /tong-quan theo tỉnh / thành phố (tỉnh
// không có file riêng — là thư mục cha của các xã), tổng số liệu cho hàng ô số, và danh sách việc khai báo của một địa bàn (đã khai / còn
// thiếu, mở ở mục nào).
import { chu, type KhoaChu } from '../../ngon-ngu'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'

export interface DiaBan {
  ma: string; tinh: string; ten_tinh: string; ten_xa: string; cap_tinh: string; cap_xa: string
  so_thon: number; so_to: number; so_ho_so: number; so_phien: number; ma_xa: string; da_lam: string
  quy_doi_to: boolean; dia_chi_2_cap: boolean; xa_cu: string[]; tren_may: boolean
}

export type MaMucTrungTam = 'tt_nguoi_dung' | 'tt_thiet_bi' | 'tt_nhat_ky' | 'tt_han_luu'
export type MaMuc = 'tong_quan' | 'tinh' | 'xa' | 'thon' | 'bo_ban_do' | 'to' | MaMucTrungTam

export interface Muc { ma: MaMuc; nhan: KhoaChu; nhom: KhoaChu | ''; bieu_tuong: string }

/** Các mục của thanh bên quản trị, theo thứ tự hiện; `nhan`/`nhom` là khóa ngôn ngữ qtb.* (#1046 đợt 21 — trang vẽ bằng chu()),
 *  `nhom` là nhãn nhóm đứng trước mục đầu tiên của nhóm. */
export const MUC: Muc[] = [
  { ma: 'tong_quan', nhan: 'qtb.muc_tong_quan', nhom: '', bieu_tuong: 'dashboard' },
  { ma: 'tinh', nhan: 'qtb.muc_tinh', nhom: 'qtb.nhom_don_vi', bieu_tuong: 'location_city' },
  { ma: 'xa', nhan: 'qtb.muc_xa', nhom: 'qtb.nhom_don_vi', bieu_tuong: 'edit_location' },
  { ma: 'thon', nhan: 'qtb.muc_thon', nhom: 'qtb.nhom_don_vi', bieu_tuong: 'holiday_village' },
  { ma: 'bo_ban_do', nhan: 'qtb.muc_bo_ban_do', nhom: 'qtb.nhom_ban_do', bieu_tuong: 'map' },      // bộ, file .dgn, đọc bản đồ (13/11/2026 — trước là tab của trang Bản đồ)
  { ma: 'to', nhan: 'qtb.muc_to', nhom: 'qtb.nhom_ban_do', bieu_tuong: 'grid_on' },
  // máy chủ trung tâm (16/11/2026 — trước là thẻ Quản trị của cửa sổ app; người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính có
  // page của quản trị"): components/quan_tri_trung_tam/. Mục Địa chỉ máy chủ và Đóng gói gỡ cùng giao diện cục bộ 8501 (24/11/2026)
  { ma: 'tt_nguoi_dung', nhan: 'qtb.muc_nguoi_dung', nhom: 'qtb.nhom_may_chu', bieu_tuong: 'admin_panel_settings' },
  { ma: 'tt_thiet_bi', nhan: 'qtb.muc_thiet_bi', nhom: 'qtb.nhom_may_chu', bieu_tuong: 'smartphone' },
  { ma: 'tt_nhat_ky', nhan: 'qtb.muc_nhat_ky', nhom: 'qtb.nhom_may_chu', bieu_tuong: 'schedule' },
  // Hạn lưu (BM-13, 29/11/2026): Xóa theo hồ sơ, Xóa ảnh hồ sơ đã bàn giao quá 12 tháng — địa bàn đang làm
  { ma: 'tt_han_luu', nhan: 'qtb.muc_han_luu', nhom: 'qtb.nhom_may_chu', bieu_tuong: 'delete' },
]

/** Phần mục của đường dẫn (/quan_tri/<mục>; tham số `muc` của đường dẫn cũ /quan_tri?muc=<mục>) → mã mục (lạ / thiếu → Tổng quan). */
export function mucTu(q: unknown): MaMuc {
  return MUC.find(m => m.ma === q)?.ma ?? 'tong_quan'
}

/** Nhãn nút chính hộp Thêm xã / phường theo chữ máy chủ trả (#1046 đợt 66): 'Chuyển sang' / 'Đưa lại' qua khóa tdb.nut_*,
 *  'Tạo địa bàn' (chữ cũ) và không có nút → 'Lưu'; chữ lạ giữ nguyên chữ máy chủ. */
export function nhanNutThemDiaBan(nut?: string): string {
  if (!nut || nut === 'Tạo địa bàn') return chu('tdb.luu')
  if (nut === 'Chuyển sang') return chu('tdb.nut_chuyen_sang')
  if (nut === 'Đưa lại') return chu('tdb.nut_dua_lai')
  return nut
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

/** Các khai báo của một địa bàn: đã có chưa, khai ở mục nào. Danh sách đã làm là tùy chọn (không tính là thiếu). Chữ thôn theo cấp của
 *  địa bàn: xã → thôn, phường → TDP (27/11/2026). Nhãn/gợi ý qua khóa qtk.* (#1046 đợt 21) — gọi trong computed/template thì đổi
 *  ngôn ngữ tự vẽ lại; mã xã / danh sách đã làm máy chủ trả giữ nguyên. */
export function viecKhai(d: DiaBan): ViecKhai[] {
  const t = chuThonNho(d.cap_xa)
  return [
    { nhan: chu('qtk.ma_xa'), ngan: chu('qtk.ma_xa'), co: !!d.ma_xa, muc: 'xa', goi_y: d.ma_xa || chu('qtk.goi_y_ma_xa') },
    { nhan: chu('qtk.dia_chi'), ngan: chu('qtk.ngan_dia_chi'), co: d.dia_chi_2_cap, muc: 'xa', goi_y: chu('qtk.goi_y_dia_chi') },
    { nhan: chu('qtk.ds_thon', { thon: t }), ngan: chuThon(d.cap_xa), co: d.so_thon > 0, muc: 'thon',
      goi_y: d.so_thon ? chu('qtk.goi_y_so_thon', { so: d.so_thon, thon: t }) : chu('qtk.goi_y_chua_thon', { thon: t }) },
    { nhan: chu('qtk.to_cua_thon', { thon: t }), ngan: chu('qtk.ngan_to'), co: d.so_to > 0, muc: 'to',
      goi_y: d.so_to ? chu('qtk.goi_y_so_to', { so: d.so_to, thon: t }) : chu('qtk.goi_y_chua_gan_to', { thon: t }) },
    { nhan: chu('qtk.quy_doi'), ngan: chu('qtk.ngan_quy_doi'), co: d.quy_doi_to, muc: 'to', goi_y: chu('qtk.goi_y_quy_doi') },
    { nhan: chu('qtk.da_lam'), ngan: chu('qtk.ngan_da_lam'), co: !!d.da_lam, muc: 'xa', duong: '/', tuy_chon: true,
      goi_y: d.da_lam || chu('qtk.goi_y_da_lam') },
  ]
}

/** Số khai báo bắt buộc còn thiếu của địa bàn. */
export function soThieu(d: DiaBan): number {
  return viecKhai(d).filter(v => !v.co && !v.tuy_chon).length
}
