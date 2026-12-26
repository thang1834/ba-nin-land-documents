<script setup lang="ts">
// Thanh trạng thái trang Rà soát OCR: tiến độ cả bảng (x/n) + ba nhãn đã kiểm / loại bỏ / chưa kiểm. 20/11/2026 người dùng: "chuyển xuống
// cùng hàng với vấn đề" — đứng đầu hàng nút "N vấn đề" của khung trái (cả chế độ Bảng lẫn Form), trước là hàng ô chọn sau ô Dòng.
// 19/11/2026 người dùng bỏ thanh tiến độ, câu "Sổ theo dõi …" (ghi sổ nền vẫn chạy, chỉ thôi hiện), "%" và chữ "Đã xong" — tên ở tooltip.
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import type { thongKe } from './ra-soat'

defineProps<{ tk: ReturnType<typeof thongKe> }>()
</script>

<template>
  <div class="rs-tt min-w-0">
    <UTooltip :text="chu('rstt.xong_tooltip', { xong: tk.xong, n: tk.n })">
      <b :class="{ 'rs-tt-xong': tk.n && !tk.chua }" :aria-label="chu('rstt.xong_aria', { xong: tk.xong, n: tk.n })">{{ tk.xong }}/{{ tk.n }}</b>
    </UTooltip>
    <UTooltip :text="chu('rstt.da_kiem_tooltip', { so: tk.da })">
      <UBadge :label="`${tk.da}`" :icon="bieuTuong('check_circle')" color="success" variant="subtle" class="flex-none rounded-full"
              :aria-label="chu('rstt.da_kiem_aria', { so: tk.da })" />
    </UTooltip>
    <UTooltip :text="chu('rstt.loai_bo_tooltip', { so: tk.loai })">
      <UBadge :label="`${tk.loai}`" :icon="bieuTuong('block')" color="neutral" variant="subtle" class="flex-none rounded-full"
              :aria-label="chu('rstt.loai_bo_aria', { so: tk.loai })" />
    </UTooltip>
    <UTooltip :text="chu('rstt.chua_kiem_tooltip', { so: tk.chua })">
      <UBadge :label="`${tk.chua}`" :icon="bieuTuong('radio_button_unchecked')" :color="tk.chua ? 'warning' : 'neutral'"
              variant="subtle" class="flex-none rounded-full" :aria-label="chu('rstt.chua_kiem_aria', { so: tk.chua })" />
    </UTooltip>
  </div>
</template>

<style scoped>
.rs-tt { display: flex; align-items: center; gap: var(--gtdd-khoang-8); height: var(--gtdd-khoang-32); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-10); border: var(--gtdd-khoang-1) solid var(--gtdd-vien-trang-thai); border-radius: var(--gtdd-bo-goc);
  background: var(--gtdd-nen-trang-thai); font-size: var(--gtdd-co-chu-14); white-space: nowrap; overflow: hidden; }
.rs-tt-xong { color: var(--ui-success); }
</style>
