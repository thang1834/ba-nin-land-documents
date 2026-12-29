// Câu vấn đề tự phát hiện của dòng Rà soát OCR (`_issues` — chip "N vấn đề", ChipVanDe.vue) theo ngôn ngữ
// (#1046 đợt 129): câu cố định lõi OCR ghi (scripts/ocr/don_dkdd.py + scripts/ocr/validate.py) qua khóa
// cvd.vd_*, mẫu có tham số giữ tên/số/file/trang/tờ/thửa nguyên văn. Tiếng Việt nguyên từng chữ, câu lạ
// (mẫu chưa khớp — biến động, chuyển quyền…) hiện nguyên văn; giá trị gốc không đổi, chỉ chữ hiện.
import { chu, type KhoaChu } from '../../ngon-ngu'

const KHOA_CO_DINH: Record<string, KhoaChu> = {
  'Không có thẻ CCCD đọc được trong hồ sơ: H/I/J/K/L theo đơn, xem ảnh': 'cvd.vd_khong_the_cccd',
  'Thẻ CCCD không khớp tên / số trên đơn, hồ sơ chỉ có một thẻ nên vẫn ghép: xem ảnh': 'cvd.vd_the_khong_khop_van_ghep',
  'Không có trang đơn ĐKĐĐ: C/T/U/X/Z/AA trống': 'cvd.vd_khong_trang_don',
  'Không đọc được diện tích trên đơn: điền AA': 'cvd.vd_khong_doc_dien_tich',
  'Không đọc được mục đích sử dụng trên đơn: điền Z': 'cvd.vd_khong_doc_muc_dich',
  'Không đọc được địa chỉ thửa trên đơn: điền X': 'cvd.vd_khong_doc_dia_chi_thua',
  'Chưa có mã CHUACOGIAY (thiếu mã xã hoặc tờ/thửa): điền T/U, C tự tính khi Lưu': 'cvd.vd_chua_ma_chuacogiay',
  'Không có file GCN hợp lệ trong hồ sơ': 'cvd.vd_khong_file_gcn',
  'Không có GT hợp lệ hoặc không đọc được thẻ nào': 'cvd.vd_khong_gt_hop_le',
  'Phần Những thay đổi có tên người nhưng không nhận ra chuyển quyền: xác minh chủ sử dụng hiện tại (H)': 'cvd.vd_thay_doi_khong_nhan_chuyen_quyen',
  'Cột H đọc mờ (độ tin cậy thấp), đối chiếu ảnh': 'cvd.vd_cot_h_mo',
  'Không có CCCD trên thẻ GT cùng tên và GCN không ghi / không đọc được số giấy tờ: để trống I': 'cvd.vd_khong_cccd_de_trong_i',
  'Không có ngày sinh trên thẻ GT cùng tên và GCN không ghi / không đọc được năm sinh: để trống J': 'cvd.vd_khong_ngay_sinh_de_trong_j',
  'GCN không ghi / không đọc được địa chỉ thường trú: L lấy theo thẻ GT, xem lại': 'cvd.vd_khong_dia_chi_thuong_tru_theo_gt',
  'GCN không ghi / không đọc được địa chỉ thường trú: để trống L': 'cvd.vd_khong_dia_chi_thuong_tru_de_trong_l',
  'Số phát hành đọc mờ': 'cvd.vd_so_phat_hanh_mo',
  'Chưa có ngày cấp (D) để xác định sổ đỏ / sổ hồng: AB/AG/AL để trống, điền theo màu GCN': 'cvd.vd_chua_ngay_cap',
  'Cột Z = ODT: ký hiệu cũ "T" (đất ở) ở TDP Dục Quang ra ODT theo phân loại địa bàn (TDP khác ONT)': 'cvd.vd_cot_z_odt_duc_quang',
  'Đồng chủ thiếu giấy tờ của một người: loại cả hồ sơ sang Chưa đạt chuẩn (không giữ dòng người đủ giấy tờ)': 'cvd.vd_dong_chu_thieu_giay_to',
  'THIEU_GIAY_TO_DONG_CHU: đồng chủ thiếu GT — cả hồ sơ chưa đạt chuẩn': 'cvd.vd_thieu_giay_to_dong_chu',
  'THUA_KE_CAN_XAC_MINH: chủ đã mất, cần xác minh thừa kế': 'cvd.vd_thua_ke_can_xac_minh',
  'CẦN SOÁT: chủ trên GCN đã mất, chưa thấy đăng ký thừa kế — I ghi Chết, O/P/Q người nhận, R Thừa kế; xác minh quyền thừa kế trước khi đạt chuẩn': 'cvd.vd_chu_mat_can_soat',
}

/** Một câu `_issues` → chữ hiện theo ngôn ngữ đang chọn; câu lạ giữ nguyên văn. */
export function nhanVanDeRs(v: string): string {
  if (KHOA_CO_DINH[v]) return chu(KHOA_CO_DINH[v])
  let m = v.match(/^Thẻ CCCD không đọc được số định danh(?:: (.+) trang (.+))?$/)
  if (m) return chu('cvd.vd_the_khong_doc_so', { them: m[1] ? chu('cvd.vd_the_khong_doc_so_them', { tep: m[1], trang: m[2]! }) : '' })
  m = v.match(/^Tên trên đơn "(.+)" khác thẻ CCCD "(.+)"( \(gần giống — OCR có thể sai một chữ\))?: H theo thẻ, xem ảnh$/)
  if (m) return chu('cvd.vd_ten_don_khac_the', { ten_don: m[1]!, ten_the: m[2]!, gan: m[3] ? chu('cvd.vd_ten_gan_giong') : '' })
  m = v.match(/^Số CCCD trên đơn (.+) khác thẻ (.+): I theo thẻ, xem ảnh$/)
  if (m) return chu('cvd.vd_so_don_khac_the', { so_don: m[1]!, so_the: m[2]! })
  m = v.match(/^Đơn bỏ trống tờ bản đồ của thửa (.+): tra bản đồ theo số thửa và địa chỉ thửa, điền T \(C tự tính khi Lưu\)$/)
  if (m) return chu('cvd.vd_don_bo_trong_to', { thua: m[1]! })
  m = v.match(/^Tờ (.+) thửa (.+) không có trong sổ theo dõi: kiểm tra tờ\/thửa trên đơn$/)
  if (m) return chu('cvd.vd_to_thua_khong_trong_so', { to: m[1]!, thua: m[2]! })
  m = v.match(/^I theo CCCD trên thẻ GT \((.+)\); GCN ghi (.+)$/)
  if (m) return chu('cvd.vd_i_theo_cccd_gt', { so_gt: m[1]!, so_gcn: m[2]! })
  m = v.match(/^GCN chỉ ghi năm sinh: J ghi năm (.+)$/)
  if (m) return chu('cvd.vd_gcn_chi_nam_sinh', { nam: m[1]! })
  return v
}
