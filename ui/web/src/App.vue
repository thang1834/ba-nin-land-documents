<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import { en, vi } from '@nuxt/ui/locale'
import { ngonNgu } from './ngon-ngu'
import AppShell from './components/chung/AppShell.vue'
import { laTrangChup } from './components/chup/chup'

// Trang Điện thoại của bản web (/lam-viec/chup — điện thoại quét mã Ghép điện thoại của trang Tiếp nhận / Nhập đơn: hồ sơ, CCCD + ký,
// ký bù, tripod): không vỏ, không thanh bên
const TrangChup = defineAsyncComponent(() => import('./components/chup/TrangChup.vue'))
const chup = laTrangChup()

// Thông báo nổi góc trên phải (01 mục 9); sáng/tối do sang-toi.ts gắn lớp .dark (#1047), ngôn ngữ của thành phần
// Nuxt UI (lịch, phân trang…) theo lựa chọn vi/en (#1046) — chuỗi của mình qua chu() ở ngon-ngu.ts.
// Trang Chụp (điện thoại): dưới giữa, không che phần đầu trang.
const locale = computed(() => (ngonNgu.value === 'en' ? en : vi))
const toaster = { position: chup ? 'bottom-center' as const : 'top-right' as const, duration: 5000, max: chup ? 2 : 5 }
</script>

<template>
  <UApp :locale="locale" :toaster="toaster" :tooltip="{ delayDuration: 150 }">
    <TrangChup v-if="chup" />
    <AppShell v-else />
  </UApp>
</template>
