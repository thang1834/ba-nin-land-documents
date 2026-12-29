// Logic thuần của trang Quản trị (13/11/2026, người dùng: "cho thành hẳn giao diện admin tách biệt … có phần quản trị cho thành phố, xã,
// thôn, tờ bản đồ"): danh sách mục của thanh bên quản trị (nhóm Kho Drive gỡ 22/11/2026), gom các địa bàn của GET /tong-quan theo tỉnh / thành phố (tỉnh
// không có file riêng — là thư mục cha của các xã), tổng số liệu cho hàng ô số, và danh sách việc khai báo của một địa bàn (đã khai / còn
// thiếu, mở ở mục nào).
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'
import type { LoiApi } from '../../api/client'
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

/** Câu lỗi kiểm tên hộp Thêm xã / phường máy chủ trả (routers/quan_tri_dia_ban._kiem_ten — #1046 đợt 85): mẫu đã biết
 *  hiện theo ngôn ngữ, tên/mã giữ nguyên; câu lạ/mới hiện nguyên văn. */
export function nhanLoiThemDiaBan(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Chọn tỉnh / thành phố trong danh sách — tỉnh mới thêm ở mục Tỉnh / thành phố.') return chu('tdb.loi_chon_tinh')
  if (v === 'Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )') return chu('tdb.loi_ten_sai')
  let m = v.match(/^Mã xã "(.+)" không đúng: cần đúng 5 chữ số theo danh mục đơn vị hành chính cấp xã \(ví dụ 07519\)$/)
  if (m) return chu('tdb.loi_ma_xa', { ma: m[1]! })
  m = v.match(/^Tên "(.+)" trùng tên thiết bị của Windows — đặt tên khác\.$/)
  if (m) return chu('tdb.loi_ten_windows', { ten: m[1]! })
  return v
}

/** Chú thích kiểm tên hộp Thêm xã / phường máy chủ trả (routers/quan_tri_dia_ban.kiem — #1046 đợt 85): đã cất / đã có /
 *  sẽ tạo theo mã địa bàn; câu lạ hiện nguyên văn. */
export function nhanChuThichThemDiaBan(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^Địa bàn `(.+)` đã cất trên máy chủ — bấm Đưa lại để dùng tiếp \(dữ liệu cũ còn nguyên\)\.$/)
  if (m) return chu('tdb.ct_da_cat', { ma: m[1]! })
  m = v.match(/^Đã có địa bàn `(.+)` trên máy chủ — chuyển sang địa bàn này\.$/)
  if (m) return chu('tdb.ct_da_co', { ma: m[1]! })
  m = v.match(/^Mã địa bàn sẽ tạo: `(.+)`\. Tạo xong thì cấp quyền cho từng người ở mục Người dùng\.$/)
  if (m) return chu('tdb.ct_se_tao', { ma: m[1]! })
  return v
}

// Lỗi/cảnh báo/ghi chú kiểm bảng thôn máy chủ trả (quan_tri_dia_ban.kiem_thon / ghi_chu_to / thon_doi_moi — #1046 đợt 85):
// tên thôn/tờ/danh sách giữ nguyên, số định dạng theo ngôn ngữ; câu lạ/mới hiện nguyên văn.
const chuThonMayChu = (v: string): string =>
  v === 'TDP' ? chu('qtth.chu_tdp') : v === 'thôn / TDP' ? chu('qtth.chu_thon_tdp') : chu('qtth.chu_thon')

/** Lỗi dãy tờ lồng trong lỗi dòng thôn (config.doc_day_to); '' khi không phải mẫu đã biết. */
function nhanLoiDayTo(v: string): string {
  let m = v.match(/^dãy "(.+)" không hợp lệ$/)
  if (m) return chu('qtth.loi_day_to', { phan: m[1]! })
  m = v.match(/^"(.+)" không phải số tờ \(ghi 232, 234-236\)$/)
  if (m) return chu('qtth.loi_khong_phai_to', { phan: m[1]! })
  return ''
}

