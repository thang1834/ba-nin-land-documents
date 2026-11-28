<script setup lang="ts">
// Dấu ✓ xanh / ✗ đỏ cạnh ô tờ / thửa của trang Nhập đơn (11/11/2026, người dùng: "để tôi biết còn xử lý"): thửa có / không có trong
// danh sách phân loại Bước 1 (máy chủ POST /api/nhap-don/thua; logic hỏi ở don.ts). Chưa gõ đủ tờ + thửa, chưa có kết quả, địa bàn
// chưa có Bước 1 (co null) → không hiện gì. Câu đầy đủ ở gợi ý (UTooltip) và aria-label.
import { computed } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { cauPhanLoai, type KetQuaThua } from './don'

const props = defineProps<{ kq?: KetQuaThua }>()
const cau = computed(() => (props.kq ? cauPhanLoai(props.kq) : ''))
</script>

<template>
  <UTooltip v-if="cau" :text="cau">
    <span role="img" class="nd-dau inline-flex" :class="kq!.co ? 'text-success' : 'text-error'" :aria-label="cau"
          :data-co="kq!.co ? '1' : '0'">
      <UIcon :name="bieuTuong(kq!.co ? 'check_circle' : 'cancel')" class="size-4" />
    </span>
  </UTooltip>
</template>
