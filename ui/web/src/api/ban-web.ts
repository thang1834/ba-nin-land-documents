// Báo có bản mới trên bản web (18/11/2026). Tab mở từ trước lúc đưa bản mới lên máy chủ trung tâm vẫn chạy giao diện cũ trên API mới
// (người dùng gặp: bấm đơn chỉ ra PDF, không nạp form) — chunk mới chưa từng được tải nên tai-lai-chunk.ts (chỉ bắt chunk tải lỗi)
// không thấy. Máy chủ (trung_tam/routers/web.py) đưa MÃ BẢN DỰNG ở thẻ <meta name="banin-ban-web"> của index.html (mã của chính trang
// đang chạy), header X-BaNin-Ban-Web của mọi trả lời /api/v1/* (trung-tam.ts gọi goiYBanWeb) và GET /api/v1/web/ban (hỏi khi tab được
// hiện lại + mỗi NHIP_KIEM_MS khi tab đang hiện). Mã khác mã của trang → banWeb.moi.
// 19/11/2026 (người dùng: "sao nó cứ có cái thông báo version mới ấy nhỉ" — mỗi lần gộp PR đổi giao diện là đưa lên, cả chục lần một
// ngày): có bản mới mà trang không còn việc dở (conViecDo — câu của useHoiRoiTrang) thì TỰ TẢI LẠI NGẦM — ngay khi tab vừa được hiện
// lại, hoặc khi tab đang hiện mà người dùng đã RANH_MS không bấm / gõ / cuộn (không tải lại giữa lúc đang thao tác). Chỉ khi chưa tải
// được mới báo (banWeb.bao → vỏ AppShell hiện thông báo nổi "Có bản mới" có nút Tải lại): trang còn việc dở, hoặc người dùng thao
// tác liên tục quá CHO_BAO_MS (vẫn tự tải lại khi rảnh). Tab ẩn: không báo, hiện lại thì tải.
// 20/11/2026 (người dùng gửi video: trang Rà soát OCR của nhân viên "cứ bị reset liên tục" — tải lại mỗi 2–5 giây): ảnh trang
// (/api/v1/ra-soat-dong/…/anh, ảnh Tiếp nhận…) được trình duyệt giữ trong bộ đệm 1 ngày CÙNG header X-BaNin-Ban-Web lúc tải — sau một
// lần đưa bản giao diện mới, ảnh lấy từ bộ đệm mang mã CŨ, trang tưởng có bản mới, tải lại, rồi lại gặp đúng ảnh đó → lặp mãi. Từ đó
// header chỉ là GỢI Ý (goiYBanWeb): mã lệch thì hỏi lại GET /api/v1/web/ban (no-store) — máy chủ thật sự phục vụ mã khác mới là bản
// mới; mã hỏi lại thấy không phải bản đang phục vụ thì nhớ để thôi hỏi.
// 28/11/2026 (docs/ke-hoach-cai-thien.md UX-8): tải lại vì bản mới (tự tải ngầm + nút Tải lại của thông báo) qua taiLaiBanMoi — bỏ
// khung trang đã lưu cho lúc mất mạng (KHO_VO của ngoai-tuyen.ts) nhưng giữ dữ liệu bản đồ đã lưu (KHO_API) và các bản nháp; tự tải
// ngầm lúc tab đang hiện chờ thêm một khoảng lệch ngẫu nhiên 0–LECH_MS riêng mỗi tab (nhiều tab không cùng tải lại một lúc sau lần đưa
// bản mới — đỡ cho máy chủ, KT-2). Tab vừa hiện lại vẫn tải ngay (lúc an toàn nhất, các tab hiện lại vốn lệch nhau).
import { reactive } from 'vue'
import { boKhungTrang } from './ngoai-tuyen'

export const META_BAN = 'banin-ban-web'
export const HEADER_BAN = 'X-BaNin-Ban-Web'
export const TUYEN_BAN = '/api/v1/web/ban'
export const NHIP_KIEM_MS = 5 * 60_000
export const NHIP_THU_MS = 10_000                        // đã biết bản mới: mỗi nhịp này xem tải lại được chưa (không gọi mạng)
export const RANH_MS = 30_000                            // không bấm / gõ / cuộn chừng này thì coi là rảnh → tải lại được
export const CHO_BAO_MS = 2 * 60_000                     // thao tác liên tục quá chừng này kể từ lúc thấy bản mới → hiện thông báo
export const LECH_MS = 60_000                            // tự tải ngầm (tab đang hiện) chờ thêm ngẫu nhiên tới chừng này kể từ lúc thấy bản mới
const THAO_TAC = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const

/** goc: mã của trang đang chạy ('' = không phải bản web có mã — không so); moi: mã mới thấy trên máy chủ ('' = chưa có bản mới);
 *  bao: chưa tự tải lại được → vỏ hiện thông báo "Có bản mới". */
export const banWeb = reactive({ goc: '', moi: '', bao: false })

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

const maKhongPhaiMoi = new Set<string>()                  // mã header đã hỏi lại: máy chủ không phục vụ mã này (trả lời từ bộ đệm)
let dangHoiLai: Promise<unknown> | null = null

