<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import { en, vi } from '@nuxt/ui/locale'
import { ngonNgu } from './ngon-ngu'
import AppShell from './components/chung/AppShell.vue'
import { laTrangChup } from './components/chup/chup'
import { THOI_GIAN_THONG_BAO_MS, TRE_TOOLTIP_MS } from './thoi-gian'
import { SO_THONG_BAO_CHUP, SO_THONG_BAO_TOI_DA } from './gioi-han'

// Trang Điện thoại của bản web (/lam-viec/chup — điện thoại quét mã Ghép điện thoại của trang Tiếp nhận / Nhập đơn: hồ sơ, CCCD + ký,
// ký bù, tripod): không vỏ, không thanh bên
const TrangChup = defineAsyncComponent(() => import('./components/chup/TrangChup.vue'))
const chup = laTrangChup()

// Thông báo nổi góc trên phải (01 mục 9); sáng/tối do sang-toi.ts gắn lớp .dark (#1047), ngôn ngữ của thành phần
// Nuxt UI (lịch, phân trang…) theo lựa chọn vi/en (#1046) — chuỗi của mình qua chu() ở ngon-ngu.ts.
// Trang Chụp (điện thoại): dưới giữa, không che phần đầu trang.
// Thông báo nổi / tooltip (#1049 đợt 70, hằng số dùng chung đợt 77): Nuxt UI nhận số trực tiếp
// (không đọc var() CSS) nên thời gian hiện, số thông báo tối đa và trễ tooltip là hằng số JS.
const locale = computed(() => (ngonNgu.value === 'en' ? en : vi))
const toaster = { position: chup ? 'bottom-center' as const : 'top-right' as const, duration: THOI_GIAN_THONG_BAO_MS, max: chup ? SO_THONG_BAO_CHUP : SO_THONG_BAO_TOI_DA }
</script>

<template>
  <UApp :locale="locale" :toaster="toaster" :tooltip="{ delayDuration: TRE_TOOLTIP_MS }">
    <TrangChup v-if="chup" />
    <AppShell v-else />
  </UApp>
</template>
