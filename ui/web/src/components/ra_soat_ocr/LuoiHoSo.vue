<script setup lang="ts">
// Lưới sửa cả hồ sơ của chế độ Bảng trang Rà soát OCR (18/11/2026): kiểu sheet Excel như lưới thửa trang Nhập đơn, cuộn ngang (cột STT
// + ID ghim trái), kiểu Ngang / Dọc (`doc`: mỗi dòng hồ sơ một cột). Lưới chỉ phát `sua(ID, cột, giá trị)` mỗi lần gõ và `chon(ID, cột)`
// khi vào ô; bản nháp do trang giữ. Thêm / xóa dòng phát `them(ID)` / `xoa([ID…])`, trang gọi máy chủ. Phím, vùng nhiều ô, dán khối,
// thao tác cột và lịch sử từng đợt yêu cầu: docs/giao-dien.md, mục Chế độ Bảng của trang Rà soát OCR. Cột nhớ trên máy: `cot-luoi.ts`;
// hoàn tác: `hoan-tac-luoi.ts`; logic thuần của bảng: `bang-ho-so.ts`.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import OChonLuoi from './OChonLuoi.vue'
import { thongBao } from '../../api/thong-bao'
import { khop, PHIM_RA_SOAT_LUOI } from '../../api/bang-phim'
import { useBatPhim } from '../../api/phim-trang'
import { dongTaiY, huongRoiO, laKhoiDan, tachDan } from '../nhap_don/bo-cuc'
import { bienVung, chonKhiBam, danVaoLuoi, doiChoCot, laNhieuO, moRongVung, ngayHien, ngayLuu, oCuaVung, tsvDong, type DongBang, type VungO } from './bang-ho-so'
import { chuanNgay } from './ra-soat'
import { RONG_DONG_DOC, RONG_TEN_DOC, rongChu, useCotLuoi, type KhoaRongDoc } from './cot-luoi'
import { taoHoanTac, type OLuoi } from './hoan-tac-luoi'

export interface CotLuoi {
  khoa: string
  nhan: string
  rong: number                   // px
  luaChon?: { value: string; label: string }[] | null      // ô chọn gõ được (nhãn theo ngôn ngữ, giá trị giữ nguyên)
  ngay?: boolean                 // ô ngày D: bảng giữ yyyy-mm-dd, ô gõ / hiện dd/mm/yyyy
  danNgay?: boolean              // ô J: dán ngày kiểu khác → dd/mm/yyyy (như form)
  so?: boolean                   // ô số (diện tích): bàn phím số trên máy cảm ứng
  ghim?: boolean                 // ghim trái cạnh cột ID khi cuộn ngang (một cột)
  goiY?: string                  // tooltip tiêu đề
}

const props = defineProps<{
  cot: CotLuoi[]; dong: DongBang[]
  khoaO: Set<string>             // 'ID|cột' chỉ đọc
  oCanh: Set<string>             // 'ID|cột' tô cam (dòng cùng thửa khác dòng đầu)
  daSua: Set<string>             // 'ID|cột' khác bảng (chưa Lưu) — tô vàng
  oCanXem?: Set<string>          // 'ID|cột' cần xem theo RapidOCR (CN-8, can-xem.ts) — dấu góc trái dưới
  dauSua?: Map<string, string>   // 'ID|cột' đã có người sửa (máy chủ trung tâm) → chú thích; góc ô có dấu xanh
  coLichSu?: boolean             // menu chuột phải của dòng có mục Lịch sử dòng
  nhoRong?: string               // khóa localStorage nhớ độ rộng cột kéo tay
  doc?: boolean                  // kiểu Dọc: mỗi dòng hồ sơ một cột (xem đầu file)
}>()
const emit = defineEmits<{ sua: [id: string, cot: string, v: string]; chon: [id: string, cot: string]; them: [id: string]; xoa: [ids: string[]]; lichSu: [id: string] }>()

// ---- cột đang hiện (thứ tự kéo + bỏ cột ẩn) và độ rộng kéo tay, nhớ trên máy
const cl = useCotLuoi(() => props.cot, () => props.nhoRong)
const { boCot, datBoCot, cotHien, cotAn, thuTuDu, rongCot, rongTenDoc, rongDongDoc, datRong, luuRong, keoRongKhoa } = cl

const COT_TT = '_tt', COT_GC = '_gc'
function gt(d: DongBang, c: string): string {
  return c === COT_TT ? d.f.tt : c === COT_GC ? d.f.gc : d.f.o[c] ?? ''
}
const khoa = (d: DongBang, c: string) => `${d.id}|${c}`
const khoaCot = (d: DongBang, c: string) => props.khoaO.has(khoa(d, c))

const bang = ref<HTMLTableElement | null>(null)
const oDang = ref<{ dong: number; cot: string } | null>(null)
const dien = ref<{ tu: number; den: number; cot: string } | null>(null)
const dongLuoi = () => [...(bang.value?.tBodies[0]?.rows ?? [])]

// ---- giá trị lúc vào ô (Esc trả về, hoàn tác) + ngăn hoàn tác
function gtTheoId(id: string, c: string): string | null {
  const d = props.dong.find(x => x.id === id)
  return d ? gt(d, c) : null
}
const ht = taoHoanTac(gtTheoId, (id, c, v) => emit('sua', id, c, v))
/** Ô vừa rời đã đổi so với lúc vào → một bước hoàn tác. */
const chotLuc = ht.chot
/** Trang ghi một bước hoàn tác (giá trị CŨ của các ô sắp đổi — Đồng bộ thửa, Alt + 1–3). */
const ghiHoanTac = (cu: OLuoi[]) => ht.ghi(cu)
function hoanTacBuoc() {
  if (!ht.lui()) thongBao(chu('rslh.khong_hoan_tac'), 'info', 2)
}
defineExpose({ ghiHoanTac })
/** Sửa nhiều ô một lần (Ctrl + D, kéo ô vuông, dán khối): ghi một bước hoàn tác rồi phát `sua`. */
const suaNhieu = ht.suaNhieu

