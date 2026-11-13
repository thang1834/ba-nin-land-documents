<script setup lang="ts">
// MapView — bản đồ Leaflet 1.9.4 một tờ (thành phần dùng chung, quy-uoc.md mục 6). Logic ở ban-do/ban-do-leaflet.ts (chép gần nguyên
// văn JS folium cũ). Một bản đồ sống suốt trang: đổi `du-lieu` chỉ thay lớp thửa (không nháy, giữ toàn màn hình, khung nhìn theo tờ).
// `dang-nap`: câu hiện giữa khung trong lúc trang chờ máy chủ trả tờ ('' = ẩn).
// Sự kiện: chon-thua (thuộc tính feature, bộ 'chinh' | 'phu'), doi-to (ô tìm "tờ_thửa" sang tờ khác), full (toàn màn hình, cột phải hiện).
// Lệnh (ref): timKhiMo(tờ, thửa) — tô đỏ + phóng tới; vaThua(mã, thuộc tính) — vá một thửa sau khi lưu; datCot(hiện); thoatFull().
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { taoBanDo, type BanDo, type DuLieuTo, type ThuocTinh } from './ban-do/ban-do-leaflet'

const props = withDefaults(defineProps<{ duLieu: DuLieuTo | null; cao?: number; dangNap?: string }>(), { cao: 560, dangNap: '' })
const emit = defineEmits<{ chonThua: [p: ThuocTinh, bo: 'chinh' | 'phu']; doiTo: [to: string]; full: [full: boolean, cot: boolean] }>()

const khung = ref<HTMLElement | null>(null)
let bd: BanDo | null = null

onMounted(() => {
  bd = taoBanDo(khung.value!, {
    chonThua: (p, bo) => emit('chonThua', p, bo),
    doiTo: to => emit('doiTo', to),
    full: (f, c) => emit('full', f, c),
  })
  if (props.duLieu) bd.datDuLieu(props.duLieu)
  bd.datDangNap(props.dangNap)
})
watch(() => props.duLieu, d => { if (d && bd) bd.datDuLieu(d) })
watch(() => props.dangNap, c => bd?.datDangNap(c))
onBeforeUnmount(() => { bd?.huy(); bd = null })

defineExpose({
  timKhiMo: (to: string, thua: string) => bd?.timKhiMo(to, thua),
  vaThua: (ma: string, p: ThuocTinh) => bd?.vaThua(ma, p),
  datCot: (hien: boolean) => bd?.datCot(hien),
  thoatFull: () => bd?.thoatFull(),
})
</script>

<template>
  <div ref="khung" class="gtdd-ban-do" :style="{ height: `${cao}px` }" />
</template>

<style scoped>
.gtdd-ban-do { width: 100%; border-radius: 12px; overflow: hidden; background: #e8e8e8; }
</style>
