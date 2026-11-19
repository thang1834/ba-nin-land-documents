<script setup lang="ts">
// Lưới sửa cả hồ sơ của chế độ Bảng trang Rà soát OCR (18/11/2026, người dùng: "cái bảng nó kiểu như excel của bên nhập đơn đăng ký
// ấy") — cùng kiểu lưới nhiều thửa của trang Nhập đơn (pages/nhap_don.vue): ô liền nhau viền mảnh, tiêu đề + cột STT nền xám, ô nhập
// không viền riêng, ô đang gõ viền đậm; Enter / ↓ sang dòng kế cùng cột, Shift+Enter / ↑ dòng trước; ← → sang ô bên cạnh khi con trỏ
// chữ đã ở mép ô hoặc cả ô đang bôi đen (vào ô bằng phím thì bôi đen cả ô); Ctrl + D chép ô phía trên; ô vuông ở góc ô đang gõ kéo
// xuống / lên để chép giá trị ô đó sang các dòng khác. Ô có danh mục là ô chọn gõ được (OChon), ô D gõ dd/mm/yyyy (xem dưới).
// Khác lưới Nhập đơn: hồ sơ có ~30 cột nên lưới cuộn ngang (cột rộng theo px, cột STT + ID ghim trái, tiêu đề ghim trên). Lưới chỉ phát
// `sua(ID, cột, giá trị)` mỗi lần gõ và `chon(ID, cột)` khi vào ô; bản nháp do trang giữ. Chuột phải vào ô STT / ID của dòng: menu Thêm
// dòng / Xóa dòng như Excel (phát `them(ID)` / `xoa([ID…])` — trang gọi máy chủ; dòng mới vào cuối hồ sơ). Chọn nhiều dòng để xóa cùng
// lúc (18/11/2026, "có thể bôi đen nhiều dòng để xoá cùng lúc"): bấm ô STT / ID chọn dòng, kéo dọc cột STT / ID hoặc Shift + bấm chọn
// một đoạn, Ctrl / ⌘ + bấm thêm / bỏ một dòng (bang-ho-so.chonKhiBam); dòng chọn tô xanh; chuột phải → Xóa n dòng đã chọn, hoặc phím
// Delete khi không gõ trong ô. Vào một ô để gõ thì bỏ chọn.
// Gõ như Excel thêm (18/11/2026, người dùng: "cải thiện phần nhập dạng grid này như excel" → "Làm cả 3 đợt"): Ctrl + V một khối ô chép
// từ Excel trải sang phải / xuống (chỉ các dòng đang có, bỏ ô khóa — bang-ho-so.danVaoLuoi); ô chọn (OChon `luoi`) không tự xổ khi vào
// ô bằng phím, Enter / ↑ ↓ đổi dòng như ô thường, bấm chuột vào ô hoặc Alt + ↓ xổ danh sách; ô D gõ 30072003 / 30/7/2003 (ô chữ, hiện dd/mm/yyyy, lưu yyyy-mm-dd khi rời
// ô); ô J dán ngày kiểu khác thành dd/mm/yyyy như form; Esc trả ô về giá trị lúc vào; Ctrl + Z hoàn tác (ô vừa gõ, Ctrl + D, kéo ô vuông,
// dán khối, Đồng bộ thửa — trang gọi `ghiHoanTac`); Shift + Space chọn dòng đang gõ, Ctrl + C chép các dòng đã chọn (TSV dán vào Excel);
// F2 đưa con trỏ về cuối ô; Ctrl + Home / Ctrl + End tới ô đầu / cuối. Tiêu đề cột đang gõ tô đậm; cột `ghim` (Họ tên) ghim cạnh ID; kéo
// mép phải tiêu đề cột để đổi độ rộng (nhớ theo `nhoRong`).
// Vùng nhiều ô (19/11/2026, người dùng: "có thể bôi đen nhiều dòng, cột"): kéo chuột qua các ô, Shift + bấm, hoặc Shift + ↑ ↓ (Shift + ← →
// khi cả ô đang bôi đen / ô trống / đã có vùng) — ô đang gõ là ô neo, vùng tô xanh. Có vùng: Ctrl + C chép vùng (TSV), Delete xóa trắng
// các ô sửa được, gõ một giá trị rồi Ctrl + Enter điền cả vùng (không Lưu — không có vùng thì Ctrl + Enter vẫn là Lưu của trang), Ctrl + V
// một giá trị điền cả vùng / một khối dán từ góc trên trái vùng, Ctrl + D chép dòng đầu vùng xuống, Esc bỏ vùng. Ô khóa trong vùng bỏ qua
// khi ghi. Mỗi thao tác là một bước hoàn tác.
// Kiểu Dọc (`doc`, 19/11/2026 — chuyển từ bản mở rộng Streamlit, người dùng: "triển khai các phần này sang"): bảng xoay — mỗi cột Excel
// một hàng (tên cột ghim trái), mỗi dòng hồ sơ một cột (đầu cột "STT · ID" là chỗ chọn dòng / chuột phải Thêm / Xóa dòng). Dữ liệu,
// vùng, hoàn tác như kiểu Ngang; chỉ đổi hướng phím: ↑ ↓ / Enter sang ô cột Excel kế (cùng dòng hồ sơ), ← → ở mép ô sang dòng hồ sơ bên
// cạnh, Shift + mũi tên mở vùng theo hướng nhìn thấy; ô vuông ở góc ô kéo sang phải / trái để chép sang các dòng khác; Ctrl + D vẫn chép
// ô của dòng hồ sơ trước (ô bên trái); khối dán / chép vùng theo đúng hướng nhìn thấy (đổi chiều khi qua lại Excel).
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import OChon from '../chung/OChon.vue'
import { thongBao } from '../../api/thong-bao'
import { dongTaiY, huongRoiO, laKhoiDan, tachDan } from '../nhap_don/bo-cuc'
import { bienVung, chonKhiBam, danVaoLuoi, laNhieuO, moRongVung, ngayHien, ngayLuu, oCuaVung, tsvDong, type DongBang, type VungO } from './bang-ho-so'
import { chuanNgay } from './ra-soat'

