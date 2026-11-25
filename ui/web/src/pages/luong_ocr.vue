<script setup lang="ts">
// Trang Chạy bước OCR (/luong_ocr): Bước 4 chạy ở máy thợ (components/may_tho/Ocr4TrungTam.vue); Bước 5 ở trang Rà soát OCR.
import KhungDiaBanTt from '../components/may_tho/KhungDiaBanTt.vue'
import Ocr4TrungTam from '../components/may_tho/Ocr4TrungTam.vue'
</script>

<template>
  <KhungDiaBanTt v-slot="{ diaBanId }">
    <Ocr4TrungTam :dia-ban-id="diaBanId" />
  </KhungDiaBanTt>
</template>
