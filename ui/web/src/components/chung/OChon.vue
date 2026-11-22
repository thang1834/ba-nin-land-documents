<script setup lang="ts">
// Ô chọn gõ được (11/11/2026, người dùng: "fix lại toàn bộ selection box đi, ko để dấu -, ko có chọn khác gõ tay, cho phép gõ tay ở đó
// luôn, ô luôn để trống" — thay bản ND-16 có mục trống "—" đầu danh sách và mục cuối "Khác — gõ tay…" mở thêm một ô gõ riêng):
//   - ô trống thì để trống (không chữ mờ "—", không mục "—" trong danh sách); muốn bỏ giá trị thì xóa chữ trong ô;
//   - vào ô là xổ danh sách gợi ý; gõ vài chữ (không cần dấu) để lọc, gợi ý khớp đầu tiên được tô sẵn; ↑ ↓ đổi gợi ý tô;
//   - Enter / Tab / bấm ra ngoài: có gợi ý đang tô → nhận gợi ý đó; không gợi ý nào khớp → GIỮ NGUYÊN chữ đã gõ làm giá trị (`tuDo`);
//     Esc: thôi gợi ý, giữ chữ đang gõ (Tab sau đó nhận đúng chữ ấy — khi muốn gõ một chữ trùng một phần với gợi ý);
//   - một điểm dừng Tab duy nhất: không nút ×, không nút ?, mục danh sách không nhận tiêu điểm.
// Mục có thể kèm chữ phụ (`phu` — tên của mã loại đất): hiện mờ sau nhãn trong danh sách, lọc theo cả hai; ô chỉ hiện nhãn.
// `luoi` (18/11/2026, ô chọn trong lưới chế độ Bảng của Rà soát OCR — gõ như Excel): vào ô KHÔNG xổ danh sách (đi dọc cột bằng Enter
// không bị danh sách che ô dưới); gõ chữ mới xổ, Alt + ↓ xổ; danh sách đóng thì ↑ ↓ Enter Esc để lưới dùng (đổi dòng, trả ô); Enter khi
// đang gõ chốt gợi ý rồi để lưới sang dòng kế (không chặn phím). 19/11/2026 (người dùng: "dropdown này chưa xổ ra"): bấm chuột vào ô
// (cả mũi tên ▾) thì xổ như ô chọn của Excel — chỉ vào ô bằng phím mới không xổ.
// Tự viết thay UInputMenu: Combobox của Reka không tô sẵn mục khớp đầu khi lọc theo cách bỏ dấu, và không nhận giá trị ngoài danh sách.
import { computed, nextTick, ref, watch } from 'vue'
import { khongDau } from './chu'

export interface MucChon { value: string; label: string; phu?: string }

const props = withDefaults(defineProps<{
  items: (string | MucChon)[]; placeholder?: string; ariaLabel?: string; tuDo?: boolean
  khongTab?: boolean               // ô không là điểm dừng phím Tab (vẫn bấm chuột / ↑ ↓ vào được) — cột ít gõ của lưới nhiều thửa
  idO?: string                     // id của chính ô gõ — cho <label for> đứng ngoài (nhãn không bọc ô)
  luoi?: boolean                   // ô trong lưới kiểu Excel: không xổ khi vào ô, phím đổi dòng để lưới dùng
  giuConTro?: boolean              // bấm chuột: con trỏ ở đúng chỗ bấm, không bôi đen cả ô — ô thường gõ số (CCCD), hay sửa một chữ số
}>(), { placeholder: '', ariaLabel: '', tuDo: true, khongTab: false, idO: '', luoi: false, giuConTro: false })
const giaTri = defineModel<string>({ default: '' })

const muc = computed<MucChon[]>(() => props.items.map(x => typeof x === 'string' ? { value: x, label: x } : x))
/** Chữ hiện trong ô: nhãn của mục đang chọn; giá trị gõ tay (ngoài danh sách) hiện nguyên văn. */
const nhanHien = computed(() => muc.value.find(x => x.value === giaTri.value)?.label ?? giaTri.value)