export interface CotLuoi {
  khoa: string
  nhan: string
  rong: number                   // px
  luaChon?: string[] | null      // ô chọn gõ được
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
  nhoRong?: string               // khóa localStorage nhớ độ rộng cột kéo tay
  doc?: boolean                  // kiểu Dọc: mỗi dòng hồ sơ một cột (xem đầu file)
}>()
const emit = defineEmits<{ sua: [id: string, cot: string, v: string]; chon: [id: string, cot: string]; them: [id: string]; xoa: [ids: string[]] }>()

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
let luc: { id: string; cot: string; v: string } | null = null
const hoanTac: [string, string, string][][] = []                 // mỗi lần: [ID, cột, giá trị cũ]…
const SO_HOAN_TAC = 100
function gtTheoId(id: string, c: string): string | null {
  const d = props.dong.find(x => x.id === id)
  return d ? gt(d, c) : null
}
/** Ô vừa rời đã đổi so với lúc vào → một bước hoàn tác. */
function chotLuc() {
  if (luc && gtTheoId(luc.id, luc.cot) !== luc.v && gtTheoId(luc.id, luc.cot) !== null) ghiHoanTac([[luc.id, luc.cot, luc.v]])
  luc = null
}
/** Trang / lưới ghi một bước hoàn tác (giá trị CŨ của các ô sắp đổi). */
function ghiHoanTac(cu: [string, string, string][]) {
  if (!cu.length) return
  hoanTac.push(cu)
  if (hoanTac.length > SO_HOAN_TAC) hoanTac.shift()
}
function hoanTacBuoc() {
  if (luc && gtTheoId(luc.id, luc.cot) !== luc.v) {      // ô đang gõ đã đổi: trả ô đó trước
    emit('sua', luc.id, luc.cot, luc.v)
    return
  }
  const b = hoanTac.pop()
  if (!b) { thongBao('Không còn gì để hoàn tác.', 'info', 2); return }
  for (const [id, c, v] of [...b].reverse()) emit('sua', id, c, v)
  if (luc) luc = { ...luc, v: gtTheoId(luc.id, luc.cot) ?? luc.v }
}
defineExpose({ ghiHoanTac })
/** Sửa nhiều ô một lần (Ctrl + D, kéo ô vuông, dán khối): ghi một bước hoàn tác rồi phát `sua`. */
function suaNhieu(ds: [string, string, string][]) {
  const doi = ds.filter(([id, c, v]) => gtTheoId(id, c) !== null && gtTheoId(id, c) !== v)
  ghiHoanTac(doi.map(([id, c]) => [id, c, gtTheoId(id, c)!]))
  for (const [id, c, v] of doi) emit('sua', id, c, v)
}

