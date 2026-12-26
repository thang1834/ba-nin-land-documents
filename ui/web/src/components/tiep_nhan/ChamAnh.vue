<script setup lang="ts">
// Chấm lên ảnh trang ở khung chi tiết của trang Tiếp nhận (14/11/2026, học CamScan):
// - kieu 'vung' (Khoanh vùng mã): kéo một khung — hoặc bấm hai góc — quanh số phát hành trên ảnh bìa → phát 'xong' [x0, y0, x1, y1];
// - kieu 'goc' (Chỉnh 4 góc): bấm lần lượt góc trái trên, phải trên, phải dưới, trái dưới của tờ giấy (kéo được để chỉnh) → phát 'xong'
//   [[x, y] × 4]. Ảnh truyền vào phải là ảnh CHƯA nắn (chỉ xoay); gocDau = góc đã nắn trước đó (vẽ lại để chỉnh tiếp).
// Toạ độ 0–1 theo ảnh đang hiện; ảnh luôn co vừa khung (không phóng) để điểm bấm khớp đúng điểm ảnh. Esc = Hủy.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { useBatPhim } from '../../api/phim-trang'
import { type Diem, diemChuan, diemPx, gocGanNhat, type Khung, loiGoc, NHAN_GOC, vuaKhung, vungDuoc, vungTuHaiDiem } from './cham-anh'

const props = defineProps<{ src: string; kieu: 'vung' | 'goc'; gocDau?: Diem[] | null; dang?: boolean }>()
const emit = defineEmits<{ xong: [gt: [number, number, number, number] | Diem[]]; thoi: [] }>()

const LE = 8
const NHAN_DOC = 'Đọc mã trong vùng'
const NHAN_NAN = 'Nắn phẳng'
const khung = ref<HTMLElement | null>(null)
const co = ref<[number, number]>([0, 0])            // cỡ thật của ảnh
const cho = ref<[number, number]>([0, 0])           // cỡ khung chứa
const k = computed<Khung>(() => vuaKhung(co.value[0], co.value[1], cho.value[0], cho.value[1], LE))

const vung = ref<[number, number, number, number] | null>(null)
const diemMot = ref<Diem | null>(null)               // bấm hai góc: góc thứ nhất đã bấm
const diem = ref<Diem[]>(props.gocDau?.length === 4 ? props.gocDau.map(p => [p[0], p[1]] as Diem) : [])
watch(() => props.src, () => { vung.value = null; diemMot.value = null })

const loi = computed(() => (props.kieu === 'goc' ? loiGoc(diem.value) : ''))
const duoc = computed(() => (props.kieu === 'vung' ? vungDuoc(vung.value) : diem.value.length === 4 && !loi.value))
const goiY = computed(() => {
  if (props.kieu === 'vung') {
    if (diemMot.value) return 'Bấm góc đối diện của khung.'
    return vung.value ? 'Bấm Đọc mã trong vùng — hoặc kéo khung khác.' : 'Kéo một khung bao quanh số phát hành (hoặc bấm hai góc của khung).'
  }
  if (diem.value.length < 4) return `Bấm góc ${NHAN_GOC[diem.value.length]} của tờ giấy (${diem.value.length + 1}/4).`
  return loi.value || 'Kéo các góc cho khớp mép giấy rồi bấm Nắn phẳng.'
})

const style = computed(() => ({ left: `${k.value.trai}px`, top: `${k.value.tren}px`, width: `${k.value.rong}px`, height: `${k.value.cao}px` }))
const hop = computed(() => {
  const v = vung.value
  if (!v) return null
  const [x0, y0] = diemPx([v[0], v[1]], k.value)
  const [x1, y1] = diemPx([v[2], v[3]], k.value)
  return { left: `${x0}px`, top: `${y0}px`, width: `${x1 - x0}px`, height: `${y1 - y0}px` }
})
const daGiac = computed(() => diem.value.map(p => diemPx(p, k.value).join(',')).join(' '))

function doCho() {
  const el = khung.value
  if (el) cho.value = [el.clientWidth, el.clientHeight]
}
function napXong(e: Event) {
  const im = e.target as HTMLImageElement
  co.value = [im.naturalWidth, im.naturalHeight]
  doCho()
}
let quan: ResizeObserver | undefined
onMounted(() => {
  doCho()
  if (typeof ResizeObserver !== 'undefined' && khung.value) { quan = new ResizeObserver(doCho); quan.observe(khung.value) }
})
onBeforeUnmount(() => { quan?.disconnect() })
function phim(e: KeyboardEvent) { if (e.key === 'Escape' && !props.dang) { e.preventDefault(); emit('thoi') } }
useBatPhim(phim)

function viTri(e: PointerEvent): [number, number] {
  const r = khung.value!.getBoundingClientRect()
  return [e.clientX - r.left, e.clientY - r.top]
}
let keo: { bat: Diem; da: boolean; goc: number } | null = null
function bam(e: PointerEvent) {
  if (e.button !== 0 || props.dang || !k.value.rong) return
  e.preventDefault()
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
  const [x, y] = viTri(e)
  const p = diemChuan(x, y, k.value)
  if (props.kieu === 'vung') { keo = { bat: p, da: false, goc: -1 }; return }
  let i = gocGanNhat(diem.value, x, y, k.value)
  if (i < 0 && diem.value.length < 4) { diem.value = [...diem.value, p]; i = diem.value.length - 1 }
  keo = { bat: p, da: false, goc: i }
}
function di(e: PointerEvent) {
  if (!keo) return
  const [x, y] = viTri(e)
  const p = diemChuan(x, y, k.value)
  if (props.kieu === 'vung') {
    if (!keo.da && Math.hypot((p[0] - keo.bat[0]) * k.value.rong, (p[1] - keo.bat[1]) * k.value.cao) < 5) return
    keo.da = true
    diemMot.value = null
    vung.value = vungTuHaiDiem(keo.bat, p)
  } else if (keo.goc >= 0) {
    const ds = [...diem.value]
    ds[keo.goc] = p
    diem.value = ds
  }
}
function tha() {
  if (keo && props.kieu === 'vung' && !keo.da) {                    // bấm (không kéo): góc thứ nhất / góc đối diện
    if (diemMot.value) { vung.value = vungTuHaiDiem(diemMot.value, keo.bat); diemMot.value = null }
    else { diemMot.value = keo.bat; vung.value = null }
  }
  keo = null
}
function chamLai() { diem.value = []; vung.value = null; diemMot.value = null }
function xong() {
  if (!duoc.value || props.dang) return
  emit('xong', props.kieu === 'vung' ? vung.value! : diem.value.map(p => [p[0], p[1]] as Diem))
}
</script>

