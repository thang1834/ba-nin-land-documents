<script setup lang="ts">
// Khung ký toàn màn hình của trang Chụp CCCD + ký (TrangChup.vue) — như khối ký toàn màn hình của trang điện thoại 8510 cũ (13/11/2026):
// UModal fullscreen phủ kín màn hình (Esc / Hủy đóng); điện thoại cầm dọc (hay khóa xoay) thì cả khối quay 90° bằng CSS để khung ký
// nằm theo chiều dài màn hình, toạ độ chạm đổi theo (chup.ts diemKy). Nét giữ dạng điểm: xoay máy / đổi cỡ thì vẽ lại vừa khung mới
// (coGianNet). Ngón thứ hai chạm lúc đang ký bị bỏ qua. Gửi chữ ký → PNG nền trong suốt, nét đen (máy chủ cắt sát nét).
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { MAU_DEN } from '../../mau-du-lieu'
import { coGianNet, type Diem, diemKy, doDayNet, type Net } from './chup'

const mo = defineModel<boolean>('open', { default: false })
const props = defineProps<{ dang?: boolean }>()
const emit = defineEmits<{ xong: [anh: Blob] }>()

const khung = ref<HTMLCanvasElement | null>(null)
const cac = ref<Net[]>([])
const xoay = ref(false)
const co = computed(() => cac.value.length > 0)
let net: Net | null = null
let tro: number | null = null

const tiLe = () => window.devicePixelRatio || 1
function veLai() {
  const c = khung.value
  const g = c?.getContext('2d')
  if (!c || !g) return
  g.clearRect(0, 0, c.width, c.height)
  g.strokeStyle = g.fillStyle = MAU_DEN
  g.lineCap = 'round'
  g.lineJoin = 'round'
  for (const n of cac.value) {
    g.lineWidth = n.r
    const [a, b] = n.d[0]!
    g.beginPath()
    g.arc(a, b, n.r / 2, 0, Math.PI * 2)
    g.fill()
    if (n.d.length < 2) continue
    g.beginPath()
    g.moveTo(a, b)
    for (const [x, y] of n.d.slice(1)) g.lineTo(x, y)
    g.stroke()
  }
}
// Cỡ canvas theo cỡ khung trên màn hình (clientWidth / clientHeight không tính phép quay) × tỉ lệ điểm ảnh
function khoiTao() {
  xoay.value = window.innerHeight > window.innerWidth
  void nextTick(() => {
    const c = khung.value
    if (!c) return
    const w = Math.round(c.clientWidth * tiLe()), h = Math.round(c.clientHeight * tiLe())
    if (!w || !h || (c.width === w && c.height === h)) return
    cac.value = coGianNet(cac.value, [c.width, c.height], [w, h])
    c.width = w
    c.height = h
    veLai()
  })
}
watch(mo, m => {
  if (m) {
    cac.value = []
    window.addEventListener('resize', khoiTao)
    khoiTao()
  } else window.removeEventListener('resize', khoiTao)
}, { immediate: true })
onBeforeUnmount(() => window.removeEventListener('resize', khoiTao))

function diem(e: PointerEvent): Diem {
  const c = khung.value!
  return diemKy(e.clientX, e.clientY, c.getBoundingClientRect(), xoay.value, c.width, c.height)
}
function bam(e: PointerEvent) {
  if (!khung.value || props.dang || net) return
  e.preventDefault()
  tro = e.pointerId
  try { khung.value.setPointerCapture(tro) } catch { /* con trỏ đã nhả */ }
  net = { r: doDayNet(khung.value.clientHeight, tiLe()), d: [diem(e)] }
  cac.value = [...cac.value, net]
  veLai()
}
function keo(e: PointerEvent) {
  if (!net || e.pointerId !== tro) return
  e.preventDefault()
  const gop = typeof e.getCoalescedEvents === 'function' ? e.getCoalescedEvents() : []      // đủ mọi điểm giữa hai khung hình
  for (const p of gop.length ? gop : [e]) net.d.push(diem(p))
  veLai()
}
function tha(e: PointerEvent) {
  if (e.pointerId !== tro) return
  net = null
  tro = null
}
function hoanTac() {
  cac.value = cac.value.slice(0, -1)
  veLai()
}
function xoa() {
  cac.value = []
  veLai()
}
const khongTraTieuDiem = (e: Event) => e.preventDefault()
function gui() {
  if (!co.value) return
  khung.value?.toBlob(b => { if (b) emit('xong', b) }, 'image/png')
}
</script>

