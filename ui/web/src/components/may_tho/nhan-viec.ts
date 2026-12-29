// Câu tiến độ việc máy chủ / máy thợ báo (`thong_bao`) theo ngôn ngữ (#1046 đợt 78).
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'

/** Câu tiến độ việc máy chủ / máy thợ báo (`thong_bao`) theo ngôn ngữ (#1046 đợt 78 — trung_tam/tho.py, bo_chay.py, buoc_1.py,
 *  viec.py): câu quen qua khóa vmt.tb_*, tên script giữ nguyên, số định dạng theo ngôn ngữ; câu lạ (lỗi thử lại…) hiện nguyên văn. */
const TB_VIEC: Record<string, KhoaChu> = {
  'Máy chủ đang chạy Bước 1': 'vmt.tb_may_chu_buoc_1',
  'Máy đang làm việc này mất liên lạc quá lâu — việc đã về hàng đợi, sẽ làm lại từ đầu.': 'vmt.tb_ve_hang_mat_lien_lac',
  'Máy làm việc dừng giữa chừng (khởi động lại dịch vụ) — việc đã về hàng đợi, sẽ làm lại từ đầu.': 'vmt.tb_ve_hang_dung',
  'dựng báo cáo Excel': 'vmt.tb_dung_bao_cao',
  'Đang tải vùng tạm từ máy chủ': 'vmt.tb_tai_vung_tam',
  'Đang chạy Bước 4': 'vmt.tb_chay_buoc_4',
  'Đang đẩy kết quả lên máy chủ': 'vmt.tb_day_ket_qua',
  'Đang đọc mã': 'vmt.tb_doc_ma',
  'Đang đổi tên': 'vmt.tb_doi_ten',
  'Đang gửi kế hoạch lên máy chủ': 'vmt.tb_gui_ke_hoach',
  'Đang đẩy dữ liệu lên máy chủ': 'vmt.tb_day_du_lieu',
}
export function nhanThongBaoViec(v: string | null | undefined): string {
  if (!v) return ''
  const khoa = TB_VIEC[v]
  if (khoa) return chu(khoa)
  let m = v.match(/^lấy hồ sơ GCN\/GT từ kho: ([\d.]+)\/([\d.]+) tệp$/)
  if (m) return chu('vmt.tb_lay_ho_so_kho', { da: dinhDangSo(Number(m[1]!.replace(/\./g, ''))), tong: dinhDangSo(Number(m[2]!.replace(/\./g, ''))) })
  m = v.match(/^OCR hồ sơ (\d+)\/(\d+)$/)
  if (m) return chu('vmt.tb_ocr_ho_so', { da: m[1]!, tong: m[2]! })
  m = v.match(/^Đang kéo hồ sơ quét (\d+)\/(\d+)$/)
  if (m) return chu('vmt.tb_keo_ho_so_quet', { da: m[1]!, tong: m[2]! })
  m = v.match(/^Đọc mã (\d+)\/(\d+) file$/)
  if (m) return chu('vmt.tb_doc_ma_file', { da: m[1]!, tong: m[2]! })
  m = v.match(/^Đang chạy (.+)$/)
  if (m) return chu('vmt.tb_chay_script', { script: m[1]! })
  return v
}


/** Câu lỗi việc máy chủ/máy thợ dựng (`loi` của việc — viec.py, bo_chay.cau_loi, buoc_1/buoc_2/so_nen/bo_chay,
 *  tiep_nhan.py, tho.py + Rust parity viec_chung/viec_nen; cũng là `canh_bao` kết quả Bước 1 khi script báo lỗi)
 *  theo ngôn ngữ (#1046 đợt 133; đợt 139 thêm câu cố định của bo_chay/buoc_2/so_nen/tho — thiếu chỗ xuất kèm,
 *  phiên chưa tổng kết/bảng rà soát, không thấy file/sổ, việc không gắn phiên, thư mục đổi tên): mẫu cố định qua
 *  khóa vmt.loi_*, tên máy/mã địa bàn/mã phiên/tên bảng/đường dẫn/lý do gốc/dòng ✗ của script giữ nguyên;
 *  câu lạ hiện nguyên văn. */