function vao(i: number, c: string) {
  chotLuc()
  chon.value = []
  vung.value = null
  oDang.value = { dong: i, cot: c }
  ht.nho(props.dong[i]!.id, c, gt(props.dong[i]!, c))
  emit('chon', props.dong[i]!.id, c)
}
function roiLuoi(e: FocusEvent) {
  if (!dien.value && !bang.value?.contains(e.relatedTarget as Node | null)) {
    oDang.value = null
    vung.value = null
    chotLuc()
  }
}
/** Đưa tiêu điểm vào ô (dòng, cột) và bôi đen cả ô — như Excel: gõ là thay. */
function vaoO(i: number, c: string) {
  void nextTick(() => {
    const o = bang.value?.querySelector<HTMLInputElement>(`td[data-dong="${i}"][data-cot="${c}"] input`)
    o?.focus()
    o?.select()
  })
}
/** Cột có ô sửa được kế cột `c` của dòng `i` về phía `huong`; hết hàng → null. */
function cotKe(i: number, c: string, huong: 1 | -1): string | null {
  const ds = cotHien.value.map(x => x.khoa)
  for (let j = ds.indexOf(c) + huong; j >= 0 && j < ds.length; j += huong) if (!khoaCot(props.dong[i]!, ds[j]!)) return ds[j]!
  return null
}
/** Dòng hồ sơ có ô cột `c` sửa được kế dòng `i` về phía `huong` (kiểu Dọc: ← → ở mép ô); hết → null. */
function dongKe(i: number, c: string, huong: 1 | -1): number | null {
  for (let j = i + huong; j >= 0 && j < props.dong.length; j += huong) if (!khoaCot(props.dong[j]!, c)) return j
  return null
}
/** Kiểu Dọc: khối ô nhìn thấy (hàng = cột Excel) ↔ khối theo dòng hồ sơ — đổi chiều mảng hai chiều. */
function doiChieu(k: string[][]): string[][] {
  const n = Math.max(0, ...k.map(h => h.length))
  return Array.from({ length: n }, (_, j) => k.map(h => h[j] ?? ''))
}
function chep(tu: number, den: number, c: string) {
  const v = gt(props.dong[tu]!, c)
  const ds: [string, string, string][] = []
  for (let i = Math.min(tu, den); i <= Math.max(tu, den); i++) {
    const d = props.dong[i]!
    if (i !== tu && !khoaCot(d, c)) ds.push([d.id, c, v])
  }
  chotLuc()
  suaNhieu(ds)
  datLuc()
}
/** Ô đầu / cuối có thể sửa của lưới (Ctrl + Home / Ctrl + End). */
function oBien(cuoi: boolean): [number, string] | null {
  const dsCot = cotHien.value.map(x => x.khoa)
  const dsDong = props.dong.map((_, i) => i)
  for (const i of cuoi ? dsDong.reverse() : dsDong)
    for (const c of cuoi ? [...dsCot].reverse() : dsCot) if (!khoaCot(props.dong[i]!, c)) return [i, c]
  return null
}
// ---- vùng nhiều ô: ô neo + ô cuối (chỉ số dòng / cột của lưới)
const vung = ref<VungO | null>(null)
const bien = computed(() => (laNhieuO(vung.value) ? bienVung(vung.value) : null))
const chiSoCot = (c: string) => cotHien.value.findIndex(x => x.khoa === c)
const trongVung = (i: number, j: number) => { const b = bien.value; return !!b && i >= b.d0 && i <= b.d1 && j >= b.c0 && j <= b.c1 }
const oVung = () => (bien.value ? oCuaVung(bien.value, props.dong.map(d => d.id), cotHien.value.map(x => x.khoa)) : [])
/** Giá trị ghi bảng của chữ `v` ở cột `k`: ô D → yyyy-mm-dd (sai thì giữ chữ), ô J → dd/mm/yyyy như form. */
function giaTriGhi(k: string, v: string): string {
  const ck = cotHien.value.find(x => x.khoa === k)
  if (ck?.ngay) return ngayLuu(v, chuanNgay) ?? v
  if (ck?.danNgay) return chuanNgay(v) ?? v
  return v
}
/** Điền một giá trị vào mọi ô sửa được của vùng (Ctrl + Enter, Ctrl + V một ô, Delete = ''). */
function dienVung(v: string) {
  goNgay.value = null
  chotLuc()
  suaNhieu(oVung().flat().filter(([id, k]) => !props.khoaO.has(`${id}|${k}`)).map(([id, k]) => [id, k, v === '' ? '' : giaTriGhi(k, v)]))
  datLuc()
}
/** Sau khi lưới tự ghi nhiều ô: giá trị lúc vào của ô đang gõ theo giá trị mới (Esc / hoàn tác không trả về giá trị trước thao tác). */
function datLuc() {
  if (oDang.value) ht.nho(props.dong[oDang.value.dong]!.id, oDang.value.cot, gt(props.dong[oDang.value.dong]!, oDang.value.cot))
}
function chepVung() {
  const khoi = oVung().map(h => h.map(([id, k]) => {
    const v = gtTheoId(id, k) ?? ''
    return cotHien.value.find(x => x.khoa === k)?.ngay ? ngayHien(v) : v
  }))
  const tsv = tsvDong(props.doc ? doiChieu(khoi) : khoi)
  void navigator.clipboard?.writeText(tsv)              // 19/11/2026: chép được thì không báo nổi
    .catch(() => thongBao(chu('rslh.khong_chep'), 'warning'))
}
/** Ctrl + D có vùng nhiều dòng: mỗi cột của vùng chép ô dòng đầu vùng xuống các dòng dưới. */
function chepXuongVung() {
  const hang = oVung()
  const dau = hang[0] ?? []
  chotLuc()
  suaNhieu(hang.slice(1).flatMap(h => h.filter(([id, k]) => !props.khoaO.has(`${id}|${k}`))
    .map(([id, k]): [string, string, string] => [id, k, gtTheoId(dau.find(([, kd]) => kd === k)![0], k) ?? ''])))
  datLuc()
}
// kéo chuột qua các ô / Shift + bấm
let keoTu: { i: number; j: number } | null = null
const dangKeoVung = ref(false)
function bamO(e: PointerEvent, i: number, c: string) {
  if (e.button !== 0 || (e.target as HTMLElement).closest('.rs-nam, .o-chon__ds')) return
  const j = chiSoCot(c)
  if (e.shiftKey && oDang.value && !(oDang.value.dong === i && oDang.value.cot === c)) {
    e.preventDefault()                                  // giữ ô đang gõ làm ô neo (không đưa tiêu điểm sang ô bấm)
    const neo = vung.value ?? { neoD: oDang.value.dong, neoC: chiSoCot(oDang.value.cot), d: i, c: j }
    vung.value = { neoD: neo.neoD, neoC: neo.neoC, d: i, c: j }
    return
  }
  vung.value = null
  keoTu = { i, j }
}
function keoQuaO(e: PointerEvent, i: number, c: string) {
  if (!keoTu || !(e.buttons & 1)) return
  const j = chiSoCot(c)
  if (!vung.value && keoTu.i === i && keoTu.j === j) return
  vung.value = { neoD: keoTu.i, neoC: keoTu.j, d: i, c: j }
  dangKeoVung.value = true
  window.getSelection()?.removeAllRanges()
}
function thaKeoO() { keoTu = null; dangKeoVung.value = false }
// ---- ô ngày D: gõ chữ, rời ô mới đổi thành yyyy-mm-dd
const goNgay = ref<{ id: string; cot: string; v: string } | null>(null)
function chuNgay(d: DongBang, c: string): string {
  return goNgay.value?.id === d.id && goNgay.value.cot === c ? goNgay.value.v : ngayHien(gt(d, c))
}
function chotNgay() {
  const g = goNgay.value
  if (!g) return
  goNgay.value = null
  const v = ngayLuu(g.v, chuanNgay)
  if (v === null) { thongBao(chu('rslh.ngay_sai', { ngay: g.v }), 'warning'); return }
  if (v !== gtTheoId(g.id, g.cot)) emit('sua', g.id, g.cot, v)
}
// ---- Ctrl + V khối ô từ Excel; ô J dán ngày kiểu khác → dd/mm/yyyy
function dan(e: ClipboardEvent, i: number, c: string) {
  const chuDan = e.clipboardData?.getData('text/plain') ?? ''  // chuDan, không phải chu() của ngon-ngu (#1046)
  const tach = tachDan(chuDan)
  const khoi = props.doc && laKhoiDan(tach) ? doiChieu(tach) : tach
  const cot = cotHien.value.find(x => x.khoa === c)
  const b = bien.value
  if (b && !laKhoiDan(khoi)) {                          // một giá trị dán vào vùng: điền cả vùng
    e.preventDefault()
    dienVung(chuDan.trim())
    return
  }
  if (b) { i = b.d0; c = cotHien.value[b.c0]!.khoa }        // khối dán vào vùng: dán từ góc trên trái vùng
  if (!laKhoiDan(khoi)) {
    if (cot?.danNgay || cot?.ngay) {
      const t = e.target as HTMLInputElement
      const a = t.selectionStart ?? t.value.length, b = t.selectionEnd ?? a
      const kq = chuanNgay(t.value.slice(0, a) + chuDan.trim() + t.value.slice(b))
      if (!kq) return
      e.preventDefault()
      if (cot.ngay) { goNgay.value = null; emit('sua', props.dong[i]!.id, c, ngayLuu(kq, chuanNgay)!) }
      else emit('sua', props.dong[i]!.id, c, kq)
    }
    return
  }
  e.preventDefault()
  goNgay.value = null
  const ghi = danVaoLuoi(khoi, props.dong.map(d => d.id), cotHien.value.map(x => x.khoa), i, c, (id, k) => props.khoaO.has(`${id}|${k}`))
    .map(([id, k, v]): [string, string, string] => [id, k, giaTriGhi(k, v)])
  chotLuc()
  suaNhieu(ghi)
  const thua = khoi.length - (props.dong.length - i)
  if (thua > 0) thongBao(chu('rslh.dan_thua', { tong: khoi.length, con: props.dong.length - i, thua }), 'warning', 8)
  datLuc()
}
function phim(e: KeyboardEvent, i: number, c: string) {
  if (e.isComposing || e.defaultPrevented) return       // đang gõ dấu tiếng Việt: Enter là chốt chữ; ô chọn đã dùng phím (danh sách mở)
  const ctrl = (e.ctrlKey || e.metaKey) && !e.altKey
  const o0 = e.target as HTMLInputElement
  const b = bien.value
  if (e.shiftKey && !ctrl && !e.altKey && e.key.startsWith('Arrow')) {   // Shift + mũi tên: mở rộng vùng từ ô đang gõ
    const doc = e.key === 'ArrowUp' || e.key === 'ArrowDown'
    const caO = !o0.value || (o0.selectionStart === 0 && o0.selectionEnd === o0.value.length)
    if (doc || b || caO) {                              // ← → khi đang bôi một phần chữ: để ô chọn chữ như thường
      e.preventDefault()
      const v = vung.value ?? { neoD: i, neoC: chiSoCot(c), d: i, c: chiSoCot(c) }
      const doc0 = e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0
      const ngang0 = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
      vung.value = props.doc ? moRongVung(v, ngang0, doc0, props.dong.length, cotHien.value.length)       // kiểu Dọc: ← → đổi dòng, ↑ ↓ đổi cột
        : moRongVung(v, doc0, ngang0, props.dong.length, cotHien.value.length)
      return
    }
  }
  if (b) {
    if (ctrl && !e.shiftKey && e.key.toLowerCase() === 'c') { e.preventDefault(); chepVung(); return }
    if (ctrl && !e.shiftKey && e.key === 'Enter') {     // gõ một giá trị rồi Ctrl + Enter: điền cả vùng (không Lưu)
      e.preventDefault()
      e.stopPropagation()
      const v = goNgay.value && goNgay.value.cot === c ? goNgay.value.v : o0.value
      if (cotHien.value.find(x => x.khoa === c)?.ngay && v.trim() && ngayLuu(v, chuanNgay) === null) {
        thongBao(chu('rslh.ngay_sai', { ngay: v }), 'warning')
        return
      }
      dienVung(v)
      return
    }
    if (ctrl && !e.shiftKey && e.key.toLowerCase() === 'd' && b.d1 > b.d0) { e.preventDefault(); chepXuongVung(); return }
    if (e.key === 'Delete' && !ctrl && !e.shiftKey && !e.altKey) { e.preventDefault(); dienVung(''); return }
    if (e.key === 'Escape' && !ctrl && !e.altKey) { e.preventDefault(); vung.value = null; return }
  }
  if (ctrl && !e.shiftKey && e.key.toLowerCase() === 'd') {
    e.preventDefault()                                  // trình duyệt: Ctrl / ⌘ + D = đánh dấu trang
    chotNgay()
    if (i > 0) chep(i - 1, i, c)
    return
  }
  if (ctrl && !e.shiftKey && e.key.toLowerCase() === 'z') {
    e.preventDefault()
    goNgay.value = null
    hoanTacBuoc()
    void nextTick(() => (e.target as HTMLInputElement).select?.())
    return
  }
  if (ctrl && (e.key === 'Home' || e.key === 'End')) {
    e.preventDefault()
    const b = oBien(e.key === 'End')
    if (b) vaoO(b[0], b[1])
    return
  }
  if (e.key === ' ' && e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault()                                  // Shift + Space: chọn dòng (Excel) — rời ô để Delete / Ctrl + C dùng cho dòng
    const id = props.dong[i]!.id
    ;(e.target as HTMLElement).blur()
    oDang.value = null
    ;({ chon: chon.value, neo } = chonKhiBam(ids(), [], null, ids().indexOf(id), 'mot'))
    return
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return        // Ctrl + Enter = Lưu của trang
  const o = e.target as HTMLInputElement
  if (e.key === 'Escape') {                             // trả ô về giá trị lúc vào
    e.preventDefault()
    goNgay.value = null
    ht.traO(props.dong[i]!.id, c)
    void nextTick(() => o.select?.())
    return
  }
  if (e.key === 'F2') {                                 // con trỏ về cuối ô (sửa tiếp, không thay cả ô)
    e.preventDefault()
    const n = o.value?.length ?? 0
    o.setSelectionRange?.(n, n)
    return
  }
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.shiftKey && o.tagName === 'INPUT') {
    const ngang = huongRoiO(e.key, o.selectionStart, o.selectionEnd, o.value.length)
    if (props.doc) {                                    // kiểu Dọc: sang dòng hồ sơ bên cạnh, cùng cột Excel
      const j = ngang ? dongKe(i, c, ngang) : null
      if (j === null) return
      e.preventDefault()
      vung.value = null
      vaoO(j, c)
      return
    }
    const ke = ngang ? cotKe(i, c, ngang) : null
    if (!ke) return
    e.preventDefault()
    vung.value = null
    vaoO(i, ke)
    return
  }
  const huong = e.key === 'ArrowDown' || (e.key === 'Enter' && !e.shiftKey) ? 1 : e.key === 'ArrowUp' || (e.key === 'Enter' && e.shiftKey) ? -1 : 0
  if (props.doc) {                                      // kiểu Dọc: sang cột Excel kế, cùng dòng hồ sơ
    const ke = huong ? cotKe(i, c, huong) : null
    if (!ke) return
    e.preventDefault()
    vung.value = null
    vaoO(i, ke)
    return
  }
  const j = i + huong
  if (!huong || j < 0 || j >= props.dong.length) return
  e.preventDefault()
  vung.value = null
  vaoO(j, c)
}
function seDien(i: number, c: string): boolean {
  const d = dien.value
  return !!d && d.cot === c && i !== d.tu && i >= Math.min(d.tu, d.den) && i <= Math.max(d.tu, d.den)
}
function batDauDien(i: number, c: string, e: PointerEvent) {
  if (e.button !== 0) return
  const nam = e.currentTarget as HTMLElement
  nam.setPointerCapture?.(e.pointerId)
  dien.value = { tu: i, den: i, cot: c }
  const di = (ev: PointerEvent) => {
    if (!dien.value) return
    const den = props.doc                               // kiểu Dọc: dòng hồ sơ là cột — theo mép phải đầu cột
      ? dongTaiY([...(bang.value?.tHead?.rows[0]?.cells ?? [])].slice(1).map(x => x.getBoundingClientRect().right), ev.clientX)
      : dongTaiY(dongLuoi().map(r => r.getBoundingClientRect().bottom), ev.clientY)
    dien.value = { ...dien.value, den }
  }
  const xong = (ev: PointerEvent) => {
    nam.removeEventListener('pointermove', di)
    nam.removeEventListener('pointerup', xong)
    nam.removeEventListener('pointercancel', xong)
    const d = dien.value
    dien.value = null
    if (d && ev.type === 'pointerup') chep(d.tu, d.den, d.cot)
  }
  nam.addEventListener('pointermove', di)
  nam.addEventListener('pointerup', xong)
  nam.addEventListener('pointercancel', xong)
}
// ---- độ rộng cột: vừa nội dung (nhấp đúp mép tiêu đề), kéo mép đổi độ rộng (cot-luoi.ts)
const chuO = (d: DongBang, c: CotLuoi) => (c.ngay ? ngayHien(gt(d, c.khoa)) : gt(d, c.khoa))
function vuaNoiDung(c: CotLuoi) {
  datRong(c.khoa, rongChu([c.nhan, ...props.dong.map(d => chuO(d, c))]) + 22)
  luuRong()
}
function vuaNoiDungDoc(k: KhoaRongDoc) {
  datRong(k, (k === RONG_TEN_DOC ? rongChu(cotHien.value.map(c => c.nhan))
    : rongChu(props.dong.flatMap((d, i) => [`${i + 1} · ${d.id}`, ...cotHien.value.map(c => chuO(d, c))]))) + 22)
  luuRong()
}
function keoRong(c: CotLuoi, e: PointerEvent) { keoRongKhoa(c.khoa, rongCot(c), e) }
// ---- kéo tiêu đề đổi chỗ cột (kiểu Ngang: kéo ngang tiêu đề cột; kiểu Dọc: kéo dọc ô tên cột ở đầu hàng)
const keoCot = ref<{ k: string; den: string | null } | null>(null)
function batDauKeoCot(e: PointerEvent, k: string) {
  if (e.button !== 0 || (e.target as HTMLElement).closest('.rs-keo-rong')) return
  const x0 = e.clientX, y0 = e.clientY
  let dang = false
  const di = (ev: PointerEvent) => {
    if (!dang && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 6) return
    dang = true
    window.getSelection()?.removeAllRanges()
    let den: string | null = null
    for (const el of bang.value?.querySelectorAll<HTMLElement>('[data-dau-cot]') ?? []) {
      const r = el.getBoundingClientRect()
      if (props.doc ? ev.clientY < r.top + r.height / 2 : ev.clientX < r.left + r.width / 2) { den = el.dataset.dauCot ?? null; break }
    }
    keoCot.value = { k, den }
  }
  const xong = () => {
    window.removeEventListener('pointermove', di)
    window.removeEventListener('pointerup', xong)
    const kc = keoCot.value
    keoCot.value = null
    if (!dang || !kc || kc.den === k) return
    vung.value = null
    datBoCot({ ...boCot.value, thu_tu: doiChoCot(thuTuDu(), k, kc.den) })
  }
  window.addEventListener('pointermove', di)
  window.addEventListener('pointerup', xong)
}
// ---- ẩn / hiện lại cột
function anCot(k: string) {
  if (cotHien.value.length <= 1) return
  if (oDang.value?.cot === k) oDang.value = null
  vung.value = null
  cl.an(k)
}
function hienCot(k: string | null) {
  vung.value = null
  cl.hien(k)
}
function datLaiCot() {
  vung.value = null
  cl.datLai()
}
/** Menu chuột phải ở tiêu đề cột. */
const mucCot = (c: CotLuoi | null, vua: () => void) => [
  [
    ...(c ? [{ label: chu('rslh.an_cot', { nhan: c.nhan }), icon: bieuTuong('visibility_off'), disabled: cotHien.value.length <= 1, onSelect: () => anCot(c.khoa) }] : []),
    ...(cotAn.value.length ? [{ label: chu('rslh.hien_cot_an', { so: cotAn.value.length }), icon: bieuTuong('visibility'),
      children: [[...cotAn.value.map(x => ({ label: x.nhan, onSelect: () => hienCot(x.khoa) }))], [{ label: chu('rslh.hien_tat_ca'), onSelect: () => hienCot(null) }]] }] : []),
  ],
  [{ label: chu('rslh.vua_noi_dung'), onSelect: vua }, { label: chu('rslh.dat_lai_cot'), icon: bieuTuong('restart_alt'), onSelect: datLaiCot }],
]
const NAM_O = computed(() => chu(props.doc ? 'rslh.nam_doc' : 'rslh.nam_ngang'))
// ---- chọn dòng ở ô STT / ID: bấm, kéo, Shift, Ctrl / ⌘ (như số dòng của Excel)
const chon = ref<string[]>([])
const daChon = computed(() => new Set(chon.value))
let neo: number | null = null
let dangKeo = false
const ids = () => props.dong.map(d => d.id)
watch(() => props.dong.map(d => d.id).join('|'), (moi, cu) => {       // dòng đã xóa / sang hồ sơ khác → bỏ khỏi chọn
  if (moi.split('|')[0] !== cu?.split('|')[0]) ht.boHet()              // sang hồ sơ khác: hoàn tác không mang theo
  const co = new Set(ids())
  vung.value = null
  chon.value = chon.value.filter(x => co.has(x))
  if (!chon.value.length) neo = null
})
function bamDong(e: PointerEvent, i: number) {
  if (e.button !== 0) return
  e.preventDefault()                                    // không bôi chữ, không đưa tiêu điểm vào ô
  ;(document.activeElement as HTMLElement | null)?.blur?.()
  oDang.value = null
  vung.value = null
  const kieu = e.shiftKey ? 'vung' : e.ctrlKey || e.metaKey ? 'doi' : 'mot'
  ;({ chon: chon.value, neo } = chonKhiBam(ids(), chon.value, neo, i, kieu))
  dangKeo = kieu !== 'doi'
}
function keoQua(i: number) {
  if (dangKeo) ({ chon: chon.value, neo } = chonKhiBam(ids(), chon.value, neo, i, 'vung'))
}
function thaKeo() { dangKeo = false }
/** Chuột phải vào dòng chưa chọn → chọn riêng dòng đó (như Excel). */
function chuotPhai(i: number) {
  if (!daChon.value.has(props.dong[i]!.id)) ({ chon: chon.value, neo } = chonKhiBam(ids(), chon.value, neo, i, 'mot'))
}
function phimTrang(e: KeyboardEvent) {
  const t = e.target as HTMLElement | null
  if (t?.closest?.('input, textarea, [contenteditable="true"], [role="combobox"], [role="dialog"], [role="menu"]')) return
  if (khop(e, PHIM_RA_SOAT_LUOI.chep_dong) && chon.value.length && !window.getSelection()?.toString()) {
    e.preventDefault()                                  // chép các dòng đã chọn (TSV — dán vào Excel)
    const co = new Set(chon.value)
    const tsv = tsvDong(props.dong.filter(d => co.has(d.id)).map(d => cotHien.value.map(c => (c.ngay ? ngayHien(gt(d, c.khoa)) : gt(d, c.khoa)))))
    void navigator.clipboard?.writeText(tsv)          // 19/11/2026: chép được thì không báo nổi
      .catch(() => thongBao(chu('rslh.khong_chep'), 'warning'))
    return
  }
  if (khop(e, PHIM_RA_SOAT_LUOI.hoan_tac) && ht.co() && bang.value?.isConnected) {
    e.preventDefault()
    hoanTacBuoc()
    return
  }
  if (e.key !== 'Delete' || !chon.value.length || e.ctrlKey || e.metaKey || e.altKey) return
  e.preventDefault()
  emit('xoa', [...chon.value])
}
onMounted(() => { window.addEventListener('pointerup', thaKeo); window.addEventListener('pointerup', thaKeoO) })
onBeforeUnmount(() => { window.removeEventListener('pointerup', thaKeo); window.removeEventListener('pointerup', thaKeoO) })
useBatPhim(phimTrang)
// menu chuột phải ở ô STT / ID của dòng (như lưới Nhập đơn)
const mucDong = (d: DongBang) => {
  const nhieu = daChon.value.has(d.id) && chon.value.length > 1
  return [
    { label: chu('rslh.them_dong'), icon: bieuTuong('add'), onSelect: () => emit('them', d.id) },
    ...(props.coLichSu ? [{ label: chu('rslh.lich_su_dong'), icon: bieuTuong('lich_su'), onSelect: () => emit('lichSu', d.id) }] : []),
    { label: nhieu ? chu('rslh.xoa_dong_chon', { so: chon.value.length }) : chu('rslh.xoa_dong'), icon: bieuTuong('delete'), color: 'error' as const,
      onSelect: () => emit('xoa', nhieu ? [...chon.value] : [d.id]) },
  ]
}
</script>

