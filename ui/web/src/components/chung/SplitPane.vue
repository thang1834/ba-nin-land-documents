<script setup lang="ts">
// Hai khối cạnh nhau có khe kéo + đổi bên (SplitPane — 05 mục 3.5, 12.3; thay BO_CUC_JS của ra_soat.py), dựng trên USplitter của Nuxt UI:
// khe kéo (chuột, hoặc đưa tiêu điểm vào khe rồi ← →) đổi độ rộng khối trái 25–70 % (nhớ localStorage `<nho>_trai`), nhấp đúp khe → về
// mặc định và xóa giá trị nhớ; doiBen() đổi bên (nhớ `<nho>_doi` '1' / '0') — USplitter dựng lại theo thứ tự mới, nên thứ tự phím Tab đi
// theo thứ tự trên màn hình; dữ liệu đang gõ nằm ở trang nên không mất. Hai khối cao bằng nhau, tự cao vừa cửa sổ: từ đỉnh khung tới đáy
// vùng nhìn, tối thiểu 420 px; tính lại khi cửa sổ đổi cỡ và khi phần phía trên đổi cao.
// xep (trang Nhập đơn, như trang Streamlit; Rà soát OCR từ 01/12/2026 — UX-6): cửa sổ hẹp hơn 860 px thì hai khối xếp trên dưới (khối
// trái cao theo nội dung, khối phải 78vh — `caoXep` đặt cao riêng từng khối), không có khe; độ rộng / đổi bên đã nhớ giữ nguyên cho lúc
// cửa sổ rộng lại. Quy tắc xếp chỉ nhắm USplitter của khung này (con trực tiếp): trước 01/12/2026 nó bắt cả thành phần Nuxt UI lồng bên
// trong (mọi `[data-slot="root"]`) — ô tích Có chung quyền của Nhập đơn bị dựng thành cột.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { chu } from '../../ngon-ngu'
import { CHIA_CAO_BAN_DAU, CHIA_CAO_TOI_THIEU, CHIA_MAC_DINH, CHIA_TOI_DA, CHIA_TOI_THIEU, DEM_DUOI_TRANG } from '../../kich-thuoc'

const props = withDefaults(defineProps<{ nhoTrai?: string; nhoDoi?: string; macDinh?: number; min?: number; max?: number; caoMin?: number;
  xep?: boolean; caoXep?: [string, string] }>(), { nhoTrai: '', nhoDoi: '', macDinh: CHIA_MAC_DINH, min: CHIA_TOI_THIEU, max: CHIA_TOI_DA, caoMin: CHIA_CAO_TOI_THIEU, xep: false,
  caoXep: () => ['auto', 'var(--gtdd-khoang-78-vh)'] })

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
const cao = ref(CHIA_CAO_BAN_DAU)
const khung = ref<HTMLDivElement | null>(null)
const chia = ref<{ panelsRef: { resize: (size: number) => void }[] } | null>(null)
const dangKeo = ref(false)

// Thứ tự khối = thứ tự trên màn hình (đổi bên thì khối phải đứng trước); cỡ khối phải là phần còn lại của khối trái.
const khoi = computed(() => {
  const t = { id: 'trai', slot: 'trai' as const, class: 'gtdd-chia__o-trai', defaultSize: trai.value, minSize: props.min, maxSize: props.max }
  const p = { id: 'phai', slot: 'phai' as const, class: 'gtdd-chia__o-phai', defaultSize: 100 - trai.value, minSize: 100 - props.max,
    maxSize: 100 - props.min }
  return doi.value ? [p, t] : [t, p]
})
const viTriTrai = computed(() => (doi.value ? 1 : 0))

function doiBen() {
  doi.value = !doi.value
  ghi(props.nhoDoi, doi.value ? '1' : '0')
}
defineExpose({ doiBen })

