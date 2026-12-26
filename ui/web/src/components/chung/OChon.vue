<script setup lang="ts">
// Ô chọn gõ được của form (Nhập đơn, Rà soát OCR) và lưới thửa của Nhập đơn. 29/11/2026 dựng trên UInputMenu của Nuxt UI (người dùng
// chốt 28/11/2026: chỉ dùng component Nuxt UI v4, "OChon → UInputMenu giữ hành vi gõ"), kiểu `autocomplete` — chữ trong ô là giá trị nên
// gõ được chữ ngoài danh sách; thành phần này chỉ giữ phần UInputMenu không tự làm. Hành vi (11/11/2026, người dùng: "ko để dấu -, ko có
// chọn khác gõ tay, cho phép gõ tay ở đó luôn, ô luôn để trống"):
//   - ô trống thì để trống (không chữ mờ, không mục "—"); muốn bỏ giá trị thì xóa chữ trong ô;
//   - vào ô là xổ danh sách, tô sẵn mục đang chọn (ô trống / giá trị ngoài danh sách: không tô gì); vào ô bôi đen cả chữ, trừ `giuConTro`;
//   - gõ vài chữ (không cần dấu, mọi từ phải khớp — lọc theo cả chữ phụ) để lọc; gợi ý khớp đầu được tô sẵn, gõ trùng hẳn một mục thì mục
//     đó lên đầu; ↑ ↓ đổi gợi ý tô (đi vòng), rê chuột không đổi gợi ý tô; không mục nào khớp thì danh sách ẩn;
//   - Enter / Tab / bấm ra ngoài: có gợi ý đang tô → nhận gợi ý đó; không → GIỮ NGUYÊN chữ đã gõ làm giá trị (`tuDo`), xóa trắng → bỏ
//     giá trị; Esc: thôi gợi ý, giữ chữ đang gõ (Tab sau đó nhận đúng chữ ấy);
//   - giá trị chỉ báo ra ngoài khi chốt (không theo từng phím); bấm chuột vào mục không lấy tiêu điểm khỏi ô (chọn xong gõ tiếp được);
//   - một điểm dừng Tab; danh sách vẽ ở cuối trang (không chen vào thứ tự Tab — trước đây Tab sau ô có danh sách dài rơi về <body>);
//     nhãn UFormField trỏ vào ô gõ.
// Mục có thể kèm chữ phụ (`phu` — tên của mã loại đất): hiện mờ sau nhãn trong danh sách; ô chỉ hiện nhãn, giá trị là `value`.
// Lưới chế độ Bảng của Rà soát OCR dùng OChonLuoi (phím kiểu Excel).
import { computed, nextTick, ref, useAttrs, watch } from 'vue'
import { khongDau } from './chu'

defineOptions({ inheritAttrs: false })

export interface MucChon { value: string; label: string; phu?: string }

const props = withDefaults(defineProps<{
  items: (string | MucChon)[]; placeholder?: string; ariaLabel?: string; tuDo?: boolean
  khongTab?: boolean               // ô không là điểm dừng phím Tab (vẫn bấm chuột / ↑ ↓ vào được) — cột ít gõ của lưới nhiều thửa
  giuConTro?: boolean              // vào ô: con trỏ ở đúng chỗ bấm, không bôi đen cả ô — ô thường gõ số (CCCD), hay sửa một chữ số
  // chỉ dựng UInputMenu khi ô có tiêu điểm, lúc khác là UInput chỉ đọc hiện chữ — lưới nhiều thửa của Nhập đơn (tới 1.000 dòng × 4 ô
  // chọn: dán 1.000 dòng 7,2 giây khi mọi ô là UInputMenu, so với 3,3 giây của ô tự dựng cũ — đo 29/11/2026, Vite dev)
  nhe?: boolean
}>(), { placeholder: '', ariaLabel: '', tuDo: true, khongTab: false, giuConTro: false, nhe: false })
const giaTri = defineModel<string>({ default: '' })

// lớp / kiểu của nơi dùng đặt lên khung ngoài (CSS có phạm vi của trang bám vào đó); thuộc tính khác (variant, phím…) vào UInputMenu
const attrs = useAttrs()
const conLai = computed(() => {
  const { class: _lop, style: _kieu, ...r } = attrs
  return r
})