<template>
  <div class="rs-luoi-khung">
    <!-- kiểu Dọc: mỗi cột Excel một hàng, mỗi dòng hồ sơ một cột -->
    <table v-if="doc" ref="bang" class="rs-luoi rs-luoi--doc" :class="{ 'rs-luoi--dien': dien, 'rs-luoi--keo-vung': dangKeoVung }" @focusout="roiLuoi">
      <colgroup>
        <col :style="{ width: `${rongTenDoc}px` }"><col v-for="d in dong" :key="d.id" :style="{ width: `${rongDongDoc}px` }">
      </colgroup>
      <thead>
        <tr>
          <UContextMenu :items="mucCot(null, () => vuaNoiDungDoc(RONG_TEN_DOC))">
            <th class="rs-ten">{{ chu('rslh.cot') }}<button v-if="cotAn.length" type="button" class="rs-cot-an" :title="chu('rslh.cot_an', { so: cotAn.length })"
                    @click="hienCot(null)">+{{ cotAn.length }}</button><span class="rs-keo-rong" :title="chu('rslh.keo_rong')"
                    @pointerdown="keoRongKhoa(RONG_TEN_DOC, rongTenDoc, $event)" @dblclick="vuaNoiDungDoc(RONG_TEN_DOC)" /></th>
          </UContextMenu>
          <UContextMenu v-for="(d, i) in dong" :key="d.id" :items="mucDong(d)">
            <th class="rs-dau-dong" :class="{ 'rs-dong-chon': daChon.has(d.id), 'rs-cot-dang': oDang?.dong === i }" :title="`${d.id} — ${chu('rslh.goi_y_stt')}`"
                @pointerdown="bamDong($event, i)" @pointerenter="keoQua(i)" @contextmenu="chuotPhai(i)">{{ i + 1 }} · {{ d.id }}<span class="rs-keo-rong"
                :title="chu('rslh.keo_rong_dong')" @pointerdown="keoRongKhoa(RONG_DONG_DOC, rongDongDoc, $event)"
                @dblclick="vuaNoiDungDoc(RONG_DONG_DOC)" /></th>
          </UContextMenu>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(c, j) in cotHien" :key="c.khoa">
          <UContextMenu :items="mucCot(c, () => vuaNoiDungDoc(RONG_TEN_DOC))">
            <th class="rs-ten rs-dau-cot" :data-dau-cot="c.khoa" :title="`${c.goiY || c.nhan} — ${chu('rslh.goi_y_tieu_de')}`"
                :class="{ 'rs-cot-dang': oDang?.cot === c.khoa, 'rs-cot-dang-keo': keoCot?.k === c.khoa, 'rs-tha-truoc': keoCot && keoCot.den === c.khoa }"
                @pointerdown="batDauKeoCot($event, c.khoa)">{{ c.nhan }}</th>
          </UContextMenu>
          <td v-for="(d, i) in dong" :key="d.id" :data-cot="c.khoa" :data-dong="i"
              :class="{ 'rs-khoa': khoaCot(d, c.khoa), 'rs-da-sua': daSua.has(khoa(d, c.khoa)), 'rs-canh': oCanh.has(khoa(d, c.khoa)),
                        'rs-se-dien': seDien(i, c.khoa), 'rs-o-dang': oDang?.dong === i && oDang.cot === c.khoa, 'rs-vung': trongVung(i, j),
                        'rs-o-dong-chon': daChon.has(d.id), 'rs-nguoi-sua': dauSua?.has(khoa(d, c.khoa)), 'rs-can-xem': oCanXem?.has(khoa(d, c.khoa)) }" :title="dauSua?.get(khoa(d, c.khoa))"
              @focusin="vao(i, c.khoa)" @keydown="phim($event, i, c.khoa)" @paste="dan($event, i, c.khoa)"
              @pointerdown="bamO($event, i, c.khoa)" @pointerenter="keoQuaO($event, i, c.khoa)">
            <span v-if="khoaCot(d, c.khoa)" class="rs-chu">{{ c.ngay ? ngayHien(gt(d, c.khoa)) : gt(d, c.khoa) }}</span>
            <input v-else-if="c.ngay" :value="chuNgay(d, c.khoa)" :aria-label="c.nhan" :placeholder="chu('rslh.ngay_placeholder')" inputmode="numeric"
                   @input="goNgay = { id: d.id, cot: c.khoa, v: ($event.target as HTMLInputElement).value }" @blur="chotNgay">
            <OChonLuoi v-else-if="c.luaChon" :model-value="gt(d, c.khoa)" :items="c.luaChon" :aria-label="c.nhan" :giu-con-tro="c.khoa === 'I'"
                   @update:model-value="(v: string) => emit('sua', d.id, c.khoa, v)" />
            <input v-else :value="gt(d, c.khoa)" :aria-label="c.nhan" :inputmode="c.so ? 'decimal' : undefined"
                   @input="emit('sua', d.id, c.khoa, ($event.target as HTMLInputElement).value)">
            <span v-if="oDang?.dong === i && oDang.cot === c.khoa && !khoaCot(d, c.khoa)" class="rs-nam" :title="NAM_O"
                  @pointerdown.prevent="batDauDien(i, c.khoa, $event)" />
          </td>
        </tr>
      </tbody>
    </table>
    <table v-else ref="bang" class="rs-luoi" :class="{ 'rs-luoi--dien': dien, 'rs-luoi--keo-vung': dangKeoVung }" @focusout="roiLuoi">
      <colgroup>
        <col style="width: var(--gtdd-khoang-40)"><col style="width: var(--gtdd-khoang-76)"><col v-for="c in cotHien" :key="c.khoa" :style="{ width: `${rongCot(c)}px` }">
      </colgroup>
      <thead>
        <tr>
          <th class="rs-stt">{{ chu('bang.stt') }}</th>
          <th class="rs-id">ID<button v-if="cotAn.length" type="button" class="rs-cot-an" :title="chu('rslh.cot_an', { so: cotAn.length })"
                  @click="hienCot(null)">+{{ cotAn.length }}</button></th>
          <UContextMenu v-for="c in cotHien" :key="c.khoa" :items="mucCot(c, () => vuaNoiDung(c))">
            <th class="rs-dau-cot" :data-dau-cot="c.khoa" :title="`${c.goiY || c.nhan} — ${chu('rslh.goi_y_tieu_de')}`"
                :class="{ 'rs-ghim': c.ghim, 'rs-cot-dang': oDang?.cot === c.khoa, 'rs-cot-dang-keo': keoCot?.k === c.khoa,
                          'rs-tha-truoc': keoCot && keoCot.den === c.khoa }"
                @pointerdown="batDauKeoCot($event, c.khoa)">{{ c.nhan }}<span class="rs-keo-rong" :title="chu('rslh.keo_rong')"
                @pointerdown="keoRong(c, $event)" @dblclick="vuaNoiDung(c)" /></th>
          </UContextMenu>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(d, i) in dong" :key="d.id" :class="{ 'rs-dong-chon': daChon.has(d.id) }">
          <UContextMenu :items="mucDong(d)">
            <td class="rs-stt rs-dau-dong" :title="chu('rslh.goi_y_stt')" @pointerdown="bamDong($event, i)" @pointerenter="keoQua(i)"
                @contextmenu="chuotPhai(i)">{{ i + 1 }}</td>
          </UContextMenu>
          <UContextMenu :items="mucDong(d)">
            <td class="rs-id rs-dau-dong" :title="`${d.id} — ${chu('rslh.goi_y_stt')}`" @pointerdown="bamDong($event, i)" @pointerenter="keoQua(i)"
                @contextmenu="chuotPhai(i)">{{ d.id }}</td>
          </UContextMenu>
          <td v-for="(c, j) in cotHien" :key="c.khoa" :data-cot="c.khoa" :data-dong="i"
              :class="{ 'rs-khoa': khoaCot(d, c.khoa), 'rs-da-sua': daSua.has(khoa(d, c.khoa)), 'rs-canh': oCanh.has(khoa(d, c.khoa)),
                        'rs-se-dien': seDien(i, c.khoa), 'rs-o-dang': oDang?.dong === i && oDang.cot === c.khoa, 'rs-ghim': c.ghim,
                        'rs-vung': trongVung(i, j), 'rs-nguoi-sua': dauSua?.has(khoa(d, c.khoa)), 'rs-can-xem': oCanXem?.has(khoa(d, c.khoa)) }" :title="dauSua?.get(khoa(d, c.khoa))"
              @focusin="vao(i, c.khoa)" @keydown="phim($event, i, c.khoa)" @paste="dan($event, i, c.khoa)"
              @pointerdown="bamO($event, i, c.khoa)" @pointerenter="keoQuaO($event, i, c.khoa)">
            <span v-if="khoaCot(d, c.khoa)" class="rs-chu">{{ c.ngay ? ngayHien(gt(d, c.khoa)) : gt(d, c.khoa) }}</span>
            <input v-else-if="c.ngay" :value="chuNgay(d, c.khoa)" :aria-label="c.nhan" :placeholder="chu('rslh.ngay_placeholder')" inputmode="numeric"
                   @input="goNgay = { id: d.id, cot: c.khoa, v: ($event.target as HTMLInputElement).value }" @blur="chotNgay">
            <OChonLuoi v-else-if="c.luaChon" :model-value="gt(d, c.khoa)" :items="c.luaChon" :aria-label="c.nhan" :giu-con-tro="c.khoa === 'I'"
                   @update:model-value="(v: string) => emit('sua', d.id, c.khoa, v)" />
            <input v-else :value="gt(d, c.khoa)" :aria-label="c.nhan" :inputmode="c.so ? 'decimal' : undefined"
                   @input="emit('sua', d.id, c.khoa, ($event.target as HTMLInputElement).value)">
            <span v-if="oDang?.dong === i && oDang.cot === c.khoa && !khoaCot(d, c.khoa)" class="rs-nam" :title="NAM_O"
                  @pointerdown.prevent="batDauDien(i, c.khoa, $event)" />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