function boCuc(co: number[]) {
  const moi = Math.round((co[viTriTrai.value] ?? trai.value) * 10) / 10
  if (moi === trai.value) return                                   // bố cục lúc dựng / sau khi về mặc định: không ghi
  trai.value = moi
  ghi(props.nhoTrai, String(moi))
}
function keo(dang: boolean) {
  dangKeo.value = dang
  if (!dang) window.dispatchEvent(new Event('resize'))             // khung ảnh / bản xem trước tự vừa lại sau khi thả khe
}
function veMacDinh() {
  trai.value = props.macDinh
  ghi(props.nhoTrai, null)
  chia.value?.panelsRef[viTriTrai.value]?.resize(props.macDinh)
}

function vua() {
  const el = khung.value
  if (!el || document.fullscreenElement) return
  const dinh = el.getBoundingClientRect().top
  cao.value = Math.max(props.caoMin, Math.floor(window.innerHeight - dinh - DEM_DUOI_TRANG))   // đệm dưới của vùng trang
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
  <div ref="khung" class="gtdd-chia" :class="{ 'gtdd-chia--keo': dangKeo, 'gtdd-chia--xep': xep }"
       :style="{ height: `${cao}px`, '--gtdd-chia-cao-trai': caoXep[0], '--gtdd-chia-cao-phai': caoXep[1] }">
    <USplitter ref="chia" :key="doi ? 'doi' : 'thuong'" :items="khoi" class="size-full" :ui="{ panel: 'min-w-0', handle: 'w-3.5' }"
               @layout="boCuc" @dragging="(_i: number, dang: boolean) => keo(dang)">
      <template #trai><div class="gtdd-chia__khoi"><slot name="trai" /></div></template>
      <template #phai><div class="gtdd-chia__khoi"><slot name="phai" /></div></template>
      <template #resize-handle>
        <UTooltip :text="chu('chung.keo_rong')" :content="{ side: 'right' }">
          <div class="gtdd-chia__nam" @dblclick="veMacDinh" />
        </UTooltip>
      </template>
    </USplitter>
  </div>
</template>

<style scoped>
.gtdd-chia { min-height: var(--gtdd-khoang-0); }
.gtdd-chia__khoi { width: var(--gtdd-khoang-100-phan-tram); height: var(--gtdd-khoang-100-phan-tram); min-width: var(--gtdd-khoang-0); }
.gtdd-chia__nam { position: absolute; inset: var(--gtdd-khoang-0); }
.gtdd-chia__nam::after { content: ""; position: absolute; top: var(--gtdd-khoang-50-phan-tram); left: var(--gtdd-khoang-5); width: var(--gtdd-khoang-4); height: var(--gtdd-khoang-44); margin-top: var(--gtdd-khoang-am-22); border-radius: var(--gtdd-bo-goc-2);
  background: var(--gtdd-khe-keo); }
.gtdd-chia :deep([data-slot="handle"]:hover) .gtdd-chia__nam::after,
.gtdd-chia--keo .gtdd-chia__nam::after { background: var(--gtdd-chinh); }
.gtdd-chia--keo, .gtdd-chia--keo * { user-select: none; }
.gtdd-chia--keo :deep(iframe) { pointer-events: none; }        /* khung xem trước nuốt pointermove khi kéo khe qua nó */
@media (max-width: 859px) {
  .gtdd-chia--xep { height: auto !important; }
  .gtdd-chia--xep > :deep([data-slot="root"]) { flex-direction: column !important; gap: var(--gtdd-khoang-12); height: auto !important; }
  .gtdd-chia--xep > :deep([data-slot="root"] > [data-slot="panel"]) { flex: var(--gtdd-khong-gian) !important; overflow: visible !important; }
  .gtdd-chia--xep > :deep([data-slot="root"] > .gtdd-chia__o-trai) { order: var(--gtdd-thu-tu-truoc); height: var(--gtdd-chia-cao-trai); }   /* đã đổi bên vẫn xếp khối trái lên trên */
  .gtdd-chia--xep > :deep([data-slot="root"] > .gtdd-chia__o-phai) { height: var(--gtdd-chia-cao-phai); }
  .gtdd-chia--xep > :deep([data-slot="root"] > [data-slot="handle"]) { display: none; }
}
</style>
