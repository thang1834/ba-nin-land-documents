<script setup lang="ts">
// Trang Đổi tên theo mã GCN (thí điểm): thư mục ở máy thợ, việc đọc mã / đổi tên xếp ở máy chủ trung tâm
// (components/may_tho/DoiTenTrungTam.vue). Địa bàn theo ô Địa bàn làm việc góc phải trên.
import DoiTenTrungTam from '../components/may_tho/DoiTenTrungTam.vue'
import KhungDiaBanTt from '../components/may_tho/KhungDiaBanTt.vue'
</script>

<template>
  <KhungDiaBanTt v-slot="{ diaBanId }">
    <DoiTenTrungTam :dia-ban-id="diaBanId" />
  </KhungDiaBanTt>
</template>
