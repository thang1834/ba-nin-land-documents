<script setup lang="ts">
// Khung in (PrintFrame — 10-tong-hop mục 3): khung `srcdoc` chứa nguyên HTML máy chủ dựng (đơn ĐKĐĐ: don_dang_ky.html_don, chữ đã
// thoát ở máy chủ — không ghép thêm chuỗi). Script nội tuyến của HTML tự thu nhỏ tờ A4 vừa bề rộng khung; ở đây đo lại chiều cao theo
// nội dung (nạp xong, khung đổi rộng). `inKhung()` chờ khung nạp xong đúng HTML hiện tại rồi gọi hộp in của trình duyệt trên khung
// (@media print của HTML đưa zoom về 1). sandbox giữ allow-scripts + allow-same-origin + allow-modals (B24: thiếu thì mất tự co và
// không gọi được print), chặn điều hướng trang cha / cửa sổ bật lên / gửi form.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ html: string; tieuDe?: string }>()
const khung = ref<HTMLIFrameElement | null>(null)
const cao = ref(400)
let choNap: Promise<void> = Promise.resolve()
let xongNap: (() => void) | null = null
let quanSat: ResizeObserver | null = null

function do_() {
  const d = khung.value?.contentDocument
  if (!d?.documentElement) return
  cao.value = Math.max(200, Math.ceil(d.documentElement.scrollHeight))
}

function batDauNap() {
  choNap = new Promise(r => { xongNap = r })
}
watch(() => props.html, batDauNap, { immediate: true })

function daNap() {
  do_()
  setTimeout(do_, 50)
  xongNap?.()
  xongNap = null
}

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && khung.value) {
    quanSat = new ResizeObserver(() => setTimeout(do_, 30))
    quanSat.observe(khung.value)
  }
})
onBeforeUnmount(() => quanSat?.disconnect())

/** Mở hộp in của trình duyệt với đúng nội dung đang hiện trong khung. */
async function inKhung() {
  await choNap
  const w = khung.value?.contentWindow
  if (!w) return
  w.focus()
  w.print()
}

defineExpose({ inKhung })
</script>

<template>
  <iframe ref="khung" :srcdoc="html" :title="tieuDe || 'Bản xem trước'" sandbox="allow-scripts allow-same-origin allow-modals"
          class="gtdd-khung-in" :style="{ height: `${cao}px` }" @load="daNap" />
</template>

<style scoped>
.gtdd-khung-in { width: 100%; border: 0; border-radius: 12px; background: #ececec; display: block; }
</style>
