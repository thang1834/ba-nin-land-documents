<script setup lang="ts">
// Hai khối cạnh nhau có khe kéo + đổi bên (SplitPane — 05 mục 3.5, 12.3; thay BO_CUC_JS của ra_soat.py): khe kéo đổi độ rộng khối trái
// 25–70 % (nhớ localStorage `<nho>_trai`), nhấp đúp khe → về mặc định và xóa giá trị nhớ; doiBen() đổi bên bằng row-reverse (nhớ
// `<nho>_doi` '1' / '0') — thứ tự DOM, nên thứ tự phím Tab, giữ khối trái trước. Hai khối cao bằng nhau, tự cao vừa cửa sổ: từ đỉnh
// khung tới đáy vùng nhìn, tối thiểu 420 px; tính lại khi cửa sổ đổi cỡ và khi phần phía trên đổi cao.
// xep (trang Nhập đơn, như trang Streamlit): cửa sổ hẹp hơn 860 px thì hai khối xếp trên dưới (khối trái cao theo nội dung, khối phải
// 78vh), không có khe; độ rộng / đổi bên đã nhớ giữ nguyên cho lúc cửa sổ rộng lại.
import { onBeforeUnmount, onMounted, ref } from 'vue'

const props = withDefaults(defineProps<{ nhoTrai?: string; nhoDoi?: string; macDinh?: number; min?: number; max?: number; caoMin?: number;
  xep?: boolean }>(), { nhoTrai: '', nhoDoi: '', macDinh: 40, min: 25, max: 70, caoMin: 420, xep: false })

function docSo(k: string): number | null {
  if (!k) return null
  try {
    const v = Number(localStorage.getItem(k))
    return Number.isFinite(v) && v > 0 ? v : null
  } catch { return null }
}
function ghi(k: string, v: string | null) {
  if (!k) return
  try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v) } catch { /* trình duyệt chặn lưu */ }
}
function docDoi() {
  try { return !!props.nhoDoi && localStorage.getItem(props.nhoDoi) === '1' } catch { return false }
}

const trai = ref(Math.min(props.max, Math.max(props.min, docSo(props.nhoTrai) ?? props.macDinh)))
const doi = ref(docDoi())
const cao = ref(620)
const khung = ref<HTMLDivElement | null>(null)
const dangKeo = ref(false)

function doiBen() {
  doi.value = !doi.value
  ghi(props.nhoDoi, doi.value ? '1' : '0')
}
defineExpose({ doiBen })

function keoBatDau(e: PointerEvent) {
  dangKeo.value = true
  ;(e.target as HTMLElement).setPointerCapture(e.pointerId)
}
function keoDi(e: PointerEvent) {
  if (!dangKeo.value || !khung.value) return
  const r = khung.value.getBoundingClientRect()
  let pt = ((e.clientX - r.left) / r.width) * 100
  if (doi.value) pt = 100 - pt
  trai.value = Math.min(props.max, Math.max(props.min, Math.round(pt * 10) / 10))
}
function keoXong() {
  if (!dangKeo.value) return
  dangKeo.value = false
  ghi(props.nhoTrai, String(trai.value))
  window.dispatchEvent(new Event('resize'))
}
function veMacDinh() {
  trai.value = props.macDinh
  ghi(props.nhoTrai, null)
}

function vua() {
  const el = khung.value
  if (!el || document.fullscreenElement) return
  const dinh = el.getBoundingClientRect().top
  cao.value = Math.max(props.caoMin, Math.floor(window.innerHeight - dinh - 36))   // 36: đệm dưới của vùng trang
}
let ro: ResizeObserver | null = null
onMounted(() => {
  vua()
  window.addEventListener('resize', vua)
  const tren = khung.value?.parentElement
  if (tren && typeof ResizeObserver !== 'undefined') { ro = new ResizeObserver(() => setTimeout(vua, 0)); ro.observe(tren) }
})
onBeforeUnmount(() => { window.removeEventListener('resize', vua); ro?.disconnect() })
</script>

<template>
  <div ref="khung" class="gtdd-chia" :class="{ 'gtdd-chia--doi': doi, 'gtdd-chia--keo': dangKeo, 'gtdd-chia--xep': xep }" :style="{ height: `${cao}px` }">
    <div class="gtdd-chia__trai" :style="{ flexBasis: `${trai}%` }"><slot name="trai" /></div>
    <div class="gtdd-chia__khe" role="separator" aria-orientation="vertical" title="Kéo để đổi độ rộng; nhấp đúp để về mặc định"
         @pointerdown="keoBatDau" @pointermove="keoDi" @pointerup="keoXong" @pointercancel="keoXong" @dblclick="veMacDinh" />
    <div class="gtdd-chia__phai"><slot name="phai" /></div>
  </div>
</template>

<style scoped>
.gtdd-chia { display: flex; gap: 0; min-height: 0; }
.gtdd-chia--doi { flex-direction: row-reverse; }
.gtdd-chia__trai { flex: 0 0 auto; min-width: 0; height: 100%; }
.gtdd-chia__phai { flex: 1 1 0; min-width: 0; height: 100%; }
.gtdd-chia__khe { flex: 0 0 14px; cursor: col-resize; position: relative; touch-action: none; }
.gtdd-chia__khe::after { content: ""; position: absolute; top: 50%; left: 5px; width: 4px; height: 44px; margin-top: -22px; border-radius: 2px;
  background: #cbd5e1; }
.gtdd-chia--keo .gtdd-chia__khe::after { background: #1d4ed8; }
.gtdd-chia--keo, .gtdd-chia--keo * { user-select: none; }
.gtdd-chia--keo iframe { pointer-events: none; }        /* khung xem trước nuốt pointermove khi kéo khe qua nó */
@media (max-width: 859px) {
  .gtdd-chia--xep { flex-direction: column; gap: 12px; height: auto !important; }
  .gtdd-chia--xep > .gtdd-chia__trai { flex-basis: auto !important; height: auto; }
  .gtdd-chia--xep > .gtdd-chia__khe { display: none; }
  .gtdd-chia--xep > .gtdd-chia__phai { flex: none; height: 78vh; }
}
</style>
