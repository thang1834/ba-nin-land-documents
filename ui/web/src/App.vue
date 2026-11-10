<script setup lang="ts">
import { vi } from '@nuxt/ui/locale'
import AppShell from './components/chung/AppShell.vue'

// Thông báo nổi góc trên phải, kiểu tối (01 mục 9); không gọi useColorMode() ở đâu (chỉ giao diện sáng — 00 mục 1).
const toaster = { position: 'top-right' as const, duration: 5000, max: 5 }
</script>

<template>
  <UApp :locale="vi" :toaster="toaster" :tooltip="{ delayDuration: 150 }">
    <AppShell />
  </UApp>
</template>
