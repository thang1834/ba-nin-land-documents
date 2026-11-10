<script setup lang="ts">
// Trang chưa chuyển sang giao diện mới (url cũ vẫn mở được, không 404). Phiên trang thêm file src/pages/<mã trang>.vue — đường dẫn cụ
// thể luôn thắng đường dẫn bắt mọi này (trang mặc định '/' là src/pages/index.vue).
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { trangThai } from '../api/trang-thai'
import HopThongBao from '../components/chung/HopThongBao.vue'

const route = useRoute()
const trang = computed(() => trangThai.khoiDong?.trang.find(t => t.duong_dan === route.path))
</script>

<template>
  <div class="flex max-w-3xl flex-col gap-4">
    <h1 class="text-2xl font-semibold">{{ trang?.tieu_de ?? 'GTDD' }}</h1>
    <HopThongBao v-if="trang" muc="info"
                 cau="Trang này chưa chuyển sang giao diện mới — trong lúc chuyển, dùng giao diện cũ (chay_giao_dien.bat, cổng 8501)." />
    <HopThongBao v-else muc="warning" cau="Không có trang này — chọn trang ở thanh bên." />
  </div>
</template>
