// Ô đã sửa trên bảng Đổi tên (DT-03, B30): chỉ dòng người dùng đã chạm; khóa `ma` chỉ có khi người dùng gõ mã, `doi` chỉ khi bấm ô
// tick. Trang bỏ hết mỗi khi nền đổi (đọc xong, đọc lại, đổi tên, đổi Nối -GCN, đổi thư mục) — dòng vừa thành Cần kiểm không mang tick cũ.
export interface SuaDong { ma?: string; doi?: boolean }

export function ganSua(sua: Record<string, SuaDong>, ten: string, thay: SuaDong) {
  sua[ten] = { ...(sua[ten] ?? {}), ...thay }
}

export function daSua(sua: Record<string, SuaDong>) {
  return Object.keys(sua).length
}
