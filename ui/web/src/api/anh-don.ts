// Cờ "tuyến nạp ảnh của Nhập đơn đang chạy bản Rust" (người dùng chốt 02/12/2026 — giữ ảnh gốc tới khi bật Rust): cửa Rust gắn header
// X-BaNin-Anh-Don: rust vào mọi trả lời khi dòng công tắc của POST /api/v1/dia-ban/{id}/nhap-don/anh đang bật (tuyen_ghi::HEADER_ANH_DON);
// bản Python không gắn. trung-tam.ts ghi lại từ mỗi trả lời API (trang Nhập đơn / Điện thoại hỏi phiên đơn, đơn đang mở theo nhịp nên cờ
// luôn mới). Cờ bật: mặt thẻ cắt trên trình duyệt + vùng mã QR gốc (cat_anh/gui_anh.ts); tắt / chưa biết: gửi ảnh chụp gốc như trước.
export const HEADER_ANH_DON = 'X-BaNin-Anh-Don'

let rust = false

/** Ghi cờ từ header của một trả lời máy chủ trung tâm. */
export function ghiCoAnhDon(gt: string | null): void {
  rust = gt === 'rust'
}

/** Tuyến nạp ảnh của Nhập đơn đang chạy bản Rust (theo trả lời gần nhất). */
export const anhDonRust = (): boolean => rust
