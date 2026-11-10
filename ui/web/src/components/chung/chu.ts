/** Chữ thường, bỏ dấu tiếng Việt (đ → d) — như huong_dan._khong_dau của máy chủ: tìm / lọc không cần gõ dấu. */
export function khongDau(s: string): string {
  return (s ?? '').toLowerCase().normalize('NFD').replace(/\p{Mn}/gu, '').replace(/đ/g, 'd')
}