/** Lỗi tên đơn vị lồng trong lỗi dòng thôn (config.loi_don_vi); '' khi không phải mẫu đã biết. */
function nhanLoiDonVi(v: string): string {
  if (v === 'Chưa có đơn vị OCR — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang') return chu('qtth.loi_chua_don_vi')
  let m = v.match(/^Tên đơn vị "(.+)" không dùng được: tên là một thư mục trong dau_vao\/ho_so_quet\/ — không được là "\." \/ "\.\.", không có ký tự (.+), không kết thúc bằng dấu chấm, không trùng tên thiết bị Windows \(CON, NUL, COM1…\)$/)
  if (m) return chu('qtth.loi_ten_don_vi', { ten: m[1]!, ky_tu: m[2]! })
  m = v.match(/^Tên đơn vị "(.+)" không được bắt đầu bằng dấu "-" \(dòng lệnh hiểu nhầm thành tham số\) — bỏ dấu "-" ở đầu$/)
  if (m) return chu('qtth.loi_ten_gach', { ten: m[1]! })
  m = v.match(/^Tên đơn vị "(.+)" không có chữ \/ số nào để đặt mã phiên ocr_<…>$/)
  if (m) return chu('qtth.loi_ten_khong_chu_so', { ten: m[1]! })
  return ''
}

export function nhanLoiThon(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Tên thôn cũ trong địa chỉ: xã chưa khai Địa chỉ 2 cấp — chọn Cấp xã trong hộp Sửa ở mục Xã / phường trước.')
    return chu('qtth.loi_ten_cu_chua_khai')
  let m = v.match(/^"(.+)" — Thôn cũ: có tờ mà chưa có tên thôn cũ$/)
  if (m) return chu('qtth.loi_thon_cu_thieu_ten', { ten: m[1]! })
  m = v.match(/^"(.+)" — Tờ bản đồ: (.+)$/)
  if (m && nhanLoiDayTo(m[2]!)) return chu('qtth.loi_to_ban_do', { ten: m[1]!, loi: nhanLoiDayTo(m[2]!) })
  m = v.match(/^"(.+)" — Thôn cũ "(.+)": (.+)$/)
  if (m && nhanLoiDayTo(m[3]!)) return chu('qtth.loi_thon_cu', { ten: m[1]!, cu: m[2]!, loi: nhanLoiDayTo(m[3]!) })
  m = v.match(/^"(.+)": (.+)$/)
  if (m && nhanLoiDonVi(m[2]!)) return chu('qtth.loi_dong', { ten: m[1]!, loi: nhanLoiDonVi(m[2]!) })
  return v
}

export function nhanCanhBaoThon(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^Trùng tên \(chỉ giữ một\): (.+)$/)
  if (m) return chu('qtth.cb_trung_ten', { ds: m[1]! })
  m = v.match(/^Bỏ \/ đổi tên "(.+)": (\d+) hồ sơ trong `dau_vao\/ho_so_quet\/(.+)\/` và phiên OCR của (thôn \/ TDP|thôn|TDP) vẫn giữ nguyên, chỉ không còn trong ô Thôn \/ TDP\.$/)
  if (m && m[1] === m[3])
    return chu('qtth.cb_bo_thon', { ten: m[1]!, so: dinhDangSo(Number(m[2])), thon: chuThonMayChu(m[4]!) })
  return v
}

export function nhanGhiChuThon(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^(\d+) tờ gán cho nhiều (thôn \/ TDP|thôn|TDP) \(thửa của tờ tính cho mọi (thôn \/ TDP|thôn|TDP) có tờ đó\): (.+)$/)
  if (m && m[2] === m[3])
    return chu('qtth.gc_to_chung', { so: dinhDangSo(Number(m[1])), thon: chuThonMayChu(m[2]!), ds: m[4]! })
  m = v.match(/^(\d+) tờ đã đọc bản đồ chưa gán (thôn \/ TDP|thôn|TDP) nào \(thửa của tờ không về (thôn \/ TDP|thôn|TDP) nào\): (.+)$/)
  if (m && m[2] === m[3])
    return chu('qtth.gc_to_chua_gan', { so: dinhDangSo(Number(m[1])), thon: chuThonMayChu(m[2]!), ds: m[4]! })
  return v
}

/** Lý do không quy đổi được tờ máy chủ trả (validate.to_thua_bddc — #1046 đợt 91): mẫu đã biết hiện theo ngôn ngữ,
 *  tên xã ngoài địa bàn/số tờ/danh sách khả năng giữ nguyên; câu lạ/mới hiện nguyên văn. */
