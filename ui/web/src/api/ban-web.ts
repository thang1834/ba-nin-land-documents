// Báo có bản mới trên bản web (18/11/2026). Tab mở từ trước lúc đưa bản mới lên máy chủ trung tâm vẫn chạy giao diện cũ trên API mới
// (người dùng gặp: bấm đơn chỉ ra PDF, không nạp form) — chunk mới chưa từng được tải nên tai-lai-chunk.ts (chỉ bắt chunk tải lỗi)
// không thấy. Máy chủ (trung_tam/routers/web.py) đưa MÃ BẢN DỰNG ở thẻ <meta name="banin-ban-web"> của index.html (mã của chính trang
// đang chạy), header X-BaNin-Ban-Web của mọi trả lời /api/v1/* (trung-tam.ts gọi soBanWeb) và GET /api/v1/web/ban (hỏi khi tab được
// hiện lại + mỗi NHIP_KIEM_MS khi tab đang hiện). Mã khác mã của trang → banWeb.moi; vỏ (AppShell) hiện thông báo nổi "Có bản mới" có
// nút Tải lại. Tab vừa được hiện lại mà đã có bản mới và trang không còn việc dở (conViecDo — câu của useHoiRoiTrang) thì tự tải lại.
// App trên máy (máy chủ giao diện 8501) không có thẻ meta → không theo dõi gì.
import { reactive } from 'vue'

export const META_BAN = 'banin-ban-web'
export const HEADER_BAN = 'X-BaNin-Ban-Web'
export const TUYEN_BAN = '/api/v1/web/ban'
export const NHIP_KIEM_MS = 5 * 60_000

/** goc: mã của trang đang chạy ('' = không phải bản web có mã — không so); moi: mã mới thấy trên máy chủ ('' = chưa có bản mới). */
export const banWeb = reactive({ goc: '', moi: '' })

/** Mã bản dựng của trang đang chạy (thẻ meta do máy chủ trung tâm chèn) → '' khi không có. */
export function maBanTrang(doc: Pick<Document, 'querySelector'> | null = typeof document === 'undefined' ? null : document): string {
  return doc?.querySelector(`meta[name="${META_BAN}"]`)?.getAttribute('content')?.trim() ?? ''
}

/** So mã máy chủ trả với mã của trang → true khi là bản mới (ghi banWeb.moi). Không có mã ở một trong hai phía thì bỏ qua. */
export function soBanWeb(ma: string | null | undefined): boolean {
  const m = (ma ?? '').trim()
  if (!banWeb.goc || !m || m === banWeb.goc) return false
  banWeb.moi = m
  return true
}

/** Hỏi máy chủ mã bản đang phục vụ (cùng nguồn gốc với trang, không cần phiên) rồi so. Lỗi mạng / máy chủ đang khởi động lại → bỏ qua. */
export async function kiemBanWeb(f: typeof fetch = (...a) => fetch(...a), goc = typeof location === 'undefined' ? '' : location.origin) {
  if (!banWeb.goc) return false
  try {
    const r = await f(goc + TUYEN_BAN, { cache: 'no-store', headers: { Accept: 'application/json' } })
    if (!r.ok) return false
    return soBanWeb(String(((await r.json()) as { ban_web?: unknown }).ban_web ?? ''))
  } catch {
    return false
  }
}

/** Phần của document việc theo dõi dùng (test truyền bản giả). */
interface DocTheoDoi {
  visibilityState: string
  querySelector(s: string): Element | null
  addEventListener(loai: 'visibilitychange', f: () => void): void
  removeEventListener(loai: 'visibilitychange', f: () => void): void
}

type MoiTruong = {
  doc: DocTheoDoi
  hoi: () => Promise<boolean>                    // kiemBanWeb
  taiLai: () => void
  conViecDo: () => boolean                       // trang còn việc chưa lưu → không tự tải lại
  hen: (f: () => void, ms: number) => unknown
  huyHen: (id: unknown) => void
}

/** Bắt đầu theo dõi (vỏ gọi một lần khi là bản web) → hàm thôi theo dõi. Không có mã trang thì không làm gì. */
export function ganTheoDoiBanWeb(mt: Partial<MoiTruong> = {}): () => void {
  const doc: DocTheoDoi = mt.doc ?? document
  const hoi = mt.hoi ?? (() => kiemBanWeb())
  const taiLai = mt.taiLai ?? (() => window.location.reload())
  const conViecDo = mt.conViecDo ?? (() => false)
  const hen = mt.hen ?? ((f: () => void, ms: number) => setInterval(f, ms))
  const huyHen = mt.huyHen ?? ((id: unknown) => clearInterval(id as ReturnType<typeof setInterval>))
  banWeb.goc = maBanTrang(doc)
  banWeb.moi = ''
  if (!banWeb.goc) return () => {}
  const khiHien = async () => {
    if (doc.visibilityState !== 'visible') return
    if (!banWeb.moi) await hoi()
    if (banWeb.moi && !conViecDo()) taiLai()
  }
  const id = hen(() => { if (doc.visibilityState === 'visible' && !banWeb.moi) void hoi() }, NHIP_KIEM_MS)
  const nghe = () => { void khiHien() }
  doc.addEventListener('visibilitychange', nghe)
  return () => {
    doc.removeEventListener('visibilitychange', nghe)
    huyHen(id)
  }
}
