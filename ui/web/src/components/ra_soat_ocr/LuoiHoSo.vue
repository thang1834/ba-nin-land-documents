<script setup lang="ts">
// Lưới sửa cả hồ sơ của chế độ Bảng trang Rà soát OCR (18/11/2026, người dùng: "cái bảng nó kiểu như excel của bên nhập đơn đăng ký
// ấy") — cùng kiểu lưới nhiều thửa của trang Nhập đơn (pages/nhap_don.vue): ô liền nhau viền mảnh, tiêu đề + cột STT nền xám, ô nhập
// không viền riêng, ô đang gõ viền đậm; Enter / ↓ sang dòng kế cùng cột, Shift+Enter / ↑ dòng trước; ← → sang ô bên cạnh khi con trỏ
// chữ đã ở mép ô hoặc cả ô đang bôi đen (vào ô bằng phím thì bôi đen cả ô); Ctrl + D chép ô phía trên; ô vuông ở góc ô đang gõ kéo
// xuống / lên để chép giá trị ô đó sang các dòng khác. Ô có danh mục là ô chọn gõ được (OChon), ô D là ô lịch.
// Khác lưới Nhập đơn: hồ sơ có ~30 cột nên lưới cuộn ngang (cột rộng theo px, cột STT + ID ghim trái, tiêu đề ghim trên). Lưới chỉ phát
// `sua(ID, cột, giá trị)` mỗi lần gõ và `chon(ID, cột)` khi vào ô; bản nháp do trang giữ. Chuột phải vào ô STT / ID của dòng: menu Thêm
// dòng / Xóa dòng như Excel (phát `them(ID)` / `xoa([ID…])` — trang gọi máy chủ; dòng mới vào cuối hồ sơ). Chọn nhiều dòng để xóa cùng
// lúc (18/11/2026, "có thể bôi đen nhiều dòng để xoá cùng lúc"): bấm ô STT / ID chọn dòng, kéo dọc cột STT / ID hoặc Shift + bấm chọn
// một đoạn, Ctrl / ⌘ + bấm thêm / bỏ một dòng (bang-ho-so.chonKhiBam); dòng chọn tô xanh; chuột phải → Xóa n dòng đã chọn, hoặc phím
// Delete khi không gõ trong ô. Vào một ô để gõ thì bỏ chọn.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import OChon from '../chung/OChon.vue'
import { dongTaiY, huongRoiO } from '../nhap_don/bo-cuc'
import { chonKhiBam, type DongBang } from './bang-ho-so'

export interface CotLuoi {
  khoa: string
  nhan: string
  rong: number                   // px
  luaChon?: string[] | null      // ô chọn gõ được
  ngay?: boolean                 // ô lịch (yyyy-mm-dd)
  goiY?: string                  // tooltip tiêu đề
}

