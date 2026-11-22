// Kiểu dữ liệu máy chủ trả cho hai trang Chạy bước (ui/api/routers/luong_excel.py, luong_ocr.py, ui/api/chay_buoc.py).
import type { BuocThanh } from '../chung/thanh-buoc'

export interface BuocNC extends BuocThanh { nhan: string; trang_thai: string | null }
export interface NguCanhTrang {
  che_do: 'local' | 'drive'
  dia_ban: string
  loi_kho: string
  buoc?: BuocNC[]
  // Excel
  /** Danh sách phân loại để làm việc (phiên + TDP máy chủ tự chọn, 22/11/2026): một mục, hoặc mỗi tổ dân phố một mục; rỗng = lỗi đọc kho. */
  danh_sach?: { phien: string; tdp: string; co: boolean; buoc: BuocNC[] }[]
  /** tdp: mục của danh_sach trùng tên file ('' = không có). */
  tep_excel?: { ten: string; ten_hien: string; tdp: string }[]
  thu_muc_excel?: string
  phien_buoc1?: string[]
  /** Danh sách đã làm đang lưu của địa bàn (dia_ban.json "da_lam") — ô Tổng hợp thửa đã xử lý mở ra là file này (13/11/2026). */
  da_lam?: { file: string; sheet: string } | null
  // OCR
  so_nhan_cpu?: number
  tesseract_bat?: boolean
  don_vi?: { ten: string; loi: string; phien?: string; phien_ddk?: string; ca_xa?: boolean; thon?: string[]; trung_phien?: string[] }
  phien_tao_lai?: string[]
  phien5?: string[]
  /** thông tin kèm từng phiên của phien5 (thôn / TDP, bước đã có) — nhãn mục ô chọn phiên Bước 5 */
  phien5_tt?: { ma: string; don_vi: string; da_co: number[] }[]
  thon5?: { xong: string[]; chua: string[]; ddk?: string[] }
  /** trạng thái các bước theo từng phiên (14/11/2026) — thanh bước theo phiên đang xem ở Bước 4 / Bước 5 */
  buoc_phien?: Record<string, BuocNC[]>
  chua_chia_thon?: number
}
export interface KiemLenh { loi: string; canh_bao: string[]; ghi_de_buoc1: boolean; kiem_ocr: boolean; loi_kho: string }


export interface OSo { nhan: string; gia_tri: number; goi_y?: string }

export interface KetQuaTaiLenHoSo {
  don_vi: string
  ghep: { ten: string; ghi_chu: string }[]
  so_file: number
  ho_so: string[]
  da_ocr_tu_truoc: string[]
  bo: { ten: string; ly_do: string }[]
  loi_kho?: string
}
