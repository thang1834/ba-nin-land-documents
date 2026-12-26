// Cột của lưới Bảng Rà soát OCR (LuoiHoSo.vue; tách ra 29/11/2026, UX-5): thứ tự người dùng kéo + cột ẩn nhớ ở
// `localStorage[<nhoRong>:cot]`, độ rộng kéo tay ở `localStorage[<nhoRong>]` (kiểu Dọc: khóa `_doc_ten` / `_doc_dong`). Trình duyệt
// chặn lưu thì chỉ mất phần nhớ. Mô tả đầy đủ: docs/giao-dien.md, Chế độ Bảng — Thao tác cột kiểu Excel.
import { computed, ref } from 'vue'
import { sapCot } from './bang-ho-so'

export interface BoCot { thu_tu: string[]; an: string[] }
export const RONG_TEN_DOC = '_doc_ten', RONG_DONG_DOC = '_doc_dong'           // kiểu Dọc: cột tên (cột Excel) và mọi cột dòng hồ sơ
export type KhoaRongDoc = typeof RONG_TEN_DOC | typeof RONG_DONG_DOC

// Token đo chữ/cột đợt 30 (#1049): canvas không đọc var() CSS nên phông đo và kích thước cột là hằng số JS đúng giá trị cũ.
const PHONG_DO_CHU = '13px system-ui, "Segoe UI", sans-serif'
const RONG_KY_TU_DU_PHONG = 7.5
const RONG_COT_TOI_THIEU = 40
const RONG_COT_TOI_DA = 800
const RONG_TEN_DOC_MAC_DINH = 150
const RONG_DONG_DOC_MAC_DINH = 180

/** Độ rộng kéo tay: 40–800 px, làm tròn. */
export const kepRong = (w: number) => Math.min(RONG_COT_TOI_DA, Math.max(RONG_COT_TOI_THIEU, Math.round(w)))

/** Chiều rộng chữ (px) theo phông của lưới — nhấp đúp mép tiêu đề = vừa nội dung (như Excel). */
let doChu: CanvasRenderingContext2D | null | undefined
export function rongChu(ds: string[]): number {
  if (doChu === undefined) doChu = document.createElement('canvas').getContext?.('2d') ?? null
  if (!doChu) return Math.max(0, ...ds.map(s => s.length * RONG_KY_TU_DU_PHONG))
  doChu.font = PHONG_DO_CHU
  return Math.max(0, ...ds.map(s => doChu!.measureText(s).width))
}

export function useCotLuoi<C extends { khoa: string; rong: number }>(cot: () => readonly C[], nhoRong: () => string | undefined) {
  // ---- cột đang hiện: thứ tự người dùng kéo + bỏ cột ẩn
  const khoaBoCot = () => (nhoRong() ? `${nhoRong()}:cot` : '')
  function docBoCot(): BoCot {
    try {
      const v = khoaBoCot() ? JSON.parse(localStorage.getItem(khoaBoCot()) ?? '{}') : {}
      return { thu_tu: Array.isArray(v.thu_tu) ? v.thu_tu : [], an: Array.isArray(v.an) ? v.an : [] }
    } catch { return { thu_tu: [], an: [] } }
  }
  const boCot = ref<BoCot>(docBoCot())
  function datBoCot(moi: BoCot) {
    boCot.value = moi
    try { if (khoaBoCot()) localStorage.setItem(khoaBoCot(), JSON.stringify(moi)) } catch { /* chỉ mất phần nhớ */ }
  }
  const cotHien = computed(() => sapCot(cot(), boCot.value.thu_tu, boCot.value.an))
  const cotAn = computed(() => cot().filter(c => boCot.value.an.includes(c.khoa)))
  /** Thứ tự đủ mọi cột (kể cả cột ẩn) — gốc để kéo đổi chỗ. */
  const thuTuDu = () => sapCot(cot(), boCot.value.thu_tu, []).map(c => c.khoa)

  // ---- độ rộng cột kéo tay
  function docRong(): Record<string, number> {
    try { return nhoRong() ? JSON.parse(localStorage.getItem(nhoRong()!) ?? '{}') : {} } catch { return {} }
  }
  const rongTay = ref<Record<string, number>>(docRong())
  const rongCot = (c: C) => rongTay.value[c.khoa] ?? c.rong
  const rongTenDoc = computed(() => rongTay.value[RONG_TEN_DOC] ?? RONG_TEN_DOC_MAC_DINH)
  const rongDongDoc = computed(() => rongTay.value[RONG_DONG_DOC] ?? RONG_DONG_DOC_MAC_DINH)
  function luuRong() {
    try { if (nhoRong()) localStorage.setItem(nhoRong()!, JSON.stringify(rongTay.value)) } catch { /* chỉ mất phần nhớ */ }
  }
  function datRong(k: string, w: number) { rongTay.value = { ...rongTay.value, [k]: kepRong(w) } }
  /** Kéo mép phải tiêu đề đổi độ rộng cột `k` (độ rộng lúc bắt đầu `w0`); thả tay thì nhớ. */
  function keoRongKhoa(k: string, w0: number, e: PointerEvent) {
    if (e.button !== 0) return
    e.preventDefault()
    e.stopPropagation()                                   // không bắt đầu kéo đổi chỗ cột
    const tay = e.currentTarget as HTMLElement
    tay.setPointerCapture?.(e.pointerId)
    const x0 = e.clientX
    const di = (ev: PointerEvent) => datRong(k, w0 + ev.clientX - x0)
    const xong = () => {
      tay.removeEventListener('pointermove', di)
      tay.removeEventListener('pointerup', xong)
      tay.removeEventListener('pointercancel', xong)
      luuRong()
    }
    tay.addEventListener('pointermove', di)
    tay.addEventListener('pointerup', xong)
    tay.addEventListener('pointercancel', xong)
  }

  // ---- ẩn / hiện lại / đặt lại
  const an = (k: string) => datBoCot({ ...boCot.value, an: [...boCot.value.an, k] })
  /** Hiện lại cột `k`; null = hiện tất cả. */
  const hien = (k: string | null) => datBoCot({ ...boCot.value, an: k === null ? [] : boCot.value.an.filter(x => x !== k) })
  /** Đặt lại thứ tự, cột ẩn và độ rộng như ban đầu. */
  function datLai() {
    datBoCot({ thu_tu: [], an: [] })
    rongTay.value = {}
    luuRong()
  }

  return { boCot, datBoCot, cotHien, cotAn, thuTuDu, rongCot, rongTenDoc, rongDongDoc, datRong, luuRong, keoRongKhoa, an, hien, datLai }
}