const props = defineProps<{
  cot: CotLuoi[]; dong: DongBang[]
  khoaO: Set<string>             // 'ID|cột' chỉ đọc
  oCanh: Set<string>             // 'ID|cột' tô cam (dòng cùng thửa khác dòng đầu)
  daSua: Set<string>             // 'ID|cột' khác bảng (chưa Lưu) — tô vàng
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

function vao(i: number, c: string) {
  chon.value = []
  oDang.value = { dong: i, cot: c }
  emit('chon', props.dong[i]!.id, c)
}
function roiLuoi(e: FocusEvent) {
  if (!dien.value && !bang.value?.contains(e.relatedTarget as Node | null)) oDang.value = null
}
/** Đưa tiêu điểm vào ô (dòng, cột) và bôi đen cả ô — như Excel: gõ là thay. */
function vaoO(i: number, c: string) {
  void nextTick(() => {
    const o = dongLuoi()[i]?.querySelector<HTMLInputElement>(`td[data-cot="${c}"] input`)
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
function chep(tu: number, den: number, c: string) {
  const v = gt(props.dong[tu]!, c)
  for (let i = Math.min(tu, den); i <= Math.max(tu, den); i++) {
    const d = props.dong[i]!
    if (i !== tu && !khoaCot(d, c) && gt(d, c) !== v) emit('sua', d.id, c, v)
  }
}
function phim(e: KeyboardEvent, i: number, c: string) {
  if (e.isComposing) return                             // đang gõ dấu tiếng Việt: Enter là chốt chữ
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'd') {
    e.preventDefault()                                  // trình duyệt: Ctrl / ⌘ + D = đánh dấu trang
    if (i > 0) chep(i - 1, i, c)
    return
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return        // Ctrl + Enter = Lưu của trang
  const o = e.target as HTMLInputElement
  if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.shiftKey && o.tagName === 'INPUT') {
    const ngang = o.type === 'date' ? 0 : huongRoiO(e.key, o.selectionStart, o.selectionEnd, o.value.length)
    const ke = ngang ? cotKe(i, c, ngang) : null
    if (!ke) return
    e.preventDefault()
    vaoO(i, ke)
    return
  }
  if (o.getAttribute('role') === 'combobox') return     // ô chọn tự dùng ↑ ↓ Enter
  const huong = e.key === 'ArrowDown' || (e.key === 'Enter' && !e.shiftKey) ? 1 : e.key === 'ArrowUp' || (e.key === 'Enter' && e.shiftKey) ? -1 : 0
  const j = i + huong
  if (!huong || j < 0 || j >= props.dong.length) return
  e.preventDefault()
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
    if (dien.value) dien.value = { ...dien.value, den: dongTaiY(dongLuoi().map(r => r.getBoundingClientRect().bottom), ev.clientY) }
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
const NAM_O = 'Kéo xuống (hoặc lên) để chép ô này sang các dòng khác; Ctrl + D chép ô phía trên'
// ---- chọn dòng ở ô STT / ID: bấm, kéo, Shift, Ctrl / ⌘ (như số dòng của Excel)
const chon = ref<string[]>([])
const daChon = computed(() => new Set(chon.value))
let neo: number | null = null
let dangKeo = false
const ids = () => props.dong.map(d => d.id)
watch(() => props.dong.map(d => d.id).join('|'), () => {       // dòng đã xóa / sang hồ sơ khác → bỏ khỏi chọn
  const co = new Set(ids())
  chon.value = chon.value.filter(x => co.has(x))
  if (!chon.value.length) neo = null
})
function bamDong(e: PointerEvent, i: number) {
  if (e.button !== 0) return
  e.preventDefault()                                    // không bôi chữ, không đưa tiêu điểm vào ô
  ;(document.activeElement as HTMLElement | null)?.blur?.()
  oDang.value = null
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
  if (e.key !== 'Delete' || !chon.value.length || e.ctrlKey || e.metaKey || e.altKey) return
  const t = e.target as HTMLElement | null
  if (t?.closest?.('input, textarea, [contenteditable="true"], [role="combobox"], [role="dialog"], [role="menu"]')) return
  e.preventDefault()
  emit('xoa', [...chon.value])
}
onMounted(() => { window.addEventListener('pointerup', thaKeo); window.addEventListener('keydown', phimTrang) })
onBeforeUnmount(() => { window.removeEventListener('pointerup', thaKeo); window.removeEventListener('keydown', phimTrang) })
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
    <table ref="bang" class="rs-luoi" :class="{ 'rs-luoi--dien': dien }" @focusout="roiLuoi">
      <colgroup>
        <col style="width: 40px"><col style="width: 76px"><col v-for="c in cot" :key="c.khoa" :style="{ width: `${c.rong}px` }">
      </colgroup>
      <thead>
        <tr>
          <th class="rs-stt">STT</th>
          <th class="rs-id">ID</th>
          <th v-for="c in cot" :key="c.khoa" :title="c.goiY || c.nhan">{{ c.nhan }}</th>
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
          <td v-for="c in cot" :key="c.khoa" :data-cot="c.khoa"
              :class="{ 'rs-khoa': khoaCot(d, c.khoa), 'rs-da-sua': daSua.has(khoa(d, c.khoa)), 'rs-canh': oCanh.has(khoa(d, c.khoa)),
                        'rs-se-dien': seDien(i, c.khoa), 'rs-o-dang': oDang?.dong === i && oDang.cot === c.khoa }"
              @focusin="vao(i, c.khoa)" @keydown="phim($event, i, c.khoa)">
            <span v-if="khoaCot(d, c.khoa)" class="rs-chu">{{ gt(d, c.khoa) }}</span>
            <input v-else-if="c.ngay" type="date" min="1800-01-01" max="2100-12-31" :value="gt(d, c.khoa)" :aria-label="c.nhan"
                   @input="emit('sua', d.id, c.khoa, ($event.target as HTMLInputElement).value)">
            <OChon v-else-if="c.luaChon" :model-value="gt(d, c.khoa)" :items="c.luaChon" :aria-label="c.nhan"
                   @update:model-value="(v: string) => emit('sua', d.id, c.khoa, v)" />
            <input v-else :value="gt(d, c.khoa)" :aria-label="c.nhan" @input="emit('sua', d.id, c.khoa, ($event.target as HTMLInputElement).value)">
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
.rs-luoi th { position: sticky; top: 0; z-index: 2; height: 30px; padding: 3px 5px; background: var(--gtdd-nen-phu); text-align: left;
  font-weight: 500; font-size: 12px; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi td { position: relative; height: 32px; padding: 0; vertical-align: top; background: #fff; }
/* cột STT + ID ghim trái khi cuộn ngang */
.rs-luoi .rs-stt { position: sticky; left: 0; z-index: 1; padding: 0; background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu);
  text-align: center; font-size: 12px; line-height: 32px; font-variant-numeric: tabular-nums; }
.rs-luoi .rs-id { position: sticky; left: 40px; z-index: 1; padding: 0 5px; background: var(--gtdd-nen-phu); line-height: 32px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi th.rs-stt, .rs-luoi th.rs-id { z-index: 3; color: inherit; line-height: 1.2; }
.rs-luoi td > input { display: block; width: 100%; height: 31px; padding: 0 5px; border: 0; outline: 0; background: transparent; font: inherit; }
.rs-luoi .rs-chu { display: block; padding: 0 5px; line-height: 31px; color: #6b7280; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rs-luoi td.rs-khoa { background: #f7f7f7; }
.rs-luoi td.rs-da-sua { background: #fef3c7; }
.rs-luoi td.rs-canh { background: #ffedd5; box-shadow: inset 0 0 0 1px #f97316; }
.rs-luoi td.rs-o-dang { box-shadow: inset 0 0 0 2px var(--gtdd-chinh); }
.rs-luoi td.rs-se-dien { background: #ededed; box-shadow: inset 0 0 0 1px #8f8f8f; }
/* dòng đang chọn (để xóa): đầu dòng xanh đậm, các ô xanh nhạt — ô đã sửa / lệch giữ màu vàng / cam */
.rs-luoi .rs-dau-dong { cursor: pointer; user-select: none; }
.rs-luoi tr.rs-dong-chon > td { background: #e8f0fe; }
.rs-luoi tr.rs-dong-chon > td.rs-dau-dong { background: #c7dafc; color: #1e3a8a; }
.rs-luoi tr.rs-dong-chon > td.rs-da-sua { background: #fef3c7; }
.rs-luoi tr.rs-dong-chon > td.rs-canh { background: #ffedd5; }
/* ô vuông kéo để chép (fill handle của Excel) ở góc phải dưới ô đang gõ */
.rs-luoi .rs-nam { position: absolute; right: -4px; bottom: -4px; z-index: 3; box-sizing: border-box; width: 9px; height: 9px;
  border: 1.5px solid #fff; background: var(--gtdd-chinh); cursor: crosshair; touch-action: none; }
.rs-luoi--dien, .rs-luoi--dien :deep(*) { cursor: crosshair !important; user-select: none; }
/* ô chọn trong lưới: không viền riêng; mũi tên ▾ chỉ hiện ở ô đang gõ */
.rs-luoi :deep(.o-chon .o-chon__o) { height: 31px; border: 0; border-radius: 0; padding: 0 5px; font-size: 13px; background: transparent; }
.rs-luoi :deep(.o-chon .o-chon__o:focus) { box-shadow: none; padding-right: 16px; }
.rs-luoi :deep(.o-chon__mui) { display: none; right: 4px; }
.rs-luoi td.rs-o-dang :deep(.o-chon__mui) { display: block; }
</style>
