// Ô đã sửa trên bảng Đổi tên (DT-03, B30): chỉ dòng người dùng đã chạm; khóa `ma` chỉ có khi người dùng gõ mã, `doi` chỉ khi bấm ô
// tick. Trang bỏ hết mỗi khi nền đổi (đọc xong, đọc lại, đổi tên, đổi thư mục) — dòng vừa thành Cần kiểm không mang tick cũ; đổi Nối -GCN
// chỉ bỏ tick, giữ mã đã gõ (chiGiuMa, 12/11/2026).
export interface SuaDong { ma?: string; doi?: boolean }

export function ganSua(sua: Record<string, SuaDong>, ten: string, thay: SuaDong) {
  sua[ten] = { ...(sua[ten] ?? {}), ...thay }
}

/** Đổi công tắc Nối -GCN: bỏ dấu tick người dùng vừa bấm (tính theo kiểu tên cũ), giữ mã đã gõ — mã không phụ thuộc kiểu tên. */
export function chiGiuMa(sua: Record<string, SuaDong>) {
  for (const k of Object.keys(sua)) {
    const ma = sua[k]!.ma
    if (ma === undefined) delete sua[k]
    else sua[k] = { ma }
  }
}

export function daSua(sua: Record<string, SuaDong>) {
  return Object.keys(sua).length
}
