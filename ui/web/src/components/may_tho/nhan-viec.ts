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

