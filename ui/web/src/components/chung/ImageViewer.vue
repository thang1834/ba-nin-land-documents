<script setup lang="ts">
// Khung xem ảnh trang hồ sơ (ImageViewer — thay iframe của ui/core/image_viewer.py; thuật toán giữ nguyên, 05 mục 3.8 + B19).
// Ảnh qua URL (máy chủ dựng JPEG 1600 px, xoay sẵn theo góc Bước 4; trình duyệt nhớ theo URL có phiên bản). Phóng quanh con trỏ (tối đa
// ×1,2 mỗi sự kiện lăn, 0,05–8 lần; 19/11/2026 bỏ nút − + Vừa 1:1 và dòng gợi ý — phóng bằng lăn chuột, Space / 0 vừa khung), kéo di, ◀ ▶ vòng tròn, xoay tay 90° từng trang, bảng Văn bản 38 %, phím M phủ kín cửa sổ (bỏ nút ⤢ 19/11/2026), ⛶ toàn màn
// hình. Phím chỉ khi khung giữ tiêu điểm. Nhớ trạng thái theo `khoa-nho` trong sessionStorage: cùng dòng giữ trang / phóng / vị trí (khi
// cỡ khung không đổi) / góc xoay / bảng văn bản; sang dòng khác → trang đầu CÙNG loại giấy, vừa khung, bỏ xoay tay, đóng bảng văn bản.
// toiO(cột): trang đã đọc ô; có bbox → khung đỏ + phóng vào ô; chỉ y → dải vàng; trang đang xoay tay 90° / 270° → không vẽ, không phóng.
// 19/11/2026 (chuyển từ bản mở rộng Streamlit): nút 📍 bật / tắt toiO (nhớ localStorage `gtdd_theo_o`, mặc định bật); bảng Văn bản dùng
// `loc` của máy chủ (core/loc_thong_tin: mỗi thông tin đưa được vào Excel một dòng, bấm là chép, mục của ô đang chọn tô vàng) — trang
// không có `loc` thì hiện văn bản gốc; lăn chuột / nhấp đúp trong bảng không phóng ảnh.
// 19/11/2026 dùng chung với trang Tiếp nhận: `chiSo` (tùy chọn) = trang đang xem do trang cha giữ, khung báo lại bằng sự kiện `trang`;
// `kieuXoay` 'ngoai' = nút ⟳ phát sự kiện `xoay` (trang cha xoay thật trên máy chủ) và để phím R / Shift + R cho trang cha, 'tat' = không
// xoay; `coVanBan` false = bỏ nút Văn bản (trang chưa OCR). Phóng / vị trí chỉ giữ lại khi cùng dòng và cùng `k` của trang (k đổi khi ảnh
// đổi — xoay, nắn — thì vừa khung lại).
// 22/11/2026 người dùng ("khi tắt chức năng theo ô, ấn vào dòng excel vẫn tự nhảy hình ảnh"): 📍 tắt thì sang dòng khác của CÙNG hồ sơ
// (`idHoSo`) giữ nguyên ảnh như cùng dòng; sang hồ sơ khác vẫn về trang đầu cùng loại giấy. Dòng đổi trước, danh sách trang + vị trí ô của
// dòng đó về sau: trong lúc chờ ảnh đứng yên, ô bấm lúc đó (bấm ô của dòng KHÁC trong lưới) nhớ lại, trang về mới tới ô.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { hienPhim, PHIM_KHUNG_ANH } from '../../api/bang-phim'
import { thongBao } from '../../api/thong-bao'
import { chu } from '../../ngon-ngu'
import { GIAY_THONG_BAO_NGAN, TRE_XOA_DAU_CHEP_ANH_MS } from '../../thoi-gian'
import {
  BUOC_PHONG_ANH, BUOC_THU_ANH, CAO_DAI_DONG, DEM_HOP_O, HE_SO_LAN_ANH_CTRL, HE_SO_LAN_ANH_TOI_DA,
  HE_SO_PHONG_DUP, LE_DAI_DONG, LE_KHUNG_O, PHONG_ANH_TOI_DA, PHONG_ANH_TOI_THIEU, PHONG_TOI_DONG_TOI_DA,
  PHONG_TOI_O_TOI_DA, RONG_HOP_O_TOI_THIEU, TI_LE_CAO_DONG,
} from '../../kich-thuoc'

/** Mục bảng Văn bản (core/loc_thong_tin.loc): ['o', cột, nhãn, giá trị, sao (1 = đọc lại dòng viết tay, 2 = câu biến động)] ·
 *  ['b', [[nhãn ô, giá trị]…]] một dòng bảng nhiều thửa · ['k', nhãn, giá trị] dòng không nhận ra nhãn. */