/* Kiểu sheet Excel như lưới thửa trang Nhập đơn (.gtdd-bang-thua): viền phải / dưới ở ô, viền trên / trái ở bảng → bo bốn góc. */
.rs-luoi-khung { flex: var(--gtdd-gian-day); min-height: var(--gtdd-khoang-0); overflow: auto; }
.rs-luoi { table-layout: fixed; width: max-content; border-collapse: separate; border-spacing: var(--gtdd-khoang-0); font-size: var(--gtdd-co-chu-13);
  border: solid var(--gtdd-vien-luoi-dam); border-width: var(--gtdd-khoang-1) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1); border-radius: var(--gtdd-bo-goc); }
.rs-luoi th, .rs-luoi td { border: solid var(--gtdd-vien-luoi); border-width: var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-khoang-1) var(--gtdd-khoang-0); }
.rs-luoi tr > :last-child { border-right-color: var(--gtdd-vien-luoi-dam); }
.rs-luoi tbody tr:last-child td { border-bottom-color: var(--gtdd-vien-luoi-dam); }
.rs-luoi thead th:first-child { border-top-left-radius: var(--gtdd-bo-goc-7); }
.rs-luoi thead th:last-child { border-top-right-radius: var(--gtdd-bo-goc-7); }
.rs-luoi tbody tr:last-child td:first-child { border-bottom-left-radius: var(--gtdd-bo-goc-7); }
.rs-luoi tbody tr:last-child td:last-child { border-bottom-right-radius: var(--gtdd-bo-goc-7); }
.rs-luoi th { position: sticky; top: var(--gtdd-khoang-0); z-index: var(--gtdd-tang-luoi-tieu-de); height: var(--gtdd-khoang-30); padding: var(--gtdd-khoang-3) var(--gtdd-khoang-5); background: var(--gtdd-nen-phu); text-align: left;
  font-weight: var(--gtdd-dam-500); font-size: var(--gtdd-co-chu-12); line-height: var(--gtdd-dong-1-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi td { position: relative; height: var(--gtdd-khoang-32); padding: var(--gtdd-khoang-0); vertical-align: top; background: var(--gtdd-nen); }
/* cột STT + ID ghim trái khi cuộn ngang */
.rs-luoi .rs-stt { position: sticky; left: var(--gtdd-khoang-0); z-index: var(--gtdd-tang-luoi-cot-ghim); padding: var(--gtdd-khoang-0); background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu);
  text-align: center; font-size: var(--gtdd-co-chu-12); line-height: var(--gtdd-khoang-32); font-variant-numeric: tabular-nums; }
.rs-luoi .rs-id { position: sticky; left: var(--gtdd-khoang-40); z-index: var(--gtdd-tang-luoi-cot-ghim); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5);; background: var(--gtdd-nen-phu); line-height: var(--gtdd-khoang-32);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi th.rs-stt, .rs-luoi th.rs-id { z-index: var(--gtdd-tang-luoi-tieu-de-ghim); color: inherit; line-height: var(--gtdd-dong-1-2); }
.rs-luoi td > input { display: block; width: var(--gtdd-khoang-100-phan-tram); height: var(--gtdd-khoang-31); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5); border: var(--gtdd-khoang-0); outline: var(--gtdd-khoang-0); background: transparent; font: inherit; }
.rs-luoi .rs-chu { display: block; padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5); line-height: var(--gtdd-khoang-31); color: var(--gtdd-chu-phu); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi td.rs-khoa { background: var(--gtdd-nen-o-khoa); }
.rs-luoi td.rs-da-sua { background: var(--gtdd-nen-o-da-sua); }
.rs-luoi td.rs-canh { background: var(--gtdd-nen-o-canh); box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-vien-o-canh); }
/* ô đã có người sửa (Lịch sử): góc phải trên có dấu xanh như ghi chú ô của Excel */
.rs-luoi td.rs-nguoi-sua::after { content: ''; position: absolute; top: var(--gtdd-khoang-0); right: var(--gtdd-khoang-0); border: var(--gtdd-khoang-4) solid; border-color: var(--gtdd-mau-nguoi-sua) var(--gtdd-mau-nguoi-sua) transparent transparent;
  pointer-events: none; }
