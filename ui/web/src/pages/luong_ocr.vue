<script setup lang="ts">
// Trang Chạy bước OCR (/luong_ocr). Thân chung với Chạy bước Excel: src/components/chay_buoc/ChayBuoc.vue.
// 16/11/2026: Nơi làm = Máy chủ trung tâm → Bước 4 chạy ở máy thợ (components/may_tho/Ocr4TrungTam.vue); Bước 5 ở trang Rà soát OCR.
import ChayBuoc from '../components/chay_buoc/ChayBuoc.vue'
import KhungNoiLam from '../components/may_tho/KhungNoiLam.vue'
import Ocr4TrungTam from '../components/may_tho/Ocr4TrungTam.vue'
</script>

<template>
  <KhungNoiLam>
    <ChayBuoc luong="ocr" />
    <template #trung-tam="{ diaBanId }">
      <Ocr4TrungTam :dia-ban-id="diaBanId" />
    </template>
  </KhungNoiLam>
</template>