export type MucLoc = ['o', string, string, string, number] | ['b', [string, string][]] | ['k', string, string]
export interface TrangAnh { k: string; kind: string; label: string; w: number; h: number; text: string; text_focus: string; url: string
  loi?: string; loc?: MucLoc[] | null }
export interface ViTriO { k: string; y?: number; dong?: string; bbox?: number[] }

const props = withDefaults(defineProps<{ trang: TrangAnh[]; idDong: string; khoaNho: string; viTri?: Record<string, ViTriO>; loi?: string
  chiSo?: number; kieuXoay?: 'xem' | 'ngoai' | 'tat'; coVanBan?: boolean; idHoSo?: string }>(),
  { viTri: () => ({}), loi: '', chiSo: undefined, kieuXoay: 'xem', coVanBan: true, idHoSo: '' })
const emit = defineEmits<{ trang: [number]; xoay: [] }>()

const TEN = computed<Record<string, string>>(() => ({ gcn: 'GCN', gt: chu('anh.gt_the') }))
const GOI_Y = { portal: false, ui: { content: 'z-[var(--gtdd-tang-goi-y-anh)]' } } as const        // UTooltip của thanh công cụ (vẽ trong khung — xem template)
const goc = ref<HTMLDivElement | null>(null)
const san = ref<HTMLDivElement | null>(null)
const vanBan = ref<HTMLElement | null>(null)
const i = ref(0)
const s = ref(1)
const tx = ref(0)
const ty = ref(0)
const xoay = ref<Record<string, number>>({})
const moVanBan = ref(false)
const moRong = ref(false)
const toanMan = ref(false)
const dangKeo = ref(false)
const dau = ref<{ k: string; y?: number; dong?: string; b?: number[] } | null>(null)
const cotDau = ref('')                                   // cột của ô vừa bấm (tô mục cùng cột trong bảng Văn bản)
const KHOA_THEO_O = 'gtdd_theo_o'
function docTheoO(): boolean {
  try { return localStorage.getItem(KHOA_THEO_O) !== '0' } catch { return true }
}
const theoO = ref(docTheoO())
const daChep = ref('')                                   // khóa mục vừa chép (nháy xanh)
let kt = ''
let keo: [number, number] | null = null
let choTrang = false                                     // đã sang dòng khác mà trang + vị trí ô của dòng đó chưa về
let oCho = ''                                            // ô bấm trong lúc chờ
let cua = { row: '', hs: '' }                            // dòng, hồ sơ của ảnh đang hiện (trong lúc chờ: vẫn là dòng trước)

interface Nho { row?: string; hs?: string; i?: number; k?: string; kind?: string; s?: number; tx?: number; ty?: number; rot?: Record<string, number>; txt?: boolean; sw?: number; sh?: number }
function docNho(): Nho {
  try { return JSON.parse(sessionStorage.getItem(props.khoaNho) || '{}') as Nho } catch { return {} }
}
/** Trạng thái nhớ còn dùng cho dòng đang mở: cùng dòng, hoặc 📍 tắt và cùng hồ sơ. */
function conGiu(nho: Nho): boolean {
  return nho.row === props.idDong || (!theoO.value && !!props.idHoSo && nho.hs === props.idHoSo)
}
function luu() {
  const p = props.trang[i.value]
  if (!p || !san.value) return
  try {
    sessionStorage.setItem(props.khoaNho, JSON.stringify({ ...cua, i: i.value, k: p.k, kind: p.kind, s: s.value, tx: tx.value, ty: ty.value,
      rot: xoay.value, txt: moVanBan.value, sw: san.value.clientWidth, sh: san.value.clientHeight }))
  } catch { /* trình duyệt chặn lưu */ }
}

const trangHien = computed(() => props.trang[i.value])
// ảnh tải hỏng (máy chủ trả lỗi cho /anh) → chỉ trang đó báo, trang khác vẫn xem được (Q13)
const anhHong = ref<Record<string, boolean>>({})
watch(() => trangHien.value?.url, url => {
  if (!url || anhHong.value[url] !== undefined || typeof Image === 'undefined') return
  const im = new Image()
  im.onerror = () => { anhHong.value = { ...anhHong.value, [url]: true } }
  im.onload = () => { anhHong.value = { ...anhHong.value, [url]: false } }
  im.src = url
}, { immediate: true })
const loiTrang = computed(() => trangHien.value?.loi || (trangHien.value && anhHong.value[trangHien.value.url] ? chu('anh.khong_tai_duoc', { nhan: trangHien.value.label }) : ''))
const goc90 = computed(() => (trangHien.value ? (xoay.value[trangHien.value.k] || 0) % 180 !== 0 : false))
const coLai = computed(() => {
  const p = trangHien.value
  if (!p) return [0, 0] as const
  return goc90.value ? [p.h, p.w] as const : [p.w, p.h] as const
})
const loai = computed(() => [...new Set(props.trang.map(p => p.kind))].map(k => ({ k, n: props.trang.filter(p => p.kind === k).length })))
const toanManDuoc = typeof document !== 'undefined' && !!document.fullscreenEnabled

