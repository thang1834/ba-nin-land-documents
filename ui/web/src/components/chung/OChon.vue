<script setup lang="ts">
// Ô chọn gõ-lọc (04 mục 12, ND-16): mục trống '' hiện "—" đứng đầu; gõ vài chữ (không cần dấu) để lọc, mục khớp đầu tiên được tô sẵn,
// Enter chọn mục đang tô — KHÔNG tạo giá trị mới; ↑ ↓ đổi mục tô; Esc bỏ; Tab sang ô kế (một điểm dừng duy nhất: không nút ×, không nút
// ?, mục danh sách không nhận tiêu điểm). `khac`: thêm mục cuối "Khác — gõ tay…" — trang tự hiện ô "<nhãn> (gõ tay)" khi chọn.
// Tự viết thay UInputMenu: Combobox của Reka không tô sẵn mục khớp đầu khi lọc theo cách bỏ dấu, nên Enter sau khi gõ không chọn được.
import { computed, nextTick, ref, watch } from 'vue'
import { khongDau } from './chu'

export interface MucChon { value: string; label: string }

const props = withDefaults(defineProps<{ items: (string | MucChon)[]; khac?: string; placeholder?: string; ariaLabel?: string }>(),
  { khac: '', placeholder: '', ariaLabel: '' })
const giaTri = defineModel<string>({ default: '' })

const muc = computed<MucChon[]>(() => [
  { value: '', label: '—' },
  ...props.items.map(x => typeof x === 'string' ? { value: x, label: x } : x),
  ...(props.khac ? [{ value: props.khac, label: props.khac }] : []),
])
const nhanHien = computed(() => {
  const m = muc.value.find(x => x.value === giaTri.value)
  return m ? (m.value ? m.label : '') : giaTri.value
})

const o = ref<HTMLInputElement | null>(null)
const ds = ref<HTMLUListElement | null>(null)
const mo = ref(false)
const chu = ref('')                  // chữ trong ô: nhãn của mục đã chọn, hoặc chữ đang gõ để lọc
const dangGo = ref(false)
const to = ref(0)
const id = `o-chon-${Math.random().toString(36).slice(2, 9)}`

watch(nhanHien, v => { if (!dangGo.value) chu.value = v }, { immediate: true })

const loc = computed(() => {
  const tu = dangGo.value ? khongDau(chu.value).split(/\s+/).filter(Boolean) : []
  return tu.length ? muc.value.filter(m => m.value && tu.every(t => khongDau(m.label).includes(t))) : muc.value
})

function moDs() {
  mo.value = true
  dangGo.value = false
  const i = loc.value.findIndex(m => m.value === giaTri.value)
  to.value = i < 0 ? 0 : i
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
  chu.value = m.value ? m.label : ''
  mo.value = false
}
function go() {
  dangGo.value = true
  mo.value = true
  to.value = 0
}
function phim(e: KeyboardEvent) {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    if (!mo.value) { moDs(); return }
    const n = loc.value.length
    if (n) to.value = (to.value + (e.key === 'ArrowDown' ? 1 : n - 1)) % n
    void nextTick(() => ds.value?.querySelector('[data-to="1"]')?.scrollIntoView({ block: 'nearest' }))
  } else if (e.key === 'Enter') {
    if (mo.value) {
      e.preventDefault()
      chon(loc.value[to.value])
    }
  } else if (e.key === 'Escape' && mo.value) {
    e.preventDefault()
    dongDs()
  }
}
function vao() {
  moDs()
  void nextTick(() => o.value?.select())
}
</script>

<template>
  <div class="o-chon">
    <input ref="o" v-model="chu" type="text" :placeholder="placeholder || '—'" :aria-label="ariaLabel || undefined" role="combobox"
           :aria-expanded="mo" :aria-controls="id" aria-autocomplete="list" autocomplete="off" class="o-chon__o"
           @input="go" @keydown="phim" @focus="vao" @blur="dongDs">
    <span class="o-chon__mui" aria-hidden="true">▾</span>
    <ul v-show="mo" :id="id" ref="ds" role="listbox" class="o-chon__ds">
      <li v-for="(m, i) in loc" :key="m.value || '_trong'" role="option" :aria-selected="m.value === giaTri" :data-to="i === to ? 1 : 0"
          :class="{ to: i === to, chon: m.value === giaTri }" @mousedown.prevent="chon(m)" @mousemove="to = i">{{ m.label }}</li>
      <li v-if="!loc.length" class="trong">Không có mục nào khớp</li>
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
.o-chon__ds li { padding: 6px 10px; border-radius: 6px; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.o-chon__ds li.to { background: var(--gtdd-nen-phu); }
.o-chon__ds li.chon { font-weight: 500; }
.o-chon__ds li.trong { color: var(--gtdd-chu-phu); cursor: default; }
</style>
