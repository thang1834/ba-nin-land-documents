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
  m = v.match(/^(Phiên .+?) chưa có bảng rà soát (\S+) trên máy chủ — bỏ (thôn \/ TDP|TDP|thôn) đó khỏi báo cáo gom\.$/)
  if (m) return chu('vmt.loi_phien_chua_bang', { ten: tenPhien(m[1]!), bang: m[2]!, thon: chu(KHOA_CAP_KHAI[m[3]!]!) })
  m = v.match(/^Phiên (.+) không còn trên máy chủ — mở lại hộp báo cáo rồi xuất lại\.$/)
  if (m) return chu('vmt.loi_phien_khong_con', { ds: m[1]! })
  m = v.match(/^Không thấy thư mục "(.+)" trên máy thợ\.$/)
  if (m) return chu('vmt.loi_khong_thay_thu_muc', { duong: m[1]! })
  return v
}

const KHOA_CAP_KHAI: Record<string, KhoaChu> = { 'thôn': 'qtth.chu_thon', 'TDP': 'qtth.chu_tdp', 'thôn / TDP': 'qtth.chu_thon_tdp' }
/** Mệnh đề khai địa bàn lồng trong dòng ✗ (scripts/config.cau_khai_dia_ban) theo ngôn ngữ; lạ giữ nguyên. */
function nhanKhaiDiaBan(v: string, muc: 'to' | 'thon_cu'): string {
  const viec = muc === 'to' ? 'gán tờ bản đồ cho từng ' : 'khai thôn cũ cho từng '
  const khoa = muc === 'to' ? 'chung.khai_to' : 'chung.khai_thon_cu'
  for (const [cap, khoaCap] of Object.entries(KHOA_CAP_KHAI)) {
    if (v === `${viec}${cap} ở trang Quản trị`) return chu('chung.khai_o_quan_tri', { viec: chu(khoa, { thon: chu(khoaCap) }) })
    if (v === `nhờ quản trị viên ${viec}${cap} rồi gửi lại bản cài`) return chu('b1.loi_khai_nho', { viec: chu(khoa, { thon: chu(khoaCap) }) })
  }
  return v
}

/** Dòng lỗi ✗ Bước 1/Bước 2 trong khung kết quả (`dong_loi` — scripts/1_process_land_data.py,
 *  2_gcn_tracker.py, trung_tam/buoc_1.py/buoc_2.py + Rust parity) theo ngôn ngữ (#1046 đợt 139):
 *  tên file/sheet/cột/mã giữ nguyên; dòng ✗ {exception} và dòng lạ giữ nguyên văn. */