function fit() {
  const el = san.value
  if (!el || !trangHien.value) return
  const [W, H] = coLai.value
  s.value = Math.min(el.clientWidth / W, el.clientHeight / H)
  tx.value = (el.clientWidth - W * s.value) / 2
  ty.value = (el.clientHeight - H * s.value) / 2
}

function show(j: number, khoiPhuc = false, nho: Nho = {}) {
  const n = props.trang.length
  if (!n) return
  i.value = ((j % n) + n) % n
  const el = san.value
  kt = el ? `${el.clientWidth}x${el.clientHeight}` : ''
  if (khoiPhuc && el && conGiu(nho) && (nho.k === undefined || nho.k === props.trang[i.value]!.k) && nho.sw === el.clientWidth
      && nho.sh === el.clientHeight && typeof nho.s === 'number') {
    s.value = nho.s; tx.value = nho.tx ?? 0; ty.value = nho.ty ?? 0
  } else fit()
  luu()
  if (i.value !== props.chiSo) emit('trang', i.value)
}

// nạp dòng mới / danh sách trang mới
function napDong() {
  const nho = docNho()
  const cung = conGiu(nho)
  cua = { row: props.idDong, hs: props.idHoSo }
  xoay.value = (cung && nho.rot) || {}
  moVanBan.value = cung && !!nho.txt
  dau.value = null
  let j = 0
  if (props.chiSo != null && props.chiSo < props.trang.length) j = props.chiSo
  else if (cung && typeof nho.i === 'number' && nho.i < props.trang.length) j = nho.i
  else {
    const k = props.trang.findIndex(p => p.kind === nho.kind)
    j = k < 0 ? 0 : k
  }
  void nextTick(() => {
    show(j, true, nho)
    const c = oCho
    oCho = ''
    if (c) toiO(c)
  })
}
watch([() => props.idDong, () => props.trang], ([id, trang], [idCu, trangCu]) => {
  if (id !== idCu) oCho = ''
  choTrang = trang === trangCu
  if (choTrang) dau.value = null
  else napDong()
})
watch(() => props.chiSo, j => { if (j != null && j !== i.value && j < props.trang.length) show(j) })

function zoomAt(k: number, mx: number, my: number) {
  const ns = Math.min(Math.max(s.value * k, PHONG_ANH_TOI_THIEU), PHONG_ANH_TOI_DA)
  const r = ns / s.value
  s.value = ns
  tx.value = mx - (mx - tx.value) * r
  ty.value = my - (my - ty.value) * r
  luu()
}
const giua = () => [(san.value?.clientWidth ?? 0) / 2, (san.value?.clientHeight ?? 0) / 2] as const

const hanhDong: Record<string, () => void> = {
  prev: () => show(i.value - 1), next: () => show(i.value + 1),
  in: () => zoomAt(BUOC_PHONG_ANH, ...giua()), out: () => zoomAt(BUOC_THU_ANH, ...giua()),
  fit: () => { fit(); luu() },
  one: () => { const [W, H] = coLai.value; s.value = 1; tx.value = ((san.value?.clientWidth ?? 0) - W) / 2; ty.value = ((san.value?.clientHeight ?? 0) - H) / 2; luu() },
  rot: () => {
    if (props.kieuXoay === 'ngoai') { emit('xoay'); return }
    if (props.kieuXoay === 'tat') return
    const k = trangHien.value!.k; xoay.value = { ...xoay.value, [k]: ((xoay.value[k] || 0) + 90) % 360 }; void nextTick(() => { fit(); luu() }) },
  txt: () => { moVanBan.value = !moVanBan.value; luu() },
  mr: () => { moRong.value = !moRong.value; void nextTick(() => { fit(); luu() }) },
  theo: () => {
    theoO.value = !theoO.value
    try { localStorage.setItem(KHOA_THEO_O, theoO.value ? '1' : '0') } catch { /* chỉ mất phần nhớ */ }
    if (!theoO.value) { dau.value = null; cotDau.value = '' }
  },
  fs: () => {
    if (document.fullscreenElement) void document.exitFullscreen()
    else goc.value?.requestFullscreen().catch(() => thongBao(chu('anh.chan_toan_man'), 'warning'))
  },
}
function bam(a: string) {
  hanhDong[a]!()
  goc.value?.focus()
}
function sangLoai(k: string) {
  show(props.trang.findIndex(p => p.kind === k))
  goc.value?.focus()
}

