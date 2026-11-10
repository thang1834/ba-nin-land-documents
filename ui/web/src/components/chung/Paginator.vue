<script setup lang="ts">
// Thanh phân trang dưới bảng (05 mục 3.6): bên trái — chỉ khi hơn một trang — Trang đầu / Trang trước / ô "Trang p / n" / Trang sau /
// Trang cuối (nút chỉ biểu tượng, tên ở tooltip; đầu / trước khóa ở trang 1, sau / cuối khóa ở trang cuối); bên phải câu số dòng do
// máy chủ dựng ("Dòng a–b / N" hoặc "Không có dòng nào khớp bộ lọc.").
import { computed } from 'vue'
import { bieuTuong } from '../../bieu-tuong'

const props = defineProps<{ trang: number; soTrang: number; cau: string }>()
const emit = defineEmits<{ 'update:trang': [number] }>()

const luaChon = computed(() => Array.from({ length: props.soTrang }, (_, i) => ({ label: `Trang ${i + 1} / ${props.soTrang}`, value: i + 1 })))

function sang(p: number) {
  const t = Math.min(Math.max(1, p), props.soTrang)
  if (t !== props.trang) emit('update:trang', t)
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <template v-if="soTrang > 1">
      <UTooltip text="Trang đầu">
        <UButton :icon="bieuTuong('first_page')" color="neutral" variant="ghost" aria-label="Trang đầu" :disabled="trang <= 1" @click="sang(1)" />
      </UTooltip>
      <UTooltip text="Trang trước">
        <UButton :icon="bieuTuong('chevron_left')" color="neutral" variant="ghost" aria-label="Trang trước" :disabled="trang <= 1"
                 @click="sang(trang - 1)" />
      </UTooltip>
      <USelect :model-value="trang" :items="luaChon" class="w-44" aria-label="Trang" @update:model-value="(v: number) => sang(v)" />
      <UTooltip text="Trang sau">
        <UButton :icon="bieuTuong('chevron_right')" color="neutral" variant="ghost" aria-label="Trang sau" :disabled="trang >= soTrang"
                 @click="sang(trang + 1)" />
      </UTooltip>
      <UTooltip text="Trang cuối">
        <UButton :icon="bieuTuong('last_page')" color="neutral" variant="ghost" aria-label="Trang cuối" :disabled="trang >= soTrang"
                 @click="sang(soTrang)" />
      </UTooltip>
    </template>
    <span class="ml-auto text-sm text-[var(--gtdd-chu-phu)]">{{ cau }}</span>
  </div>
</template>
