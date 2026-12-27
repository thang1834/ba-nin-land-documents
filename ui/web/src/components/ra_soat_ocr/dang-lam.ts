// Ai đang làm hồ sơ nào ở trang Rà soát OCR (20/11/2026 — người dùng: "người này người kia cùng làm 1 hồ sơ cùng lúc, … để mọi người biết
// ai đang làm hồ sơ nào, phiên nào"). Chỉ nguồn máy chủ trung tâm (trung_tam/dang_lam.py, PUT / DELETE /api/v1/dia-ban/{id}/dang-lam).
// Chỉ để biết, không khóa. Trang gửi hồ sơ / dòng đang mở ngay khi đổi (chờ GOM_MS cho khỏi gửi dồn khi bấm qua nhiều dòng) và nhắc lại
// mỗi NHIP_MS; mỗi lần gửi nhận lại danh sách người KHÁC đang làm ở địa bàn. Rời trang thì xóa mục của mình (pagehide: fetch keepalive
// — sendBeacon không gửi được header Authorization); tắt máy / mất mạng thì máy chủ tự bỏ sau 90 giây không nhắc.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { dauPhien, layPhien, trungTam, type PhienTrungTam } from '../../api/trung-tam'
import type { Bang } from './nguon'
import type { DongRs } from './ra-soat'
import { BANG_MAU_NGUOI_DANG_LAM } from '../../mau-du-lieu'
import { chu } from '../../ngon-ngu'

export interface NguoiDangLam {
  nguoi_dung_id: number; ten: string; phien_ocr_id: number; phien: string; bang: string; ma_ho_so: string; ma_dong: string
}
export interface ViTriLam { phien_ocr_id: number; bang: string; ma_ho_so: string; ma_dong: string }
export const NHIP_MS = 20_000
export const GOM_MS = 400

/** Một người khác đang làm, gộp các tab của họ (hồ sơ không trùng, theo thứ tự xuất hiện) — một hình tròn (AvatarDangLam.vue). */
export interface NguoiNhom { id: number; ten: string; ho_so: string[] }
/** Người khác thỏa `loc`, mỗi người một mục. */
export function nhomNguoi(ds: NguoiDangLam[], loc: (n: NguoiDangLam) => boolean): NguoiNhom[] {
  const m = new Map<number, NguoiNhom>()
  for (const n of ds) {
    if (!loc(n)) continue
    let x = m.get(n.nguoi_dung_id)
    if (!x) m.set(n.nguoi_dung_id, (x = { id: n.nguoi_dung_id, ten: n.ten, ho_so: [] }))
    if (!x.ho_so.includes(n.ma_ho_so)) x.ho_so.push(n.ma_ho_so)
  }
  return [...m.values()]
}
/** "An" · "An, Bình" · "An, Bình +2". */
export function gopTen(ten: string[], toiDa = 2): string {
  return ten.slice(0, toiDa).join(', ') + (ten.length > toiDa ? ` +${ten.length - toiDa}` : '')
}
// màu hình tròn theo người ở mau-du-lieu.ts; chữ trắng đọc được trên cả nền sáng lẫn tối
export const mauNguoi = (id: number) => BANG_MAU_NGUOI_DANG_LAM[Math.abs(id) % BANG_MAU_NGUOI_DANG_LAM.length]!
/** Chữ trong hình tròn: chữ cái đầu của tên gọi (từ cuối — "Nguyễn Văn An" → "A"), in hoa. */
export const chuCai = (ten: string) => (ten.trim().split(/\s+/).pop() ?? '').charAt(0).toLocaleUpperCase('vi') || '?'

/** pagehide: xóa mục của tab trên máy chủ bằng fetch keepalive (lúc này không chờ được gì) → đã gửi chưa. */
export function roiKhiDong(diaBanId: number | null, tab: string, p: PhienTrungTam | null, goi: typeof fetch = (...a) => fetch(...a)): boolean {
  if (diaBanId === null || !p) return false
  const h: Record<string, string> = dauPhien(p)            // trình duyệt: cookie phiên tự đi kèm
  if (p.ban) h['X-BaNin-Ban'] = p.ban
  void goi(`${p.may_chu}/api/v1/dia-ban/${diaBanId}/dang-lam?tab=${encodeURIComponent(tab)}`, { method: 'DELETE', keepalive: true, headers: h })
    .catch(() => undefined)                              // trang đang đóng, không báo được ai: máy chủ tự bỏ mục sau 90 giây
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
    // xóa không được (mất mạng): máy chủ tự bỏ mục sau 90 giây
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

// Trang Rà soát OCR (tách khỏi pages/ra_soat_ocr.vue 01/12/2026, UX-5): người KHÁC đang mở trang ở cùng địa bàn — hình tròn chữ cái đầu
// tên bên phải nhãn "Phiên" (người trong phiên đang xem) và "Hồ sơ" (người đang mở đúng hồ sơ này), rê chuột ra tên, kiểu Google Docs;
// trong danh sách xổ của ô Phiên / Hồ sơ mỗi mục cũng có hình tròn của người đang ở đó; nhãn vàng "An cũng đang mở hồ sơ này" sau nút
// vấn đề (ChipVanDe.vue). Hành vi và lịch sử: docs/giao-dien.md mục 4.
export function useDangLamRaSoat(o: { diaBanId: () => number | null; phien: () => string; bang: () => Bang | null; dong: () => DongRs | null }) {
  const dangLam = ref<NguoiDangLam[]>([])
  const viTri = computed<ViTriLam | null>(() => {
    const b = o.bang(), d = o.dong()
    return b?.phien_id !== undefined && d ? { phien_ocr_id: b.phien_id, bang: b.bang, ma_ho_so: d._ma_ho_so, ma_dong: d._id } : null
  })
  const dl = taoDangLam({ diaBanId: o.diaBanId, viTri: () => viTri.value, nhan: ds => { dangLam.value = ds } })
  dl.batDau()
  watch(() => `${o.diaBanId()}|${JSON.stringify(viTri.value)}`, () => dl.guiNgay())
  onBeforeUnmount(() => dl.dung())
  const nguoiPhienMa = (ma: string) => nhomNguoi(dangLam.value, n => n.phien === ma)
  /** Hồ sơ `ma` trong đúng phiên + bảng đang xem. */
  const nguoiHoSoMa = (ma: string) => nhomNguoi(dangLam.value, n => n.phien === o.bang()?.phien && n.bang === o.bang()?.bang && n.ma_ho_so === ma)
  const nguoiPhienXem = computed(() => nguoiPhienMa(o.phien()))
  const nguoiHoSoXem = computed(() => { const d = o.dong(); return d ? nguoiHoSoMa(d._ma_ho_so) : [] })
  const cungHoSo = computed(() => nguoiHoSoXem.value.map(n => n.ten))
  return { dangLam, nguoiPhienMa, nguoiHoSoMa, nguoiPhienXem, nguoiHoSoXem, cungHoSo }
}
export const cauPhien = (n: NguoiNhom) => chu('rs.dang_lam_phien', { ten: n.ten, ho_so: n.ho_so.join(', ') })
export const cauHoSo = (n: NguoiNhom) => chu('rs.cung_mo_ho_so', { ten: n.ten })
export const cauMucHoSo = (n: NguoiNhom) => chu('rs.dang_mo_ho_so', { ten: n.ten })