const PHIM: Record<string, string> = { ArrowLeft: 'prev', ArrowRight: 'next', PageUp: 'prev', PageDown: 'next', '+': 'in', '=': 'in', '-': 'out',
  '0': 'fit', ' ': 'fit', '1': 'one', f: 'fs', F: 'fs', t: 'txt', T: 'txt', r: 'rot', R: 'rot', m: 'mr', M: 'mr' }
function phim(e: KeyboardEvent) {
  if (e.ctrlKey || e.metaKey || e.altKey) return
  let a: string | undefined = PHIM[e.key]
  if ((a === 'rot' && props.kieuXoay !== 'xem') || (a === 'txt' && !props.coVanBan)) a = undefined   // R / Shift + R để trang cha xoay
  if (!a && e.key === 'Escape' && moRong.value && !document.fullscreenElement) { e.preventDefault(); hanhDong.mr!(); return }
  if (a) { e.preventDefault(); hanhDong[a]!() }
}

const LN = Math.log(HE_SO_LAN_ANH_TOI_DA)
function trongVanBan(e: Event): boolean {
  return !!vanBan.value && vanBan.value.contains(e.target as Node)
}
function lan(e: WheelEvent) {
  if (trongVanBan(e)) return                             // lăn trong bảng Văn bản: cuộn bảng, không phóng ảnh
  e.preventDefault()
  const el = san.value!
  const r = el.getBoundingClientRect()
  const d = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? el.clientHeight : 1)
  const m = d * (e.ctrlKey ? HE_SO_LAN_ANH_CTRL : LN / 100)
  zoomAt(Math.exp(-Math.max(-LN, Math.min(LN, m))), e.clientX - r.left, e.clientY - r.top)
}
function xuong(e: PointerEvent) {
  if (vanBan.value && (e.target === vanBan.value || vanBan.value.contains(e.target as Node))) return
  keo = [e.clientX - tx.value, e.clientY - ty.value]
  san.value?.setPointerCapture(e.pointerId)
  dangKeo.value = true
  if (!dangGoNgoai()) goc.value?.focus()
}
/** Đang gõ trong một ô ngoài khung ảnh (form / lưới): kéo ảnh không lấy mất ô đang gõ (18/11/2026 — trước đó kéo ảnh xong gõ số là phóng
 *  ảnh thay vì gõ vào ô). */
function dangGoNgoai(): boolean {
  const a = document.activeElement as HTMLElement | null
  return !!a && !goc.value?.contains(a) && (a.tagName === 'INPUT' || a.tagName === 'TEXTAREA')
}
function giuO(e: MouseEvent) {
  if (dangGoNgoai()) e.preventDefault()                // không cho trình duyệt chuyển tiêu điểm khỏi ô đang gõ
}
function di(e: PointerEvent) {
  if (keo) { tx.value = e.clientX - keo[0]; ty.value = e.clientY - keo[1] }
}
function len() {
  if (keo) { keo = null; dangKeo.value = false; luu() }
}
function dup(e: MouseEvent) {
  if (trongVanBan(e)) return
  const r = san.value!.getBoundingClientRect()
  zoomAt(HE_SO_PHONG_DUP, e.clientX - r.left, e.clientY - r.top)
}

/** Bấm / đưa tiêu điểm vào ô của form → ảnh tới ô (05 mục 3.8 "Bấm ô form → ảnh tới ô"). */
function toiO(cot: string) {
  if (!theoO.value) return                                // nút 📍 đang tắt
  cotDau.value = cot
  if (choTrang) { oCho = cot; return }
  const v = props.viTri[cot]
  if (!v) return
  const j = props.trang.findIndex(p => p.k === v.k)
  if (j < 0) return
  dau.value = { k: v.k, y: v.y, dong: v.dong, b: v.bbox }
  if (j !== i.value) show(j)
  const p = trangHien.value!
  const el = san.value!
  if (xoay.value[p.k]) return                    // xoay tay (kể cả 180°): tọa độ hộp theo ảnh chưa xoay tay — không vẽ, không phóng
  if (Array.isArray(v.bbox)) {
    const b = v.bbox
    const cx = (b[0]! + b[2]!) / 2, cy = (b[1]! + b[3]!) / 2
    s.value = Math.min(PHONG_TOI_O_TOI_DA, el.clientWidth / (Math.max(b[2]! - b[0]! + DEM_HOP_O, RONG_HOP_O_TOI_THIEU) * p.w))
    tx.value = el.clientWidth / 2 - cx * p.w * s.value
    ty.value = el.clientHeight / 2 - cy * p.h * s.value
  } else if (typeof v.y === 'number') {
    s.value = Math.min(PHONG_TOI_DONG_TOI_DA, Math.max(el.clientWidth / p.w, el.clientHeight / (TI_LE_CAO_DONG * p.h)))
    tx.value = (el.clientWidth - p.w * s.value) / 2
    ty.value = el.clientHeight / 2 - v.y * p.h * s.value
  } else return
  luu()
  void nextTick(() => {
    const m = vanBan.value?.querySelector('mark, .vb-to')
    if (m && moVanBan.value) m.scrollIntoView({ block: 'center' })
  })
}
/** Trang gọi một thao tác của khung ảnh mà không đưa tiêu điểm vào khung (18/11/2026 — phím Alt của Rà soát OCR khi đang gõ trong ô):
 *  'prev' / 'next' trang, 'in' / 'out' phóng, 'fit' vừa khung, 'rot' xoay. */
