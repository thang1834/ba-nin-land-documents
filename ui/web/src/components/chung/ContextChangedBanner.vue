<script setup lang="ts">
// Dải vàng đầu vùng trang: nguyên văn câu 409 ngu_canh_doi của máy chủ ("Địa bàn vừa được đổi ở tab khác: … — thao tác vừa bấm KHÔNG
// được thực hiện…"). Hiện một lần; mất khi đóng hoặc chuyển trang (01 mục 2 bước 12, 02 D.5–D.6).
import { watch } from 'vue'
import { useRoute } from 'vue-router'
import { trangThai } from '../../api/trang-thai'

const route = useRoute()
watch(() => route.path, () => { trangThai.canhBaoDoi = '' })
</script>

<template>
  <UAlert v-if="trangThai.canhBaoDoi" color="warning" variant="subtle" icon="material-symbols-light:warning-outline"
          :description="trangThai.canhBaoDoi" close class="mb-4" @update:open="trangThai.canhBaoDoi = ''" />
</template>
