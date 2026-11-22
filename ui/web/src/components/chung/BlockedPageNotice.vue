<script setup lang="ts">
// Cổng chặn trang: máy chủ từ chối dữ liệu của trang vì chưa chọn địa bàn (409) / tài khoản không đủ quyền (403) — hiện đúng câu máy chủ
// trả thay cho thân trang (01 mục 1.3, 07 D.34). Lỗi khác: hộp đỏ.
import { computed } from 'vue'
import { laCong, type LoiApi } from '../../api/client'
import HopThongBao from './HopThongBao.vue'

const props = defineProps<{ loi: LoiApi }>()
const muc = computed(() => (laCong(props.loi) ? 'info' as const : 'error' as const))
</script>

<template>
  <HopThongBao :muc="muc" :cau="loi.loi" />
</template>
