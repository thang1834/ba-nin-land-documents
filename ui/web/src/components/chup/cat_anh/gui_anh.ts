// Chuẩn bị ảnh trước khi gửi lên `POST /api/v1/tiep-nhan/{id}/trang` (mục Hồ sơ của trang Điện thoại — MucHoSo.vue): giải mã trên trình
// duyệt, cắt / nắn như app Android Bá Nin Quét (cat_trang.ts, chạy trong Web Worker tho_cat.ts), mã hóa JPEG. Ảnh máy ảnh iPhone
// 4032 × 3024 (2–4 MB) thành thẻ 1012 × 638 hay trang ≤ 2500 px — gửi nhanh hơn, máy chủ khỏi tự dò thẻ 3–7 s / ảnh.
// Xoay theo EXIF: giải mã qua <img> rồi vẽ lên canvas — Safari 13.1+ (iOS 13.4+), Chrome 81+, Firefox 77+ tự xoay theo EXIF khi vẽ <img>
// (CSS image-orientation mặc định from-image) và naturalWidth / naturalHeight đã là cỡ sau xoay; không đọc EXIF bằng tay.
// Worker không chạy được (trình duyệt cũ) → cắt ở luồng chính. Lỗi khi cắt → gửi toàn ảnh thu về 2500 px (máy chủ tự dò); lỗi trước đó
// (không có canvas, ảnh không giải mã được) → trả ảnh gốc như trước. Không bao giờ chặn việc gửi.
import { chu } from '../../../ngon-ngu'
import { type AnhRgba } from './nan_anh'
import { CANH_GUI, CHAT_LUONG_GIAY, CHAT_LUONG_QR, catTrang, coVua, type KetQuaCat, type LoaiTrang, MAX_SIDE } from './cat_trang'

const CHO_GIAI_MA_MS = 20000
const CHO_CAT_MS = 60000

/** `qr`: vùng mã QR cắt từ ảnh gốc gửi kèm thẻ (chỉ khi `kemQr` và thẻ trên ảnh gốc đủ lớn — cat_trang.ts `vungQr`). */
export interface AnhGui { anh: Blob; ten: string; qr: Blob[] }

/** Ảnh để gửi: đã cắt / thu nhỏ (`trang.jpg`), hoặc tệp gốc khi xử lý hỏng. `kemQr`: thẻ của Nhập đơn — kèm vùng mã QR gốc. */
export async function anhDeGui(tep: File, loai: LoaiTrang, kemQr = false): Promise<AnhGui> {
  try {
    return { ...(await xuLyAnh(tep, loai, kemQr)), ten: 'trang.jpg' }
  } catch {
    return { anh: tep, ten: tep.name || 'anh.jpg', qr: [] }
  }
}

function canvas(w: number, h: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  const g = c.getContext('2d')
  if (!g) throw new Error(chu('chup.loi_canvas'))
  return [c, g]
}

/** Trả bộ nhớ canvas ngay (Safari iPhone giới hạn tổng bộ nhớ canvas, giữ lâu dễ hỏng ảnh sau). */
function bo(c: HTMLCanvasElement) { c.width = 0; c.height = 0 }

function jpeg(c: HTMLCanvasElement, q: number): Promise<Blob> {
  return new Promise((ok, loi) => c.toBlob(b => (b ? ok(b) : loi(new Error(chu('chup.loi_ma_hoa_jpeg')))), 'image/jpeg', q))
}

async function moAnh(tep: Blob): Promise<HTMLImageElement> {
  const url = URL.createObjectURL(tep)
  try {
    const img = new Image()
    const xong = new Promise<void>((ok, loi) => {
      img.onload = () => ok()
      img.onerror = () => loi(new Error(chu('chup.loi_giai_ma_anh')))
      setTimeout(() => loi(new Error(chu('chup.loi_giai_ma_lau'))), CHO_GIAI_MA_MS)
    })
    img.src = url
    await xong
    if (!img.naturalWidth || !img.naturalHeight) throw new Error(chu('chup.loi_anh_rong'))
    return img
  } finally {
    URL.revokeObjectURL(url)
  }
}

