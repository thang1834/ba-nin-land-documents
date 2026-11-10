<script setup lang="ts">
// Cổng chặn trang: máy chủ từ chối dữ liệu của trang vì chưa đăng nhập kho (401) / Gmail chưa được chia sẻ địa bàn (403) / chưa chọn
// địa bàn (409) / trang chỉ chạy ở chế độ máy — hiện đúng câu máy chủ trả thay cho thân trang (01 mục 1.3, 07 D.34). Lỗi khác: hộp đỏ.
import { computed } from 'vue'
import type { LoiApi } from '../../api/client'
import HopThongBao from './HopThongBao.vue'

const props = defineProps<{ loi: LoiApi }>()
const muc = computed(() => {
  if (props.loi.ma === 'dia_ban_chua_chia_se') return 'warning' as const
  if (['chua_dang_nhap_kho', 'chua_co_dia_ban', 'chi_che_do_may'].includes(props.loi.ma)) return 'info' as const
  return 'error' as const
})
</script>

<template>
  <HopThongBao :muc="muc" :cau="loi.loi" />
</template>
