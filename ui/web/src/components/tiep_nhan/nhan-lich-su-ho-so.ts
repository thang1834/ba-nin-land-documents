// Tên thao tác + chi tiết + lý do không hoàn tác của lịch sử hồ sơ tiếp nhận máy chủ trả theo ngôn ngữ (#1046 đợt 81).
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'
import { nhanLyDoChuyen } from './nhan-kiem-lo'

/** Tên thao tác (OWN_NAMES/TEN_HANH_DONG của trung_tam/tiep_nhan_hoan_tac.py + nhat_ky_xem.py) → khóa. */
const TEN: Record<string, KhoaChu> = {
  'Tạo hồ sơ': 'tn.ls_tao_ho_so', 'Thêm trang': 'tn.ls_them_trang', 'Xóa trang': 'tn.ls_xoa_trang',
  'Xoay trang': 'tn.ls_xoay_trang', 'Sửa trang': 'tn.ls_sua_trang', 'Đổi nhóm GCN / GT': 'tn.ls_doi_nhom',
  'Chỉnh 4 góc trang': 'tn.ls_nan_trang', 'Sửa mã': 'tn.ls_sua_ma', 'Đổi thôn': 'tn.ls_doi_thon',
  'Hoàn tất': 'tn.ls_hoan_tat', 'Mở lại': 'tn.ls_mo_lai', 'Chép GT': 'tn.ls_chep_gt',
  'Tự dò thẻ GT': 'tn.ls_tu_do_gt', 'Tự đọc mã bìa': 'tn.ls_goi_y_ma', 'Dọn ảnh': 'tn.ls_don_anh',
  'Hủy': 'tn.ls_huy', 'Chuyển vào OCR': 'tn.ls_chuyen', 'Thu hồi': 'tn.ls_thu_hoi',
  'Hoàn tác': 'tn.hoan_tac',
}

/** Mảnh chi tiết cố định (_detail/PAGE_ACTIONS/TEN_TRANG_THAI) → khóa. */
const MANH: Record<string, KhoaChu> = {
  '(thay trang cũ)': 'tn.ls_thay_trang_cu', '— từ file': 'tn.ls_tu_file',
  'đổi GCN ↔ GT': 'tn.ls_doi_loai', 'lên một chỗ': 'tn.ls_len_mot_cho',
  'xuống một chỗ': 'tn.ls_xuong_mot_cho', 'lấy lại ảnh gốc': 'tn.ls_lay_lai_anh_goc',
  '(trống)': 'tn.ls_trong',
  'Đang chụp': 'tn.ls_tt_dang_chup', 'Chờ chuyển': 'tn.ls_tt_cho_chuyen', 'Trùng mã': 'tn.ls_tt_trung',
  'Lỗi chuyển': 'tn.ls_tt_loi_chuyen', 'Đã chuyển': 'tn.ls_tt_da_chuyen', 'Đã hủy': 'tn.ls_tt_huy',
}

/** Lý do không hoàn tác (_reason/KHONG_DUOC) → khóa. */
const LY_DO: Record<string, KhoaChu> = {
  'Tạo hồ sơ không hoàn tác được — bấm Hủy hồ sơ nếu không cần.': 'tn.ls_ly_do_tao',
  'Lần Chuyển vào OCR không hoàn tác được.': 'tn.ls_ly_do_chuyen',
  'Thu hồi không hoàn tác được — bấm Chuyển vào OCR để chuyển lại.': 'tn.ls_ly_do_thu_hoi',
  'Hồ sơ đã chuyển vào OCR — không hoàn tác được (Thu hồi nếu cần sửa).': 'tn.ls_ly_do_da_chuyen',
  'Ảnh của hồ sơ đã được dọn — không hoàn tác được.': 'tn.ls_ly_do_don_anh',
  'Thao tác này làm trước khi có Hoàn tác — không hoàn tác được.': 'tn.ls_ly_do_cu',
  'Chưa có thao tác nào để hoàn tác.': 'tn.ls_ly_do_chua_co',
  'Chỉ người gửi hồ sơ này hoặc quản trị viên mới hoàn tác lần hủy được.': 'tn.ls_ly_do_chi_nguoi_gui',
}

/** Tên một thao tác; tên lạ hiện nguyên văn. */
export function nhanTenViecLs(v: string | null | undefined): string {
  if (!v) return ''
  const khoa = TEN[v]
  return khoa ? chu(khoa) : v
}

/** Tên lượt hoàn tác: máy chủ nối các tên thao tác bằng ', ' — dịch từng tên. */
export function nhanTenHoanTac(v: string | null | undefined): string {
  if (!v) return ''
  return v.split(', ').map(nhanTenViecLs).join(', ')
}

/** Chi tiết một thao tác: thôn/mã/trang/góc giữ nguyên, mảnh cố định + lý do chuyển qua khóa; câu lạ nguyên văn. */
export function nhanChiTietLs(v: string | null | undefined): string {
  if (!v) return ''
  const khoa = MANH[v]
  if (khoa) return chu(khoa)
  const m = v.match(/^(\d+) trang GT$/)
  if (m) return chu('tn.ls_trang_gt', { n: dinhDangSo(Number(m[1])) })
  // thêm trang: "GCN 1 (thay trang cũ) — từ file" — thay từng mảnh cố định ở cuối
  let ra = v
  for (const [goc, k] of Object.entries(MANH)) {
    if (goc.startsWith('(') || goc.startsWith('—')) ra = ra.replace(goc, chu(k))
  }
  if (ra !== v) return ra
  // sửa mã: "(trống) → AB…" / đổi thôn, xoay/sửa/nắn trang: "GCN 1 · mảnh"
  ra = v.replace('(trống)', chu('tn.ls_trong'))
  for (const [goc, k] of Object.entries(MANH)) {
    if (ra.endsWith(` · ${goc}`)) ra = `${ra.slice(0, -goc.length)}${chu(k)}`
  }
  if (ra !== v) return ra
  // chuyển: lý do không chuyển được (đợt 80) hoặc tên trạng thái đã qua MANH ở trên
  return nhanLyDoChuyen(v)
}

/** Lý do nút Hoàn tác mờ; mẫu "{tên} không hoàn tác được." dịch cả tên; câu lạ nguyên văn. */
export function nhanLyDoHoanTac(v: string | null | undefined): string {
  if (!v) return ''
  const khoa = LY_DO[v]
  if (khoa) return chu(khoa)
  const m = v.match(/^(.+) không hoàn tác được\.$/)
  if (m) return chu('tn.ls_ly_do_khong_duoc', { ten: nhanTenViecLs(m[1]!) })
  return v
}