/** Vẽ ảnh (đã xoay EXIF) về cạnh dài ≤ `maxSide`. */
function ve(img: HTMLImageElement, maxSide: number): HTMLCanvasElement {
  const [w, h] = coVua(img.naturalWidth, img.naturalHeight, maxSide)
  const [c, g] = canvas(w, h)
  g.imageSmoothingEnabled = true
  g.imageSmoothingQuality = 'high'
  g.drawImage(img, 0, 0, w, h)
  return c
}

/** Điểm ảnh của ảnh đã xoay EXIF, cạnh dài ≤ MAX_SIDE. */
function diemAnh(img: HTMLImageElement): AnhRgba {
  const c = ve(img, MAX_SIDE)
  try { return c.getContext('2d')!.getImageData(0, 0, c.width, c.height) } finally { bo(c) }
}

/** Cắt trong Web Worker (chuyển quyền bộ đệm ảnh sang worker). Worker không tạo / không chạy được → 'khong_tho'. */
function catTrongTho(full: AnhRgba, loai: LoaiTrang, kemQr: boolean): Promise<KetQuaCat | 'khong_tho'> {
  return new Promise((ok, loi) => {
    let tho: Worker
    try {
      tho = new Worker(new URL('./tho_cat.ts', import.meta.url), { type: 'module' })
    } catch {
      ok('khong_tho')
      return
    }
    let xong = false
    const het = (f: () => void) => { if (!xong) { xong = true; clearTimeout(gio); tho.terminate(); f() } }
    const gio = setTimeout(() => het(() => loi(new Error(chu('chup.loi_cat_lau')))), CHO_CAT_MS)
    tho.onmessage = (e: MessageEvent<{ anh: AnhRgba | null; chatLuong?: number; qr?: AnhRgba[]; loi?: string }>) => het(() => {
      const d = e.data
      if (d.loi) loi(new Error(d.loi))
      else ok(d.anh ? { anh: d.anh, chatLuong: d.chatLuong ?? CHAT_LUONG_GIAY, qr: d.qr ?? [] } : { anh: null, lyDo: null })
    })
    tho.onerror = () => het(() => ok('khong_tho'))
    tho.postMessage({ width: full.width, height: full.height, data: full.data, loai, kemQr }, [full.data.buffer])
  })
}

/** Điểm ảnh → JPEG chất lượng `q`. */
async function maHoa(a: AnhRgba, q: number): Promise<Blob> {
  const [c, g] = canvas(a.width, a.height)
  const d = g.createImageData(a.width, a.height)
  d.data.set(a.data)
  g.putImageData(d, 0, 0)
  try { return await jpeg(c, q) } finally { bo(c) }
}

async function xuLyAnh(tep: Blob, loai: LoaiTrang, kemQr: boolean): Promise<{ anh: Blob; qr: Blob[] }> {
  canvas(1, 1)                                            // không có canvas (trình duyệt cũ, môi trường thử) → ảnh gốc, khỏi giải mã
  const img = await moAnh(tep)
  let r: KetQuaCat | null = null
  try {
    const t = await catTrongTho(diemAnh(img), loai, kemQr)
    // Worker không chạy được: cắt ở luồng chính (bộ đệm cũ đã chuyển sang worker, đọc lại điểm ảnh).
    r = t === 'khong_tho' ? catTrang(diemAnh(img), loai, kemQr) : t
  } catch { /* cắt hỏng / quá lâu (thường là hết bộ nhớ): gửi toàn ảnh thu nhỏ, máy chủ tự dò */ }
  if (r?.anh) {
    const qr: Blob[] = []
    for (const v of r.qr ?? []) {
      try { qr.push(await maHoa(v, CHAT_LUONG_QR)) } catch { /* vùng QR chỉ để đọc mã chắc hơn: hỏng thì thôi */ }
    }
    return { anh: await maHoa(r.anh, r.chatLuong), qr }
  }
  const c = ve(img, CANH_GUI)
  try { return { anh: await jpeg(c, CHAT_LUONG_GIAY), qr: [] } } finally { bo(c) }
}
