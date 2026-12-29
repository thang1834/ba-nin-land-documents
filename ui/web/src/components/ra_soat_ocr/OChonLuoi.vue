<script setup lang="ts">
// Ô chọn gõ được trong lưới chế độ Bảng của Rà soát OCR (LuoiHoSo.vue — gõ như Excel). Tách khỏi OChon 29/11/2026 khi các ô chọn của
// form chuyển sang UInputMenu: lưới cần phím mà UInputMenu không nhường — ô giữ nguyên là ngoại lệ có chủ đích (docs/giao-dien.md mục 1).
//   - vào ô bằng phím KHÔNG xổ danh sách (đi dọc cột bằng Enter không bị danh sách che ô dưới); gõ chữ mới xổ, Alt + ↓ xổ; bấm chuột vào
//     ô thì xổ như ô chọn của Excel (19/11/2026, người dùng: "dropdown này chưa xổ ra"); đang gõ dở thì xổ gợi ý theo chữ đang gõ;
//   - danh sách đóng thì ↑ ↓ Enter Esc để lưới dùng (đổi dòng, trả ô); Enter khi đang gõ chốt gợi ý rồi để lưới sang dòng kế;
//   - gõ vài chữ (không cần dấu) để lọc, gợi ý khớp đầu được tô sẵn (gõ trùng hẳn một mục thì tô mục đó); ↑ ↓ đổi gợi ý tô khi danh
//     sách mở; Esc thôi gợi ý, giữ chữ đang gõ; rời ô: có gợi ý đang tô → nhận gợi ý đó, không khớp → giữ nguyên chữ đã gõ, xóa trắng →
//     bỏ giá trị; `giuConTro`: bấm chuột giữ con trỏ ở chỗ bấm (ô I gõ số CCCD), không bôi đen cả ô.
// Danh sách tabindex −1: Chrome cho khung cuộn được nhận Tab — Tab rơi vào danh sách rồi danh sách ẩn thì tiêu điểm về <body>.
import { computed, nextTick, ref, watch } from 'vue'
import { khongDau } from '../chung/chu'
import { NGUONG_MO_LEN_DANH_SACH } from '../../kich-thuoc'

const props = withDefaults(defineProps<{ items: { value: string; label: string }[]; ariaLabel?: string; giuConTro?: boolean }>(), { ariaLabel: '', giuConTro: false })
const giaTri = defineModel<string>({ default: '' })

const o = ref<HTMLInputElement | null>(null)
const ds = ref<HTMLUListElement | null>(null)
const mo = ref(false)
const chu = ref('')                  // chữ trong ô: giá trị, hoặc chữ đang gõ
const dangGo = ref(false)
const to = ref(-1)                   // gợi ý đang tô (−1 = không tô gì)
const len = ref(false)               // danh sách mở lên trên ô (dưới không đủ chỗ trong khung cuộn chứa ô)
const id = `o-chon-${Math.random().toString(36).slice(2, 9)}`

// mục {value, label}: chữ trong ô là nhãn của giá trị đang chọn (#1046 đợt 141 — nhãn gợi ý cố định theo ngôn ngữ,
// giá trị gửi máy chủ giữ nguyên); gõ lọc theo cả nhãn lẫn giá trị gốc, gõ trùng nhãn/giá trị thì nhận giá trị đó
const nhanHien = computed(() => props.items.find(m => m.value === giaTri.value)?.label ?? giaTri.value)
const loc = computed(() => {
  const tu = dangGo.value ? khongDau(chu.value).split(/\s+/).filter(Boolean) : []
  return tu.length ? props.items.filter(m => tu.every(t => khongDau(`${m.label} ${m.value}`).includes(t))) : props.items
})
watch(nhanHien, v => { if (!dangGo.value) chu.value = v }, { immediate: true })

