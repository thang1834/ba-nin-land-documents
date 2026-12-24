<script setup lang="ts">
// Một dòng chữ có tô các đoạn khớp ô tìm (không dấu) — câu hỏi và đoạn trích ở tab Hỏi đáp. Dựng bằng đoạn chữ, không v-html.
import { computed } from 'vue'
import { chiaDoan } from '../chung/chu'

const props = defineProps<{ chu: string; tu: string[] }>()
const doan = computed(() => chiaDoan(props.chu, props.tu))
</script>

<template>
  <span><template v-for="(d, i) in doan" :key="i"><mark v-if="d.khop" class="gtdd-chu-to">{{ d.chu }}</mark><template v-else>{{ d.chu }}</template></template></span>
</template>

<style scoped>
.gtdd-chu-to { background: var(--gtdd-nen-danh-dau); color: inherit; border-radius: var(--gtdd-bo-goc-3); }
</style>