function lam(a: string) {
  hanhDong[a]?.()
}
defineExpose({ toiO, lam })

// dấu trên trang: khung đỏ (bbox) hoặc dải vàng (y); trang xoay tay 90° / 180° / 270° → không vẽ (sửa sai sót nhỏ 180° của bản cũ)
const dauHien = computed(() => {
  const p = trangHien.value
  const d = dau.value
  if (!p || !d || d.k !== p.k || (xoay.value[p.k] || 0) !== 0) return null
  if (Array.isArray(d.b)) {
    const b = d.b, e = LE_KHUNG_O
    return { loai: 'o', style: { left: `${(b[0]! - e) * p.w}px`, top: `${(b[1]! - e) * p.h}px`, width: `${(b[2]! - b[0]! + 2 * e) * p.w}px`,
      height: `${(b[3]! - b[1]! + 2 * e) * p.h}px` } }
  }
  if (typeof d.y === 'number') return { loai: 'vet', style: { top: `${(d.y - LE_DAI_DONG) * p.h}px`, height: `${CAO_DAI_DONG * p.h}px` } }
  return null
})
// bảng văn bản: phần đầu ★ dòng viết tay, dòng khớp ô đang chọn tô vàng — dựng bằng đoạn văn bản (không v-html)
const doanVanBan = computed(() => {
  const p = trangHien.value
  if (!p) return [] as { chu: string; to?: boolean }[]
  const t = p.text || chu('anh.khong_co_text')
  const d = dau.value
  if (d && d.k === p.k && d.dong) {
    const vt = t.indexOf(d.dong)
    if (vt >= 0) return [{ chu: t.slice(0, vt) }, { chu: d.dong, to: true }, { chu: t.slice(vt + d.dong.length) }]
  }
  return [{ chu: t }]
})

/** Bấm một mục bảng Văn bản: chép giá trị (đang bôi chọn chữ thì không chép đè). */
function chep(v: string, khoaMuc: string) {
  if ((window.getSelection?.()?.toString().length ?? 0) > 1) return
  // 19/11/2026 người dùng ("tắt bớt toast không cần thiết"): chép được thì chỉ nháy xanh mục, không báo nổi; chỉ báo khi không chép được
  const bao = (ok: boolean) => {
    if (ok) { daChep.value = khoaMuc; setTimeout(() => { if (daChep.value === khoaMuc) daChep.value = '' }, TRE_XOA_DAU_CHEP_ANH_MS) }
    else thongBao(chu('anh.khong_chep_duoc', { chu: v }), 'warning', GIAY_THONG_BAO_NGAN)
  }
  if (!navigator.clipboard?.writeText) { bao(false); return }
  navigator.clipboard.writeText(v).then(() => bao(true), () => bao(false))
}

function doiCo() {
  const el = san.value
  if (!el) return
  const c = `${el.clientWidth}x${el.clientHeight}`
  if (!document.fullscreenElement && c !== kt) { kt = c; fit() }
}
let ro: ResizeObserver | null = null
function doiToanMan() {
  toanMan.value = !!document.fullscreenElement
  void nextTick(() => { fit(); luu() })
}
onMounted(() => {
  if (san.value && typeof ResizeObserver !== 'undefined') { ro = new ResizeObserver(doiCo); ro.observe(san.value) }
  document.addEventListener('fullscreenchange', doiToanMan)
  napDong()
})
onBeforeUnmount(() => { ro?.disconnect(); document.removeEventListener('fullscreenchange', doiToanMan) })
</script>