/** Ô gần đáy khung cuộn thì danh sách mở lên trên — mở xuống sẽ bị khung cắt. */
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
  len.value = day - r.bottom < NGUONG_MO_LEN_DANH_SACH && r.top - dinh > day - r.bottom
}
function moDs() {
  huongMo()
  mo.value = true
  dangGo.value = false
  to.value = loc.value.findIndex(m => m.value === giaTri.value)
}
function chon(m: { value: string; label: string } | undefined) {
  if (m === undefined) return
  giaTri.value = m.value
  dangGo.value = false
  chu.value = m.label
  mo.value = false
}
/** Rời ô / Enter khi không tô gợi ý: rỗng → bỏ giá trị; trùng hẳn một mục (không kể dấu, hoa thường) → mục đó; còn lại giữ nguyên chữ. */
function chot() {
  if (!dangGo.value) { mo.value = false; chu.value = nhanHien.value; return }
  if (mo.value && to.value >= 0 && loc.value[to.value] !== undefined) { chon(loc.value[to.value]); return }
  const t = chu.value.trim()
  const trung = t ? props.items.find(m => khongDau(m.label) === khongDau(t) || khongDau(m.value) === khongDau(t)) : undefined
  if (trung !== undefined) { chon(trung); return }
  giaTri.value = t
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
  to.value = !k ? -1 : trung >= 0 ? trung : loc.value.length ? 0 : -1
}
function phim(e: KeyboardEvent) {
  if (e.altKey && e.key === 'ArrowDown') { e.preventDefault(); if (!mo.value) moDs(); return }
  if (!mo.value && (e.key === 'ArrowDown' || e.key === 'ArrowUp' || e.key === 'Escape')) return     // lưới đổi dòng / trả ô
  if (e.key === 'Enter') {                                            // chốt rồi để lưới sang dòng kế (không chặn phím)
    if (mo.value && to.value >= 0) chon(loc.value[to.value])
    else if (dangGo.value) chot()
  } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    const n = loc.value.length
    if (n) to.value = to.value < 0 ? (e.key === 'ArrowDown' ? 0 : n - 1) : (to.value + (e.key === 'ArrowDown' ? 1 : n - 1)) % n
    void nextTick(() => ds.value?.querySelector('[data-to="1"]')?.scrollIntoView({ block: 'nearest' }))
  } else if (e.key === 'Escape') {
    e.preventDefault()
    mo.value = false                                                  // thôi gợi ý, giữ chữ đang gõ
    to.value = -1
  }
}
function vao() {
  if (!props.giuConTro) void nextTick(() => o.value?.select())
}
function bam() {
  if (mo.value) return
  if (dangGo.value) { huongMo(); mo.value = true } else moDs()
}
</script>

<template>
  <div class="o-chon">
    <input ref="o" v-model="chu" type="text" :aria-label="ariaLabel || undefined" role="combobox" :aria-expanded="mo" :aria-controls="id"
           aria-autocomplete="list" autocomplete="off" class="o-chon__o" @input="go" @keydown="phim" @focus="vao" @blur="chot" @click="bam">
    <span class="o-chon__mui" aria-hidden="true">▾</span>
    <ul v-show="mo && loc.length" :id="id" ref="ds" role="listbox" tabindex="-1" class="o-chon__ds" :class="{ len }">
      <li v-for="(m, i) in loc" :key="m.value" role="option" :aria-selected="m.value === giaTri" :data-to="i === to ? 1 : 0"
          :class="{ to: i === to, chon: m.value === giaTri }" @mousedown.prevent="chon(m)">{{ m.label }}</li>
    </ul>
  </div>
</template>

<style scoped>
.o-chon { position: relative; width: var(--gtdd-khoang-100-phan-tram); }
.o-chon__o { width: var(--gtdd-khoang-100-phan-tram); height: var(--gtdd-khoang-32); border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-o-nhap); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-26) var(--gtdd-khoang-0) var(--gtdd-khoang-10);
  font-size: var(--gtdd-co-chu-14); background: transparent; outline: none; }
.o-chon__o:focus { border-color: var(--gtdd-chinh); box-shadow: var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-chinh); }
.o-chon__mui { position: absolute; right: var(--gtdd-khoang-9); top: var(--gtdd-khoang-50-phan-tram); transform: translateY(var(--gtdd-khoang-am-50-phan-tram)); color: var(--gtdd-chu-phu); pointer-events: none;
  font-size: var(--gtdd-co-chu-12); }
.o-chon__ds { position: absolute; z-index: var(--gtdd-tang-ds-chon-luoi); left: var(--gtdd-khoang-0); right: var(--gtdd-khoang-0); top: calc(var(--gtdd-khoang-100-phan-tram) + var(--gtdd-khoang-4)); max-height: var(--gtdd-ds-chon-luoi-cao-toi-da); overflow: auto; min-width: var(--gtdd-ds-o-chon-rong-toi-thieu);
  background: var(--gtdd-nen); border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-10); box-shadow: var(--gtdd-bong-noi-nhat); padding: var(--gtdd-khoang-4);
  font-size: var(--gtdd-co-chu-14); outline: none; }
/* mục dài tự xuống dòng, không cắt chữ (18/11/2026 — nguồn gốc sử dụng đất dài hơn bề rộng ô) */
.o-chon__ds li { padding: var(--gtdd-khoang-6) var(--gtdd-khoang-10);; border-radius: var(--gtdd-bo-goc-nho); cursor: pointer; white-space: normal; overflow-wrap: anywhere; line-height: var(--gtdd-dong-1-35); }
.o-chon__ds.len { top: auto; bottom: calc(var(--gtdd-khoang-100-phan-tram) + var(--gtdd-khoang-4)); }
.o-chon__ds li.to, .o-chon__ds li:hover { background: var(--gtdd-nen-phu); }   /* rê chuột chỉ tô bằng CSS: gợi ý "đang tô" chỉ đổi bằng phím */
.o-chon__ds li.chon { font-weight: var(--gtdd-dam-500); }
</style>
