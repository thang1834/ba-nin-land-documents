// Chữ trên chip nền màu trạng thái (#1047): nền chip là màu nghiệp vụ máy chủ trả (trạng thái thửa
// ui/core/ban_do.py TRANG_THAI, màu bộ bản đồ) — không đổi nền/ý nghĩa màu ở cả sáng lẫn tối, chỉ chọn
// chữ đen hay trắng theo độ sáng của nền. Trước đây chữ trắng cố định: trên xanh lá "Có chủ" #00c853
// chỉ 2,24 : 1, cam "Chưa có chủ" #ff9100 2,26 : 1, xám nhạt "TDP khác" #cfd8dc 1,45 : 1 (WCAG AA cho
// chữ 12 px là 4,5 : 1). Với mọi nền #rrggbb, một trong hai chữ đen/trắng luôn đạt ≥ √21 ≈ 4,58 : 1
// nên chọn phía tương phản cao hơn là đủ AA ở cả hai chế độ (nền chip không theo chế độ).
// Trả token thay vì hex: --gtdd-den (#000) / --gtdd-chu-tren-mau (#fff), một giá trị cả hai chế độ.

/** Độ sáng tương đối WCAG của màu #rgb/#rrggbb; null nếu không phải dạng đó. */
function doSang(mau: string): number | null {
  const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(mau.trim())
  if (!m) return null
  const h = m[1]!.length === 3 ? [...m[1]!].map(c => c + c).join('') : m[1]!
  const kenh = [0, 2, 4].map(i => {
    const s = parseInt(h.slice(i, i + 2), 16) / 255
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * kenh[0]! + 0.7152 * kenh[1]! + 0.0722 * kenh[2]!
}

/** Token màu chữ đọc được trên nền chip `mauNen`: đen khi nền sáng, trắng khi nền đậm.
 * Màu nền không đọc được dạng hex thì giữ chữ trắng như trước. */
export function chuTrenMau(mauNen: string): string {
  const sang = doSang(mauNen ?? '')
  if (sang === null) return 'var(--gtdd-chu-tren-mau)'
  // tương phản với đen = (sang + 0,05) / 0,05; với trắng = 1,05 / (sang + 0,05)
  return (sang + 0.05) / 0.05 >= 1.05 / (sang + 0.05) ? 'var(--gtdd-den)' : 'var(--gtdd-chu-tren-mau)'
}
