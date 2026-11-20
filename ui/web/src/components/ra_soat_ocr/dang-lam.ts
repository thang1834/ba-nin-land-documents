// Ai đang làm hồ sơ nào ở trang Rà soát OCR (20/11/2026 — người dùng: "người này người kia cùng làm 1 hồ sơ cùng lúc, … để mọi người biết
// ai đang làm hồ sơ nào, phiên nào"). Chỉ nguồn máy chủ trung tâm (trung_tam/dang_lam.py, PUT / DELETE /api/v1/dia-ban/{id}/dang-lam).
// Chỉ để biết, không khóa. Trang gửi hồ sơ / dòng đang mở ngay khi đổi (chờ GOM_MS cho khỏi gửi dồn khi bấm qua nhiều dòng) và nhắc lại
// mỗi NHIP_MS; mỗi lần gửi nhận lại danh sách người KHÁC đang làm ở địa bàn. Rời trang thì xóa mục của mình (pagehide: fetch keepalive
// — sendBeacon không gửi được header Authorization); tắt máy / mất mạng thì máy chủ tự bỏ sau 90 giây không nhắc.
import { layPhien, trungTam, type PhienTrungTam } from '../../api/trung-tam'

export interface NguoiDangLam {
  nguoi_dung_id: number; ten: string; phien_ocr_id: number; phien: string; bang: string; ma_ho_so: string; ma_dong: string
}
export interface ViTriLam { phien_ocr_id: number; bang: string; ma_ho_so: string; ma_dong: string }
export const NHIP_MS = 20_000
export const GOM_MS = 400

function themTen(m: Map<string, string[]>, khoa: string, ten: string) {
  const ds = m.get(khoa)
  if (!ds) m.set(khoa, [ten])
  else if (!ds.includes(ten)) ds.push(ten)
}
/** Mã phiên → tên người khác đang làm (không trùng). */
export function theoPhien(ds: NguoiDangLam[]): Map<string, string[]> {
  const m = new Map<string, string[]>()
  for (const n of ds) themTen(m, n.phien, n.ten)
  return m
}
/** Mã hồ sơ → tên người khác đang làm, trong đúng (phiên, bảng) đang xem. */
export function theoHoSoLam(ds: NguoiDangLam[], phien: string, bang: string): Map<string, string[]> {
  const m = new Map<string, string[]>()
  for (const n of ds) if (n.phien === phien && n.bang === bang) themTen(m, n.ma_ho_so, n.ten)
  return m
}
/** "An" · "An, Bình" · "An, Bình +2". */
export function gopTen(ten: string[], toiDa = 2): string {
  return ten.slice(0, toiDa).join(', ') + (ten.length > toiDa ? ` +${ten.length - toiDa}` : '')
}
/** Hậu tố nhãn ô Phiên / Hồ sơ: " · 👤 An, Bình" ('' khi không ai). */
export const hauToNguoi = (ten: string[] | undefined) => (ten?.length ? ` · 👤 ${gopTen(ten)}` : '')

/** pagehide: xóa mục của tab trên máy chủ bằng fetch keepalive (lúc này không chờ được gì) → đã gửi chưa. */
export function roiKhiDong(diaBanId: number | null, tab: string, p: PhienTrungTam | null, goi: typeof fetch = (...a) => fetch(...a)): boolean {
  if (diaBanId === null || !p) return false
  const h: Record<string, string> = { Authorization: `Bearer ${p.phien}` }
  if (p.ban) h['X-BaNin-Ban'] = p.ban
  void goi(`${p.may_chu}/api/v1/dia-ban/${diaBanId}/dang-lam?tab=${encodeURIComponent(tab)}`, { method: 'DELETE', keepalive: true, headers: h })
    .catch(() => undefined)
  return true
}

/** Vòng gửi của một trang. `diaBanId()` null (không làm trên máy chủ trung tâm) → không gửi, danh sách rỗng. */
export function taoDangLam(o: { diaBanId: () => number | null; viTri: () => ViTriLam | null; nhan: (ds: NguoiDangLam[]) => void }) {
  const tab = crypto.randomUUID()
  let chay = false
  let lan = 0                                  // lần gửi mới nhất: trả lời của lần cũ đến muộn không đè, không hẹn thêm vòng
  let hen = 0
  let daGui: number | null = null              // địa bàn đã có mục của tab này trên máy chủ
  let phien: PhienTrungTam | null = null

  function xoaMuc() {
    if (daGui !== null) void trungTam.del(`/api/v1/dia-ban/${daGui}/dang-lam`, { tab }).catch(() => undefined)
    daGui = null
  }
  async function gui() {
    const so = ++lan
    window.clearTimeout(hen)
    const id = o.diaBanId()
    if (id !== daGui) xoaMuc()
    if (id === null) {
      o.nhan([])
      return
    }
    try {
      const r = await trungTam.put<{ nguoi: NguoiDangLam[] }>(`/api/v1/dia-ban/${id}/dang-lam`, { tab, ...(o.viTri() ?? {}) })
      daGui = id
      if (chay && so === lan) o.nhan(r.nguoi)
    } catch {
      if (chay && so === lan) o.nhan([])         // mất mạng / máy chủ chưa có tuyến này: thôi hiện, nhịp sau thử lại
    }
    if (chay && so === lan) hen = window.setTimeout(() => void gui(), NHIP_MS)
  }
  function guiNgay() {
    if (!chay) return
    window.clearTimeout(hen)
    hen = window.setTimeout(() => void gui(), GOM_MS)
  }
  const khiAn = () => { if (document.visibilityState === 'visible') guiNgay() }
  const khiRoi = () => { roiKhiDong(daGui, tab, phien); daGui = null }
  const khiVe = (e: PageTransitionEvent) => { if (e.persisted) guiNgay() }

  return {
    tab,
    batDau() {
      if (chay) return
      chay = true
      void layPhien().then(p => { phien = p })
      document.addEventListener('visibilitychange', khiAn)
      window.addEventListener('pagehide', khiRoi)
      window.addEventListener('pageshow', khiVe)
      guiNgay()
    },
    guiNgay,
    dung() {
      if (!chay) return
      chay = false
      lan++
      window.clearTimeout(hen)
      document.removeEventListener('visibilitychange', khiAn)
      window.removeEventListener('pagehide', khiRoi)
      window.removeEventListener('pageshow', khiVe)
      xoaMuc()
      o.nhan([])
    },
  }
}
