// Phóng ảnh trang ở khung chi tiết của trang Tiếp nhận (12/11/2026): lăn chuột phóng to / thu nhỏ quanh con trỏ, kéo để di ảnh khi đang
// phóng, nhấp đúp về vừa khung. Ảnh vẫn do CSS co vừa khung; phóng = `transform: translate(x, y) scale(z)` với gốc ở góc trên trái của
// ảnh — phần tính tỉ lệ / vị trí (thuần) nằm ở đây, trang chỉ đo ảnh và gán kiểu.

/** Mức phóng `z` (1 = vừa khung) và độ dời `x`, `y` (px) của góc trên trái ảnh so với chỗ của nó lúc vừa khung. */
export interface Phong { z: number; x: number; y: number }
export const VUA_KHUNG: Readonly<Phong> = { z: 1, x: 0, y: 0 }
export const PHONG_MAX = 8

const LN = Math.log(1.2)

/** Hệ số của một lần lăn chuột, như khung ảnh Rà soát OCR (ImageViewer): chuột thường ×1,2 mỗi nấc, bàn rê theo độ vuốt (Ctrl + lăn =
 *  chụm hai ngón); lăn lên (deltaY âm) là phóng to. `caoTrang` = chiều cao quy đổi khi trình duyệt báo độ lăn theo trang. */
export function heSoLan(deltaY: number, deltaMode = 0, ctrl = false, caoTrang = 800): number {
  const d = deltaY * (deltaMode === 1 ? 16 : deltaMode === 2 ? caoTrang : 1)
  const m = d * (ctrl ? 0.01 : LN / 100)
  return Math.exp(-Math.max(-LN, Math.min(LN, m)))
}

/** Kẹp mức phóng vào 1–PHONG_MAX và độ dời sao cho ảnh đã phóng vẫn phủ kín chỗ của ảnh lúc vừa khung (`rong` × `cao`, px) — không
 *  kéo ảnh ra khỏi tầm nhìn; về tới mức 1 (hay số không hợp lệ) là vừa khung. */
export function kepPhong(p: Phong, rong: number, cao: number): Phong {
  const z = Math.min(PHONG_MAX, p.z)
  if (!(z > 1.001) || !Number.isFinite(p.x) || !Number.isFinite(p.y)) return { ...VUA_KHUNG }
  return { z, x: Math.min(0, Math.max(rong * (1 - z), p.x)), y: Math.min(0, Math.max(cao * (1 - z), p.y)) }
}

/** Phóng thêm `heSo` lần quanh con trỏ: (`dx`, `dy`) = vị trí con trỏ tính từ góc trên trái của ảnh ĐANG HIỆN (đã phóng) — điểm ảnh
 *  dưới con trỏ đứng yên, trừ khi chạm mức kẹp. */
export function phongQuanh(p: Phong, heSo: number, dx: number, dy: number, rong: number, cao: number): Phong {
  const z = Math.min(PHONG_MAX, Math.max(1, p.z * heSo))
  const k = 1 - z / p.z
  return kepPhong({ z, x: p.x + dx * k, y: p.y + dy * k }, rong, cao)
}

/** Kéo ảnh đang phóng đi (`dx`, `dy`) px. */
export function diAnh(p: Phong, dx: number, dy: number, rong: number, cao: number): Phong {
  return kepPhong({ z: p.z, x: p.x + dx, y: p.y + dy }, rong, cao)
}

/** Giá trị `transform` của ảnh; vừa khung thì không đặt gì. */
export function kieuPhong(p: Phong): string | undefined {
  return p.z > 1 ? `translate(${p.x}px, ${p.y}px) scale(${p.z})` : undefined
}