export function nhanDongLoiBuoc1(v: string): string {
  let m = v.match(/^✗ (.+) \(sheet (.+)\) thiếu cột bắt buộc: (.+)\. Dừng, không xử lý tiếp\.$/)
  if (m) return chu('b1.loi_thieu_cot_file', { file: m[1]!, sheet: m[2]!, cot: m[3]! })
  m = v.match(/^✗ Phiên chưa có kết quả Bước 1 \((.+)\) — chạy Bước 1 trước, hoặc chọn phiên đã có$/)
  if (m) return chu('b1.loi_phien_chua_buoc_1', { file: m[1]! })
  m = v.match(/^✗ Chưa thôn nào khai tờ bản đồ — (.+)$/)
  if (m) return chu('b1.loi_chua_khai_to', { khai: nhanKhaiDiaBan(m[1]!, 'to') })
  m = v.match(/^✗ Chưa thôn nào khai thôn cũ — (.+)$/)
  if (m) return chu('b1.loi_chua_khai_thon_cu', { khai: nhanKhaiDiaBan(m[1]!, 'thon_cu') })
  m = v.match(/^✗ Không suy được tên tổ dân phố từ tên file "(.+)"; thêm --tdp "<tên TDP>"$/)
  if (m) return chu('b1.loi_khong_suy_tdp', { file: m[1]! })
  m = v.match(/^✗ Bước 1 đã xong nhưng Bước 2 \(sổ theo dõi\) lỗi \(mã (.+)\) — xem log phía trên; chạy lại Bước 1 để cập nhật sổ$/)
  if (m) return chu('b1.loi_buoc_2_sau_buoc_1', { ma: m[1]! })
  if (v === '✗ Nguồn không có sheet dữ liệu nào trong bốn sheet đất ở / NN') return chu('b1.loi_nguon_khong_sheet')
  m = v.match(/^✗ Nguồn thiếu cột (.+)$/)
  if (m) return chu('b1.loi_nguon_thieu_cot', { cot: m[1]! })
  m = v.match(/^✗ Sổ (.+) không có sheet "([^"]+)" — đặt lại tên sheet trong Excel, hoặc lấy bản trong theo_doi\/sao_luu\/$/)
  if (m) return chu('b1.loi_so_khong_sheet', { file: m[1]!, sheet: m[2]! })
  m = v.match(/^✗ (.+) không có cột "Mã tờ-thửa"; không thể ghép dữ liệu nhập tay$/)
  if (m) return chu('b1.loi_khong_cot_ma_to_thua', { file: m[1]! })
  m = v.match(/^✗ Không thấy nguồn (.+)$/)
  if (m) return chu('b1.loi_khong_thay_nguon', { file: m[1]! })
  if (v === '✗ Sổ theo dõi liên tục bị ghi ở nơi khác (trang Sổ theo dõi, Excel) trong lúc Bước 2 chạy — chưa ghi gì; lưu xong / đóng Excel rồi chạy lại Bước 2') return chu('b1.loi_so_dang_ghi_noi_khac')
  m = v.match(/^✗ Bước (\d+) chạy quá (\d+) phút — đã dừng\.$/)
  if (m) return chu('b1.loi_chay_qua', { buoc: m[1]!, phut: m[2]! })
  return v
}

/** Dòng thống kê kết quả Bước 1/Bước 2/tách thôn (`dong_thong_ke` — dòng sau ✅ của script
 *  1_process_land_data.py / 2_gcn_tracker.py + Rust parity buoc_2) theo ngôn ngữ (#1046 đợt 137):
 *  số/tên sheet giữ nguyên, dòng ==== và dòng lạ giữ nguyên văn. */
export function nhanDongThongKeBuoc1(v: string): string {
  let m = v.match(/^📊 TỔNG HỢP (\d+) dòng \(UBND riêng (\d+); cần rà soát (\d+)\)$/)
  if (m) return chu('b1.tk_tong_hop', { n: m[1]!, u: m[2]!, r: m[3]! })
  if (v === '   Lưu ý: không cộng sheet TỔNG HỢP với các sheet con khi đếm thửa.') return chu('b1.tk_luu_y_tong_hop')
  m = v.match(/^ {3}Lưu ý: thửa ở tờ chung nằm trong file của mọi (thôn cũ|thôn) có tờ đó — không cộng các (thôn cũ|thôn) để ra tổng (cả xã|cả phường|cả đặc khu)\.$/)
  if (m) return chu('b1.tk_luu_y_to_chung', { cap: chu(m[1] === 'thôn cũ' ? 'b1.tk_cap_thon_cu' : 'b1.tk_cap_thon'), ca: chu(m[3] === 'cả phường' ? 'cap.ca_phuong' : m[3] === 'cả đặc khu' ? 'cap.ca_dac_khu' : 'cap.ca_xa') })
  m = v.match(/^ {3}Giữ (\d+) dòng cũ, thêm (\d+) thửa mới, tổng (\d+); xung đột nguồn: (\d+)$/)
  if (m) return chu('b1.tk_giu_them', { cu: m[1]!, moi: m[2]!, tong: m[3]!, xd: m[4]! })
  m = v.match(/^ {3}⚠ Xem sheet "([^"]+)" và tự quyết định, script không ghi đè\.$/)
  if (m) return chu('b1.tk_xem_sheet_xung_dot', { sheet: m[1]! })
  return v
}
