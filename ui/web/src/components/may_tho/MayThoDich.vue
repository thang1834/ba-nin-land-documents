<script setup lang="ts">
// Dòng máy thợ nhận việc gọi 9router của quản trị viên + "9router trên máy này: sẵn sàng / không kết nối được (lý do)" — máy thợ báo khi hỏi
// việc (máy chủ không tự gọi 9router). Không có máy thợ đang chạy: câu của máy chủ kèm lệnh bật máy thợ. Thay nút Kiểm kết nối OCR của
// trang trên máy. Chỉ dùng cho quản trị viên (trang tự ẩn với người khác).
import { computed } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { cau9Router, cauMayDich, type TinhTrangMayTho } from './may-tho'

const props = defineProps<{ tt: TinhTrangMayTho | null; tenMay: string }>()
const dich = computed(() => props.tt?.dich ?? null)
const ok = computed(() => !!dich.value?.llm?.ok)
</script>

<template>
  <div v-if="tt?.quan_tri" class="flex flex-col gap-1 text-sm">
    <template v-if="dich">
      <span class="text-[var(--gtdd-chu-phu)]">{{ cauMayDich(tt, tenMay) }}</span>
      <span class="flex items-center gap-1" :class="ok ? '' : 'text-[var(--ui-warning)]'">
        <UIcon :name="bieuTuong(ok ? 'check_circle' : 'warning')" class="size-4 shrink-0" />{{ cau9Router(dich) }}
      </span>
    </template>
    <UAlert v-else color="warning" variant="subtle" :description="tt.cau" />
  </div>
</template>