<template>
  <div class="ca">
    <div ref="khung" class="ca-khung" @pointerdown="bam" @pointermove="di" @pointerup="tha" @pointercancel="tha">
      <img :src="src" alt="Ảnh trang" draggable="false" :style="style" @load="napXong">
      <div v-if="hop" class="ca-hop" :style="hop" />
      <span v-if="diemMot" class="ca-diem nho" :style="{ left: `${diemPx(diemMot, k)[0]}px`, top: `${diemPx(diemMot, k)[1]}px` }" />
      <svg v-if="kieu === 'goc' && diem.length > 1" class="ca-ve" :width="cho[0]" :height="cho[1]" aria-hidden="true">
        <polygon v-if="diem.length === 4" :points="daGiac" :class="{ sai: !!loi }" />
        <polyline v-else :points="daGiac" />
      </svg>
      <span v-for="(p, i) in kieu === 'goc' ? diem : []" :key="i" class="ca-diem" :class="{ sai: !!loi }" :aria-label="`Góc ${NHAN_GOC[i]} — kéo để chỉnh`"
            :style="{ left: `${diemPx(p, k)[0]}px`, top: `${diemPx(p, k)[1]}px` }">{{ i + 1 }}</span>
    </div>
    <div class="ca-thanh">
      <UIcon :name="bieuTuong(kieu === 'vung' ? 'crop_free' : 'crop')" class="shrink-0 text-[var(--gtdd-chu-phu)]" />
      <span class="min-w-0 flex-1" :class="{ 'text-warning': kieu === 'goc' && diem.length === 4 && !!loi }" role="status">{{ goiY }}</span>
      <UTooltip text="Hủy (Esc)">
        <UButton label="Hủy" color="neutral" variant="outline" size="xs" :disabled="dang" @click="emit('thoi')" />
      </UTooltip>
      <UButton v-if="kieu === 'goc'" label="Chấm lại" color="neutral" variant="outline" size="xs" :disabled="dang || !diem.length" @click="chamLai" />
      <UButton :label="kieu === 'vung' ? NHAN_DOC : NHAN_NAN" color="primary" size="xs" :disabled="!duoc" :loading="dang" @click="xong" />
    </div>
  </div>
</template>

<style scoped>
.ca { display: flex; flex-direction: column; flex: var(--gtdd-gian-day); min-height: var(--gtdd-khoang-0); }
.ca-khung { position: relative; flex: var(--gtdd-gian-day); min-height: var(--gtdd-khoang-0); margin: var(--gtdd-khoang-0) var(--gtdd-khoang-16); border-radius: var(--gtdd-bo-goc-lon); background: var(--gtdd-nen-phu); overflow: hidden;
  cursor: crosshair; touch-action: none; user-select: none; }
.ca-khung img { position: absolute; max-width: none; pointer-events: none; }
.ca-hop { position: absolute; border: var(--gtdd-khoang-2) solid var(--gtdd-anh-vien-dung); background: var(--gtdd-anh-nen-dung); pointer-events: none; }
.ca-ve { position: absolute; inset: var(--gtdd-khoang-0); pointer-events: none; }
.ca-ve polygon, .ca-ve polyline { fill: var(--gtdd-anh-nen-dung-ve); stroke: var(--gtdd-anh-vien-dung); stroke-width: var(--gtdd-net-bieu-tuong); }
.ca-ve polyline { fill: none; stroke-dasharray: var(--gtdd-net-dut-ve); }
.ca-ve polygon.sai { fill: var(--gtdd-anh-nen-sai); stroke: var(--gtdd-anh-vien-sai); }
.ca-diem { position: absolute; width: var(--gtdd-khoang-26); height: var(--gtdd-khoang-26); margin: var(--gtdd-khoang-am-13) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-am-13); border-radius: var(--gtdd-bo-goc-tron); background: var(--gtdd-anh-vien-dung); color: var(--gtdd-chu-tren-mau);
  border: var(--gtdd-khoang-2) solid var(--gtdd-anh-vien-cham); box-shadow: var(--gtdd-anh-bong-cham); display: flex; align-items: center; justify-content: center;
  font-size: var(--gtdd-co-chu-12); font-weight: var(--gtdd-dam-600); cursor: move; pointer-events: none; }
.ca-diem.sai { background: var(--gtdd-anh-vien-sai); }
.ca-diem.nho { width: var(--gtdd-khoang-12); height: var(--gtdd-khoang-12); margin: var(--gtdd-khoang-am-6) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-am-6); }
.ca-thanh { display: flex; flex-wrap: wrap; align-items: center; gap: var(--gtdd-khoang-6) var(--gtdd-khoang-8); padding: var(--gtdd-khoang-10) var(--gtdd-khoang-16) var(--gtdd-khoang-12); font-size: var(--gtdd-co-chu-13); }
</style>