<template>
  <div ref="goc" class="gtdd-anh" :class="{ 'gtdd-anh--mo-rong': moRong }" tabindex="0" @keydown="phim">
    <div class="gtdd-anh__thanh">
      <!-- 28/11/2026: nút UButton + gợi ý UTooltip (kèm phím UKbd) thay <button title>; gợi ý vẽ trong khung (:portal="false") để vẫn
           hiện khi khung đang toàn màn hình (requestFullscreen chỉ hiện phần tử con của khung), lớp token để nằm trên vùng ảnh -->
      <span class="flex gap-0.5">
        <UTooltip v-for="x in loai" :key="x.k" :text="chu('anh.xem_loai', { loai: TEN[x.k] ?? x.k })" v-bind="GOI_Y">
          <UButton class="loai" :class="{ on: trangHien?.kind === x.k }" size="xs" color="neutral" variant="solid"
                   @click="sangLoai(x.k)">{{ TEN[x.k] ?? x.k.toUpperCase() }} · {{ chu('anh.so_trang', { so: x.n }) }}</UButton>
        </UTooltip>
      </span>
      <UTooltip :text="chu('anh.trang_truoc')" :kbds="PHIM_KHUNG_ANH.lat.slice(0, 1)" v-bind="GOI_Y">
        <UButton size="xs" color="neutral" variant="solid" :aria-label="chu('anh.trang_truoc')" @click="bam('prev')">◀</UButton>
      </UTooltip>
      <span class="nhan" :class="{ gt: trangHien?.kind === 'gt' }">{{ trangHien?.label }}</span>
      <UTooltip :text="chu('anh.trang_sau')" :kbds="PHIM_KHUNG_ANH.lat.slice(1)" v-bind="GOI_Y">
        <UButton size="xs" color="neutral" variant="solid" :aria-label="chu('anh.trang_sau')" @click="bam('next')">▶</UButton>
      </UTooltip>
      <UTooltip v-if="kieuXoay !== 'tat'" :text="chu('anh.xoay_90')" :kbds="hienPhim(PHIM_KHUNG_ANH.xoay)" v-bind="GOI_Y">
        <UButton size="xs" color="neutral" variant="solid" :aria-label="chu('anh.xoay_90')" @click="bam('rot')">⟳</UButton>
      </UTooltip>
      <UTooltip v-if="coVanBan" :text="theoO ? chu('anh.theo_o_bat_mo_ta') : chu('anh.theo_o_tat_mo_ta')"
                v-bind="GOI_Y">
        <UButton :class="{ on: theoO }" size="xs" color="neutral" variant="solid" :aria-label="theoO ? chu('anh.theo_o_bat') : chu('anh.theo_o_tat')"
                 @click="bam('theo')">📍</UButton>
      </UTooltip>
      <UTooltip v-if="coVanBan" :text="chu('anh.van_ban_ocr')" :kbds="hienPhim(PHIM_KHUNG_ANH.van_ban)" v-bind="GOI_Y">
        <UButton size="xs" color="neutral" variant="solid" @click="bam('txt')">{{ chu('anh.van_ban') }}</UButton>
      </UTooltip>
      <UTooltip v-if="toanManDuoc" :text="chu('anh.toan_man')" :kbds="hienPhim(PHIM_KHUNG_ANH.toan_man)" v-bind="GOI_Y">
        <UButton size="xs" color="neutral" variant="solid" :aria-label="chu('anh.toan_man')" @click="bam('fs')">⛶</UButton>
      </UTooltip>
    </div>
    <div v-if="loi" class="gtdd-anh__trong loi">{{ loi }}</div>
    <div v-else-if="!trang.length" class="gtdd-anh__trong">{{ chu('anh.khong_co_anh') }}</div>
    <div v-show="trang.length && !loi" ref="san" class="gtdd-anh__san" :class="{ keo: dangKeo }" @wheel="lan" @pointerdown="xuong" @mousedown="giuO"
         @pointermove="di" @pointerup="len" @pointercancel="len" @dblclick="dup">
      <div v-if="trangHien" class="hop" :style="{ width: `${coLai[0]}px`, height: `${coLai[1]}px`, transform: `translate(${tx}px,${ty}px) scale(${s})` }">
        <div class="anh" :style="{ width: `${trangHien.w}px`, height: `${trangHien.h}px`, left: `${(coLai[0] - trangHien.w) / 2}px`,
                                   top: `${(coLai[1] - trangHien.h) / 2}px`, transform: `rotate(${xoay[trangHien.k] || 0}deg)`,
                                   backgroundImage: `url(&quot;${trangHien.url}&quot;)` }" />
        <div v-if="dauHien?.loai === 'vet'" class="vet" :style="dauHien.style" />
        <div v-if="dauHien?.loai === 'o'" class="o" :style="dauHien.style" />
      </div>
      <div v-if="loiTrang" class="loi-trang">{{ loiTrang }}</div>
      <div v-if="moVanBan && trangHien?.loc" ref="vanBan" class="van-ban vb-gon">
        <div class="vb-dau">{{ chu('anh.thong_tin_excel') }}</div>
        <template v-for="(x, j) in trangHien.loc" :key="j">
          <div v-if="x[0] === 'o'" class="vb-dong" :class="{ 'vb-bd': x[4] === 2, 'vb-to': !!x[1] && x[1] === cotDau, 'vb-chep': daChep === `${j}` }"
               @click="chep(x[3], `${j}`)">
            <span class="vb-nhan"><b v-if="x[1]">{{ x[1] }}</b><template v-if="x[1]"> · </template>{{ x[2] }}<template v-if="x[4] === 1"> ★</template></span>
            <span class="vb-gt">{{ x[3] }}</span>
          </div>
          <div v-else-if="x[0] === 'b'" class="vb-hang">
            <span v-for="(o, m) in x[1]" :key="m" class="vb-o" :class="{ 'vb-chep': daChep === `${j}.${m}` }" :title="o[0]"
                  @click="chep(o[1], `${j}.${m}`)"><i v-if="o[0].includes(' · ')">{{ o[0].split(' · ')[0] }}</i>{{ o[1] }}</span>
          </div>
          <div v-else class="vb-dong vb-khac" :class="{ 'vb-chep': daChep === `${j}` }" @click="chep(x[2], `${j}`)">
            <span v-if="x[1]" class="vb-nhan">{{ x[1] }}</span><span class="vb-gt">{{ x[2] }}</span>
          </div>
        </template>
        <div v-if="!trangHien.loc.length" class="vb-dau">{{ chu('anh.khong_thong_tin_excel') }}</div>
      </div>
      <pre v-else-if="moVanBan" ref="vanBan" class="van-ban"><template v-if="trangHien?.text_focus"><b>{{ chu('anh.doc_lai_viet_tay') }}</b>
{{ trangHien.text_focus }}