/* ô "cần xem" theo RapidOCR (CN-8, cờ TO_O_CAN_XEM): góc trái dưới có dấu màu cảnh báo của chủ đề */
.rs-luoi td.rs-can-xem::before { content: ''; position: absolute; left: var(--gtdd-khoang-0); bottom: var(--gtdd-khoang-0); border: var(--gtdd-khoang-5) solid;
  border-color: transparent transparent var(--ui-warning) var(--ui-warning); pointer-events: none; }
.rs-luoi td.rs-o-dang { box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-2) var(--gtdd-chinh); }
.rs-luoi td.rs-se-dien { background: var(--gtdd-nen-o-se-dien); box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-vien-o-se-dien); }
/* cột ghim (Họ tên) cạnh ID; tiêu đề cột đang gõ tô đậm; tay kéo độ rộng ở mép phải tiêu đề */
.rs-luoi .rs-ghim { position: sticky; left: var(--gtdd-khoang-116); z-index: var(--gtdd-tang-luoi-cot-ghim); box-shadow: inset var(--gtdd-khoang-am-1) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-vien-luoi-dam); }
.rs-luoi th.rs-ghim { z-index: var(--gtdd-tang-luoi-tieu-de-ghim); }
.rs-luoi th.rs-cot-dang { background: var(--gtdd-nen-cot-dang); color: var(--gtdd-chu-cot-dang); }
.rs-luoi .rs-keo-rong { position: absolute; top: var(--gtdd-khoang-0); right: var(--gtdd-khoang-0); z-index: var(--gtdd-tang-luoi-cot-ghim); width: var(--gtdd-khoang-6); height: var(--gtdd-khoang-100-phan-tram); cursor: col-resize; }
.rs-luoi .rs-keo-rong:hover { background: var(--gtdd-chinh); opacity: var(--gtdd-do-mo-50); }
/* tiêu đề cột kéo đổi chỗ được; cột đang kéo mờ, chỗ thả có vạch xanh (kiểu Ngang: trái, kiểu Dọc: trên); nút "+n" hiện lại cột ẩn */
.rs-luoi .rs-dau-cot { cursor: grab; user-select: none; }
.rs-luoi .rs-cot-dang-keo { opacity: var(--gtdd-do-mo-45); }
.rs-luoi:not(.rs-luoi--doc) .rs-tha-truoc { box-shadow: inset var(--gtdd-khoang-3) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-chinh); }
.rs-luoi--doc .rs-tha-truoc { box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-3) var(--gtdd-khoang-0) var(--gtdd-chinh); }
.rs-luoi .rs-cot-an { margin-left: var(--gtdd-khoang-6); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5); border-radius: var(--gtdd-bo-goc); background: var(--gtdd-nen-chip-cot-an); color: var(--gtdd-chu-chip-cot-an); font-size: var(--gtdd-co-chu-12); line-height: var(--gtdd-khoang-16); cursor: pointer; }
/* dòng đang chọn (để xóa): đầu dòng xanh đậm, các ô xanh nhạt — ô đã sửa / lệch giữ màu vàng / cam */
.rs-luoi .rs-dau-dong { cursor: pointer; user-select: none; }
.rs-luoi tr.rs-dong-chon > td { background: var(--gtdd-nen-dong-chon); }
.rs-luoi tr.rs-dong-chon > td.rs-dau-dong { background: var(--gtdd-nen-dau-dong-chon); color: var(--gtdd-chu-dau-dong-chon); }
.rs-luoi tr.rs-dong-chon > td.rs-da-sua { background: var(--gtdd-nen-o-da-sua); }
.rs-luoi tr.rs-dong-chon > td.rs-canh { background: var(--gtdd-nen-o-canh); }
/* vùng nhiều ô (kéo / Shift): nền xanh như Excel, kể cả ô đã sửa / ô khóa; đang kéo vùng thì không bôi chữ */
.rs-luoi td.rs-vung, .rs-luoi tr.rs-dong-chon > td.rs-vung { background: var(--gtdd-nen-vung-chon); }
.rs-luoi--keo-vung, .rs-luoi--keo-vung :deep(*) { user-select: none; }
/* ô vuông kéo để chép (fill handle của Excel) ở góc phải dưới ô đang gõ */
.rs-luoi .rs-nam { position: absolute; right: var(--gtdd-khoang-am-4); bottom: var(--gtdd-khoang-am-4); z-index: var(--gtdd-tang-luoi-nam); box-sizing: border-box; width: var(--gtdd-khoang-9); height: var(--gtdd-khoang-9);
  border: var(--gtdd-khoang-1-5) solid var(--gtdd-vien-nam-chep); background: var(--gtdd-chinh); cursor: crosshair; touch-action: none; }
