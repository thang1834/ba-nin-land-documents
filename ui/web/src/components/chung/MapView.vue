<script setup lang="ts">
// MapView — bản đồ Leaflet 1.9.4 một tờ (thành phần dùng chung, quy-uoc.md mục 6). Logic ở ban-do/ban-do-leaflet.ts (chép gần nguyên
// văn JS folium cũ). Một bản đồ sống suốt trang: đổi `du-lieu` chỉ thay lớp thửa (không nháy, giữ toàn màn hình, khung nhìn theo tờ).
// `dang-nap`: câu hiện giữa khung trong lúc trang chờ máy chủ trả tờ ('' = ẩn).
// `tat-ca-to`: các tờ của lớp tất cả tờ (ô Phạm vi Cả xã / thôn; [] = Không) — trang giữ danh sách nên bản đồ dựng lại vẫn đủ tờ.
// Sự kiện: chon-thua (thuộc tính feature, bộ 'chinh' | 'phu' | 'tat_ca' — thửa của tờ khác), doi-to (ô tìm "tờ_thửa" sang tờ khác), full
// (toàn màn hình, cột phải hiện), mo-thua (tờ, mã — bấm dòng của danh sách tìm theo tên chủ).
// `tim-chu`: hàm trang gọi GET /api/ban-do/tim-chu khi ô tìm gõ tên chủ.
// Lệnh (ref): timKhiMo(tờ, thửa) — tô đỏ + phóng tới; vaThua(mã, thuộc tính) — vá một thửa sau khi lưu; datCot(hiện); thoatFull();
// xemTatCa() — phóng vừa mọi tờ của lớp tất cả tờ (trừ khi người dùng đã kéo / phóng / bấm từ lúc lớp bắt đầu nạp).
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { PHIM, taoBanDo, type BanDo, type DuLieuTo, type KetQuaTimChu, type ThuocTinh, type ToTatCa } from './ban-do/ban-do-leaflet'
import { usePhimTrang } from '../../api/phim-trang'
import HopInTo from './HopInTo.vue'
import { chu } from '../../ngon-ngu'

// Cao khung bản đồ mặc định đợt 70 (#1049): prop số trực tiếp nên là hằng số JS đúng giá trị cũ.
const CAO_BAN_DO_MAC_DINH = 560
const props = withDefaults(defineProps<{ duLieu: DuLieuTo | null; cao?: number; dangNap?: string; tatCaTo?: ToTatCa[]
  timChu: (q: string) => Promise<KetQuaTimChu>; tenDiaBan?: string }>(), { cao: CAO_BAN_DO_MAC_DINH, dangNap: '', tatCaTo: () => [], tenDiaBan: '' })
const emit = defineEmits<{ chonThua: [p: ThuocTinh, bo: 'chinh' | 'phu' | 'tat_ca']; doiTo: [to: string]; full: [full: boolean, cot: boolean]
  moThua: [to: string, ma: string] }>()

const khung = ref<HTMLElement | null>(null)

// Phím của bản đồ hiện ở hộp Phím tắt chung (`?`), tab "Bản đồ" — 19/11/2026 bỏ nút ? / bảng hướng dẫn riêng góc dưới-phải bản đồ
const KBD: Record<string, string[]> = { 'Space': ['space'], 'Esc': ['escape'], '+ / −': ['+', '-'], '← ↑ → ↓': ['arrowleft', 'arrowup', 'arrowright', 'arrowdown'] }
usePhimTrang(() => PHIM.map(([k, khoa]) => ({ nhan: chu(khoa), kbds: KBD[k] ?? [k.toLowerCase()], nhom: chu('bdo.nhom_phim') })))
let bd: BanDo | null = null
const moIn = ref(false)

onMounted(() => {
  bd = taoBanDo(khung.value!, {
    chonThua: (p, bo) => emit('chonThua', p, bo),
    doiTo: to => emit('doiTo', to),
    full: (f, c) => emit('full', f, c),
    timChu: q => props.timChu(q),
    moThua: (to, ma) => emit('moThua', to, ma),
    moIn: () => { bd?.thoatFull(); moIn.value = true },
  })
  if (props.duLieu) bd.datDuLieu(props.duLieu)
  bd.datTatCa(props.tatCaTo)
  bd.datDangNap(props.dangNap)
})
watch(() => props.duLieu, d => { if (d && bd) bd.datDuLieu(d) })
watch(() => props.tatCaTo, ds => bd?.datTatCa(ds))
watch(() => props.dangNap, c => bd?.datDangNap(c))
onBeforeUnmount(() => { bd?.huy(); bd = null })

defineExpose({
  timKhiMo: (to: string, thua: string) => bd?.timKhiMo(to, thua),
  vaThua: (ma: string, p: ThuocTinh) => bd?.vaThua(ma, p),
  datCot: (hien: boolean) => bd?.datCot(hien),
  thoatFull: () => bd?.thoatFull(),
  xemTatCa: () => bd?.xemTatCa(),
})
</script>

<template>
  <div ref="khung" class="gtdd-ban-do" :style="{ height: `${cao}px` }" />
  <HopInTo v-model:open="moIn" :lay-du-lieu="() => bd?.duLieuIn() ?? null" :ten-dia-ban="tenDiaBan" />
</template>

<style scoped>
.gtdd-ban-do { width: var(--gtdd-khoang-100-phan-tram); border-radius: var(--gtdd-bo-goc-lon); overflow: hidden; background: var(--gtdd-nen-cho); }
</style>
