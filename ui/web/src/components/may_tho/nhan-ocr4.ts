// Nhãn ô số + gợi ý + câu tình trạng Bước 4 OCR hiện theo ngôn ngữ (#1046 đợt 77): chuỗi lõi
// commands.tom_tat_don_vi / tom_tat_ddk / cau_don_vi máy chủ trả lên. Tiếng Việt nguyên văn,
// số/tên phiên/tên danh sách giữ nguyên cách ghi máy chủ, câu lạ hiện nguyên văn; giá trị gốc
// không đổi (trang vẫn tra ô số theo nhãn gốc 'Đã OCR'/'Chờ OCR'), chỉ chữ hiện.
import { chu, type KhoaChu } from '../../ngon-ngu'
import { chuThon } from '../chung/cap-don-vi'

const KHOA_O_SO: Record<string, KhoaChu> = {
  'Hồ sơ': 'ocr4.o_ho_so', 'Đã OCR': 'ocr4.o_da_ocr', 'Chưa OCR xong': 'ocr4.o_chua_xong',
  'Đã làm (Biểu 1)': 'ocr4.o_da_lam', 'Có PDF mới': 'ocr4.o_pdf_moi', 'Chờ OCR': 'ocr4.o_cho_ocr',
}
/** Nhãn ô số tình trạng Bước 4 (o_so[].nhan); nhãn lạ giữ nguyên văn. */
export const nhanOSoOcr4 = (v: string): string => (KHOA_O_SO[v] ? chu(KHOA_O_SO[v]) : v)

/** Gợi ý ô số (o_so[].goi_y): chưa OCR xong / đã làm (Biểu 1) / có PDF mới. */
export function nhanGoiYOcr4(v: string): string {
  if (!v) return v
  if (v === 'Còn trang chưa OCR được — OCR mới OCR lại cả hồ sơ') return chu('ocr4.goi_y_chua_xong')
  if (v === 'Hồ sơ đã OCR mà thư mục nguồn có PDF bản đã OCR không có (ví dụ GT bổ sung sau) — OCR mới bỏ qua; '
    + 'muốn đọc lại: Tùy chọn → OCR lại hồ sơ chọn') return chu('ocr4.goi_y_pdf_moi')
  const m = v.match(/^Hồ sơ có mã trong (.+) — không OCR \(Tùy chọn → Kể cả hồ sơ đã làm để OCR\)$/)
  if (m) return chu('ocr4.goi_y_da_lam', { ten: m[1]! })
  return v
}

/** Câu tình trạng dưới các ô số (cau của tom_tat_don_vi / tom_tat_ddk, gồm cả hai mảnh phụ
 * "bỏ … đã làm" / "hồ sơ chọn OCR lại" ở cuối câu). Câu lạ hiện nguyên văn. */
export function nhanCauOcr4(v: string | undefined, capXa?: string | null): string {
  if (!v) return ''
  if (v === 'Đơn vị chưa có hồ sơ — bấm Đưa thư mục hồ sơ lên.') return chu('ocr4.chua_ho_so')
  let m = v.match(/^Thôn có (\d+) hồ sơ đơn, (\d+) đã OCR — lần này OCR (\d+) hồ sơ( \(ép chạy lại\))?\.$/)
  if (m) return chu('ocr4.cau_ddk', { thon: chuThon(capXa), tong: m[1]!, da: m[2]!, cho: m[3]!, ep: m[4] ? chu('ocr4.cau_ddk_ep') : '' })
  // mảnh "bỏ … đã làm" đứng giữa câu ép / không cần OCR, cuối hai câu còn lại (sau mảnh chọn OCR lại)
  m = v.match(/^Đơn vị có (\d+) hồ sơ — Ép chạy lại: OCR lại (tất cả )?(\d+) hồ sơ \(cả (\d+) đã OCR\)( \(bỏ (\d+) hồ sơ đã làm — Biểu 1\))?; kết quả cũ của phiên (.+) dời vào dot\/(.+)\/_cu_<giờ>\/ \(không xóa\)$/)
  if (m && m[7] === m[8])
    return chu(m[2] ? 'ocr4.cau_ep_tat_ca' : 'ocr4.cau_ep',
      { tong: m[1]!, n: m[3]!, da: m[4]!, phien: m[7]!, bo: m[6] ? chu('ocr4.cau_bo_da_lam', { n: m[6] }) : '' })
  m = v.match(/^Đơn vị có (\d+) hồ sơ, (\d+) đã OCR — không có hồ sơ nào cần OCR( \(bỏ (\d+) hồ sơ đã làm — Biểu 1\))?; ▶ Chạy chỉ bù bảng rà soát \/ tổng kết còn thiếu, không OCR, không tốn hạn mức$/)
  if (m) return chu('ocr4.cau_khong_can', { tong: m[1]!, da: m[2]!, bo: m[4] ? chu('ocr4.cau_bo_da_lam', { n: m[4] }) : '' })
  let con = v, chon = '', bo = ''
  m = con.match(/^(.*) \(bỏ (\d+) hồ sơ đã làm — Biểu 1\)$/)
  if (m) { con = m[1]!; bo = chu('ocr4.cau_bo_da_lam', { n: m[2]! }) }
  m = con.match(/^(.*) \+ (\d+) hồ sơ chọn OCR lại$/)
  if (m) { con = m[1]!; chon = chu('ocr4.cau_chon_lai', { n: m[2]! }) }
  m = con.match(/^Đơn vị có (\d+) hồ sơ, (\d+) đã OCR \((\d+) chưa OCR xong\) — lần này OCR (\d+) hồ sơ chưa OCR \+ (\d+) hồ sơ OCR lại$/)
  if (m) return chu('ocr4.cau_chua_xong', { tong: m[1]!, da: m[2]!, chua_xong: m[3]!, cho: m[4]!, lai: m[5]!, chon, bo })
  m = con.match(/^Đơn vị có (\d+) hồ sơ, (\d+) đã OCR — lần này OCR (\d+) hồ sơ chưa OCR$/)
  if (m) return chu('ocr4.cau_thuong', { tong: m[1]!, da: m[2]!, cho: m[3]!, chon, bo })
  m = con.match(/^Đơn vị có (\d+) hồ sơ, (\d+) đã OCR — lần này OCR (\d+) hồ sơ\.$/)
  if (m && !bo) return chu('ocr4.cau_thuong_ngan', { tong: m[1]!, da: m[2]!, cho: m[3]! })
  return v
}