.rs-luoi--dien, .rs-luoi--dien :deep(*) { cursor: crosshair !important; user-select: none; }
/* kiểu Dọc: cột tên (cột Excel) ghim trái, đầu cột dòng hồ sơ ghim trên; dòng hồ sơ đang chọn tô xanh cả cột */
.rs-luoi--doc .rs-ten { position: sticky; left: var(--gtdd-khoang-0); z-index: var(--gtdd-tang-luoi-cot-ghim); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-6); background: var(--gtdd-nen-phu); font-weight: var(--gtdd-dam-500); font-size: var(--gtdd-co-chu-12);
  line-height: var(--gtdd-dong-1-2); text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; box-shadow: inset var(--gtdd-khoang-am-1) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-vien-luoi-dam); }
.rs-luoi--doc thead .rs-ten { z-index: var(--gtdd-tang-luoi-tieu-de-ghim); }
.rs-luoi--doc tbody th { height: var(--gtdd-khoang-32); border: solid var(--gtdd-vien-luoi); border-width: var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-khoang-1) var(--gtdd-khoang-0); }
.rs-luoi--doc th.rs-dau-dong.rs-dong-chon { background: var(--gtdd-nen-dau-dong-chon); color: var(--gtdd-chu-dau-dong-chon); }
.rs-luoi--doc td.rs-o-dong-chon { background: var(--gtdd-nen-dong-chon); }
.rs-luoi--doc td.rs-o-dong-chon.rs-da-sua { background: var(--gtdd-nen-o-da-sua); }
.rs-luoi--doc td.rs-o-dong-chon.rs-canh { background: var(--gtdd-nen-o-canh); }
.rs-luoi--doc td.rs-vung { background: var(--gtdd-nen-vung-chon); }
/* ô chọn trong lưới: không viền riêng; mũi tên ▾ chỉ hiện ở ô đang gõ */
.rs-luoi :deep(.o-chon .o-chon__o) { height: var(--gtdd-khoang-31); border: var(--gtdd-khoang-0); border-radius: var(--gtdd-khoang-0); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-5);; font-size: var(--gtdd-co-chu-13); background: transparent; }
.rs-luoi :deep(.o-chon .o-chon__o:focus) { box-shadow: none; padding-right: var(--gtdd-khoang-16);; }
.rs-luoi :deep(.o-chon__mui) { display: none; right: var(--gtdd-khoang-4); }
.rs-luoi td.rs-o-dang :deep(.o-chon__mui) { display: block; }
/* Màn cảm ứng (#1049 đợt 2 còn thiếu): ô nhập / ô chọn cao 40 px cho dễ chạm (ô bảng 41 = ô nhập 40 + viền dưới 1). */
@media (pointer: coarse) {
  .rs-luoi td { height: var(--gtdd-khoang-41); }
  .rs-luoi td > input, .rs-luoi :deep(.o-chon .o-chon__o) { height: var(--gtdd-khoang-40); }
  .rs-luoi .rs-chu, .rs-luoi .rs-stt, .rs-luoi .rs-id { line-height: var(--gtdd-khoang-40); }
  .rs-luoi--doc tbody th { height: var(--gtdd-khoang-41); }
}
</style>
