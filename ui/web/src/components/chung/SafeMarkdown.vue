<script setup lang="ts">
// Markdown đầy đủ (GFM) an toàn cho nội dung của ứng dụng — xem safe-markdown.ts. Liên kết nội bộ chuyển trang bằng router.
// `to`: các từ đã bỏ dấu cần tô (ô tìm trang Hỏi đáp).
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { dungMarkdown } from './safe-markdown'

const props = defineProps<{ nguon: string; to?: string[] }>()
const router = useRouter()
const html = computed(() => dungMarkdown(props.nguon, props.to))

function bam(e: MouseEvent) {
  // chỉ click trái không phím phụ mới chuyển trang trong ứng dụng; ctrl / cmd / shift-click giữ hành vi mở tab mới của trình duyệt
  if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return
  const a = (e.target as HTMLElement).closest('a[data-noi-bo]') as HTMLAnchorElement | null
  if (a) {
    e.preventDefault()
    void router.push(a.getAttribute('href') ?? '/')
  }
}
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html -- markdown-it html:false: HTML thô của nguồn đã bị thoát -->
  <div class="gtdd-markdown" @click="bam" v-html="html" />
</template>

<style scoped>
.gtdd-markdown { line-height: 1.6; overflow-wrap: anywhere; }
.gtdd-markdown :deep(h2) { font-size: 1.25rem; font-weight: 600; margin: 1.2em 0 0.5em; }
.gtdd-markdown :deep(h3) { font-size: 1.1rem; font-weight: 600; margin: 1em 0 0.4em; }
.gtdd-markdown :deep(h4) { font-weight: 600; margin: 0.8em 0 0.3em; }
.gtdd-markdown :deep(p) { margin: 0.5em 0; }
.gtdd-markdown :deep(ul) { list-style: disc; padding-left: 1.4em; margin: 0.4em 0; }
.gtdd-markdown :deep(ol) { list-style: decimal; padding-left: 1.4em; margin: 0.4em 0; }
.gtdd-markdown :deep(li) { margin: 0.15em 0; }
.gtdd-markdown :deep(code) { background: var(--gtdd-nen-phu); border-radius: var(--gtdd-bo-goc-nho); padding: 0 var(--gtdd-khoang-4); font-size: 0.92em; }
.gtdd-markdown :deep(pre) { background: var(--gtdd-nen-phu); border-radius: var(--gtdd-bo-goc-10); padding: var(--gtdd-khoang-10) var(--gtdd-khoang-12); overflow-x: auto; margin: 0.6em 0; }
.gtdd-markdown :deep(pre code) { background: none; padding: 0; }
.gtdd-markdown :deep(a) { text-decoration: underline; }
.gtdd-markdown :deep(hr) { border: 0; border-top: var(--gtdd-khoang-1) solid var(--gtdd-vien); margin: 1em 0; }
.gtdd-markdown :deep(blockquote) { border-left: var(--gtdd-khoang-3) solid var(--gtdd-vien); padding-left: var(--gtdd-khoang-10); color: var(--gtdd-chu-phu); }
.gtdd-markdown :deep(.gtdd-md-bang) { overflow-x: auto; margin: 0.6em 0; }
.gtdd-markdown :deep(table) { border-collapse: collapse; font-size: var(--gtdd-co-chu-14); }
.gtdd-markdown :deep(th), .gtdd-markdown :deep(td) { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); padding: var(--gtdd-khoang-4) var(--gtdd-khoang-8); text-align: left; vertical-align: top; }
.gtdd-markdown :deep(th) { background: var(--gtdd-nen-phu); font-weight: 500; }
.gtdd-markdown :deep(mark) { background: var(--gtdd-nen-danh-dau); color: inherit; border-radius: var(--gtdd-bo-goc-3); }
</style>