const o = ref<HTMLInputElement | null>(null)
const ds = ref<HTMLUListElement | null>(null)
const mo = ref(false)
const chu = ref('')                  // chữ trong ô: nhãn của mục đã chọn, giá trị gõ tay, hoặc chữ đang gõ
const dangGo = ref(false)
const to = ref(-1)                   // gợi ý đang tô (−1 = không tô gì: Enter / Tab giữ chữ đang gõ)
const len = ref(false)               // danh sách mở lên trên ô (dưới không đủ chỗ trong khung cuộn chứa ô)
const id = `o-chon-${Math.random().toString(36).slice(2, 9)}`

watch(nhanHien, v => { if (!dangGo.value) chu.value = v }, { immediate: true })

const loc = computed(() => {
  const tu = dangGo.value ? khongDau(chu.value).split(/\s+/).filter(Boolean) : []
  return tu.length ? muc.value.filter(m => tu.every(t => khongDau(`${m.label} ${m.phu ?? ''}`).includes(t))) : muc.value
})

/** Ô gần đáy khung cuộn (form Rà soát OCR, lưới nhiều thửa) thì danh sách mở lên trên — mở xuống sẽ bị khung cắt. */
function huongMo() {
  const el = o.value
  if (!el) return
  let day = window.innerHeight, dinh = 0
  for (let p = el.parentElement; p; p = p.parentElement) {
    if (/(auto|scroll|hidden)/.test(getComputedStyle(p).overflowY)) {
      const r = p.getBoundingClientRect()
      day = Math.min(day, r.bottom)
      dinh = Math.max(dinh, r.top)
      break
    }
  }
  const r = el.getBoundingClientRect()
  len.value = day - r.bottom < 200 && r.top - dinh > day - r.bottom
}
function moDs() {
  huongMo()
  mo.value = true
  dangGo.value = false
  to.value = loc.value.findIndex(m => m.value === giaTri.value)
}
function dongDs() {
  mo.value = false
  dangGo.value = false
  chu.value = nhanHien.value
}
function chon(m: MucChon | undefined) {
  if (!m) return
  giaTri.value = m.value
  dangGo.value = false
  chu.value = m.label
  mo.value = false
}
/** Rời ô / Enter khi không tô gợi ý: chốt chữ đang gõ — rỗng → bỏ giá trị; trùng hẳn một mục (không kể dấu, hoa thường) → mục đó;
 *  còn lại giữ nguyên chữ (`tuDo`), hoặc trả ô về giá trị cũ khi ô không cho gõ tự do. */
