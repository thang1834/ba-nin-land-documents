<script setup lang="ts">
// Trang Cài đặt (16/11/2026). Chỉ có trong app Bá Nin trao được phiên máy chủ trung tâm (api/noi-lam.ts themTrangCaiDat — không có
// trong danh sách trang của máy chủ giao diện). Trang chỉ XẾP KHỐI: mỗi khối là một thành phần tự đủ trong components/cai_dat/ (một UCard,
// tiêu đề khối ở #header, tự đọc dữ liệu, tự ẩn / tự báo khi không dùng được) — thêm khối mới = thêm một dòng ở đây, không sửa khối khác.
// - KhoiNoiLam: Nơi làm (Trên máy này / Máy chủ trung tâm), áp cho mọi trang.
// - KhoiApp: tài khoản + Đăng xuất, Thư mục Bá Nin, bản app, Kiểm tra bản mới / Cập nhật (app 0.5.0 — trước ở cửa sổ vỏ) — TRÊN khối Nơi làm.
// Bản web trong app 0.7.0 (la-web.ts): chỉ KhoiApp (không Thư mục Bá Nin); không có Nơi làm — bản web luôn làm trên máy chủ trung tâm.
import KhoiApp from '../components/cai_dat/KhoiApp.vue'
import KhoiNoiLam from '../components/cai_dat/KhoiNoiLam.vue'
import { laWeb } from '../api/la-web'

const coWeb = laWeb()
</script>

<template>
  <div class="flex flex-col gap-4">
    <KhoiApp />
    <KhoiNoiLam v-if="!coWeb" />
  </div>
</template>
