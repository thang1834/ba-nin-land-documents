<script setup lang="ts">
// Trang mặc định '/' — Chạy bước Excel (url cũ luong_excel): Bước 1 qua máy chủ trung tâm (components/may_tho/Buoc1TrungTam.vue; 18/11/2026
// máy chủ tự chạy, không qua máy thợ).
import Buoc1TrungTam from '../components/may_tho/Buoc1TrungTam.vue'
import KhungDiaBanTt from '../components/may_tho/KhungDiaBanTt.vue'
</script>

<template>
  <KhungDiaBanTt v-slot="{ diaBanId }">
    <Buoc1TrungTam :dia-ban-id="diaBanId" />
  </KhungDiaBanTt>
</template>