function chot() {
  if (!dangGo.value) { dongDs(); return }
  const t = chu.value.trim()
  const k = khongDau(t)
  const trung = t ? muc.value.find(m => khongDau(m.label) === k || khongDau(m.value) === k) : undefined
  if (mo.value && to.value >= 0 && loc.value[to.value]) { chon(loc.value[to.value]); return }
  if (trung) { chon(trung); return }
  if (!t || props.tuDo) giaTri.value = t
  dangGo.value = false
  mo.value = false
  void nextTick(() => { chu.value = nhanHien.value })
}
function go() {
  if (!mo.value) huongMo()
  dangGo.value = true
  mo.value = true
  const k = khongDau(chu.value.trim())
  const trung = loc.value.findIndex(m => khongDau(m.label) === k || khongDau(m.value) === k)
  // ô đã xóa trắng: không tô gì (Tab = bỏ giá trị); gõ trùng hẳn một mục: tô mục đó; còn lại tô gợi ý khớp đầu tiên
  to.value = !k ? -1 : trung >= 0 ? trung : loc.value.length ? 0 : -1
}
function phim(e: KeyboardEvent) {
  if (props.luoi) {
    if (e.altKey && e.key === 'ArrowDown') { e.preventDefault(); if (!mo.value) moDs(); return }
    if (!mo.value && (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Escape')) return     // lưới đổi dòng / trả ô
    if (e.key === 'Enter') {                                          // chốt rồi để lưới sang dòng kế
      if (mo.value && to.value >= 0) chon(loc.value[to.value])
      else if (dangGo.value) chot()
      return
    }
  }
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    if (!mo.value) { moDs(); return }
    const n = loc.value.length
    if (n) to.value = to.value < 0 ? (e.key === 'ArrowDown' ? 0 : n - 1) : (to.value + (e.key === 'ArrowDown' ? 1 : n - 1)) % n
    void nextTick(() => ds.value?.querySelector('[data-to="1"]')?.scrollIntoView({ block: 'nearest' }))
  } else if (e.key === 'Enter') {
    if (mo.value && to.value >= 0) {
      e.preventDefault()
      chon(loc.value[to.value])
    } else if (dangGo.value) {
      e.preventDefault()
      chot()
    }
  } else if (e.key === 'Escape' && mo.value) {
    e.preventDefault()
    mo.value = false               // thôi gợi ý, giữ chữ đang gõ
    to.value = -1
  }
}
function vao() {
  if (!props.luoi) moDs()
  if (!props.giuConTro) void nextTick(() => o.value?.select())
}
/** Ô lưới: bấm chuột là xổ (đang gõ dở thì xổ gợi ý theo chữ đang gõ, không bỏ chữ ấy). */
function bam() {
  if (!props.luoi || mo.value) return
  if (dangGo.value) { huongMo(); mo.value = true } else moDs()
}
</script>

<template>
  <div class="o-chon">
    <input :id="idO || undefined" ref="o" v-model="chu" type="text" :placeholder="placeholder || undefined" :aria-label="ariaLabel || undefined" role="combobox"
           :aria-expanded="mo" :aria-controls="id" aria-autocomplete="list" autocomplete="off" class="o-chon__o"
           :tabindex="khongTab ? -1 : undefined"
           @input="go" @keydown="phim" @focus="vao" @blur="chot" @click="bam">
    <span class="o-chon__mui" aria-hidden="true">▾</span>
    <ul v-show="mo && loc.length" :id="id" ref="ds" role="listbox" class="o-chon__ds" :class="{ len }">
      <li v-for="(m, i) in loc" :key="m.value" role="option" :aria-selected="m.value === giaTri" :data-to="i === to ? 1 : 0"
          :class="{ to: i === to, chon: m.value === giaTri }" @mousedown.prevent="chon(m)">{{ m.label }}<span
            v-if="m.phu" class="phu">{{ m.phu }}</span></li>
    </ul>
  </div>
</template>

<style scoped>
.o-chon { position: relative; width: 100%; }
.o-chon__o { width: 100%; height: 32px; border: 1px solid var(--gtdd-vien); border-radius: calc(var(--ui-radius) * 1.5); padding: 0 26px 0 10px;
  font-size: 14px; background: transparent; outline: none; }         /* cao 32 px + bo như UInput cỡ md: cùng hàng thẳng đáy */
.o-chon__o:focus { border-color: #0d0d0d; box-shadow: 0 0 0 1px #0d0d0d; }
.o-chon__mui { position: absolute; right: 9px; top: 50%; transform: translateY(-50%); color: var(--gtdd-chu-phu); pointer-events: none;
  font-size: 12px; }
.o-chon__ds { position: absolute; z-index: 50; left: 0; right: 0; top: calc(100% + 4px); max-height: 260px; overflow: auto; min-width: 12rem;
  background: #fff; border: 1px solid var(--gtdd-vien); border-radius: 10px; box-shadow: 0 6px 20px rgba(0, 0, 0, .08); padding: 4px;
  font-size: 14px; }
/* mục dài tự xuống dòng, không cắt chữ (18/11/2026 — nguồn gốc sử dụng đất ở Rà soát OCR dài hơn bề rộng ô) */
.o-chon__ds li { padding: 6px 10px; border-radius: 6px; cursor: pointer; white-space: normal; overflow-wrap: anywhere; line-height: 1.35; }
.o-chon__ds.len { top: auto; bottom: calc(100% + 4px); }
.o-chon__ds li.to, .o-chon__ds li:hover { background: var(--gtdd-nen-phu); }   /* rê chuột chỉ tô bằng CSS: gợi ý "đang tô" (Enter / Tab nhận) chỉ đổi bằng phím */
.o-chon__ds li.chon { font-weight: 500; }
.o-chon__ds li .phu { margin-left: 8px; color: var(--gtdd-chu-phu); font-weight: 400; }
</style>
