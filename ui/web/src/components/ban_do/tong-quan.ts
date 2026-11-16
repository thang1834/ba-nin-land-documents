// Kiểu của GET /api/ban-do/tong-quan — dùng chung cho trang Bản đồ (xem, quy chủ) và mục Bộ bản đồ của trang Quản trị (bộ, .dgn, đọc).
// Chỉ có kiểu: file này không được mang mã gọi /api/quan-tri-ban-do/… (bản đóng gói không có trang Quản trị — dong_goi.DAU_QUAN_TRI_WEB).

export interface BoTq { ma: string; ten: string; mau: string; so_to: number; xa_cu?: string }

/** Cách xem tờ 2 cấp: một tờ sau sáp nhập + các bộ xã cũ có bản vẽ tờ đó (nguồn đầu là lớp chính). */
export interface ToHaiCap { to: string; nhan: string; doi_thua: boolean; nguon: { bo: string; ten: string; to_cu: string; xa_cu: string }[] }

export interface TongQuan {
  dia_ban: string; che_do: 'may' | 'kho' | 'trung_tam'; doc_duoc: boolean; ly_do_khong_doc: string; dang_doc: 'runner' | 'ngam' | null
  phang: { so_dgn: number; so_to: number; ten_bo: string; thu_muc: string } | null; loi_kho: string; so_viec_xong: number
  bo?: { chinh: string | null; ds: BoTq[] }; to?: { to: string; nhan: string; co_o_bo: string[] }[]; tdp?: string; co_buoc_1?: boolean
  goi_y_bo?: { ten: string; mau: string }; thu_muc_dgn_chinh?: string
  xa_cu?: string[]; hai_cap?: { to: ToHaiCap[] } | null
  /** Tờ 2 cấp của từng thôn (thon.json "to_ban_do") — ô Phạm vi của công tắc Hiện tất cả tờ. */
  to_thon?: { ten: string; to: string[] }[]
  /** Máy chủ trung tâm: con trỏ sự kiện lúc đọc tổng quan (trang nghe sự kiện 'ban_do' từ sau đó). */
  su_kien_id?: number
  /** Máy chủ trung tâm: TDP có phiên Bước 1 riêng — ô Thôn / TDP của trang (rỗng: Bước 1 chạy cho cả xã, không có ô). */
  tdp_ds?: string[]
  /** Máy chủ trung tâm: người này có quyền sửa địa bàn — thẻ thửa có tab Quy chủ. */
  sua_duoc?: boolean
}
