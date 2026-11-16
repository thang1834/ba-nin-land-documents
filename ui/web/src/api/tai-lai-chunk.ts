// Tải lại trang khi tải chunk lỗi (16/11/2026): đưa bản mới lên (máy chủ trung tâm, hay git pull + bản dựng mới ở máy), tên tệp assets/*
// đổi theo băm. Tab đang mở từ bản trước (index cũ trong bộ nhớ) chuyển sang trang chưa tải thì xin chunk tên cũ → 404 → trang thiếu
// CSS / JS, vỡ bố cục (người dùng gặp ở Nhập đơn trên bản web). Gặp lỗi đó: tải lại trang ở ĐÚNG đường đang đi tới (index mới, chunk mới)
// một lần; trong CACH_LAN_MS sau lần tải lại vẫn lỗi thì thôi (máy chủ hỏng thật — không lặp tải lại mãi). Máy chủ trung tâm còn phục
// vụ assets/* của bản trước (trung_tam/routers/web.py) nên phần lớn tab cũ không tới bước này.
import type { Router } from 'vue-router'

export const KHOA_TAI_LAI = 'gtdd_tai_lai_chunk'
export const CACH_LAN_MS = 60_000

/** Lỗi do trình duyệt không tải được module động / CSS của chunk (câu của Chrome, Firefox, Safari, Vite). */
export function laLoiTaiChunk(e: unknown): boolean {
  const cau = e instanceof Error ? e.message : String(e ?? '')
  return /Failed to fetch dynamically imported module|error loading dynamically imported module|Importing a module script failed|Unable to preload CSS|Failed to load module script/i
    .test(cau)
}

/** Tải lại bằng `taiLai` nếu chưa tải lại vì lỗi chunk trong CACH_LAN_MS → true khi đã tải lại. Kho phiên bị chặn thì vẫn tải lại một
 *  lần (không đọc được mốc = chưa tải lại). */
export function taiLaiMotLan(taiLai: () => void, kho: Pick<Storage, 'getItem' | 'setItem'> | null = phienTab(), bay = Date.now()): boolean {
  let cu = 0
  try { cu = Number(kho?.getItem(KHOA_TAI_LAI) ?? 0) || 0 } catch { /* trình duyệt chặn lưu */ }
  if (cu && bay - cu >= 0 && bay - cu < CACH_LAN_MS) return false
  try { kho?.setItem(KHOA_TAI_LAI, String(bay)) } catch { /* như trên */ }
  taiLai()
  return true
}

function phienTab(): Storage | null {
  try { return typeof sessionStorage === 'undefined' ? null : sessionStorage } catch { return null }
}

export const HEN_PRELOAD_MS = 1000

/** Gắn vào router + cửa sổ: chuyển trang lỗi vì chunk → tải lại ở ĐƯỜNG ĐANG ĐI TỚI. Vite báo không tải trước được (vite:preloadError —
 *  thường là CSS của chunk, đến TRƯỚC lỗi chuyển trang) → không chặn lỗi (để router.onError biết đường đích), chỉ hẹn tải lại trang hiện
 *  tại sau HEN_PRELOAD_MS cho trường hợp không qua chuyển trang; router đã tải lại thì mốc chặn lượt hẹn này. */
export function ganTaiLaiChunk(router: Router, w: Pick<Window, 'addEventListener' | 'location'> = window,
  hen: (f: () => void, ms: number) => unknown = setTimeout) {
  router.onError((e, den) => {
    if (laLoiTaiChunk(e)) taiLaiMotLan(() => { w.location.href = router.resolve(den.fullPath).href })
  })
  w.addEventListener('vite:preloadError', () => {
    hen(() => taiLaiMotLan(() => w.location.reload()), HEN_PRELOAD_MS)
  })
}
