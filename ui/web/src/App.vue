<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import { en, vi } from '@nuxt/ui/locale'
import { ngonNgu } from './ngon-ngu'
import AppShell from './components/chung/AppShell.vue'
import { laTrangChup } from './components/chup/chup'
import { TRE_TOOLTIP_MS } from './thoi-gian'

// Trang Điện thoại của bản web (/lam-viec/chup — điện thoại quét mã Ghép điện thoại của trang Tiếp nhận / Nhập đơn: hồ sơ, CCCD + ký,
// ký bù, tripod): không vỏ, không thanh bên
const TrangChup = defineAsyncComponent(() => import('./components/chup/TrangChup.vue'))
const chup = laTrangChup()

// Thông báo nổi góc trên phải (01 mục 9); sáng/tối do sang-toi.ts gắn lớp .dark (#1047), ngôn ngữ của thành phần
// Nuxt UI (lịch, phân trang…) theo lựa chọn vi/en (#1046) — chuỗi của mình qua chu() ở ngon-ngu.ts.
// Trang Chụp (điện thoại): dưới giữa, không che phần đầu trang.
// Thông báo nổi / tooltip đợt 70 (#1049): Nuxt UI nhận số trực tiếp (không đọc var() CSS) nên
// thời gian hiện, số thông báo tối đa và trễ tooltip là hằng số JS đúng giá trị cũ.
const THOI_GIAN_THONG_BAO = 5000
const SO_THONG_BAO_TOI_DA = 5
const SO_THONG_BAO_CHUP = 2
const locale = computed(() => (ngonNgu.value === 'en' ? en : vi))
const toaster = { position: chup ? 'bottom-center' as const : 'top-right' as const, duration: THOI_GIAN_THONG_BAO, max: chup ? SO_THONG_BAO_CHUP : SO_THONG_BAO_TOI_DA }
</script>

<template>
  <UApp :locale="locale" :toaster="toaster" :tooltip="{ delayDuration: TRE_TOOLTIP_MS }">
    <TrangChup v-if="chup" />
    <AppShell v-else />
  </UApp>
</template>