const LOI_VIEC: Record<string, KhoaChu> = {
  'Bước 1 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_dung_buoc_1',
  'Bước 2 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_dung_buoc_2',
  'Bước 4 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_dung_buoc_4',
  'Bước 5 dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_dung_buoc_5',
  'Bước dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_dung_buoc',
  'Đổi tên dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_dung_doi_ten',
  'Ghi sổ theo dõi dừng giữa chừng mà không báo lý do — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_dung_ghi_so',
  'Máy chủ gặp lỗi khi chạy Bước 1 — báo quản trị viên.': 'vmt.loi_may_chu_buoc_1',
  'Máy chủ gặp lỗi khi chạy Bước 2 — báo quản trị viên.': 'vmt.loi_may_chu_buoc_2',
  'Máy chủ gặp lỗi khi xuất báo cáo — báo quản trị viên.': 'vmt.loi_may_chu_bao_cao',
  'Máy chủ gặp lỗi khi ghi sổ theo dõi — báo quản trị viên.': 'vmt.loi_may_chu_ghi_so',
  'Máy chủ gặp lỗi khi dò thẻ trên trang GT — báo quản trị viên.': 'vmt.loi_may_chu_gt',
  'Máy chủ gặp lỗi khi đọc mã từ bìa — báo quản trị viên.': 'vmt.loi_may_chu_bia',
  'Máy chủ gặp lỗi khi xóa ảnh đã dọn khỏi đĩa — báo quản trị viên.': 'vmt.loi_may_chu_xoa_anh',
  'Máy chủ gặp lỗi khi đưa Báo cáo ngày lên Google Sheet — báo quản trị viên.': 'vmt.loi_may_chu_sheet_bcn',
  'Máy thợ gặp lỗi khi làm việc này — báo quản trị viên xem nhật ký máy thợ.': 'vmt.loi_may_tho_lam_viec',
  'Lệnh đẩy dừng giữa chừng mà không báo lý do — xem nhật ký máy thợ.': 'vmt.loi_day_len_dung',
  'Phiên này chưa có bảng rà soát đó trên máy chủ.': 'vmt.loi_phien_chua_bang_do',
  'Bước 5 chạy xong nhưng không thấy file báo cáo — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_buoc5_khong_file',
  'Việc xuất báo cáo này không gắn với phiên OCR nào.': 'vmt.loi_bao_cao_khong_phien',
  'Máy chủ không còn danh sách phân loại — chạy Bước 1 chế độ Phân loại rồi chạy lại.': 'vmt.loi_pl_khong_con',
  'Máy chủ thiếu tệp danh sách phân loại — quản trị viên đưa file lên lại.': 'vmt.loi_pl_thieu_tep',
  'Bước 2 chạy xong nhưng không thấy sổ theo dõi — báo quản trị viên xem nhật ký của việc.': 'vmt.loi_buoc2_khong_so',
  'Việc ghi sổ theo dõi này không gắn với phiên OCR nào.': 'vmt.loi_ghi_so_khong_phien',
  'Thư mục nằm ngoài thư mục gốc đã khai.': 'vmt.loi_thu_muc_ngoai_goc',
}
/** Tên phiên máy chủ dựng trong câu lỗi ("Phiên này" / "Phiên <mã>") theo ngôn ngữ; mã phiên giữ nguyên. */
const tenPhien = (ten: string): string =>
  ten === 'Phiên này' ? chu('vmt.phien_nay') : chu('vmt.phien_ma', { ma: ten.slice('Phiên '.length) })
export function nhanLoiViec(v: string | null | undefined): string {
  if (!v) return ''
  const khoa = LOI_VIEC[v]
  if (khoa) return chu(khoa)
  let m = v.match(/^Máy làm việc này đã ngừng giữa chừng (\d+) lần nên không giao lại nữa — xem máy chạy việc, rồi tạo lại việc nếu vẫn cần\.$/)
  if (m) return chu('vmt.loi_ngung', { n: dinhDangSo(Number(m[1])) })
  m = v.match(/^Máy chủ không xóa được (\d+) tệp ảnh đã dọn khỏi đĩa — báo quản trị viên \(docs\/loi-thuong-gap\.md\)\.$/)
  if (m) return chu('vmt.loi_xoa_anh_con', { n: dinhDangSo(Number(m[1])) })
  m = v.match(/^Máy thợ này \((.+)\) không có dữ liệu của địa bàn (\S+) \(data\/\2\/\) — chạy lệnh đẩy ở máy quản trị có dữ liệu đó\.$/)
  if (m) return chu('vmt.loi_tho_khong_du_lieu', { may: m[1]!, ma: m[2]! })
  m = v.match(/^Máy thợ từ chối việc này \((.+)\) — cập nhật máy thợ cho khớp máy chủ; vẫn lỗi thì báo quản trị viên\.$/)
  if (m) return chu('vmt.loi_tho_tu_choi', { ly_do: m[1]! })
  m = v.match(/^Máy thợ không đẩy được kết quả lên máy chủ \((.+)\) — việc sẽ được làm lại\.$/)
  if (m) return chu('vmt.loi_tho_khong_day_kq', { ly_do: m[1]! })
  m = v.match(/^Đẩy dữ liệu không được: (.+)$/)
  if (m) return chu('vmt.loi_day_len', { cau: nhanLoiViec(m[1]!) })
  m = v.match(/^Máy chủ không đủ chỗ trống để xuất kèm hồ sơ GCN\/GT \(cần khoảng (\d+) MB\) — chọn "Không xuất" ở ô Xuất kèm hồ sơ GCN\/GT rồi xuất lại, và báo quản trị viên\.$/)
  if (m) return chu('vmt.loi_thieu_cho', { mb: dinhDangSo(Number(m[1])) })
  m = v.match(/^(Phiên .+?) chưa có tổng kết Bước 4 trên máy chủ — quản trị viên đưa hồ sơ của phiên lên lại \(lệnh nhap-ho-so\)\.$/)
  if (m) return chu('vmt.loi_phien_chua_tong_ket', { ten: tenPhien(m[1]!) })
  m = v.match(/^(Phiên .+?) chưa có bảng rà soát (\S+) trên máy chủ — bỏ thôn đó khỏi báo cáo gom\.$/)
  if (m) return chu('vmt.loi_phien_chua_bang', { ten: tenPhien(m[1]!), bang: m[2]! })
  m = v.match(/^Phiên (.+) không còn trên máy chủ — mở lại hộp báo cáo rồi xuất lại\.$/)
  if (m) return chu('vmt.loi_phien_khong_con', { ds: m[1]! })
  m = v.match(/^Không thấy thư mục "(.+)" trên máy thợ\.$/)
  if (m) return chu('vmt.loi_khong_thay_thu_muc', { duong: m[1]! })
  return v
}
