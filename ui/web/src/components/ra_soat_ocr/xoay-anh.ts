// Ảnh trang Rà soát do bản Rust của máy chủ trả (01/12/2026, GĐ E — docs/ke-hoach-rust.md GĐ5): nguyên ảnh quét nhúng trong PDF hồ sơ,
// chưa thu nhỏ, chưa xoay; header `x-banin-xoay` = góc (độ) phải xoay NGƯỢC chiều kim đồng hồ như Pillow `rotate(góc, expand=True)` của
// bản Python. Trình duyệt dựng lại đúng như ảnh bản Python: cạnh dài ≤ CANH_ANH, xoay theo góc. Ảnh bản Python không có header (đã xoay).

/** image_viewer.SIDE của máy chủ: cạnh dài ảnh trang. */
export const CANH_ANH = 1600

/** Khung vẽ: cỡ ảnh sau thu nhỏ (`rong` × `cao`, không phóng to), cỡ canvas sau xoay, góc quay canvas (radian, dương = theo chiều kim đồng
 *  hồ — ngược dấu với Pillow). Góc ngoài bội 90 làm tròn về bội 90 gần nhất (máy chủ chỉ trả bội 90). */
export function khungXoay(rongGoc: number, caoGoc: number, goc: number, canh = CANH_ANH) {
  const ti = Math.min(1, canh / Math.max(rongGoc, caoGoc, 1))
  const rong = Math.max(1, Math.round(rongGoc * ti))
  const cao = Math.max(1, Math.round(caoGoc * ti))
  const g = ((Math.round(goc / 90) * 90) % 360 + 360) % 360
  const doi = g === 90 || g === 270
  return { rong, cao, canvasRong: doi ? cao : rong, canvasCao: doi ? rong : cao, quay: -g * Math.PI / 180 }
}

/** Ảnh gốc → JPEG đã thu nhỏ và xoay `goc` độ ngược chiều kim đồng hồ. */
export async function xoayAnh(anh: Blob, goc: number): Promise<Blob> {
  const bm = await createImageBitmap(anh)
  try {
    const k = khungXoay(bm.width, bm.height, goc)
    const cv = document.createElement('canvas')
    cv.width = k.canvasRong
    cv.height = k.canvasCao
    const ctx = cv.getContext('2d')
    if (!ctx) return anh
    ctx.imageSmoothingEnabled = true
    ctx.imageSmoothingQuality = 'high'              // thu ảnh 300 dpi về 1600: mặc định 'low' làm răng cưa chữ nhỏ
    ctx.translate(k.canvasRong / 2, k.canvasCao / 2)
    ctx.rotate(k.quay)
    ctx.drawImage(bm, -k.rong / 2, -k.cao / 2, k.rong, k.cao)
    return await new Promise<Blob>(ok => cv.toBlob(b => ok(b ?? anh), 'image/jpeg', 0.85))
  } finally {
    bm.close()
  }
}

/** Header góc xoay của trả lời ảnh trang → góc (độ); không có / lạ → null (ảnh đã xoay sẵn). */
export function gocXoay(dau: Headers): number | null {
  const v = dau.get('x-banin-xoay')
  if (v === null || !/^-?\d{1,4}$/.test(v.trim())) return null
  return Number(v.trim())
}