const muc = computed<MucChon[]>(() => props.items.map(x => typeof x === 'string' ? { value: x, label: x } : x))
/** Chữ hiện trong ô: nhãn của mục đang chọn; giá trị gõ tay (ngoài danh sách) hiện nguyên văn. */
const nhanHien = computed(() => muc.value.find(x => x.value === giaTri.value)?.label ?? giaTri.value)

const goc = ref<HTMLElement | null>(null)
const dung = ref(!props.nhe)         // đã dựng UInputMenu (luôn, trừ ô `nhe` chưa có tiêu điểm)
const chu = ref('')                 // chữ trong ô (giá trị của UInputMenu): nhãn của mục đã chọn, giá trị gõ tay, hoặc chữ đang gõ
const dangGo = ref(false)
const mo = ref(false)
const to = ref<string>()             // nhãn của gợi ý đang tô (undefined = không tô gì: Enter / Tab giữ chữ đang gõ)
let diChuyen = false                 // đang xử lý ↑ ↓ của người dùng (tô do người dùng chọn, không phải Reka tự tô)
let vuaChon = false                  // vừa chọn mục: Reka báo lại nhãn mục làm chữ trong ô — bỏ qua lần đó
const lopDs = `o-chon-ds-${Math.random().toString(36).slice(2, 9)}`
// danh sách: rộng ít nhất bằng ô (12rem), mục dài tự xuống dòng (18/11/2026 — nguồn gốc sử dụng đất dài hơn bề rộng ô)
const UI = { content: `min-w-48 ${lopDs}`, itemLabel: 'whitespace-normal [overflow-wrap:anywhere]' }
// không mục nào khớp: danh sách ẩn hẳn (không che ô dưới); mousedown không lấy tiêu điểm khỏi ô
const NOI_DUNG = Object.assign({ hideWhenEmpty: true }, { onMousedown: (e: MouseEvent) => e.preventDefault() })

watch(nhanHien, v => { if (!dangGo.value) chu.value = v }, { immediate: true })

const loc = computed(() => {
  const tu = dangGo.value ? khongDau(chu.value).split(/\s+/).filter(Boolean) : []
  const ds = tu.length ? muc.value.filter(m => tu.every(t => khongDau(`${m.label} ${m.phu ?? ''}`).includes(t))) : muc.value
  const k = dangGo.value ? khongDau(chu.value.trim()) : ''
  const i = k ? ds.findIndex(m => khongDau(m.label) === k || khongDau(m.value) === k) : -1
  return i > 0 ? [ds[i]!, ...ds.slice(0, i), ...ds.slice(i + 1)] : ds    // trùng hẳn một mục: mục đó lên đầu (được tô sẵn)
})
const mucMenu = computed(() => loc.value.map(m => ({ label: m.label, phu: m.phu, onSelect: () => chon(m) })))

function chon(m: MucChon | undefined) {
  if (!m) return
  vuaChon = true
  void nextTick(() => { vuaChon = false })
  giaTri.value = m.value
  dangGo.value = false
  chu.value = m.label
  to.value = undefined
}
/** Chữ trong ô đổi: mỗi phím gõ, hoặc nhãn của mục vừa chọn (đã xử lý ở `chon`). */
function doiChu(v: unknown) {
  if (vuaChon) return
  chu.value = typeof v === 'string' ? v : ''
  dangGo.value = true
}
/** Rời ô / Enter khi không tô gợi ý: chốt chữ đang gõ — rỗng → bỏ giá trị; trùng hẳn một mục (không kể dấu, hoa thường) → mục đó;
 *  còn lại giữ nguyên chữ (`tuDo`), hoặc trả ô về giá trị cũ khi ô không cho gõ tự do. */
function chot() {
  if (!dangGo.value) { chu.value = nhanHien.value; return }
  // không đòi danh sách còn mở: bấm chuột ra ngoài thì Reka đóng danh sách (pointerdown) TRƯỚC khi ô mất tiêu điểm — gợi ý đang tô vẫn
  // được nhận; Esc / chọn mục / rời ô mới bỏ `to`; mục không còn trong danh sách đang lọc thì không nhận
  const dangTo = to.value !== undefined ? loc.value.find(m => m.label === to.value) : undefined
  if (dangTo) { chon(dangTo); return }
  const t = chu.value.trim()
  const k = khongDau(t)
  const trung = t ? muc.value.find(m => khongDau(m.label) === k || khongDau(m.value) === k) : undefined
  if (trung) { chon(trung); return }
  if (!t || props.tuDo) giaTri.value = t
  dangGo.value = false
  void nextTick(() => { chu.value = nhanHien.value })
}
function doiMo(v: boolean) {
  mo.value = v
}
/** Reka tô mục đầu khi mở danh sách lúc ô chưa có mục nào được chọn, và khi ô bị xóa trắng — ô cũ không tô gì (Enter / Tab không nhận
 *  mục đầu): bỏ tô bằng sự kiện rời chuột của danh sách (Reka thôi tô khi chuột rời đi). ↑ ↓ của người dùng thì giữ.
 *  Gắn với Nuxt UI 4.13.1 / reka-ui 2.11: gốc ListboxRoot là phần tử `[data-slot="root"]` của UInputMenu và nghe `pointerleave` để
 *  thôi tô — nâng bản thì chạy lại tests/o-chon.test.ts (ca "không tô mục nào", "↓ tô mục đầu"). */
