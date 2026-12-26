<script setup lang="ts">
// Hình tròn chữ cái đầu tên người khác đang làm (trang Rà soát OCR, máy chủ trung tâm). 20/11/2026 người dùng: "hiển thị như google docs
// ấy nhỉ, hiển thị avatar với tooltips là ai khi hover vào, hiển thị bên phải label của phiên, hồ sơ" — thay chữ " · 👤 <tên>" trong ô chọn.
// Mỗi người một màu (mauNguoi), rê chuột từng hình: `cau(người)`; quá `toiDa` người thì gom vào hình "+N".
import { computed } from 'vue'
import { chuCai, mauNguoi, type NguoiNhom } from './dang-lam'

const p = withDefaults(defineProps<{ nguoi: NguoiNhom[]; cau: (n: NguoiNhom) => string; size?: '3xs' | '2xs'; toiDa?: number }>(),
  { size: '2xs', toiDa: 3 })
const hien = computed(() => (p.nguoi.length > p.toiDa ? p.nguoi.slice(0, p.toiDa - 1) : p.nguoi))
const thua = computed(() => p.nguoi.slice(hien.value.length))
</script>

<template>
  <span v-if="nguoi.length" class="inline-flex flex-none items-center">
    <!-- span bọc: chỗ rê chuột / Tab tới của tooltip (UAvatar không ảnh đẩy aria-label xuống chữ bên trong) -->
    <UTooltip v-for="n in hien" :key="n.id" :text="cau(n)">
      <span tabindex="0" :aria-label="cau(n)" class="-me-1 inline-flex rounded-full ring-[length:var(--gtdd-vong-2)] ring-bg last:me-0">
        <UAvatar :text="chuCai(n.ten)" :size="size" :style="{ backgroundColor: mauNguoi(n.id) }" :ui="{ fallback: 'font-semibold text-white' }" />
      </span>
    </UTooltip>
    <UTooltip v-if="thua.length" :text="thua.map(cau).join(' · ')">
      <span tabindex="0" :aria-label="thua.map(cau).join(' · ')" class="inline-flex rounded-full ring-[length:var(--gtdd-vong-2)] ring-bg">
        <UAvatar :text="`+${thua.length}`" :size="size" />
      </span>
    </UTooltip>
  </span>
</template>