/** Header X-BaNin-Ban-Web của một trả lời → gợi ý có bản mới. Trả lời có thể lấy từ bộ đệm trình duyệt (ảnh trang) mang mã cũ, nên
 *  mã lệch chỉ khiến hỏi lại máy chủ (`kiem`, mặc định kiemBanWeb — no-store); một lần hỏi một lúc, mã đã biết không phải mới thì thôi. */
export function goiYBanWeb(ma: string | null | undefined, kiem: () => Promise<boolean> = () => kiemBanWeb()): void {
  const m = (ma ?? '').trim()
  if (!banWeb.goc || !m || m === banWeb.goc || banWeb.moi || maKhongPhaiMoi.has(m) || dangHoiLai) return
  dangHoiLai = kiem()
    .then(moi => { if (!moi && banWeb.moi !== m) maKhongPhaiMoi.add(m) })
    .catch(() => {})                                     // hỏi lại không được (mất mạng): thôi — trả lời sau còn mang mã lệch thì hỏi lại
    .finally(() => { dangHoiLai = null })
}

/** Tải lại để dùng bản mới: bỏ khung trang đã lưu (bộ đệm bản đồ, bản nháp giữ nguyên) rồi tải lại; bỏ không được vẫn tải lại. */
export async function taiLaiBanMoi(boKhung: () => Promise<void> = boKhungTrang, taiLai: () => void = () => window.location.reload()) {
  try {
    await boKhung()
  } catch { /* bỏ qua: luuVo bỏ khung cũ khi mã bản đổi */ }
  taiLai()
}

/** Chỉ cho test: quên các mã đã hỏi lại. */
export function _quenGoiY() {
  maKhongPhaiMoi.clear()
  dangHoiLai = null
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
  bayGio: () => number
  ngheThaoTac: (f: () => void) => () => void     // gọi f mỗi lần người dùng bấm / gõ / cuộn → hàm thôi nghe
  ngauNhien: () => number                        // Math.random — độ lệch tự tải ngầm của tab này
}

function ngheThaoTacCuaSo(f: () => void) {
  for (const loai of THAO_TAC) window.addEventListener(loai, f, { capture: true, passive: true })
  return () => { for (const loai of THAO_TAC) window.removeEventListener(loai, f, { capture: true }) }
}

/** Bắt đầu theo dõi (vỏ gọi một lần khi là bản web) → hàm thôi theo dõi. Không có mã trang thì không làm gì. */
export function ganTheoDoiBanWeb(mt: Partial<MoiTruong> = {}): () => void {
  const doc: DocTheoDoi = mt.doc ?? document
  const hoi = mt.hoi ?? (() => kiemBanWeb())
  const taiLai = mt.taiLai ?? (() => { void taiLaiBanMoi() })
  const conViecDo = mt.conViecDo ?? (() => false)
  const hen = mt.hen ?? ((f: () => void, ms: number) => setInterval(f, ms))
  const huyHen = mt.huyHen ?? ((id: unknown) => clearInterval(id as ReturnType<typeof setInterval>))
  const bayGio = mt.bayGio ?? (() => Date.now())
  banWeb.goc = maBanTrang(doc)
  banWeb.moi = ''
  banWeb.bao = false
  if (!banWeb.goc) return () => {}
  let lanThaoTac = bayGio()
  let thayMoi = ''                                         // mã bản mới đã tính giờ chờ
  let lucThay = 0
  const lech = Math.max(0, Math.min(1, (mt.ngauNhien ?? Math.random)())) * LECH_MS
  // có bản mới: tải lại ngay khi được (vuaHien: tab vừa được hiện lại — người dùng chưa kịp thao tác; không thì khi rảnh và đã qua độ
  // lệch của tab), không thì báo khi cần
  const thu = (vuaHien = false) => {
    if (!banWeb.moi || doc.visibilityState !== 'visible') return
    const nay = bayGio()
    if (thayMoi !== banWeb.moi) { thayMoi = banWeb.moi; lucThay = nay }
    if (conViecDo()) { banWeb.bao = true; return }
    if (vuaHien || (nay - lanThaoTac >= RANH_MS && nay - lucThay >= lech)) { taiLai(); return }
    if (nay - lucThay >= CHO_BAO_MS) banWeb.bao = true
  }
  const khiHien = async () => {
    if (doc.visibilityState !== 'visible') return
    if (!banWeb.moi) await hoi()
    thu(true)
  }
  const idKiem = hen(() => {
    if (doc.visibilityState === 'visible' && !banWeb.moi) void hoi().then(() => thu())
  }, NHIP_KIEM_MS)
  const idThu = hen(() => thu(), NHIP_THU_MS)
  const nghe = () => { void khiHien() }
  doc.addEventListener('visibilitychange', nghe)
  const thoiNghe = (mt.ngheThaoTac ?? ngheThaoTacCuaSo)(() => { lanThaoTac = bayGio() })
  return () => {
    doc.removeEventListener('visibilitychange', nghe)
    thoiNghe()
    huyHen(idKiem)
    huyHen(idThu)
  }
}
