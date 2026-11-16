// Khung Ký trên màn hình (KhungKy.vue, 16/11/2026 — bỏ máy chủ 8510: đơn mới ở Trên máy này không còn chữ ký từ điện thoại). Phần
// thuần để Vitest thử không cần canvas: đổi toạ độ con trỏ về toạ độ khung vẽ, gom nét, kiểm có nét chưa. Ảnh ra là PNG nền trong suốt,
// nét đen — máy chủ giao diện chuẩn hóa như chữ ký điện thoại gửi (may_chu/cccd.chuan_chu_ky: cắt sát nét).

export type Diem = [number, number]
export type Net = Diem[]

/** Cỡ khung vẽ (điểm ảnh của canvas) — rộng gấp ba cao như ô chữ ký trên đơn; hiện co theo bề ngang hộp, toạ độ đổi về cỡ này. */
export const KHUNG_RONG = 900
export const KHUNG_CAO = 300
export const DO_DAY = 6

/** Toạ độ con trỏ trên màn hình → toạ độ trong khung vẽ (canvas hiện co / giãn theo CSS). */
export function diemTrongKhung(x: number, y: number, hop: { left: number; top: number; width: number; height: number },
  rong = KHUNG_RONG, cao = KHUNG_CAO): Diem {
  const kx = hop.width ? rong / hop.width : 1
  const ky = hop.height ? cao / hop.height : 1
  return [Math.round((x - hop.left) * kx * 10) / 10, Math.round((y - hop.top) * ky * 10) / 10]
}

/** Có nét ký chưa (một chấm cũng tính — người ký có thể chỉ chấm một dấu). */
export function coNet(cac: Net[]): boolean {
  return cac.some(n => n.length > 0)
}

/** Vẽ lại mọi nét lên ngữ cảnh 2D (xóa trước) — dùng khi đổi cỡ, Hoàn tác. */
export function veLai(ctx: Pick<CanvasRenderingContext2D, 'clearRect' | 'beginPath' | 'moveTo' | 'lineTo' | 'stroke' | 'arc' | 'fill'>
  & { lineWidth: number; lineCap: CanvasLineCap; lineJoin: CanvasLineJoin; strokeStyle: unknown; fillStyle: unknown }, cac: Net[]) {
  ctx.clearRect(0, 0, KHUNG_RONG, KHUNG_CAO)
  ctx.lineWidth = DO_DAY
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  ctx.strokeStyle = '#000'
  ctx.fillStyle = '#000'
  for (const n of cac) {
    if (!n.length) continue
    ctx.beginPath()
    if (n.length === 1) {
      ctx.arc(n[0]![0], n[0]![1], DO_DAY / 2, 0, Math.PI * 2)
      ctx.fill()
      continue
    }
    ctx.moveTo(n[0]![0], n[0]![1])
    for (const [x, y] of n.slice(1)) ctx.lineTo(x, y)
    ctx.stroke()
  }
}
