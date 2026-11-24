// Trạng thái một việc như thanh bên / thông báo hiển thị — dựng từ hàng việc của máy chủ trung tâm (api/viec-web.ts). Bộ hỏi việc đang
// chạy của giao diện cục bộ 8501 (/api/viec/trang-thai) đã gỡ cùng 8501 (24/11/2026).
/** Một dòng nhật ký việc (khối Log — chung/LogView.vue): máy chủ trung tâm / máy thợ gắn sẵn lớp màu, cờ nhiễu, mã hồ sơ. */
export interface DongLog {
  so: number
  chu: string
  lop: string
  /** dòng nhiễu (UserWarning, site-packages…) — LogView ẩn */
  an?: boolean
  /** dòng thuộc một hồ sơ Bước 4: mã + loại dòng — LogView gom khối theo hồ sơ */
  ma?: string
  nhom?: 'done' | 'err' | 'start' | 'page' | 'page_loi'
  err_tail?: string
  err_k?: number
  tong?: number
}

export interface TrangThaiViec {
  dang_chay: boolean
  nhan: string
  ma_viec: string
  da_chay: string
  ket_qua: 'xong' | 'loi' | 'dung' | null
  so_viec_xong: number
  bat_dau_luc: string
  ket_thuc_luc: string
  loai: string
  du_lieu: Record<string, unknown>
  tong_dong: number
  dau_vet: string
  tien_do?: { i: number | null; n: number | null; thong_diep: string; eta_giay: number | null; pha: string }
  dong_loi?: string[]
  /** (luồng, bước, đơn vị OCR) đọc từ lệnh của việc — null khi không phải một bước (Bản đồ, Báo cáo ngày…) */
  buoc?: { luong: 'excel' | 'ocr' | null; so: number; don_vi: string | null } | null
  /** mã trang của việc (viec-web.ts TRANG_CUA_LOAI) — '' khi không xác định được; xem api/bao-viec.ts (12/11/2026) */
  trang?: string
  /** đường dẫn cụ thể trong trang của việc khi khác đường dẫn của trang (Đọc bản đồ → /quan_tri/bo_ban_do) */
  duong_dan?: string
}