<!-- UModal fullscreen (28/11/2026, trước là lớp phủ tự dựng): hộp thoại, bẫy tiêu điểm, khóa cuộn nền (Reka khóa ở lớp phủ — giữ lớp
     phủ), Esc = Hủy. Không hiệu ứng mở: scale-in dùng transform, đè phép quay 90°. Khối .ky-tm trong nội dung hộp tự phủ / quay theo
     màn hình (nội dung hộp không transform nên position: fixed của khối vẫn tính theo màn hình). Đóng không trả tiêu điểm về nút đã mở hộp:
     Safari iPhone không đặt tiêu điểm khi chạm nút, trả về phần tử cũ ở xa làm trang nhảy cuộn (như lớp phủ cũ, không đụng tiêu điểm). -->
<template>
  <UModal v-model:open="mo" fullscreen :transition="false" :title="chu('chup.ky_toan_man')" :ui="{ content: 'z-[var(--gtdd-tang-ky-toan-man)]' }"
          :content="{ onCloseAutoFocus: khongTraTieuDiem }">
    <template #content>
      <div class="ky-tm" :class="{ 'ky-tm--xoay': xoay }">
        <div class="ky-tm__thanh">
          <UButton :label="chu('chup.huy')" :icon="bieuTuong('dong')" color="neutral" variant="ghost" @click="mo = false" />
          <span class="flex-1" />
          <UButton :icon="bieuTuong('undo')" color="neutral" variant="ghost" :aria-label="chu('chup.hoan_tac')" :disabled="!co || dang" @click="hoanTac" />
          <UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" :aria-label="chu('chup.xoa_het')" :disabled="!co || dang" @click="xoa" />
          <UButton :label="chu('chup.gui_chu_ky')" color="primary" :disabled="!co" :loading="dang" @click="gui" />
        </div>
        <div class="ky-tm__khung">
          <span v-if="!co" class="ky-tm__goi-y">{{ chu('chup.ky_vao_day') }}</span>
          <canvas ref="khung" class="ky-tm__canvas" :aria-label="chu('chup.khung_ky')"
                  @pointerdown="bam" @pointermove="keo" @pointerup="tha" @pointercancel="tha" />
        </div>
      </div>
    </template>
  </UModal>
</template>

<style scoped>
/* đệm vùng an toàn (tai thỏ, góc bo, vạch Home — TrangChup bật viewport-fit=cover): thanh nút và khung ký không nằm dưới chúng */
.ky-tm { position: fixed; inset: var(--gtdd-khoang-0); display: flex; flex-direction: column; background: var(--gtdd-nen-giay);
  padding: env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left); }
/* cầm dọc: quay 90° quanh góc trên trái, đặt ở mép phải → khối rộng bằng chiều cao màn hình; mép của khối đã quay ứng với mép màn hình:
   trên = phải, phải = dưới, dưới = trái, trái = trên */
.ky-tm--xoay { inset: var(--gtdd-khoang-0) auto auto var(--gtdd-khoang-100-phan-tram); width: var(--gtdd-khoang-100-vh); width: var(--gtdd-khoang-100-dvh); height: var(--gtdd-khoang-100-vw); transform-origin: var(--gtdd-khoang-0) var(--gtdd-khoang-0); transform: rotate(var(--gtdd-goc-90));
  padding: env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left) env(safe-area-inset-top); }
.ky-tm__thanh { display: flex; align-items: center; gap: var(--gtdd-khoang-4); padding: var(--gtdd-khoang-6) var(--gtdd-khoang-8); border-bottom: var(--gtdd-khoang-1) solid var(--ui-border); }
.ky-tm__khung { position: relative; flex: var(--gtdd-gian-1); min-height: var(--gtdd-khoang-0); }
.ky-tm__khung::after { content: ""; position: absolute; left: var(--gtdd-khoang-8-phan-tram); right: var(--gtdd-khoang-8-phan-tram); bottom: var(--gtdd-khoang-28-phan-tram); border-bottom: var(--gtdd-khoang-1) solid var(--ui-border-accented);
  pointer-events: none; }
.ky-tm__goi-y { position: absolute; left: var(--gtdd-khoang-0); right: var(--gtdd-khoang-0); bottom: calc(var(--gtdd-khoang-28-phan-tram) + var(--gtdd-khoang-8)); text-align: center; font-size: var(--gtdd-co-chu-20);
  color: var(--ui-text-dimmed); pointer-events: none; }
.ky-tm__canvas { position: absolute; inset: var(--gtdd-khoang-0); width: var(--gtdd-khoang-100-phan-tram); height: var(--gtdd-khoang-100-phan-tram); touch-action: none; user-select: none; }
</style>
