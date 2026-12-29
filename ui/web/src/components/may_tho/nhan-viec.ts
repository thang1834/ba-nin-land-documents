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
 *  theo ngôn ngữ (#1046 đợt 133): mẫu cố định qua khóa vmt.loi_*, tên máy/mã địa bàn/lý do gốc/dòng ✗ của
 *  script giữ nguyên; câu lạ hiện nguyên văn. */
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
}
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
  return v
}

/** Dòng thống kê kết quả Bước 1/Bước 2/tách thôn (`dong_thong_ke` — dòng sau ✅ của script
 *  1_process_land_data.py / 2_gcn_tracker.py + Rust parity buoc_2) theo ngôn ngữ (#1046 đợt 137):
 *  số/tên sheet giữ nguyên, dòng ==== và dòng lạ giữ nguyên văn. */
export function nhanDongThongKeBuoc1(v: string): string {
  let m = v.match(/^📊 TỔNG HỢP (\d+) dòng \(UBND riêng (\d+); cần rà soát (\d+)\)$/)
  if (m) return chu('b1.tk_tong_hop', { n: m[1]!, u: m[2]!, r: m[3]! })
  if (v === '   Lưu ý: không cộng sheet TỔNG HỢP với các sheet con khi đếm thửa.') return chu('b1.tk_luu_y_tong_hop')
  m = v.match(/^   Lưu ý: thửa ở tờ chung nằm trong file của mọi (thôn cũ|thôn) có tờ đó — không cộng các (thôn cũ|thôn) để ra tổng cả xã\.$/)
  if (m) return chu('b1.tk_luu_y_to_chung', { cap: chu(m[1] === 'thôn cũ' ? 'b1.tk_cap_thon_cu' : 'b1.tk_cap_thon') })
  m = v.match(/^   Giữ (\d+) dòng cũ, thêm (\d+) thửa mới, tổng (\d+); xung đột nguồn: (\d+)$/)
  if (m) return chu('b1.tk_giu_them', { cu: m[1]!, moi: m[2]!, tong: m[3]!, xd: m[4]! })
  m = v.match(/^   ⚠ Xem sheet "([^"]+)" và tự quyết định, script không ghi đè\.$/)
  if (m) return chu('b1.tk_xem_sheet_xung_dot', { sheet: m[1]! })
  return v
}
