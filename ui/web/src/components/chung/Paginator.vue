<script setup lang="ts">
// Thanh phân trang dưới bảng (05 mục 3.6), dựng trên UPagination của Nuxt UI: bên trái câu số dòng do máy chủ dựng ("Dòng a–b / N" hoặc
// "Không có dòng nào khớp bộ lọc."); bên phải — chỉ khi hơn một trang — Trang đầu / Trang trước / các số trang (trang đang xem tô đậm,
// xa thì gộp thành …) / Trang sau / Trang cuối; đầu / trước khóa ở trang 1, sau / cuối khóa ở trang cuối.
import { chu } from '../../ngon-ngu'

const props = defineProps<{ trang: number; soTrang: number; cau: string }>()
const emit = defineEmits<{ 'update:trang': [number] }>()

function sang(p: number) {
  const t = Math.min(Math.max(1, p), props.soTrang)
  if (t !== props.trang) emit('update:trang', t)
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cau }}</span>
    <UPagination v-if="soTrang > 1" class="ml-auto" :page="trang" :total="soTrang" :items-per-page="1" :sibling-count="1" show-edges size="sm"
                 color="neutral" variant="ghost" active-color="primary" active-variant="solid" :aria-label="chu('chung.phan_trang')"
                 @update:page="sang" />
  </div>
</template>
