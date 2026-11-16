<script setup lang="ts">
// Ký trên màn hình (16/11/2026 — bỏ máy chủ 8510): người dân ký bằng chuột, bút cảm ứng hoặc ngón tay (màn hình cảm ứng) vào khung
// trong hộp UModal; Dùng chữ ký → PNG nền trong suốt phát qua 'xong' để trang Nhập đơn nạp vào phiên đơn như chữ ký từ file
// (/api/nhap-don/dien-thoai/anh loai chu_ky — máy chủ giao diện cắt sát nét). Phần thuần: ky.ts.
import { computed, nextTick, ref, watch } from 'vue'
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
  <UModal v-model:open="mo" title="Ký trên màn hình" description="Ký bằng chuột, bút cảm ứng hoặc ngón tay vào khung dưới — chữ ký vào ô chữ ký của đơn."
          :ui="{ content: 'max-w-3xl' }">
    <template #body>
      <canvas ref="khung" :width="KHUNG_RONG" :height="KHUNG_CAO" class="nd-khung-ky" aria-label="Khung ký"
              @pointerdown="bam" @pointermove="keo" @pointerup="tha" @pointercancel="tha" @pointerleave="tha" />
      <p class="mt-2 text-xs text-[var(--gtdd-chu-phu)]">{{ co ? 'Ký xong bấm Dùng chữ ký. Ký hỏng thì Hoàn tác (bỏ nét cuối) hoặc Xóa hết.' : 'Chưa có nét ký.' }}</p>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton label="Hoàn tác" color="neutral" variant="ghost" :disabled="!co || dang" @click="hoanTac" />
        <UButton label="Xóa hết" color="neutral" variant="ghost" :disabled="!co || dang" @click="xoa" />
        <span class="flex-1" />
        <UButton label="Thôi" color="neutral" variant="outline" @click="mo = false" />
        <UButton label="Dùng chữ ký" color="primary" :disabled="!co" :loading="dang" @click="dung" />
      </div>
    </template>
  </UModal>
</template>

<style scoped>
.nd-khung-ky { display: block; width: 100%; aspect-ratio: 3 / 1; touch-action: none; cursor: crosshair; background: #fff;
  border: 1px dashed var(--ui-border-accented); border-radius: 6px; }
</style>
