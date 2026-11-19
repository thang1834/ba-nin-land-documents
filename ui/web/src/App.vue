<script setup lang="ts">
import { defineAsyncComponent } from 'vue'
import { vi } from '@nuxt/ui/locale'
import { laWeb } from './api/la-web'
import AppShell from './components/chung/AppShell.vue'
import { laTrangChup } from './components/chup/chup'

// Trang Điện thoại của bản web (/lam-viec/chup — điện thoại quét mã Ghép điện thoại của trang Tiếp nhận / Nhập đơn: hồ sơ, CCCD + ký,
// ký bù, tripod): không vỏ, không thanh bên
const TrangChup = defineAsyncComponent(() => import('./components/chup/TrangChup.vue'))
const chup = laWeb() && laTrangChup()

// Thông báo nổi góc trên phải, kiểu tối (01 mục 9); không gọi useColorMode() ở đâu (chỉ giao diện sáng — 00 mục 1).
// Trang Chụp (điện thoại): dưới giữa, không che phần đầu trang.
const toaster = { position: chup ? 'bottom-center' as const : 'top-right' as const, duration: 5000, max: chup ? 2 : 5 }
</script>

<template>
  <UApp :locale="vi" :toaster="toaster" :tooltip="{ delayDuration: 150 }">
    <TrangChup v-if="chup" />
    <AppShell v-else />
  </UApp>
</template>
