<script setup lang="ts">
// Ký trên màn hình (16/11/2026 — bỏ máy chủ 8510): người dân ký bằng chuột, bút cảm ứng hoặc ngón tay (màn hình cảm ứng) vào khung
// trong hộp UModal; Dùng chữ ký → PNG nền trong suốt phát qua 'xong' để trang Nhập đơn nạp vào phiên đơn như chữ ký từ file
// (…/nhap-don/anh loai chu_ky — máy chủ trung tâm cắt sát nét). Phần thuần: ky.ts.
import { computed, nextTick, ref, watch } from 'vue'
import { chu } from '../../ngon-ngu'
import { coNet, diemTrongKhung, KHUNG_CAO, KHUNG_RONG, type Net, veLai } from './ky'

const mo = defineModel<boolean>('open', { default: false })
const props = defineProps<{ dang?: boolean }>()
const emit = defineEmits<{ xong: [anh: Blob] }>()

const khung = ref<HTMLCanvasElement | null>(null)
const cac = ref<Net[]>([])
const dangVe = ref(false)
const co = computed(() => coNet(cac.value))

function ctx() {
  return khung.value?.getContext('2d') ?? null
}
function ve() {
  const c = ctx()
  if (c) veLai(c, cac.value)
}
watch(mo, m => {
  if (!m) return
  cac.value = []
  void nextTick(ve)
})

function diem(e: PointerEvent) {
  return diemTrongKhung(e.clientX, e.clientY, khung.value!.getBoundingClientRect())
}
function bam(e: PointerEvent) {
  if (!khung.value || props.dang) return
  e.preventDefault()
  khung.value.setPointerCapture?.(e.pointerId)
  dangVe.value = true
  cac.value = [...cac.value, [diem(e)]]
  ve()
}
function keo(e: PointerEvent) {
  if (!dangVe.value) return
  e.preventDefault()
  const n = cac.value[cac.value.length - 1]!
  n.push(diem(e))
  ve()
}
function tha() {
  dangVe.value = false
}
function hoanTac() {
  cac.value = cac.value.slice(0, -1)
  ve()
}
function xoa() {
  cac.value = []
  ve()
}
function dung() {
  const k = khung.value
  if (!k || !co.value) return
  k.toBlob(b => { if (b) emit('xong', b) }, 'image/png')
}
</script>

<template>
  <UModal v-model:open="mo" :title="chu('kk.tieu_de')" :description="chu('kk.mo_ta')"
          :ui="{ content: 'max-w-3xl' }">
    <template #body>
      <canvas ref="khung" :width="KHUNG_RONG" :height="KHUNG_CAO" class="nd-khung-ky" :aria-label="chu('kk.aria_khung')"
              @pointerdown="bam" @pointermove="keo" @pointerup="tha" @pointercancel="tha" @pointerleave="tha" />
      <p class="mt-2 text-xs text-[var(--gtdd-chu-phu)]">{{ co ? chu('kk.nhac_co_net') : chu('kk.chua_co_net') }}</p>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton :label="chu('kk.hoan_tac')" color="neutral" variant="ghost" :disabled="!co || dang" @click="hoanTac" />
        <UButton :label="chu('kk.xoa_het')" color="neutral" variant="ghost" :disabled="!co || dang" @click="xoa" />
        <span class="flex-1" />
        <UButton :label="chu('chung.huy')" color="neutral" variant="outline" @click="mo = false" />
        <UButton :label="chu('kk.dung_chu_ky')" color="primary" :disabled="!co" :loading="dang" @click="dung" />
      </div>
    </template>
  </UModal>
</template>

<style scoped>
.nd-khung-ky { display: block; width: var(--gtdd-khoang-100-phan-tram); aspect-ratio: var(--gtdd-ti-le-ky); touch-action: none; cursor: crosshair; background: var(--gtdd-nen-giay);
  border: var(--gtdd-khoang-1) dashed var(--ui-border-accented); border-radius: var(--gtdd-bo-goc-nho); }
</style>
