<script setup lang="ts">
// Biểu đồ dùng chung (Chart — 10-tong-hop mục 3, đã xoá 17/12/2026): UChart của Nuxt UI 4.12 + @tanstack/charts (ghim chính xác), định nghĩa dựng ở
// bieu-do.ts. Thay Altair / Vega-Lite của Streamlit: cột chồng ngang / dọc, đường + điểm (trục loại hoặc trục ngày); bảng màu xám do máy
// chủ trả; chú giải dưới (HTML, không nằm trong SVG); tooltip của UChart (tiêu đề = nhóm, mỗi loại một dòng). Không có dữ liệu → không vẽ gì.
import { computed } from 'vue'
import { caoBieuDo, dinhNghia, mauHienThi, type DuLieuBieuDo, type KieuBieuDo } from './bieu-do'
import { chu } from '../../ngon-ngu'

const props = withDefaults(defineProps<{ kieu: KieuBieuDo; duLieu: DuLieuBieuDo; thoiGian?: boolean; moTa?: string }>(),
  { thoiGian: false, moTa: '' })

const dn = computed(() => dinhNghia(props.kieu, props.duLieu, props.thoiGian))
const cao = computed(() => caoBieuDo(props.kieu, props.duLieu))
const mau = computed(() => mauHienThi(props.duLieu))
// 18/11/2026: hộp số khi trỏ chuột nền trắng chữ đậm — trước đó nền tối, dòng loại màu xám mờ, không đọc được số.
// Chế độ tối (#1047) đảo sang nền xám đậm/chữ sáng bằng biến thể dark: theo lớp .dark của sang-toi.ts.
const UI_TOOLTIP = {
  tooltip: 'bg-white text-neutral-900 ring ring-neutral-200 shadow-md dark:bg-neutral-800 dark:text-neutral-100 dark:ring-neutral-700',
  tooltipTitle: 'text-neutral-900 font-semibold dark:text-neutral-100',
  tooltipRow: 'text-neutral-800 data-[active=true]:text-neutral-950 data-[active=true]:font-semibold dark:text-neutral-200 dark:data-[active=true]:text-white',
  tooltipValue: 'text-neutral-950 dark:text-white',
}
</script>

<template>
  <div v-if="duLieu.dong.length" class="gtdd-bieu-do">
    <UChart :definition="dn" :height="cao" :ui="UI_TOOLTIP" :aria-label="moTa || duLieu.truc_so || chu('chung.bieu_do')" />
    <ul v-if="duLieu.loai.length > 1" class="gtdd-chu-giai" :aria-label="chu('chung.chu_giai')">
      <li v-for="(l, i) in duLieu.loai" :key="l"><span class="o" :style="{ background: mau[i] }" />{{ l }}</li>
    </ul>
  </div>
</template>

<style scoped>
.gtdd-bieu-do { width: var(--gtdd-khoang-100-phan-tram); min-width: var(--gtdd-khoang-0); }     /* trong ô grid: không nở theo bề rộng tối thiểu của SVG, không tràn cột */
.gtdd-chu-giai { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--gtdd-khoang-4) var(--gtdd-khoang-16); font-size: var(--gtdd-co-chu-12); color: var(--gtdd-chu-phu); margin-top: var(--gtdd-khoang-4); }
.gtdd-chu-giai li { display: inline-flex; align-items: center; gap: var(--gtdd-khoang-6); }
.gtdd-chu-giai .o { width: var(--gtdd-khoang-10); height: var(--gtdd-khoang-10); border-radius: var(--gtdd-bo-goc-2); border: var(--gtdd-khoang-1) solid var(--gtdd-vien); }
</style>