function vao(i: number, c: string) {
  chotLuc()
  chon.value = []
  vung.value = null
  oDang.value = { dong: i, cot: c }
  luc = { id: props.dong[i]!.id, cot: c, v: gt(props.dong[i]!, c) }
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
  const ds = props.cot.map(x => x.khoa)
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
  if (oDang.value) luc = { id: props.dong[oDang.value.dong]!.id, cot: oDang.value.cot, v: gt(props.dong[oDang.value.dong]!, oDang.value.cot) }
}
/** Ô đầu / cuối có thể sửa của lưới (Ctrl + Home / Ctrl + End). */
function oBien(cuoi: boolean): [number, string] | null {
  const dsCot = props.cot.map(x => x.khoa)
  const dsDong = props.dong.map((_, i) => i)
  for (const i of cuoi ? dsDong.reverse() : dsDong)
    for (const c of cuoi ? [...dsCot].reverse() : dsCot) if (!khoaCot(props.dong[i]!, c)) return [i, c]
  return null
}
// ---- vùng nhiều ô: ô neo + ô cuối (chỉ số dòng / cột của lưới)
const vung = ref<VungO | null>(null)
const bien = computed(() => (laNhieuO(vung.value) ? bienVung(vung.value) : null))
const chiSoCot = (c: string) => props.cot.findIndex(x => x.khoa === c)
const trongVung = (i: number, j: number) => { const b = bien.value; return !!b && i >= b.d0 && i <= b.d1 && j >= b.c0 && j <= b.c1 }
const oVung = () => (bien.value ? oCuaVung(bien.value, props.dong.map(d => d.id), props.cot.map(x => x.khoa)) : [])
/** Giá trị ghi bảng của chữ `v` ở cột `k`: ô D → yyyy-mm-dd (sai thì giữ chữ), ô J → dd/mm/yyyy như form. */
function giaTriGhi(k: string, v: string): string {
  const ck = props.cot.find(x => x.khoa === k)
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
  if (oDang.value) luc = { id: props.dong[oDang.value.dong]!.id, cot: oDang.value.cot, v: gt(props.dong[oDang.value.dong]!, oDang.value.cot) }
}
function chepVung() {
  const khoi = oVung().map(h => h.map(([id, k]) => {
    const v = gtTheoId(id, k) ?? ''
    return props.cot.find(x => x.khoa === k)?.ngay ? ngayHien(v) : v
  }))
  const tsv = tsvDong(props.doc ? doiChieu(khoi) : khoi)
  const b = bien.value!
  void navigator.clipboard?.writeText(tsv)
    .then(() => thongBao(`Đã chép ${b.d1 - b.d0 + 1} dòng × ${b.c1 - b.c0 + 1} cột — dán vào Excel hoặc vào lưới bằng Ctrl + V.`, 'success', 3))
    .catch(() => thongBao('Trình duyệt không cho chép — chọn lại rồi thử lại.', 'warning'))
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
  if (v === null) { thongBao(`Ngày "${g.v}" không đúng — gõ dd/mm/yyyy (vd 30/07/2003 hoặc 30072003).`, 'warning'); return }
  if (v !== gtTheoId(g.id, g.cot)) emit('sua', g.id, g.cot, v)
}
// ---- Ctrl + V khối ô từ Excel; ô J dán ngày kiểu khác → dd/mm/yyyy
function dan(e: ClipboardEvent, i: number, c: string) {
  const chu = e.clipboardData?.getData('text/plain') ?? ''
  const tach = tachDan(chu)
  const khoi = props.doc && laKhoiDan(tach) ? doiChieu(tach) : tach
  const cot = props.cot.find(x => x.khoa === c)
  const b = bien.value
  if (b && !laKhoiDan(khoi)) {                          // một giá trị dán vào vùng: điền cả vùng
    e.preventDefault()
    dienVung(chu.trim())
    return
  }
  if (b) { i = b.d0; c = props.cot[b.c0]!.khoa }        // khối dán vào vùng: dán từ góc trên trái vùng
  if (!laKhoiDan(khoi)) {
    if (cot?.danNgay || cot?.ngay) {
      const t = e.target as HTMLInputElement
      const a = t.selectionStart ?? t.value.length, b = t.selectionEnd ?? a
      const kq = chuanNgay(t.value.slice(0, a) + chu.trim() + t.value.slice(b))
      if (!kq) return
      e.preventDefault()
      if (cot.ngay) { goNgay.value = null; emit('sua', props.dong[i]!.id, c, ngayLuu(kq, chuanNgay)!) }
      else emit('sua', props.dong[i]!.id, c, kq)
    }
    return
  }
  e.preventDefault()
  goNgay.value = null
  const ghi = danVaoLuoi(khoi, props.dong.map(d => d.id), props.cot.map(x => x.khoa), i, c, (id, k) => props.khoaO.has(`${id}|${k}`))
    .map(([id, k, v]): [string, string, string] => [id, k, giaTriGhi(k, v)])
  chotLuc()
  suaNhieu(ghi)
  const thua = khoi.length - (props.dong.length - i)
  if (thua > 0) thongBao(`Khối dán có ${khoi.length} dòng, lưới chỉ còn ${props.dong.length - i} dòng từ ô này — ${thua} dòng cuối bỏ qua (thêm dòng trước rồi dán lại).`, 'warning', 8)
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
      vung.value = props.doc ? moRongVung(v, ngang0, doc0, props.dong.length, props.cot.length)       // kiểu Dọc: ← → đổi dòng, ↑ ↓ đổi cột
        : moRongVung(v, doc0, ngang0, props.dong.length, props.cot.length)
      return
    }
  }
  if (b) {
    if (ctrl && !e.shiftKey && e.key.toLowerCase() === 'c') { e.preventDefault(); chepVung(); return }
    if (ctrl && !e.shiftKey && e.key === 'Enter') {     // gõ một giá trị rồi Ctrl + Enter: điền cả vùng (không Lưu)
      e.preventDefault()
      e.stopPropagation()
      const v = goNgay.value && goNgay.value.cot === c ? goNgay.value.v : o0.value
      if (props.cot.find(x => x.khoa === c)?.ngay && v.trim() && ngayLuu(v, chuanNgay) === null) {
        thongBao(`Ngày "${v}" không đúng — gõ dd/mm/yyyy (vd 30/07/2003 hoặc 30072003).`, 'warning')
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
    if (luc && luc.id === props.dong[i]!.id && luc.cot === c && gt(props.dong[i]!, c) !== luc.v) emit('sua', luc.id, c, luc.v)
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
// ---- độ rộng cột kéo tay (mép phải tiêu đề), nhớ theo `nhoRong`
function docRong(): Record<string, number> {
  try { return props.nhoRong ? JSON.parse(localStorage.getItem(props.nhoRong) ?? '{}') : {} } catch { return {} }
}
const rongTay = ref<Record<string, number>>(docRong())
const rongCot = (c: CotLuoi) => rongTay.value[c.khoa] ?? c.rong
function keoRong(c: CotLuoi, e: PointerEvent) {
  if (e.button !== 0) return
  e.preventDefault()
  const tay = e.currentTarget as HTMLElement
  tay.setPointerCapture?.(e.pointerId)
  const x0 = e.clientX, w0 = rongCot(c)
  const di = (ev: PointerEvent) => { rongTay.value = { ...rongTay.value, [c.khoa]: Math.max(40, Math.round(w0 + ev.clientX - x0)) } }
  const xong = () => {
    tay.removeEventListener('pointermove', di)
    tay.removeEventListener('pointerup', xong)
    tay.removeEventListener('pointercancel', xong)
    try { if (props.nhoRong) localStorage.setItem(props.nhoRong, JSON.stringify(rongTay.value)) } catch { /* chỉ mất phần nhớ */ }
  }
  tay.addEventListener('pointermove', di)
  tay.addEventListener('pointerup', xong)
  tay.addEventListener('pointercancel', xong)
}
const NAM_O = computed(() => (props.doc ? 'Kéo sang phải (hoặc trái) để chép ô này sang các dòng khác; Ctrl + D chép ô bên trái'
  : 'Kéo xuống (hoặc lên) để chép ô này sang các dòng khác; Ctrl + D chép ô phía trên'))
// ---- chọn dòng ở ô STT / ID: bấm, kéo, Shift, Ctrl / ⌘ (như số dòng của Excel)
const chon = ref<string[]>([])
const daChon = computed(() => new Set(chon.value))
let neo: number | null = null
let dangKeo = false
const ids = () => props.dong.map(d => d.id)
watch(() => props.dong.map(d => d.id).join('|'), (moi, cu) => {       // dòng đã xóa / sang hồ sơ khác → bỏ khỏi chọn
  if (moi.split('|')[0] !== cu?.split('|')[0]) hoanTac.length = 0      // sang hồ sơ khác: hoàn tác không mang theo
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
  const ctrl = (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey
  if (ctrl && e.key.toLowerCase() === 'c' && chon.value.length && !window.getSelection()?.toString()) {
    e.preventDefault()                                  // chép các dòng đã chọn (TSV — dán vào Excel)
    const co = new Set(chon.value)
    const tsv = tsvDong(props.dong.filter(d => co.has(d.id)).map(d => props.cot.map(c => (c.ngay ? ngayHien(gt(d, c.khoa)) : gt(d, c.khoa)))))
    void navigator.clipboard?.writeText(tsv).then(() => thongBao(`Đã chép ${co.size} dòng — dán vào Excel bằng Ctrl + V.`, 'success', 3))
      .catch(() => thongBao('Trình duyệt không cho chép — chọn lại rồi thử lại.', 'warning'))
    return
  }
  if (ctrl && e.key.toLowerCase() === 'z' && hoanTac.length && bang.value?.isConnected) {
    e.preventDefault()
    hoanTacBuoc()
    return
  }
  if (e.key !== 'Delete' || !chon.value.length || e.ctrlKey || e.metaKey || e.altKey) return
  e.preventDefault()
  emit('xoa', [...chon.value])
}
onMounted(() => { window.addEventListener('pointerup', thaKeo); window.addEventListener('pointerup', thaKeoO); window.addEventListener('keydown', phimTrang) })
onBeforeUnmount(() => { window.removeEventListener('pointerup', thaKeo); window.removeEventListener('pointerup', thaKeoO); window.removeEventListener('keydown', phimTrang) })
// menu chuột phải ở ô STT / ID của dòng (như lưới Nhập đơn)
const GOI_Y_STT = 'Bấm chọn dòng (kéo / Shift / Ctrl chọn nhiều dòng); chuột phải để thêm / xóa dòng'
const mucDong = (d: DongBang) => {
  const nhieu = daChon.value.has(d.id) && chon.value.length > 1
  return [
    { label: 'Thêm dòng (chép cột người, cột thửa trống)', icon: bieuTuong('add'), onSelect: () => emit('them', d.id) },
    { label: nhieu ? `Xóa ${chon.value.length} dòng đã chọn` : 'Xóa dòng', icon: bieuTuong('delete'), color: 'error' as const,
      onSelect: () => emit('xoa', nhieu ? [...chon.value] : [d.id]) },
  ]
}
</script>

<template>
  <div class="rs-luoi-khung">
    <!-- kiểu Dọc: mỗi cột Excel một hàng, mỗi dòng hồ sơ một cột -->
    <table v-if="doc" ref="bang" class="rs-luoi rs-luoi--doc" :class="{ 'rs-luoi--dien': dien, 'rs-luoi--keo-vung': dangKeoVung }" @focusout="roiLuoi">
      <colgroup>
        <col style="width: 150px"><col v-for="d in dong" :key="d.id" style="width: 180px">
      </colgroup>
      <thead>
        <tr>
          <th class="rs-ten">Cột</th>
          <UContextMenu v-for="(d, i) in dong" :key="d.id" :items="mucDong(d)">
            <th class="rs-dau-dong" :class="{ 'rs-dong-chon': daChon.has(d.id), 'rs-cot-dang': oDang?.dong === i }" :title="`${d.id} — ${GOI_Y_STT}`"
                @pointerdown="bamDong($event, i)" @pointerenter="keoQua(i)" @contextmenu="chuotPhai(i)">{{ i + 1 }} · {{ d.id }}</th>
          </UContextMenu>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(c, j) in cot" :key="c.khoa">
          <th class="rs-ten" :title="c.goiY || c.nhan" :class="{ 'rs-cot-dang': oDang?.cot === c.khoa }">{{ c.nhan }}</th>
          <td v-for="(d, i) in dong" :key="d.id" :data-cot="c.khoa" :data-dong="i"
              :class="{ 'rs-khoa': khoaCot(d, c.khoa), 'rs-da-sua': daSua.has(khoa(d, c.khoa)), 'rs-canh': oCanh.has(khoa(d, c.khoa)),
                        'rs-se-dien': seDien(i, c.khoa), 'rs-o-dang': oDang?.dong === i && oDang.cot === c.khoa, 'rs-vung': trongVung(i, j),
                        'rs-o-dong-chon': daChon.has(d.id) }"
              @focusin="vao(i, c.khoa)" @keydown="phim($event, i, c.khoa)" @paste="dan($event, i, c.khoa)"
              @pointerdown="bamO($event, i, c.khoa)" @pointerenter="keoQuaO($event, i, c.khoa)">
            <span v-if="khoaCot(d, c.khoa)" class="rs-chu">{{ c.ngay ? ngayHien(gt(d, c.khoa)) : gt(d, c.khoa) }}</span>
            <input v-else-if="c.ngay" :value="chuNgay(d, c.khoa)" :aria-label="c.nhan" placeholder="dd/mm/yyyy" inputmode="numeric"
                   @input="goNgay = { id: d.id, cot: c.khoa, v: ($event.target as HTMLInputElement).value }" @blur="chotNgay">
            <OChon v-else-if="c.luaChon" luoi :model-value="gt(d, c.khoa)" :items="c.luaChon" :aria-label="c.nhan"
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
        <col style="width: 40px"><col style="width: 76px"><col v-for="c in cot" :key="c.khoa" :style="{ width: `${rongCot(c)}px` }">
      </colgroup>
      <thead>
        <tr>
          <th class="rs-stt">STT</th>
          <th class="rs-id">ID</th>
          <th v-for="c in cot" :key="c.khoa" :title="c.goiY || c.nhan" :class="{ 'rs-ghim': c.ghim, 'rs-cot-dang': oDang?.cot === c.khoa }">{{ c.nhan }}<span
                class="rs-keo-rong" title="Kéo để đổi độ rộng cột" @pointerdown="keoRong(c, $event)" /></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(d, i) in dong" :key="d.id" :class="{ 'rs-dong-chon': daChon.has(d.id) }">
          <UContextMenu :items="mucDong(d)">
            <td class="rs-stt rs-dau-dong" :title="GOI_Y_STT" @pointerdown="bamDong($event, i)" @pointerenter="keoQua(i)"
                @contextmenu="chuotPhai(i)">{{ i + 1 }}</td>
          </UContextMenu>
          <UContextMenu :items="mucDong(d)">
            <td class="rs-id rs-dau-dong" :title="`${d.id} — ${GOI_Y_STT}`" @pointerdown="bamDong($event, i)" @pointerenter="keoQua(i)"
                @contextmenu="chuotPhai(i)">{{ d.id }}</td>
          </UContextMenu>
          <td v-for="(c, j) in cot" :key="c.khoa" :data-cot="c.khoa" :data-dong="i"
              :class="{ 'rs-khoa': khoaCot(d, c.khoa), 'rs-da-sua': daSua.has(khoa(d, c.khoa)), 'rs-canh': oCanh.has(khoa(d, c.khoa)),
                        'rs-se-dien': seDien(i, c.khoa), 'rs-o-dang': oDang?.dong === i && oDang.cot === c.khoa, 'rs-ghim': c.ghim,
                        'rs-vung': trongVung(i, j) }"
              @focusin="vao(i, c.khoa)" @keydown="phim($event, i, c.khoa)" @paste="dan($event, i, c.khoa)"
              @pointerdown="bamO($event, i, c.khoa)" @pointerenter="keoQuaO($event, i, c.khoa)">
            <span v-if="khoaCot(d, c.khoa)" class="rs-chu">{{ c.ngay ? ngayHien(gt(d, c.khoa)) : gt(d, c.khoa) }}</span>
            <input v-else-if="c.ngay" :value="chuNgay(d, c.khoa)" :aria-label="c.nhan" placeholder="dd/mm/yyyy" inputmode="numeric"
                   @input="goNgay = { id: d.id, cot: c.khoa, v: ($event.target as HTMLInputElement).value }" @blur="chotNgay">
            <OChon v-else-if="c.luaChon" luoi :model-value="gt(d, c.khoa)" :items="c.luaChon" :aria-label="c.nhan"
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
.rs-luoi-khung { flex: 1 1 0; min-height: 0; overflow: auto; }
.rs-luoi { table-layout: fixed; width: max-content; border-collapse: separate; border-spacing: 0; font-size: 13px;
  border: solid #d4d4d4; border-width: 1px 0 0 1px; border-radius: 8px; }
.rs-luoi th, .rs-luoi td { border: solid #e0e0e0; border-width: 0 1px 1px 0; }
.rs-luoi tr > :last-child { border-right-color: #d4d4d4; }
.rs-luoi tbody tr:last-child td { border-bottom-color: #d4d4d4; }
.rs-luoi thead th:first-child { border-top-left-radius: 7px; }
.rs-luoi thead th:last-child { border-top-right-radius: 7px; }
.rs-luoi tbody tr:last-child td:first-child { border-bottom-left-radius: 7px; }
.rs-luoi tbody tr:last-child td:last-child { border-bottom-right-radius: 7px; }
.rs-luoi th { position: sticky; top: 0; z-index: 5; height: 30px; padding: 3px 5px; background: var(--gtdd-nen-phu); text-align: left;
  font-weight: 500; font-size: 12px; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi td { position: relative; height: 32px; padding: 0; vertical-align: top; background: #fff; }
/* cột STT + ID ghim trái khi cuộn ngang */
.rs-luoi .rs-stt { position: sticky; left: 0; z-index: 4; padding: 0; background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu);
  text-align: center; font-size: 12px; line-height: 32px; font-variant-numeric: tabular-nums; }
.rs-luoi .rs-id { position: sticky; left: 40px; z-index: 4; padding: 0 5px; background: var(--gtdd-nen-phu); line-height: 32px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi th.rs-stt, .rs-luoi th.rs-id { z-index: 6; color: inherit; line-height: 1.2; }
.rs-luoi td > input { display: block; width: 100%; height: 31px; padding: 0 5px; border: 0; outline: 0; background: transparent; font: inherit; }
.rs-luoi .rs-chu { display: block; padding: 0 5px; line-height: 31px; color: #6b7280; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi td.rs-khoa { background: #f7f7f7; }
.rs-luoi td.rs-da-sua { background: #fef3c7; }
.rs-luoi td.rs-canh { background: #ffedd5; box-shadow: inset 0 0 0 1px #f97316; }
.rs-luoi td.rs-o-dang { box-shadow: inset 0 0 0 2px var(--gtdd-chinh); }
.rs-luoi td.rs-se-dien { background: #ededed; box-shadow: inset 0 0 0 1px #8f8f8f; }
/* cột ghim (Họ tên) cạnh ID; tiêu đề cột đang gõ tô đậm; tay kéo độ rộng ở mép phải tiêu đề */
.rs-luoi .rs-ghim { position: sticky; left: 116px; z-index: 4; box-shadow: inset -1px 0 0 #d4d4d4; }
.rs-luoi th.rs-ghim { z-index: 6; }
.rs-luoi th.rs-cot-dang { background: #dfe3ea; color: #111; }
.rs-luoi .rs-keo-rong { position: absolute; top: 0; right: 0; z-index: 4; width: 6px; height: 100%; cursor: col-resize; }
/* dòng đang chọn (để xóa): đầu dòng xanh đậm, các ô xanh nhạt — ô đã sửa / lệch giữ màu vàng / cam */
.rs-luoi .rs-dau-dong { cursor: pointer; user-select: none; }
.rs-luoi tr.rs-dong-chon > td { background: #e8f0fe; }
.rs-luoi tr.rs-dong-chon > td.rs-dau-dong { background: #c7dafc; color: #1e3a8a; }
.rs-luoi tr.rs-dong-chon > td.rs-da-sua { background: #fef3c7; }
.rs-luoi tr.rs-dong-chon > td.rs-canh { background: #ffedd5; }
/* vùng nhiều ô (kéo / Shift): nền xanh như Excel, kể cả ô đã sửa / ô khóa; đang kéo vùng thì không bôi chữ */
.rs-luoi td.rs-vung, .rs-luoi tr.rs-dong-chon > td.rs-vung { background: #d3e3fd; }
.rs-luoi--keo-vung, .rs-luoi--keo-vung :deep(*) { user-select: none; }
/* ô vuông kéo để chép (fill handle của Excel) ở góc phải dưới ô đang gõ */
.rs-luoi .rs-nam { position: absolute; right: -4px; bottom: -4px; z-index: 3; box-sizing: border-box; width: 9px; height: 9px;
  border: 1.5px solid #fff; background: var(--gtdd-chinh); cursor: crosshair; touch-action: none; }
.rs-luoi--dien, .rs-luoi--dien :deep(*) { cursor: crosshair !important; user-select: none; }
/* kiểu Dọc: cột tên (cột Excel) ghim trái, đầu cột dòng hồ sơ ghim trên; dòng hồ sơ đang chọn tô xanh cả cột */
.rs-luoi--doc .rs-ten { position: sticky; left: 0; z-index: 4; padding: 0 6px; background: var(--gtdd-nen-phu); font-weight: 500; font-size: 12px;
  line-height: 1.2; text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; box-shadow: inset -1px 0 0 #d4d4d4; }
.rs-luoi--doc thead .rs-ten { z-index: 6; }
.rs-luoi--doc tbody th { height: 32px; border: solid #e0e0e0; border-width: 0 1px 1px 0; }
.rs-luoi--doc th.rs-dau-dong.rs-dong-chon { background: #c7dafc; color: #1e3a8a; }
.rs-luoi--doc td.rs-o-dong-chon { background: #e8f0fe; }
.rs-luoi--doc td.rs-o-dong-chon.rs-da-sua { background: #fef3c7; }
.rs-luoi--doc td.rs-o-dong-chon.rs-canh { background: #ffedd5; }
.rs-luoi--doc td.rs-vung { background: #d3e3fd; }
/* ô chọn trong lưới: không viền riêng; mũi tên ▾ chỉ hiện ở ô đang gõ */
.rs-luoi :deep(.o-chon .o-chon__o) { height: 31px; border: 0; border-radius: 0; padding: 0 5px; font-size: 13px; background: transparent; }
.rs-luoi :deep(.o-chon .o-chon__o:focus) { box-shadow: none; padding-right: 16px; }
.rs-luoi :deep(.o-chon__mui) { display: none; right: 4px; }
.rs-luoi td.rs-o-dang :deep(.o-chon__mui) { display: block; }
</style>
