// Cắt một ảnh vừa chụp trước khi gửi — chuyển từ `PageProcessor.process` của app Android Bá Nin Quét
// (`ba-nin-quet/App/Android/app/src/main/java/com/stephhoang/smartdoc/media/PageProcessor.kt`), bỏ phần chấm chất lượng (Quality):
// - GT: tìm thẻ (findCard) → nắn về 1012 × 638 (thẻ dọc 638 × 1012 rồi quay −90°), lẹm LEM_PX mỗi cạnh rồi đưa lại đúng cỡ, bo góc thẻ.
// - GCN: tìm tờ giấy (findPaper) → nới (grown) → nắn theo warpSize, nhưng thu về cạnh dài ≤ CANH_GUI (máy chủ chỉ giữ 2500 —
//   `scripts/config.py` MAY_CHU_CANH_ANH; app Android giữ cỡ thật).
// Khác app: lẹm + đưa lại cỡ + quay gộp vào một lần nắn (chọn 4 góc nguồn tương ứng) thay ba lần nội suy — cùng hình học, đỡ mờ.
// Không thấy / không chắc → null (gửi toàn ảnh thu về CANH_GUI, máy chủ tự dò tiếp). Thuần mảng điểm ảnh, không DOM.
import { type AnhRgba, apDung, boGocThe, homography, khung, nan, rgbThuNho } from './nan_anh'
import { pt, type Pt } from './raster'
import { findCard, findPaper, grown, type Reason, warpSize, WORK_PX } from './tim_giay'

/** Cạnh dài tối đa của ảnh giải mã (như `PageProcessor.MAX_SIDE`). */
export const MAX_SIDE = 4000
/** Cạnh dài tối đa của ảnh gửi (trang GCN đã nắn, toàn ảnh khi không cắt) — máy chủ cũng chỉ giữ cỡ này. */
export const CANH_GUI = 2500
export const CARD_PX: [number, number] = [1012, 638]
export const LEM_PX = 6
export const CHAT_LUONG_THE = 0.92
export const CHAT_LUONG_GIAY = 0.9

export type LoaiTrang = 'GCN' | 'GT'
export type KetQuaCat = { anh: AnhRgba; chatLuong: number } | { anh: null; lyDo: Reason | null }

/** Cỡ sau khi thu cạnh dài về ≤ `maxSide` (như `Images.fit`: cắt phần lẻ, không phóng to). */
export function coVua(w: number, h: number, maxSide: number): [number, number] {
  const side = Math.max(w, h)
  if (side <= maxSide) return [w, h]
  const k = maxSide / side
  return [Math.max(1, Math.trunc(w * k)), Math.max(1, Math.trunc(h * k))]
}

/** `full`: ảnh đã xoay đúng chiều, cạnh dài ≤ MAX_SIDE. */
export function catTrang(full: AnhRgba, loai: LoaiTrang): KetQuaCat {
  const [ww, wh] = coVua(full.width, full.height, WORK_PX)
  const rgb = rgbThuNho(full, ww, wh)
  const k = full.width / ww
  const len = (q: Pt[]) => q.map(p => pt(p.x * k, p.y * k))
  if (loai === 'GT') {
    const found = findCard(rgb)
    if (!found.quad) return { anh: null, lyDo: found.reason }
    return { anh: boGocThe(nanThe(full, len(found.quad))), chatLuong: CHAT_LUONG_THE }
  }
  const found = findPaper(rgb)
  if (!found.quad) return { anh: null, lyDo: found.reason }
  const g = grown(len(found.quad), full.width, full.height)
  const [w, h] = warpSize(g)
  const [ow, oh] = coVua(w, h, CANH_GUI)
  const thuNho = Math.max(w, h) / Math.max(ow, oh)
  return { anh: nan(full, g, ow, oh, thuNho > 1.25 ? 2 : 1), chatLuong: CHAT_LUONG_GIAY }
}

/** Thẻ: nắn `q` về CARD_PX theo chiều thẻ, lẹm LEM_PX mỗi cạnh, thẻ dọc quay −90° (ngược chiều kim đồng hồ) — một lần nội suy. */
export function nanThe(full: AnhRgba, q: Pt[]): AnhRgba {
  const [rw, rh] = warpSize(q)
  const [cw, ch] = rw >= rh ? CARD_PX : [CARD_PX[1], CARD_PX[0]]
  const m = homography(khung(cw, ch), q)                       // ảnh đã nắn (cw × ch) → ảnh vào
  const L = LEM_PX
  const trong = [pt(L, L), pt(cw - L, L), pt(cw - L, ch - L), pt(L, ch - L)].map(p => apDung(m, p.x, p.y))
  // Quay −90°: cạnh phải lên thành cạnh trên — góc trên-phải của thẻ dọc thành góc trên-trái của ảnh ra.
  const goc = ch > cw ? [trong[1]!, trong[2]!, trong[3]!, trong[0]!] : trong
  return nan(full, goc, CARD_PX[0], CARD_PX[1])
}