export function nhanLyDoQuyDoiTo(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Địa bàn chưa có bảng quy đổi tờ: điền tay V theo bản đồ địa chính') return chu('qtqd.ly_chua_bang')
  let m = v.match(/^(.+): không quy đổi tờ (\d+) — điền tay V nếu thửa thuộc địa bàn$/)
  if (m) return chu('qtqd.ly_ngoai', { ngoai: m[1]!, to: m[2]! })
  m = v.match(/^Không rõ xã cũ trong địa chỉ thửa trên GCN để quy đổi tờ (\d+) \(có thể là (.+)\): điền tay V theo bản đồ địa chính$/)
  if (m) return chu('qtqd.ly_khong_ro_xa', { to: m[1]!, cac: m[2]! })
  m = v.match(/^Tờ (\d+) trên GCN ngoài bảng quy đổi tờ: điền tay V theo bản đồ địa chính$/)
  if (m) return chu('qtqd.ly_ngoai_bang', { to: m[1]! })
  return v
}

/** Lỗi 422 khung Thử quy đổi tờ máy chủ trả (routers/quan_tri_dia_ban.thu_quy_doi_to — #1046 đợt 91). */
export function nhanLoiThuQuyDoi(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Gõ số tờ ghi trên GCN (chỉ chữ số).') return chu('qtqd.loi_go_so')
  return v
}

/** Lỗi máy chủ của các hộp quản trị địa bàn (routers/quan_tri_dia_ban: Thêm/Sửa tỉnh, Sửa xã, gán tờ, lưu bảng quy đổi tờ,
 *  kiểm thôn — #1046 đợt 136): mẫu đã biết hiện theo ngôn ngữ, tên/mã/số giữ nguyên; câu lạ/mới trả null ở hàm trong.
 *  Nhiều lỗi dòng nối '; ' (422 của PUT /to, PUT /thon) dịch từng câu khi khớp hết, không khớp hết giữ nguyên văn. */
