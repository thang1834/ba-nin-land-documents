<script setup lang="ts">
// Đường dẫn bắt mọi: url không có trang (gõ nhầm, url cũ đã bỏ) vẫn mở vỏ ứng dụng, không 404 trắng — UError của Nuxt UI + nút Về
// trang đầu. Trang thật là file src/pages/<mã trang>.vue — đường dẫn cụ thể luôn thắng đường dẫn này (trang mặc định '/' là
// src/pages/index.vue). Trang có trong danh sách của máy chủ mà thiếu file .vue (lỗi khi thêm trang) → UEmpty báo thay vì trang trắng.
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import { chu } from '../ngon-ngu'

const route = useRoute()
const trang = computed(() => trangThai.khoiDong?.trang.find(t => t.duong_dan === route.path))
const trangDau = computed(() => trangThai.khoiDong?.trang.find(t => t.mac_dinh)?.duong_dan ?? '/')
</script>

<template>
  <UEmpty v-if="trang" :icon="bieuTuong(trang.bieu_tuong)" :title="trang.tieu_de" variant="naked" class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu-vua)]"
          :description="chu('trang404.chua_co_giao_dien')" />
  <UError v-else as="section" :icon="bieuTuong('link_off')" :clear="false" class="min-h-[var(--gtdd-khung-trong-cao-toi-thieu)]"
          :error="{ statusCode: 404, statusMessage: chu('trang404.khong_co_trang'), message: chu('trang404.chon_trang') }"
          :ui="{ statusMessage: 'text-2xl sm:text-3xl', message: 'text-base max-w-2xl' }">
    <template #links>
      <UButton :label="chu('trang404.ve_trang_dau')" :icon="bieuTuong('home')" :to="trangDau" color="primary" size="lg" />
    </template>
  </UError>
</template>
