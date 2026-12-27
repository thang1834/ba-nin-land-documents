<script setup lang="ts">
// Khung in (PrintFrame — 10-tong-hop mục 3, đã xoá 17/12/2026): khung `srcdoc` chứa nguyên HTML máy chủ dựng (đơn ĐKĐĐ: don_dang_ky.html_don, chữ đã
// thoát ở máy chủ — không ghép thêm chuỗi). Script nội tuyến của HTML tự thu nhỏ tờ A4 vừa bề rộng khung; ở đây đo lại chiều cao theo
// nội dung (nạp xong, khung đổi rộng). `inKhung()` chờ khung nạp xong đúng HTML hiện tại rồi gọi hộp in của trình duyệt trên khung
// (@media print của HTML đưa zoom về 1). sandbox phải có allow-scripts + allow-same-origin + allow-modals (B24: thiếu thì mất tự co và
// không gọi được print) — với srcdoc cùng nguồn, cặp allow-scripts + allow-same-origin nghĩa là KHÔNG còn cách ly thật (script trong khung
// gỡ được sandbox); chỉ còn chặn gửi form / cửa sổ bật lên / điều hướng trang cha. An toàn dựa vào nguồn HTML: máy chủ dựng, mọi chữ người
// gõ đã html.escape (don_dang_ky.html_don) — không bao giờ đưa HTML khác vào đây.
// vuaKhung (trang Nhập đơn): khung cao kín chỗ chứa (chỗ chứa phải có chiều cao), không đo theo nội dung; thuộc tính data-vua-khung báo
// script của html_don thu tờ vừa trọn khung (cả bề cao) và cuộn bên trong khi phóng to. cuaSo(): cửa sổ của khung (gọi ndZoom).
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { chu } from '../../ngon-ngu'
import { TRE_DO_KHUNG_IN_MS, TRE_DO_LAI_KHUNG_IN_MS } from '../../thoi-gian'
import { CAO_KHUNG_IN_BAN_DAU, CAO_KHUNG_IN_TOI_THIEU } from '../../kich-thuoc'

const props = defineProps<{ html: string; tieuDe?: string; vuaKhung?: boolean }>()
const khung = ref<HTMLIFrameElement | null>(null)
const cao = ref(CAO_KHUNG_IN_BAN_DAU)
let choNap: Promise<void> = Promise.resolve()
let xongNap: (() => void) | null = null
let quanSat: ResizeObserver | null = null

function do_() {
  if (props.vuaKhung) return
  const d = khung.value?.contentDocument
  if (!d?.documentElement) return
  cao.value = Math.max(CAO_KHUNG_IN_TOI_THIEU, Math.ceil(d.documentElement.scrollHeight))
}

function batDauNap() {
  xongNap?.()                                    // promise cũ resolve luôn: lượt in đang chờ nó không treo, vòng chờ dưới sẽ chờ tiếp promise mới
  choNap = new Promise(r => { xongNap = r })
}
watch(() => props.html, batDauNap, { immediate: true })

function daNap() {
  do_()
  setTimeout(do_, TRE_DO_KHUNG_IN_MS)
  xongNap?.()
  xongNap = null
}

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && khung.value) {
    quanSat = new ResizeObserver(() => setTimeout(do_, TRE_DO_LAI_KHUNG_IN_MS))
    quanSat.observe(khung.value)
  }
})
onBeforeUnmount(() => quanSat?.disconnect())

/** Mở hộp in của trình duyệt với đúng nội dung đang hiện trong khung. */
async function inKhung() {
  let p: Promise<void>
  do {                                           // html đổi giữa lúc chờ → chờ lần nạp của bản mới nhất
    p = choNap
    await p
  } while (p !== choNap)
  const w = khung.value?.contentWindow
  if (!w) return
  w.focus()
  w.print()
}

/** Cửa sổ của khung (null khi chưa gắn). */
function cuaSo(): Window | null {
  return khung.value?.contentWindow ?? null
}

defineExpose({ inKhung, cuaSo })
</script>

<template>
  <iframe ref="khung" :srcdoc="html" :title="tieuDe || chu('chung.ban_xem_truoc')" sandbox="allow-scripts allow-same-origin allow-modals"
          class="gtdd-khung-in" :data-vua-khung="vuaKhung ? '' : undefined" :style="{ height: vuaKhung ? 'var(--gtdd-khoang-100-phan-tram)' : `${cao}px` }"
          @load="daNap" />
</template>

<style scoped>
.gtdd-khung-in { width: var(--gtdd-khoang-100-phan-tram); border: var(--gtdd-khoang-0); border-radius: var(--gtdd-bo-goc-lon); background: var(--gtdd-muc-re); display: block; }
</style>