</template><template v-for="(d, j) in doanVanBan" :key="j"><mark v-if="d.to">{{ d.chu }}</mark><template v-else>{{ d.chu }}</template></template></pre>
    </div>
  </div>
</template>

<style scoped>
.gtdd-anh { display: flex; flex-direction: column; height: var(--gtdd-khoang-100-phan-tram); min-height: var(--gtdd-khoang-0); background: var(--gtdd-anh-nen-khung); border-radius: var(--gtdd-bo-goc-lon); overflow: hidden; outline: none;
  font: var(--gtdd-co-chu-13) var(--gtdd-phong-he-thong); }
.gtdd-anh:focus-within .gtdd-anh__thanh { box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-am-2) var(--gtdd-anh-vien-tieu-diem); }
.gtdd-anh--mo-rong { position: fixed; inset: var(--gtdd-khoang-0); z-index: var(--gtdd-tang-anh-mo-rong); border-radius: var(--gtdd-khoang-0); }
.gtdd-anh__thanh { display: flex; flex-wrap: wrap; gap: var(--gtdd-khoang-4); align-items: center; padding: var(--gtdd-khoang-4) var(--gtdd-khoang-6); background: var(--gtdd-anh-nen-thanh); color: var(--gtdd-anh-chu-thanh); }
.gtdd-anh__thanh button { background: var(--gtdd-anh-nen-nut); color: var(--gtdd-anh-chu-nut); border: var(--gtdd-khoang-0); border-radius: var(--gtdd-bo-goc-4); padding: var(--gtdd-khoang-3) var(--gtdd-khoang-9); cursor: pointer; font-size: var(--gtdd-co-chu-13);
  font-weight: var(--gtdd-dam-400); }
.gtdd-anh__thanh button:hover { background: var(--gtdd-anh-nut-re); }
.gtdd-anh__thanh button.loai { background: var(--gtdd-anh-nut-loai); opacity: var(--gtdd-do-mo-75); }
.gtdd-anh__thanh button.loai.on, .gtdd-anh__thanh button.on { background: var(--gtdd-anh-nut-bat); opacity: var(--gtdd-do-mo-100); }
.nhan { margin: var(--gtdd-khoang-0) var(--gtdd-khoang-6); font-weight: var(--gtdd-dam-600); min-width: var(--gtdd-nhan-anh-rong-toi-thieu); text-align: center; }
.nhan.gt { color: var(--gtdd-anh-chu-nhan-gt); }
.gtdd-anh__trong { color: var(--gtdd-anh-chu-trong); padding: var(--gtdd-khoang-24); text-align: center; }
.gtdd-anh__trong.loi { color: var(--gtdd-anh-chu-loi); }
.loi-trang { position: absolute; left: var(--gtdd-khoang-12); right: var(--gtdd-khoang-12); top: var(--gtdd-khoang-12); padding: var(--gtdd-khoang-8) var(--gtdd-khoang-10);border-radius: var(--gtdd-bo-goc); background: var(--gtdd-anh-nen-loi-trang);
  color: var(--gtdd-anh-chu-loi-trang); font-size: var(--gtdd-co-chu-13); pointer-events: none; }
