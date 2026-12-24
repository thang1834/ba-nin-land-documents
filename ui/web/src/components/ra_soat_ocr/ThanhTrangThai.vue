<script setup lang="ts">
// Thanh trạng thái trang Rà soát OCR: tiến độ cả bảng (x/n) + ba nhãn đã kiểm / loại bỏ / chưa kiểm. 20/11/2026 người dùng: "chuyển xuống
// cùng hàng với vấn đề" — đứng đầu hàng nút "N vấn đề" của khung trái (cả chế độ Bảng lẫn Form), trước là hàng ô chọn sau ô Dòng.
// 19/11/2026 người dùng bỏ thanh tiến độ, câu "Sổ theo dõi …" (ghi sổ nền vẫn chạy, chỉ thôi hiện), "%" và chữ "Đã xong" — tên ở tooltip.
import { bieuTuong } from '../../bieu-tuong'
import type { thongKe } from './ra-soat'

defineProps<{ tk: ReturnType<typeof thongKe> }>()
</script>

<template>
  <div class="rs-tt min-w-0">
    <UTooltip :text="`Đã xong ${tk.xong}/${tk.n} dòng (đã kiểm + loại bỏ)`">
      <b :class="{ 'rs-tt-xong': tk.n && !tk.chua }" :aria-label="`Đã xong ${tk.xong}/${tk.n}`">{{ tk.xong }}/{{ tk.n }}</b>
    </UTooltip>
    <UTooltip :text="`${tk.da} dòng đã kiểm`">
      <UBadge :label="`${tk.da}`" :icon="bieuTuong('check_circle')" color="success" variant="subtle" class="flex-none rounded-full"
              :aria-label="`${tk.da} đã kiểm`" />
    </UTooltip>
    <UTooltip :text="`${tk.loai} dòng loại bỏ`">
      <UBadge :label="`${tk.loai}`" :icon="bieuTuong('block')" color="neutral" variant="subtle" class="flex-none rounded-full"
              :aria-label="`${tk.loai} loại bỏ`" />
    </UTooltip>
    <UTooltip :text="`${tk.chua} dòng chưa kiểm`">
      <UBadge :label="`${tk.chua}`" :icon="bieuTuong('radio_button_unchecked')" :color="tk.chua ? 'warning' : 'neutral'"
              variant="subtle" class="flex-none rounded-full" :aria-label="`${tk.chua} chưa kiểm`" />
    </UTooltip>
  </div>
</template>

<style scoped>
.rs-tt { display: flex; align-items: center; gap: 8px; height: 32px; padding: 0 10px; border: 1px solid var(--gtdd-vien-trang-thai); border-radius: var(--gtdd-bo-goc);
  background: var(--gtdd-nen-trang-thai); font-size: 14px; white-space: nowrap; overflow: hidden; }
.rs-tt-xong { color: var(--ui-success); }
</style>