function doiTo(p?: { value?: unknown }) {
  const nhan = typeof p?.value === 'string' ? p.value : undefined
  const tuTo = !diChuyen && (dangGo.value ? !chu.value.trim() : !muc.value.some(m => m.label === chu.value))
  if (nhan !== undefined && tuTo) {
    to.value = undefined
    goc.value?.querySelector('[data-slot="root"]')?.dispatchEvent(new Event('pointerleave'))
    return
  }
  to.value = nhan
}
function ghiPhim(e: KeyboardEvent) {
  diChuyen = ['ArrowDown', 'ArrowUp', 'Home', 'End', 'PageDown', 'PageUp'].includes(e.key)
}
function phim(e: KeyboardEvent) {
  diChuyen = false
  if (e.key === 'Escape') to.value = undefined                       // thôi gợi ý: Tab / Enter sau đó nhận đúng chữ đang gõ
  if (e.key === 'Enter' && !e.defaultPrevented && !e.isComposing && dangGo.value) {    // Reka đã nhận gợi ý đang tô thì chặn phím sẵn
    e.preventDefault()
    chot()
  }
}
function vao(e: FocusEvent) {
  const o = e.target
  if (!(o instanceof HTMLInputElement) || props.giuConTro) return  // Nuxt UI cũng phát focus giả khi mở danh sách
  void nextTick(() => o.select())
}
function roi(e: FocusEvent) {
  if (!(e.target instanceof HTMLInputElement)) return              // blur giả khi đóng danh sách
  if ((e.relatedTarget as Element | null)?.closest?.(`.${lopDs}`)) return
  chot()
  doiMo(false)
  to.value = undefined
  if (props.nhe) dung.value = false
}
/** Ô `nhe`: ô chữ chỉ đọc vừa nhận tiêu điểm (chuột, ← → / Enter của lưới) → dựng UInputMenu rồi chuyển tiêu điểm sang ô gõ của nó
 *  (xổ danh sách như mọi ô chọn); phím gõ kế tiếp tới sau lượt vẽ lại nên rơi vào ô mới. */
function batDau() {
  if (dung.value) return
  dung.value = true
  void nextTick(() => goc.value?.querySelector<HTMLInputElement>('input[role="combobox"]')?.focus())
}
</script>

<template>
  <div ref="goc" class="o-chon" :class="$attrs.class" :style="$attrs.style as never" @keydown.capture="ghiPhim" @focusin="batDau">
    <!-- highlight-on-hover false: rê chuột không đổi gợi ý đang tô (Enter / Tab chỉ nhận gợi ý chọn bằng phím) -->
    <UInputMenu v-if="dung" :model-value="chu" :open="mo" mode="autocomplete" :items="mucMenu" value-key="label" ignore-filter loop
                open-on-focus :highlight-on-hover="false" :placeholder="placeholder || undefined" :aria-label="ariaLabel || undefined"
                :tabindex="khongTab ? -1 : undefined" :content="NOI_DUNG" :ui="UI" class="w-full"
                @update:model-value="doiChu" @update:open="doiMo" @highlight="doiTo" @focus="vao" @blur="roi" @keydown="phim" v-bind="conLai">
      <template #item-label="{ item }">{{ item.label }}<span v-if="item.phu" class="ms-2 text-muted">{{ item.phu }}</span></template>
    </UInputMenu>
    <UInput v-else :model-value="nhanHien" readonly :aria-label="ariaLabel || undefined" :tabindex="khongTab ? -1 : undefined" class="w-full"
            v-bind="conLai" />
  </div>
</template>

<style scoped>
.o-chon { width: var(--gtdd-khoang-100-phan-tram); }
</style>