.gtdd-anh__san { flex: var(--gtdd-gian-1); position: relative; overflow: hidden; cursor: grab; touch-action: none; background: var(--gtdd-anh-nen-san); min-height: var(--gtdd-khoang-0); }
.gtdd-anh__san.keo { cursor: grabbing; }
.hop { position: absolute; left: var(--gtdd-khoang-0); top: var(--gtdd-khoang-0); transform-origin: var(--gtdd-khoang-0) var(--gtdd-khoang-0); will-change: transform; }
.anh { position: absolute; transform-origin: center center; background: var(--gtdd-anh-nen-trang) center / var(--gtdd-khoang-100-phan-tram) var(--gtdd-khoang-100-phan-tram) no-repeat; }
.vet { position: absolute; left: var(--gtdd-khoang-0); right: var(--gtdd-khoang-0); background: var(--gtdd-anh-nen-vet); border-top: var(--gtdd-khoang-2) solid var(--gtdd-mau-canh-vang); border-bottom: var(--gtdd-khoang-2) solid var(--gtdd-mau-canh-vang);
  pointer-events: none; }
.o { position: absolute; border: var(--gtdd-khoang-3) solid var(--gtdd-anh-vien-o); border-radius: var(--gtdd-bo-goc-3); box-shadow: var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-2) var(--gtdd-anh-bong-o); pointer-events: none; }
.van-ban { position: absolute; right: var(--gtdd-khoang-0); top: var(--gtdd-khoang-0); bottom: var(--gtdd-khoang-0); width: var(--gtdd-khoang-38-phan-tram); overflow: auto; background: var(--gtdd-anh-nen-van-ban); color: var(--gtdd-anh-chu-van-ban); margin: var(--gtdd-khoang-0);
  padding: var(--gtdd-khoang-8); white-space: pre-wrap; word-break: break-word; font: var(--gtdd-co-chu-12) var(--gtdd-phong-mono); border-left: var(--gtdd-khoang-1) solid var(--gtdd-anh-vien-van-ban); cursor: auto; }
.van-ban b { color: var(--gtdd-anh-chu-van-ban-noi); }
.van-ban mark { background: var(--gtdd-anh-nen-to); color: var(--gtdd-anh-chu-van-ban); }
/* bảng Văn bản gọn: mỗi thông tin một dòng, bấm là chép */
.vb-gon { white-space: normal; overscroll-behavior: contain; padding: var(--gtdd-khoang-6) var(--gtdd-khoang-6) var(--gtdd-khoang-16); font: var(--gtdd-co-chu-14)/var(--gtdd-dong-1-35) var(--gtdd-phong-he-thong); color: var(--gtdd-anh-chu-van-ban); }
.vb-dau { font-size: var(--gtdd-co-chu-12); color: var(--gtdd-chu-phu); padding: var(--gtdd-khoang-2) var(--gtdd-khoang-6) var(--gtdd-khoang-6); }
.vb-dong { display: flex; gap: var(--gtdd-khoang-8); align-items: baseline; padding: var(--gtdd-khoang-5) var(--gtdd-khoang-6); border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-anh-vien-dong-van-ban); border-radius: var(--gtdd-bo-goc-4); cursor: pointer; }
.vb-dong:hover, .vb-o:hover { background: var(--gtdd-anh-nen-re-dong); }
.vb-nhan { flex: var(--gtdd-khong-gian-tu-nhien); max-width: var(--gtdd-khoang-46-phan-tram); font-size: var(--gtdd-co-chu-12); color: var(--gtdd-chu-phu); }
.vb-nhan b, .vb-o i { color: var(--gtdd-anh-chu-nhan); font-weight: var(--gtdd-dam-600); font-style: normal; }
.vb-gt { flex: var(--gtdd-gian-tu-nhien); min-width: var(--gtdd-khoang-0); overflow-wrap: anywhere; font-weight: var(--gtdd-dam-600); }
.vb-khac .vb-gt { font-weight: var(--gtdd-dam-400); font-size: var(--gtdd-co-chu-13); }
.vb-bd { margin-left: var(--gtdd-khoang-16); }
.vb-hang { display: flex; flex-wrap: wrap; gap: var(--gtdd-khoang-4); padding: var(--gtdd-khoang-5) var(--gtdd-khoang-6); border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-anh-vien-dong-van-ban); }
.vb-o { padding: var(--gtdd-khoang-2) var(--gtdd-khoang-8); border: var(--gtdd-khoang-1) solid var(--gtdd-anh-vien-o-van-ban); border-radius: var(--gtdd-bo-goc-10); background: var(--gtdd-anh-nen-o-van-ban); font-weight: var(--gtdd-dam-600); cursor: pointer; }
.vb-o i { font-size: var(--gtdd-co-chu-12); margin-right: var(--gtdd-khoang-4); }
.vb-to { background: var(--gtdd-anh-nen-to); }
.vb-dong.vb-chep, .vb-o.vb-chep { background: var(--gtdd-anh-nen-da-chep); }
</style>
