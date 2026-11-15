<script setup lang="ts">
// Trang mặc định '/' — Chạy bước Excel (url cũ luong_excel). Thân chung với Chạy bước OCR: src/components/chay_buoc/ChayBuoc.vue.
// 16/11/2026: Nơi làm = Máy chủ trung tâm → Bước 1 chạy ở máy thợ (components/may_tho/Buoc1TrungTam.vue).
import ChayBuoc from '../components/chay_buoc/ChayBuoc.vue'
import Buoc1TrungTam from '../components/may_tho/Buoc1TrungTam.vue'
import KhungNoiLam from '../components/may_tho/KhungNoiLam.vue'
</script>

<template>
  <KhungNoiLam>
    <ChayBuoc luong="excel" />
    <template #trung-tam="{ diaBanId }">
      <Buoc1TrungTam :dia-ban-id="diaBanId" />
    </template>
  </KhungNoiLam>
</template>
