<script setup lang="ts">
// Đường dẫn bắt mọi: url không có trang (gõ nhầm, url cũ đã bỏ) vẫn mở vỏ ứng dụng, không 404 trắng. Trang thật là file
// src/pages/<mã trang>.vue — đường dẫn cụ thể luôn thắng đường dẫn này (trang mặc định '/' là src/pages/index.vue). Trang có trong
// danh sách của máy chủ mà thiếu file .vue (lỗi khi thêm trang) → câu báo lỗi thay vì trang trắng.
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
                 cau="Trang này chưa có trên giao diện — báo người bảo trì." />
    <HopThongBao v-else muc="warning" cau="Không có trang này — chọn trang ở thanh bên." />
  </div>
</template>
