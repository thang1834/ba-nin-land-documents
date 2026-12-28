// Trạng thái + thao tác của ba mục quản trị MÁY CHỦ TRUNG TÂM ở trang Quản trị (MucNguoiDung / MucThietBi / MucNhatKy): người dùng +
// quyền địa bàn, thiết bị, nhật ký (docs/may-chu-trung-tam.md mục 5b). Trước app 0.5.0 là thẻ Quản trị của cửa sổ vỏ (vo_app QuanTri.vue,
// gọi máy chủ qua lệnh Rust `quan_tri`); 16/11/2026 người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị chứ
// không để ở màn chờ này nha" → chuyển vào đây, gọi thẳng máy chủ bằng client trung-tam.ts (tự gắn phiên app trao, Idempotency-Key cho
// lệnh ghi; lỗi là LoiApi mang câu `loi` của máy chủ — hiện nguyên văn). Máy chủ tự kiểm vai quản trị ở mọi tuyến (nhân viên nhận 403).
// Tách khỏi component để test không cần dựng Nuxt UI (tests/quan-tri-trung-tam.test.ts). Mỗi mục tạo một bộ trạng thái riêng.
import { reactive, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import { chu, type KhoaChu } from '../../ngon-ngu'
import { nhanInLai, nhanTrangThaiDon } from '../chung/ban-do/nhan-trang-thai'

export type VaiNguoi = 'admin' | 'nhan_vien'
export type VaiDiaBan = 'sua' | 'xem'
export interface NguoiDung {
  id: number; email: string; ho_ten: string; vai: VaiNguoi; khoa: boolean; phien_ban: number
  quyen: { dia_ban: string; vai: VaiDiaBan }[]
}
export interface DiaBan { id: number; ma: string; ten_tinh: string; ten_xa: string }
/** POST /api/v1/ma-ghep {muc_dich: 'cai_may_tho'}: mã một lần cho bộ cài banin-cai (docs/may-chu-trung-tam.md mục 5n). */
export interface MaCai { ma: string; het_han_luc: string; giay: number }
export interface ThietBi {
  id: number; nguoi_dung_id: number; ten: string; loai: string; ban_app: number | null
  tao_luc: string; dung_cuoi_luc: string; thu_hoi_luc: string | null
}
export interface DongNhatKy {
  id: number; luc: string; nguoi_dung_id: number | null; thiet_bi_id: number | null; dia_ban_id: number | null
  hanh_dong: string; doi_tuong: string; doi_tuong_id: string | null
  truoc?: unknown; sau?: unknown; email?: string | null; nguon?: string | null; luot?: string | null; ma?: string | null
}
/** Tên tiếng Việt của việc / loại (GET /api/v1/nhat-ky/loc — trung_tam/nhat_ky_xem.py). */
export interface NhanNhatKy { hanh_dong: Record<string, string>; doi_tuong: Record<string, string> }
/** Một ô khác nhau: `cu` / `moi` là chữ. */
export interface OSua { cot: string; ten: string; cu: string; moi: string }
export interface DongLichSu { bang: string; ten_bang: string; viec: 'them' | 'sua' | 'xoa'; ma: string | null; nhom: string | null; o: OSua[] }
/** GET /api/v1/nhat-ky/{id}/chi-tiet: `o` = ô khác nhau của chính dòng nhật ký, `dong` = lịch sử từng ô cùng lượt ghi, `con` = số dòng chưa trả. */
export interface ChiTietNhatKy extends DongNhatKy { o: OSua[]; dong: DongLichSu[]; con: number }
/** Bộ lọc nhật ký; trống ('' / null) = không lọc. Ngày dạng yyyy-mm-dd, giờ Việt Nam, kể cả ngày cuối. `tim`: mã, tên, Gmail, tên máy,
 *  tên việc / loại / nguồn, giá trị trước / sau (máy chủ tìm — nhat_ky_xem.dieu_kien). */
export interface LocNhatKy {
  nguoi: number | null; thietBi: number | null; diaBan: number | null; loai: string; viec: string; nguon: string; tim: string
  tuNgay: string; denNgay: string
}
/** GET /api/v1/nhat-ky?trang=…: một trang + tổng số dòng khớp bộ lọc. */
export interface TrangNhatKy { dong: DongNhatKy[]; tong: number }

/** Cỡ trang nhật ký lúc đầu (đổi được 15 / 30 / 50 / 100 như các bảng khác). */
export const TRANG_NHAT_KY = 15
/** Khóa ngôn ngữ của vai / quyền (dùng chung khóa app.* với khối App trang Cài đặt); hiện bằng chu(TEN_VAI[vai]). */
export const TEN_VAI: Record<VaiNguoi, KhoaChu> = { admin: 'app.vai_quan_tri', nhan_vien: 'app.vai_nhan_vien' }
export const TEN_QUYEN: Record<VaiDiaBan, KhoaChu> = { sua: 'app.quyen_sua', xem: 'app.quyen_xem' }
export const KHONG_TU_KHOA: KhoaChu = 'qtnd.khong_tu_khoa'
const KHOA_VIEC_O: Record<string, KhoaChu> = { them: 'qtnk.viec_them', sua: 'qtnk.viec_sua', xoa: 'qtnk.viec_xoa' }
/** Khóa nhãn hành động nhật ký theo mã `hanh_dong` (TEN_HANH_DONG của trung_tam/nhat_ky_xem.py — #1046 đợt 104);
 *  mã đã có khóa trùng nhãn thì dùng lại khóa đó, còn lại khóa qtnk.hd_*. Nhãn loại đối tượng `doi_tuong` còn nguyên văn máy chủ. */
export const KHOA_HANH_DONG_NK: Record<string, KhoaChu> = {
  dang_nhap: 'qtnk.hd_dang_nhap', dang_xuat: 'chung.dang_xuat', dang_nhap_hong: 'qtnk.hd_dang_nhap_hong',
  tai_ve: 'xhs.tai_ve', nhan: 'qtnk.hd_nhan', them: 'qtnk.viec_them', sua: 'qtnk.viec_sua', xoa: 'qtnk.viec_xoa',
  nhap: 'qtnk.hd_nhap', cap_nhat: 'app.cap_nhat', khoi_phuc: 'ls.khoi_phuc', day_len: 'qtnk.hd_day_len',
  tai_len: 'chung.tai_len', tai_zip: 'qtnk.hd_tai_zip', xuat_excel: 'qtnk.xuat_excel', cap_quyen: 'qtnd.cap_quyen',
  bo_quyen: 'qtnd.bo_quyen', thu_hoi: 'qtnk.hd_thu_hoi', tao_ma_ghep: 'qtnk.hd_tao_ma_ghep',
  cap_khoa_tho: 'qtnk.hd_cap_khoa_tho', tho_ocr: 'qtnk.hd_tho_ocr', tho_tep: 'qtnk.hd_tho_tep',
  tho_buoc_1: 'qtnk.hd_tho_buoc_1', tho_ban_do: 'qtnk.hd_tho_ban_do', giu_nguyen: 'dcc.giu_nguyen',
  luu_ho_so: 'qtnk.hd_luu_ho_so', go_ocr: 'qtnk.hd_go_ocr', ky_bu: 'nd.ky_bu', bo_sung_cccd: 'nd.nut_bo_sung',
  chu_ky_cho: 'qtnk.hd_chu_ky_cho', huy: 'chung.huy', chuyen: 'tn.ls_chuyen', cat: 'qtxa.cat',
  dua_lai: 'qtnk.hd_dua_lai', chia: 'qtnk.hd_chia', gop: 'qtnk.hd_gop', xong: 'qtnk.hd_xong', loi: 'qtnk.hd_loi',
  danh_dau: 'qtnk.hd_danh_dau', bo_danh_dau: 'qtnk.hd_bo_danh_dau', them_trang: 'tn.ls_them_trang',
  xoa_trang: 'tn.ls_xoa_trang', xoay_trang: 'tn.ls_xoay_trang', sua_trang: 'tn.ls_sua_trang',
  doi_nhom: 'tn.ls_doi_nhom', nan_trang: 'tn.ls_nan_trang', sua_ma: 'tn.ls_sua_ma', doi_thon: 'tn.ls_doi_thon',
  hoan_tat: 'tn.ls_hoan_tat', mo_lai: 'tn.ls_mo_lai', chep_gt: 'tn.ls_chep_gt', tu_do_gt: 'tn.ls_tu_do_gt',
  goi_y_ma: 'tn.ls_goi_y_ma', don_anh: 'tn.ls_don_anh', hoan_tac: 'tn.hoan_tac', them_bo: 'bbd.them_bo_tieu_de',
  sua_bo: 'qtnk.hd_sua_bo', bo_chinh: 'qtnk.hd_bo_chinh', sua_thang: 'qtnk.hd_sua_thang', bo_bo: 'bbd.bo_bo_tieu_de',
  xoa_to_khong_ro: 'qtnk.hd_xoa_to_khong_ro', gui_anh: 'qtnk.hd_gui_anh', xoa_anh: 'qtnk.hd_xoa_anh',
  ghi_ket_qua: 'qtnk.hd_ghi_ket_qua', dong: 'qtnd.dong', bat: 'qtnk.hd_bat', tat: 'qtnk.hd_tat',
  ra_lenh_chup: 'qtnk.hd_ra_lenh_chup', doc: 'qtnk.hd_doc', xem_giay_to: 'qtnk.hd_xem_giay_to',
  tim_cccd: 'qtnk.hd_tim_cccd', han_luu: 'qtnk.hd_han_luu', xoa_theo_yeu_cau: 'qtnk.hd_xoa_theo_yeu_cau',
  xoa_anh_ban_giao: 'qtnk.hd_xoa_anh_ban_giao',
}
/** Nhãn hành động nhật ký theo ngôn ngữ: mã đã biết qua khóa, mã lạ giữ tên máy chủ (không có thì nguyên mã). */
export function nhanHanhDongNhatKy(ma: string, tenMayChu?: string): string {
  return KHOA_HANH_DONG_NK[ma] ? chu(KHOA_HANH_DONG_NK[ma]!) : (tenMayChu ?? ma)
}

/** Khóa nhãn loại đối tượng nhật ký theo mã `doi_tuong` (TEN_DOI_TUONG của trung_tam/nhat_ky_xem.py — #1046 đợt 103);
 *  nhãn hành động `hanh_dong` còn nguyên văn máy chủ, để đợt sau. */
export const KHOA_DOI_TUONG_NK: Record<string, KhoaChu> = {
  ra_soat_dong: 'qtnk.dt_ra_soat_dong', ra_soat_bang: 'qtnk.dt_ra_soat_bang', ho_so_phien: 'qtnk.dt_ho_so_phien',
  phien_ocr: 'qtnk.dt_phien_ocr', don_dkdd: 'qtnk.dt_don_dkdd', tn_ho_so: 'qtnk.dt_tn_ho_so',
  ho_so_quet: 'qtnk.dt_ho_so_quet', theo_doi_thua: 'qtnk.dt_theo_doi_thua', theo_doi: 'qtnk.dt_theo_doi',
  quy_chu: 'qtnk.dt_quy_chu', doi_chieu_chu: 'qtnk.dt_doi_chieu_chu', ban_do: 'qtnk.dt_ban_do',
  bao_cao: 'qtnk.dt_bao_cao', bao_cao_ngay: 'qtnk.dt_bao_cao_ngay', ban_giao: 'qtnk.dt_ban_giao',
  da_lam: 'qtnk.dt_da_lam', tien_do_moc: 'qtnk.dt_tien_do_moc', tep_dia_ban: 'qtnk.dt_tep_dia_ban',
  viec: 'qtnk.dt_viec', nguoi_dung: 'qtnk.dt_nguoi_dung', thiet_bi: 'qtnk.dt_thiet_bi',
  quyen_dia_ban: 'qtnk.dt_quyen_dia_ban', ma_ghep: 'qtnk.dt_ma_ghep', dia_ban: 'qtnk.dt_dia_ban',
  thon: 'qtnk.dt_thon', tinh: 'qtnk.dt_tinh', so_theo_doi_chia_se: 'qtnk.dt_so_theo_doi_chia_se',
  phan_loai_chia_se: 'qtnk.dt_phan_loai_chia_se', bao_cao_ngay_chia_se: 'qtnk.dt_bao_cao_ngay_chia_se',
  nhat_ky: 'qtnk.dt_nhat_ky', csdl: 'qtnk.dt_csdl', dang_nhap: 'qtnk.dt_dang_nhap', don_mo: 'qtnk.dt_don_mo',
  tripod: 'qtnk.dt_tripod', phieu_ke_thua: 'qtnk.dt_phieu_ke_thua', kiem_trung: 'qtnk.dt_kiem_trung',
  ho_so: 'qtnk.dt_ho_so', sheet_tdp_drive: 'qtnk.dt_sheet_tdp_drive', vbdlis_tien_do: 'qtnk.dt_vbdlis_tien_do',
}
/** Nhãn loại đối tượng nhật ký theo ngôn ngữ: mã đã biết qua khóa qtnk.dt_*, mã lạ giữ tên máy chủ (không có thì nguyên mã). */
export function nhanDoiTuongNhatKy(ma: string, tenMayChu?: string): string {
  return KHOA_DOI_TUONG_NK[ma] ? chu(KHOA_DOI_TUONG_NK[ma]!) : (tenMayChu ?? ma)
}

/** Khóa tên trường khung chi tiết nhật ký theo mã cột `cot` (TEN_O của trung_tam/nhat_ky_xem.py — #1046 đợt 105);
 *  nhãn trùng khóa sẵn có thì dùng lại khóa đó. */
export const KHOA_TEN_O_NK: Record<string, KhoaChu> = {
  ma: 'qtnk.o_ma', ma_dong: 'rsgb.cot_id_dong', ma_ho_so: 'qthl.ma_ho_so', ma_to_thua: 'tt.ma_to_thua',
  trang_thai: 'rsgb.cot_trang_thai', ghi_chu: 'rsbc.cot_ghi_chu', bang: 'std.nhom_bang', tab: 'qc.cot_sheet',
  phien_ocr_id: 'qtnk.o_phien_ocr_id', phien: 'rsbc.cot_phien', thon: 'cap.thon', ho_ten: 'qtnd.ho_ten',
  mau: 'nd.mau_don', so_thua: 'tht.so_thua', ngay_luu: 'qtnk.o_ngay_luu', ky_bu_luc: 'qtnk.o_ky_bu_luc',
  nguon: 'qtnk.nguon', tep_don_id: 'qtnk.o_tep_don_id', tep_cccd_id: 'qtnk.o_tep_cccd_id', tep_chu_ky_id: 'qtnk.o_tep_chu_ky_id',
  tep_truoc_id: 'qtnk.o_tep_truoc_id', tep_sau_id: 'qtnk.o_tep_sau_id', ten: 'qtti.ten', email: 'qttb.cot_gmail',
  vai: 'qtnd.vai', khoa: 'qtnd.khoa', loai: 'qttb.cot_loai', so_dong: 'rscp.cot_so_dong',
  so_ho_so: 'qtnk.o_so_ho_so', ly_do: 'qthl.ly_do', tham_so: 'qtnk.o_tham_so', loi: 'bbd.tt_loi',
  bao_cao: 'rsbc.cot_bao_cao', thu_tu: 'qtnk.o_thu_tu', to_ban_do: 'qtnk.o_to_ban_do', thon_cu: 'tht.thon_cu',
  ten_tinh: 'cap.tinh', ten_xa: 'cap.xa', ma_xa: 'qtk.ma_xa', trang: 'dtt.cot_trang',
  xoay: 'qtnk.o_xoay', goc: 'qtnk.o_goc', cap: 'qtti.cap', ghi_de: 'qtnk.o_ghi_de',
  them: 'rsgb.cot_them', sua: 'cs.vai_sua', xoa: 'qthl.xoa', don_vi: 'qtnk.o_don_vi',
  bang_csdl: 'std.nhom_bang', role: 'qtnk.o_role', gia_tri: 'qtnk.o_gia_tri', may: 'qtnk.o_may',
  so_tep: 'qtnk.o_so_tep', loc: 'rs.bo_loc', _phan_loai: 'qtnk.o__phan_loai', _rel: 'qtnk.o__rel',
  _issues: 'qtnk.o__issues', _file_gcn: 'qtnk.o__file_gcn', _file_gt: 'qtnk.o__file_gt', _so_trang: 'qtnk.o__so_trang',
  _yellow: 'qtnk.o__yellow', _khong_cot: 'qtnk.o__khong_cot', anh: 'chup.anh', doc_the: 'qtnk.o_doc_the',
  dien_thoai: 'tn.tripod_dien_thoai', thay: 'qtnk.o_thay', chup: 'chup.chup', tu_don: 'qtnk.o_tu_don',
  tep: 'qtnk.o_tep', so_trang: 'pkt.so_trang', giay: 'qtnk.o_giay', md5: 'qtnk.o_md5',
  so_o: 'qtnk.o_so_o', sao_luu: 'qtnk.o_sao_luu', dot: 'qtnk.o_dot', ghi: 'qtnk.o_ghi',
  bo_qua: 'qtnk.o_bo_qua',
}
/** Tên trường khung chi tiết nhật ký theo ngôn ngữ: mã cột đã biết qua khóa, ô form đơn (`form.…`) qua khóa mẫu,
 *  cột lạ (cột rà soát / sổ theo dõi máy chủ đã dựng tên) giữ tên máy chủ (không có thì nguyên mã cột). */
export function nhanTenONhatKy(cot: string, tenMayChu?: string): string {
  if (KHOA_TEN_O_NK[cot]) return chu(KHOA_TEN_O_NK[cot]!)
  if (cot.startsWith('form.')) return chu('qtnk.o_form_don', { duong: cot.slice(5).replaceAll('.', ' › ') })
  return tenMayChu ?? cot
}

/** Khóa giá trị cũ/mới khung chi tiết nhật ký theo cột + giá trị máy chủ dựng (mã thô của trung_tam/mo_hinh.py,
 *  nhãn tiếng Việt của lich_su_doc.APPLICATION_VALUE_LABELS / cột sổ theo dõi / quy chủ — #1046 đợt 108);
 *  nhãn trùng khóa sẵn có thì dùng lại khóa đó. */
const KHOA_GT_THEO_COT_NK: Record<string, Record<string, KhoaChu>> = {
  trang_thai: { da_luu: 'nd.da_luu', da_chuyen: 'qtnk.gt_da_chuyen', huy: 'chup.tt_huy',
    'Đã lưu': 'nd.da_luu', 'Đã chuyển vào OCR': 'qtnk.gt_da_chuyen', 'Đã hủy': 'chup.tt_huy',
    'Chưa kiểm': 'rsfd.tt_chua', 'Đã kiểm': 'rsfd.tt_da', 'Loại bỏ': 'rsfd.tt_loai',
    cho: 'qtnk.gt_cho', dang_lam: 'vmt.dang_lam', xong: 'vmt.xong', loi: 'qtnk.gt_loi',
    dang_chup: 'tn.ls_tt_dang_chup', cho_chuyen: 'tn.ls_tt_cho_chuyen', trung: 'qtnk.gt_trung',
    loi_chuyen: 'tn.ls_tt_loi_chuyen' },
  nguon: { may_tinh: 'qtnk.gt_may_tinh', dien_thoai: 'nd.dien_thoai',
    'Máy tính': 'qtnk.gt_may_tinh', 'Điện thoại': 'nd.dien_thoai' },
  mau: { dat_o: 'ndt.dat_o', nn1: 'qtnk.gt_mau_nn1', nnN: 'qtnk.gt_mau_nnn',
    'Đất ở': 'ndt.dat_o', 'Nông nghiệp 1 thửa': 'qtnk.gt_mau_nn1', 'Nông nghiệp nhiều thửa': 'qtnk.gt_mau_nnn' },
  template: { dat_o: 'ndt.dat_o', nn1: 'qtnk.gt_mau_nn1', nnN: 'qtnk.gt_mau_nnn',
    'Đất ở': 'ndt.dat_o', 'Nông nghiệp 1 thửa': 'qtnk.gt_mau_nn1', 'Nông nghiệp nhiều thửa': 'qtnk.gt_mau_nnn' },
  vai: { admin: 'app.vai_quan_tri', nhan_vien: 'app.vai_nhan_vien', sua: 'app.quyen_sua', xem: 'app.quyen_xem' },
  loai: { windows: 'qtnk.gt_windows', mac: 'qtnk.gt_mac', android: 'qtnk.gt_android', ios: 'qtnk.gt_ios',
    khac: 'b1.nhom_khac', tho: 'ls.may_tho', web: 'qtnk.gt_web' },
  cap: { 'Thành phố': 'qtnk.gt_thanh_pho', 'Tỉnh': 'cap.tinh', 'Xã': 'cap.xa', 'Phường': 'cap.phuong',
    'Đặc khu': 'qtnk.gt_dac_khu' },
  gioi_tinh: { Nam: 'rsfd.nam', 'Nữ': 'rsfd.nu' },
  'Xác minh chủ': { 'Chưa xác minh': 'qtnk.gt_chua_xac_minh', 'Đã xác minh': 'tt.phan_loai_da_xac_minh' },
  'Chủ sử dụng xác minh': { 'Chưa xác minh': 'qtnk.gt_chua_xac_minh', 'Đã xác minh': 'tt.phan_loai_da_xac_minh' },
  'Tình trạng cấp GCN': { 'Chưa xác minh': 'qtnk.gt_chua_xac_minh', 'Đã cấp': 'qtnk.gt_da_cap', 'Chưa cấp': 'qtnk.gt_chua_cap' },
  'Tình trạng giấy': { 'Chưa rõ': 'qtnk.gt_chua_ro', 'Còn giữ': 'qtnk.gt_con_giu', 'Báo mất': 'qtnk.gt_bao_mat',
    'Hư hỏng': 'qtnk.gt_hu_hong' },
  'Đã thu CCCD': { 'Chưa': 'qtnk.gt_chua', 'Đã thu CCCD': 'qtnk.gt_da_thu_cccd' },
  'Đã thu GCN': { 'Chưa': 'qtnk.gt_chua', 'Đã thu GCN': 'td.cot_da_thu_gcn', 'Không áp dụng': 'qtnk.gt_khong_ap_dung' },
}
/** Cột đúng/sai máy chủ dựng thành 'có' / 'không' (nhat_ky_xem.chu) — chỉ khớp ở các cột này và ô form đơn,
 *  chữ người dùng nhập ở cột khác giữ nguyên văn. */
const COT_BOOL_NK = new Set(['khoa', 'ghi_de', 'them', 'sua', 'xoa', 'doc_the', 'thay', 'chup', 'tu_don', 'anh',
  'rieng', 'tren_may', 'quy_doi_to', 'dia_chi_2_cap'])
/** Giá trị cũ/mới của một ô khung chi tiết nhật ký theo ngôn ngữ đang chọn: chỉ khớp mẫu đã biết theo đúng cột
 *  (trạng thái đơn/rà soát/việc/tiếp nhận, nơi làm, mẫu đơn, vai/quyền, loại thiết bị, cấp đơn vị, giới tính,
 *  ô chọn sổ theo dõi, trạng thái đơn/In lại của quy chủ, tệp Có/Đã thay, cột đúng/sai có/không);
 *  giá trị người dùng nhập và giá trị lạ giữ nguyên văn. */
export function nhanGiaTriONhatKy(cot: string, v: string): string {
  if (!v) return v
  if (cot === 'Trạng thái đơn') return nhanTrangThaiDon(v)
  if (cot === 'In lại') return nhanInLai(v)
  if (/^tep_\w+_id$/.test(cot)) {
    if (v === 'Có') return chu('qtnk.gt_co_hoa')
    if (v === 'Đã thay') return chu('qtnk.gt_da_thay')
    return v
  }
  const cuoi = cot.split('.').at(-1)!
  const khoa = KHOA_GT_THEO_COT_NK[cot]?.[v] ?? KHOA_GT_THEO_COT_NK[cuoi]?.[v]
    ?? (cuoi === 'cap_tinh' || cuoi === 'cap_xa' ? KHOA_GT_THEO_COT_NK.cap?.[v] : undefined)
  if (khoa) return chu(khoa)
  if (COT_BOOL_NK.has(cuoi) || cot.startsWith('form.')) {
    if (v === 'có') return chu('qtnk.gt_co')
    if (v === 'không') return chu('qtnk.gt_khong')
    if (v === 'Có') return chu('qtnk.gt_co_hoa')
    if (v === 'Không') return chu('qtnk.gt_khong_hoa')
  }
  return v
}

/** "0.2.0" ← 200, "1.2.3" ← 10203 (mã số bản app gửi máy chủ — docs/app-windows.md). */
export function tenBan(ma: number | null): string {
  if (!ma) return '—'
  return `${Math.floor(ma / 10000)}.${Math.floor(ma / 100) % 100}.${ma % 100}`
}

/** Giờ Việt Nam, dạng 15/11/2026 22:45. */
export function gio(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(d)
  const lay = (t: string) => p.find(x => x.type === t)?.value ?? ''
  return `${lay('day')}/${lay('month')}/${lay('year')} ${lay('hour')}:${lay('minute')}`
}

function chuCua(v: unknown, k: string): string {
  const x = v && typeof v === 'object' ? (v as Record<string, unknown>)[k] : null
  return typeof x === 'string' ? x : ''
}
/** "Sửa · dòng rà soát AB 123456#1": việc, loại rồi mã hồ sơ / đơn / dòng (không có thì tên, Gmail, số của bản ghi). */
export function moTaNhatKy(d: DongNhatKy, nhan: NhanNhatKy): string {
  const hd = nhanHanhDongNhatKy(d.hanh_dong, nhan.hanh_dong[d.hanh_dong])
  if (d.hanh_dong === 'dang_nhap' || d.hanh_dong === 'dang_xuat') return hd
  const ma = d.ma || chuCua(d.sau, 'ten') || chuCua(d.sau, 'email') || chuCua(d.truoc, 'ten') || chuCua(d.truoc, 'email') || d.doi_tuong_id
  return `${hd} · ${nhanDoiTuongNhatKy(d.doi_tuong, nhan.doi_tuong[d.doi_tuong])}${ma ? ` ${ma}` : ''}`
}

/** Ngày kế tiếp của yyyy-mm-dd. */
function ngaySau(ngay: string): string {
  const d = new Date(`${ngay}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  return d.toISOString().slice(0, 10)
}
export const locTrong = (): LocNhatKy => ({ nguoi: null, thietBi: null, diaBan: null, loai: '', viec: '', nguon: '', tim: '', tuNgay: '', denNgay: '' })
/** Bộ lọc → tham số của GET /api/v1/nhat-ky và …/xuat. */
export function thamLoc(l: LocNhatKy): Record<string, string | number> {
  const coNgay = (n: string) => /^\d{4}-\d\d-\d\d$/.test(n)
  return {
    ...(l.nguoi != null && { nguoi_dung_id: l.nguoi }), ...(l.thietBi != null && { thiet_bi_id: l.thietBi }),
    ...(l.diaBan != null && { dia_ban_id: l.diaBan }),
    ...(l.loai && { doi_tuong: l.loai }), ...(l.viec && { hanh_dong: l.viec }), ...(l.nguon && { nguon: l.nguon }),
    ...(l.tim.trim() && { tim: l.tim.trim() }),
    ...(coNgay(l.tuNgay) && { tu_luc: `${l.tuNgay}T00:00:00+07:00` }), ...(coNgay(l.denNgay) && { den_luc: `${ngaySau(l.denNgay)}T00:00:00+07:00` }),
  }
}

/** Dòng của bảng chi tiết: mỗi ô khác nhau một dòng. */
export interface DongO { khoa: string; ma: string; viec: string; ten: string; cu: string; moi: string }
export function dongO(ct: ChiTietNhatKy): DongO[] {
  return ct.dong.flatMap((d, i) => d.o.map(o => ({
    khoa: `${i}:${o.cot}`, ma: d.ma ?? '', viec: `${KHOA_VIEC_O[d.viec] ? chu(KHOA_VIEC_O[d.viec]) : d.viec} ${nhanDoiTuongNhatKy(d.bang === 'quy_chu_sua' ? 'quy_chu' : d.bang, d.ten_bang)}`, ten: nhanTenONhatKy(o.cot, o.ten), cu: nhanGiaTriONhatKy(o.cot, o.cu), moi: nhanGiaTriONhatKy(o.cot, o.moi) })))
}
/** Chỗ đổi giữa giá trị cũ và mới để tô: phần đầu và phần cuối chung (theo ký tự người đọc thấy) để nguyên, `cu` / `moi` là phần giữa đã
 *  đổi. Hai bên giống hệt → cu / moi rỗng. */
export interface ChoDoi { dau: string; cu: string; moi: string; cuoi: string }
const tachKyTu = (s: string): string[] => (typeof Intl.Segmenter === 'function'
  ? Array.from(new Intl.Segmenter('vi', { granularity: 'grapheme' }).segment(s), x => x.segment) : Array.from(s))
export function choDoi(cu: string, moi: string): ChoDoi {
  const a = tachKyTu(cu), b = tachKyTu(moi)
  let dau = 0
  while (dau < a.length && dau < b.length && a[dau] === b[dau]) dau++
  let cuoi = 0
  while (cuoi < a.length - dau && cuoi < b.length - dau && a[a.length - 1 - cuoi] === b[b.length - 1 - cuoi]) cuoi++
  return { dau: a.slice(0, dau).join(''), cu: a.slice(dau, a.length - cuoi).join(''), moi: b.slice(dau, b.length - cuoi).join(''),
    cuoi: a.slice(a.length - cuoi).join('') }
}

/** Có hiện bảng ô của chính dòng nhật ký không: dòng thêm / sửa / xóa đã có lịch sử từng ô thì bảng đó chỉ lặp lại. */
export const hienTomTat = (ct: ChiTietNhatKy) => ct.o.length > 0 && !(ct.dong.length && ['them', 'sua', 'xoa'].includes(ct.hanh_dong))

/** Thao tác bấm hai lần (khóa người, thu hồi máy): lần đầu chỉ ghi khóa đang chờ (`cho`, nút đổi chữ thành "Bấm lần nữa để …"),
 *  lần hai cùng khóa mới làm. `huy()` khi đóng hộp / đổi dòng. */
export function taoHaiLan() {
  const cho = ref('')
  function bam(khoa: string, lam: () => unknown) {
    if (cho.value !== khoa) {
      cho.value = khoa
      return
    }
    cho.value = ''
    void lam()
  }
  return { cho, bam, huy: () => { cho.value = '' } }
}

/** Máy còn hiệu lực trước, dùng gần nhất trước. */
function xepThietBi(ds: ThietBi[]): ThietBi[] {
  return ds.sort((a, b) => Number(!!a.thu_hoi_luc) - Number(!!b.thu_hoi_luc) || b.dung_cuoi_luc.localeCompare(a.dung_cuoi_luc))
}

export function taoQuanTri() {
  const tt = reactive({
    nguoi: [] as NguoiDung[],
    diaBan: [] as DiaBan[],
    thietBi: [] as ThietBi[],
    /** Mã cài máy thợ vừa tạo (mục Thiết bị). */
    maCai: null as MaCai | null,
    nhatKy: [] as DongNhatKy[],
    /** Số dòng nhật ký khớp bộ lọc (mọi trang), trang đang xem (từ 1), cỡ trang. */
    tongNhatKy: 0,
    trangNhatKy: 1,
    coTrangNhatKy: TRANG_NHAT_KY as number,
    /** Gmail đang đăng nhập (GET /api/v1/toi) — chặn tự khóa / tự bỏ quyền quản trị. */
    emailToi: '',
    loc: locTrong(),
    nhan: null as NhanNhatKy | null,
    dang: false,
    /** Đã nạp xong lần đầu (để hiện khung trống thay vì nhấp nháy). */
    daNap: false,
    loi: '',
    /** Câu báo đã làm xong của thao tác vừa rồi (component báo bằng thông báo nổi). */
    xong: '',
  })

  const cau = (e: unknown) => (e instanceof LoiApi ? e.loi : chu('qtnd.loi_khong_luong'))

  /** Chạy một thao tác: bật cờ đang làm, gom lỗi thành câu; true khi xong không lỗi. */
  async function lam(f: () => Promise<unknown>, baoXong = ''): Promise<boolean> {
    tt.dang = true
    tt.loi = ''
    tt.xong = ''
    try {
      await f()
      tt.xong = baoXong
      return true
    } catch (e) {
      tt.loi = cau(e)
      return false
    } finally {
      tt.dang = false
      tt.daNap = true
    }
  }

  async function napNguoiVaDiaBan() {
    const [nguoi, diaBan] = await Promise.all([
      trungTam.get<NguoiDung[]>('/api/v1/quan-tri/nguoi-dung'), trungTam.get<DiaBan[]>('/api/v1/dia-ban')])
    tt.nguoi = nguoi
    tt.diaBan = diaBan
  }
  /** Mục Người dùng: người + địa bàn + Gmail của chính mình. */
  const nap = () => lam(async () => {
    const [toi] = await Promise.all([trungTam.get<{ nguoi: { email: string } }>('/api/v1/toi'), napNguoiVaDiaBan()])
    tt.emailToi = toi.nguoi.email.toLowerCase()
  })

  const emailCua = (id: number | null) => (id == null ? '' : tt.nguoi.find(n => n.id === id)?.email ?? `#${id}`)
  const tenXa = (ma: string) => tt.diaBan.find(d => d.ma === ma)?.ten_xa ?? ma
  const laToi = (n: NguoiDung) => !!tt.emailToi && n.email.toLowerCase() === tt.emailToi

  function themNguoi(email: string, hoTen: string, vai: VaiNguoi) {
    const e = email.trim().toLowerCase()
    if (!/^[^@\s]+@[^@\s]+$/.test(e)) {
      tt.loi = chu('qtnd.gmail_sai_dang')
      return Promise.resolve(false)
    }
    return lam(async () => {
      await trungTam.post('/api/v1/quan-tri/nguoi-dung', { email: e, ho_ten: hoTen.trim(), vai })
      await napNguoiVaDiaBan()
    }, chu('qtnd.da_them', { email: e }))
  }

  /** Đổi vai / khóa. Người khác vừa sửa (409) thì giữ câu của máy chủ rồi nạp lại bản mới. */
  async function suaNguoi(n: NguoiDung, thay: { ho_ten?: string; vai?: VaiNguoi; khoa?: boolean }) {
    if (laToi(n) && (thay.khoa === true || thay.vai === 'nhan_vien')) {
      tt.loi = chu(KHONG_TU_KHOA)
      return false
    }
    const ok = await lam(() => trungTam.patch(`/api/v1/quan-tri/nguoi-dung/${n.id}`, { phien_ban: n.phien_ban, ...thay }),
      thay.khoa === true ? chu('qtnd.da_khoa_email', { email: n.email }) : thay.khoa === false ? chu('qtnd.da_mo_khoa_email', { email: n.email }) : chu('qtnd.da_luu_email', { email: n.email }))
    const loi = tt.loi
    await napNguoiVaDiaBan().catch(() => {})
    tt.loi = loi
    return ok
  }

  /** vai 'bo' = bỏ quyền ở địa bàn đó. */
  async function datQuyen(n: NguoiDung, maDiaBan: string, vai: VaiDiaBan | 'bo') {
    const duong = `/api/v1/quan-tri/nguoi-dung/${n.id}/quyen/${maDiaBan}`
    return lam(async () => {
      await (vai === 'bo' ? trungTam.del(duong) : trungTam.put(duong, { vai }))
      await napNguoiVaDiaBan()
    }, vai === 'bo' ? chu('qtnd.da_bo_quyen', { email: n.email, xa: tenXa(maDiaBan) }) : chu('qtnd.quyen_o', { email: n.email, quyen: chu(TEN_QUYEN[vai]), xa: tenXa(maDiaBan) }))
  }

  async function napThietBi() {
    return lam(async () => {
      if (!tt.nguoi.length) await napNguoiVaDiaBan()
      tt.thietBi = xepThietBi(await trungTam.get<ThietBi[]>('/api/v1/quan-tri/thiet-bi'))
    })
  }

  async function thuHoi(tb: ThietBi) {
    return lam(async () => {
      await trungTam.post(`/api/v1/quan-tri/thiet-bi/${tb.id}/thu-hoi`)
      tt.thietBi = xepThietBi(await trungTam.get<ThietBi[]>('/api/v1/quan-tri/thiet-bi'))
    }, chu('qttb.da_thu_hoi_may', { ten: tb.ten }))
  }

  /** Mã cài máy thợ: chỉ phiên bộ cài banin-cai đổi được mã này lấy khóa thợ (điện thoại quét mã ghép thường không cấp được khóa). */
  async function taoMaCai() {
    return lam(async () => {
      tt.maCai = await trungTam.post<MaCai>('/api/v1/ma-ghep', { muc_dich: 'cai_may_tho' })
    })
  }

  let luotNap = 0
  /** Một trang nhật ký (từ 1) theo bộ lọc tt.loc và cỡ trang tt.coTrangNhatKy — máy chủ chia trang, trả kèm tổng số dòng. Đổi bộ lọc /
   *  trang giữa lúc đang tải thì bỏ lượt cũ. */
  async function napNhatKy(trang = 1) {
    const luot = ++luotNap
    return lam(async () => {
      if (!tt.nguoi.length) await napNguoiVaDiaBan()
      // tên máy cho ô lọc Máy; không đọc được thì ô đó chỉ trống
      if (!tt.thietBi.length) tt.thietBi = xepThietBi(await trungTam.get<ThietBi[]>('/api/v1/quan-tri/thiet-bi').catch(() => []))
      // máy chủ bản cũ chưa có tuyến này: hiện mã thay tên, hai ô lọc Loại / Việc trống
      tt.nhan ??= await trungTam.get<NhanNhatKy>('/api/v1/nhat-ky/loc').catch(() => ({ hanh_dong: {}, doi_tuong: {} }))
      const kq = await trungTam.get<TrangNhatKy>('/api/v1/nhat-ky', { trang, gioi_han: tt.coTrangNhatKy, ...thamLoc(tt.loc) })
      if (luot !== luotNap) return
      tt.nhatKy = kq.dong
      tt.tongNhatKy = kq.tong
      tt.trangNhatKy = trang
    })
  }

  const chiTietNhatKy = (id: number) => trungTam.get<ChiTietNhatKy>(`/api/v1/nhat-ky/${id}/chi-tiet`)
  /** File Excel theo bộ lọc đang chọn. */
  const xuatNhatKy = () => {
    const q = new URLSearchParams(Object.entries(thamLoc(tt.loc)).map(([k, v]) => [k, String(v)])).toString()
    return trungTam.taiFile(`/api/v1/nhat-ky/xuat${q && `?${q}`}`, 'nhat_ky.xlsx')
  }

  return { tt, nap, themNguoi, suaNguoi, datQuyen, napThietBi, thuHoi, taoMaCai, napNhatKy, chiTietNhatKy, xuatNhatKy, emailCua, tenXa, laToi }
}
