// Câu vấn đề tự phát hiện của dòng Rà soát OCR (`_issues` — chip "N vấn đề", ChipVanDe.vue) theo ngôn ngữ
// (#1046 đợt 129–130): câu cố định lõi OCR ghi (scripts/ocr/don_dkdd.py + scripts/ocr/validate.py) qua khóa
// cvd.vd_*, mẫu có tham số giữ tên/số/file/trang/tờ/thửa nguyên văn. Tiếng Việt nguyên từng chữ, câu lạ
// (mẫu chưa khớp — quan hệ, lý do lồng…) hiện nguyên văn; giá trị gốc không đổi, chỉ chữ hiện.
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
  'Thẻ CCCD không đọc được tên: H theo đơn': 'cvd.vd_the_khong_doc_ten',
  'Không đọc được số CCCD trên thẻ lẫn trên đơn: điền I': 'cvd.vd_khong_doc_so_cccd',
  'Thẻ CCCD không đọc được ngày sinh: điền J': 'cvd.vd_the_khong_doc_ngay_sinh',
  'Thẻ CCCD không đọc được giới tính: điền K': 'cvd.vd_the_khong_doc_gioi_tinh',
  'Thẻ CCCD không đọc được nơi thường trú: L theo địa chỉ trên đơn': 'cvd.vd_the_khong_doc_thuong_tru',
  'Không đọc được địa chỉ thường trú: điền L': 'cvd.vd_khong_doc_thuong_tru',
  'Trang Những thay đổi ghi chuyển quyền MỘT PHẦN thửa (giảm diện tích / phần còn lại): H–N giữ chủ ở trang cấp — xác minh chủ sử dụng và diện tích còn lại': 'cvd.vd_chuyen_quyen_mot_phan',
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
  m = v.match(/^Hồ sơ có thêm thẻ CCCD không phải người kê khai \(không lập dòng\): (.+)$/)
  if (m) return chu('cvd.vd_them_the_khac', { ds: m[1]! })
  m = v.match(/^Số định danh "(.+)" không phải CCCD 12 số: xem ảnh$/)
  if (m) return chu('cvd.vd_so_khong_phai_cccd', { so: m[1]! })
  m = v.match(/^Cột (\w+): đơn ghi "(.+)" \(không phải số tờ\/thửa\): để trống$/)
  if (m) return chu('cvd.vd_cot_don_ghi_khong_so', { cot: m[1]!, goc: m[2]! })
  m = v.match(/^Cột (\w+) = (.+) không có trong danh sách chọn của mẫu \((.+)\): xem lại$/)
  if (m) return chu('cvd.vd_cot_khong_trong_danh_sach', { cot: m[1]!, ma: m[2]!, ds: m[3]! })
  m = v.match(/^Tờ (.+) thửa (.+) lệch sổ theo dõi: (.+)$/)
  if (m) return chu('cvd.vd_to_thua_lech_so', { to: m[1]!, thua: m[2]!, ds: m[3]! })
  m = v.match(/^Cột (\w+) = (.+) quy đổi từ ký hiệu cũ "(.+)" trên GCN — xem lại mã loại đất$/)
  if (m) return chu('cvd.vd_cot_quy_doi_ky_hieu_cu', { cot: m[1]!, ma: m[2]!, goc: m[3]! })
  m = v.match(/^Mục đích sử dụng ghi "(.+)": chưa có mã tương ứng, điền (\w+) theo quy định hiện hành$/)
  if (m) return chu('cvd.vd_muc_dich_chua_ma', { goc: m[1]!, cot: m[2]! })
  m = v.match(/^Thửa ghi (.+) loại đất; báo cáo chỉ có 3 cột loại đất, phần còn lại: (.+)$/)
  if (m) return chu('cvd.vd_thua_nhieu_loai_dat', { so: m[1]!, ds: m[2]! })
  m = v.match(/^Đính chính tên ở trang Những thay đổi: "(.+)" → "(.+)" \(cột H lấy tên đã đính chính\)$/)
  if (m) return chu('cvd.vd_dinh_chinh_ten', { cu: m[1]!, moi: m[2]! })
  m = v.match(/^Biến động đính chính tên thành "(.+?)"( \(tên cũ "(.+)"\))?: không xác định được chủ nào trên GCN — xem ảnh, sửa H$/)
  if (m) return chu('cvd.vd_bien_dong_dinh_chinh_ten', { moi: m[1]!, them: m[3] ? chu('cvd.vd_bien_dong_ten_cu', { cu: m[3] }) : '' })
  m = v.match(/^Địa chỉ thửa suy ra từ dòng thôn in rời trên GCN mẫu 2003 \("(.+)"\): xem lại ảnh$/)
  if (m) return chu('cvd.vd_dia_chi_thua_suy_ra', { dia_chi: m[1]! })
  m = v.match(/^Mục đích sử dụng: (.+)$/)
  if (m) return chu('cvd.vd_muc_dich_su_dung', { ds: m[1]! })
  m = v.match(/^Có (.+) dòng biến động\/đính chính: (.+)$/)
  if (m) return chu('cvd.vd_dong_bien_dong', { so: m[1]!, ds: m[2]! })
  m = v.match(/^GCN có (.+) bộ thửa\/tờ\/diện tích đọc được \(nhiều thửa hoặc thửa lịch sử\): kiểm tra$/)
  if (m) return chu('cvd.vd_gcn_nhieu_bo_thua', { so: m[1]! })
  m = v.match(/^"(.+)": số giấy tờ ở phần biến động \((.+)\) khác trang cấp \((.+)\); dùng trang cấp, xem ảnh$/)
  if (m) return chu('cvd.vd_so_giay_to_khac_trang_cap', { ten: m[1]!, so_bd: m[2]!, so_cap: m[3]! })
  m = v.match(/^GCN có chuyển quyền \((.+?)\): H–N ghi người nhận ở lần thay đổi cuối(; chủ cũ không lập dòng: (.+))?$/)
  if (m) return chu('cvd.vd_gcn_chuyen_quyen', { ly_do: m[1]!, them: m[3] ? chu('cvd.vd_chu_cu_khong_lap_dong', { ds: m[3] }) : '' })
  m = v.match(/^Thẻ GT của chủ cũ \(đã chuyển quyền, không lập dòng\): (.+)$/)
  if (m) return chu('cvd.vd_the_gt_chu_cu', { ds: m[1]! })
  m = v.match(/^GT là giấy tờ của người khác, GCN không có chuyển quyền: O\/P\/Q ghi người trên thẻ GT \(người sử dụng hiện tại\): (.+)$/)
  if (m) return chu('cvd.vd_gt_nguoi_khac', { ds: m[1]! })
  m = v.match(/^Thẻ GT không khớp người nào trên GCN \(không lập dòng\): (.+)$/)
  if (m) return chu('cvd.vd_the_gt_khong_khop', { ds: m[1]! })
  m = v.match(/^Thẻ GT không đọc được số định danh \(không lập dòng\)(?:: (.+) trang (.+))?$/)
  if (m) return chu('cvd.vd_the_gt_khong_doc_so', { them: m[1] ? chu('cvd.vd_the_khong_doc_so_them', { tep: m[1], trang: m[2]! }) : '' })
  m = v.match(/^Cột Q giữ địa chỉ thường trú như thẻ GT, chưa đổi được sang 2 cấp: (.+)$/)
  if (m) return chu('cvd.vd_cot_q_giu_thuong_tru', { ly_do: m[1]! })
  m = v.match(/^Thẻ GT ghi số (.+) \(không phải CCCD 12 số\): I lấy số trên GCN$/)
  if (m) return chu('cvd.vd_the_gt_so_khong_cccd', { so: m[1]! })
  m = v.match(/^Danh xưng trên GCN "(.*)" không rõ giới tính: điền K$/)
  if (m) return chu('cvd.vd_danh_xung_khong_ro', { tien_to: m[1]! })
  m = v.match(/^Cột K theo thẻ GT vì danh xưng trên GCN "(.*)" không rõ giới tính$/)
  if (m) return chu('cvd.vd_cot_k_theo_gt', { tien_to: m[1]! })
  m = v.match(/^Không xác định được vai trò \((.+), giới tính trống\): điền N$/)
  if (m) return chu('cvd.vd_khong_ro_vai_tro', { vai: m[1]! })
  m = v.match(/^Không đọc được tên chủ trên GCN: H\/I\/J… để trống; thẻ GT ghi (.+)$/)
  if (m) return chu('cvd.vd_khong_doc_ten_chu', { the: m[1]! })
  m = v.match(/^Cột (\w+): đọc "(.+)" nhưng không chuẩn hóa được, để trống$/)
  if (m) return chu('cvd.vd_cot_khong_chuan_hoa', { cot: m[1]!, goc: m[2]! })
  m = v.match(/^Cột (\w+): GCN ghi "(.+)" \(không phải số tờ\/thửa\): để trống$/)
  if (m) return chu('cvd.vd_cot_gcn_khong_so', { cot: m[1]!, goc: m[2]! })
  return v
}

/** Gợi ý ô ngày cấp D (`_goi_y_D` — ui/core/ra_soat.o_ngay_D + Rust parity) theo ngôn ngữ
 *  (#1046 đợt 143): giá trị cũ giữ nguyên, câu lạ giữ nguyên văn. */
export function nhanGoiYD(v: string | null | undefined): string {
  if (!v) return ''
  const m = v.match(/^Giá trị cũ không đọc được thành ngày: "([\s\S]*)" — chọn ngày đúng$/)
  return m ? chu('rsfd.goi_y_d', { cu: m[1]! }) : v
}
