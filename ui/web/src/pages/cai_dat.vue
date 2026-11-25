<script setup lang="ts">
// Trang Cài đặt (16/11/2026). Chỉ có trong app Bá Nin (api/web.ts themTrangCaiDat). Trang chỉ XẾP KHỐI: mỗi khối là một thành phần tự đủ
// trong components/cai_dat/ (một UCard, tiêu đề khối ở #header, tự đọc dữ liệu, tự ẩn / tự báo khi không dùng được) — thêm khối mới =
// thêm một dòng ở đây, không sửa khối khác.
// - KhoiApp: tài khoản + Đăng xuất, bản app, Kiểm tra bản mới / Cập nhật.
import KhoiApp from '../components/cai_dat/KhoiApp.vue'
</script>

<template>
  <div class="flex flex-col gap-4">
    <KhoiApp />
  </div>
</template>
