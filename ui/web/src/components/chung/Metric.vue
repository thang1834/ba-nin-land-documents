<script setup lang="ts">
// Ô số liệu (st.metric border=True): nhãn xám 13 px, số 26 px; `goi-y` hiện khi rê chuột.
defineProps<{ nhan: string; giaTri: string | number; goiY?: string }>()
</script>

<template>
  <div class="gtdd-o-so" :title="goiY">
    <div class="nhan">{{ nhan }}</div>
    <div class="gtdd-so-lieu">{{ giaTri }}</div>
  </div>
</template>
