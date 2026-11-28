<script setup lang="ts">
// Ô số liệu (st.metric border=True): nhãn xám 13 px, số 26 px; `goi-y` hiện khi rê chuột. Đặt trong hàng flex / grid: các ô chia đều
// bề rộng (flex-1) và cao bằng nhau (hàng flex / grid tự kéo giãn).
defineProps<{ nhan: string; giaTri: string | number; goiY?: string }>()
</script>

<template>
  <UTooltip :text="goiY" :disabled="!goiY">
    <div class="gtdd-o-so flex-1">
      <div class="nhan">{{ nhan }}</div>
      <div class="gtdd-so-lieu">{{ giaTri }}</div>
    </div>
  </UTooltip>
</template>