function nhanMotLoiQuanTriDiaBan(v: string): string | null {
  const them = nhanLoiThemDiaBan(v)                       // tên sai / mã xã / chọn tỉnh / tên Windows (đợt 85)
  if (them !== v) return them
  const dayTo = nhanLoiDayTo(v)                           // dãy tờ của tờ đánh lại số thửa trong bảng quy đổi
  if (dayTo) return dayTo
  const coDinh: Record<string, KhoaChu> = {
    'Gõ tên tỉnh / thành phố': 'qtti.loi_go_ten',
    'Cấp phải là một trong: Thành phố, Tỉnh': 'qtti.loi_cap',
    'Tên tỉnh / thành phố phải có chữ hoặc số': 'qtti.loi_ten_khong_chu_so',
    'Không có tỉnh / thành phố này trong danh sách — tải lại trang rồi chọn lại.': 'qtti.loi_khong_co',
    'Tên tỉnh / thành phố không được để trống': 'qtti.loi_ten_trong',
    'Gõ tên xã / phường.': 'qtxa.loi_go_ten',
    'Cấp xã phải là một trong: Xã, Phường, Đặc khu': 'qtxa.loi_cap',
    'Chọn cấp xã (Xã / Phường / Đặc khu) trước khi khai các xã cũ.': 'qtxa.loi_chon_cap_truoc',
    'Tỉnh / thành phố của xã chưa có cấp — chọn cấp ở mục Tỉnh / thành phố (nút Sửa) trước.': 'qtxa.loi_tinh_chua_cap',
    'Tên tỉnh / thành phố và tên xã / phường không được để trống': 'qtxa.loi_ten_trong',
    'Tên xã / phường mới phải bắt đầu bằng Xã, Phường, Đặc khu (ví dụ "Xã Cẩm Lý")': 'qtxa.loi_ten_xa_moi',
    'Tên tỉnh / thành phố mới phải bắt đầu bằng Thành phố, Tỉnh (ví dụ "Thành phố Bắc Ninh")': 'qtxa.loi_ten_tinh_moi',
    'Cấu hình địa chỉ 2 cấp không đúng dạng': 'qtxa.loi_cau_hinh',
    'Chọn tỉnh / thành phố và gõ tên phường / xã.': 'qtxa.loi_chon_tinh_go_ten',
    'Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại.': 'qtxa.loi_khong_co_dia_ban',
    'Bảng quy đổi tờ không đúng dạng': 'qtqd.loi_bang_dang',
    'Chọn một kiểu: một bảng chung cho cả địa bàn, hoặc theo từng xã cũ': 'qtqd.loi_chon_mot_kieu',
    'Bảng thôn → xã cũ không đúng dạng': 'qtqd.loi_bang_thon_xa_cu',
  }
  if (coDinh[v]) return chu(coDinh[v])
  let m = v.match(/^Tên tỉnh "(.+)" trùng tên dành riêng của chương trình — đặt tên khác$/)
  if (m) return chu('qtti.loi_ten_danh_rieng', { ten: m[1]! })
  m = v.match(/^Đã có tỉnh \/ thành phố "(.+)" trong danh sách$/)
  if (m) return chu('qtti.loi_da_co', { ten: m[1]! })
  m = v.match(/^Không có (.+) trong danh sách hiện có — tải lại trang rồi chọn lại\.$/)
  if (m) return chu('qtth.loi_khong_co_them', { ten: m[1]! })
  m = v.match(/^Địa bàn chưa có (thôn \/ TDP|thôn|TDP) nào — khai danh sách (thôn \/ TDP|thôn|TDP) ở mục Thôn \/ TDP rồi mới gán tờ\.$/)
  if (m && m[1] === m[2]) return chu('qtto.loi_chua_thon', { thon: chuThonMayChu(m[1]!) })
  m = v.match(/^Tờ (.+): không có (thôn \/ TDP|thôn|TDP) "(.+)" trong danh sách (thôn \/ TDP|thôn|TDP)$/)
  if (m && m[2] === m[4]) return chu('qtto.loi_khong_co_thon', { to: m[1]!, thon: chuThonMayChu(m[2]!), ten: m[3]! })
  m = v.match(/^Tờ "(.+)": (.+)$/)
  if (m && nhanLoiDayTo(m[2]!)) return chu('qtto.loi_to', { to: m[1]!, loi: nhanLoiDayTo(m[2]!) })
  m = v.match(/^Dòng (\d+): chưa có tên xã cũ$/)
  if (m) return chu('qtqd.loi_dong_chua_ten', { dong: m[1]! })
  m = v.match(/^Dòng (\d+): xã cũ "(.+)" khai hai lần với khoảng tờ giao nhau$/)
  if (m) return chu('qtqd.loi_giao_nhau', { dong: m[1]!, ten: m[2]! })
  m = v.match(/^Thôn "(.+)": xã cũ "(.+)" không có trong bảng xã cũ$/)
  if (m) return chu('qtqd.loi_thon_xa_cu', { thon: m[1]!, xa: m[2]! })
  m = v.match(/^Dòng (\d+)(?: \((.+)\))?: (.+)$/)       // lỗi một khoảng tờ (config._khoang_to)
  if (m) {
    const dong = m[2] ? chu('qtqd.dong_ten', { so: m[1]!, ten: m[2] }) : chu('qtqd.dong', { so: m[1]! })
    const con = m[3]!
    if (con === 'không đúng dạng') return chu('qtqd.loi_dong_dang', { dong })
    const truong: Record<string, KhoaChu> = { 'tờ từ': 'qtqd.truong_to_tu', 'tờ đến': 'qtqd.truong_to_den', 'số cộng': 'qtqd.truong_cong' }
    let n = con.match(/^(tờ từ|tờ đến|số cộng) "(.+)" không phải số nguyên$/)
    if (n) return chu('qtqd.loi_so', { dong, truong: chu(truong[n[1]!]!), gia_tri: n[2]! })
    n = con.match(/^(tờ từ|tờ đến|số cộng) phải từ (\d+) trở lên, nhận (-?\d+)$/)
    if (n) return chu('qtqd.loi_so_nho', { dong, truong: chu(truong[n[1]!]!), nho: n[2]!, so: n[3]! })
    n = con.match(/^tờ đến \((\d+)\) nhỏ hơn tờ từ \((\d+)\)$/)
    if (n) return chu('qtqd.loi_den_nho_tu', { dong, den: n[1]!, tu: n[2]! })
  }
  return null
}

export function nhanLoiQuanTriDiaBan(v: string | null | undefined): string {
  if (!v) return ''
  const mot = nhanMotLoiQuanTriDiaBan(v)
  if (mot !== null) return mot
  const phan = v.split('; ')
  if (phan.length > 1) {
    const dich = phan.map(nhanMotLoiQuanTriDiaBan)
    if (dich.every(d => d !== null)) return dich.join('; ')
  }
  return v
}

/** Câu lỗi hộp quản trị địa bàn để hiện: khớp mẫu thì theo ngôn ngữ (đổi ngôn ngữ vẽ lại khi gọi trong computed),
 *  câu lạ giữ câu chung theo mã của LoiApi (English không rơi xuống nguyên văn tiếng Việt). */
export function cauLoiQuanTriDiaBan(e: LoiApi): string {
  const cau = nhanLoiQuanTriDiaBan(e.loiGoc)
  return cau === e.loiGoc ? e.loi : cau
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
