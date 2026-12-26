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
.gtdd-markdown { line-height: var(--gtdd-dong-1-6); overflow-wrap: anywhere; }
.gtdd-markdown :deep(h2) { font-size: var(--gtdd-co-chu-1-25-rem); font-weight: var(--gtdd-dam-600); margin: var(--gtdd-khoang-1-2-em) var(--gtdd-khoang-0) var(--gtdd-khoang-0-5-em); }
.gtdd-markdown :deep(h3) { font-size: var(--gtdd-co-chu-1-1-rem); font-weight: var(--gtdd-dam-600); margin: var(--gtdd-khoang-1-em) var(--gtdd-khoang-0) var(--gtdd-khoang-0-4-em); }
.gtdd-markdown :deep(h4) { font-weight: var(--gtdd-dam-600); margin: var(--gtdd-khoang-0-8-em) var(--gtdd-khoang-0) var(--gtdd-khoang-0-3-em); }
.gtdd-markdown :deep(p) { margin: var(--gtdd-khoang-0-5-em) var(--gtdd-khoang-0); }
.gtdd-markdown :deep(ul) { list-style: disc; padding-left: var(--gtdd-khoang-1-4-em); margin: var(--gtdd-khoang-0-4-em) var(--gtdd-khoang-0); }
.gtdd-markdown :deep(ol) { list-style: decimal; padding-left: var(--gtdd-khoang-1-4-em); margin: var(--gtdd-khoang-0-4-em) var(--gtdd-khoang-0); }
.gtdd-markdown :deep(li) { margin: var(--gtdd-khoang-0-15-em) var(--gtdd-khoang-0); }
.gtdd-markdown :deep(code) { background: var(--gtdd-nen-phu); border-radius: var(--gtdd-bo-goc-nho); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-4); font-size: var(--gtdd-co-chu-0-92-em); }
.gtdd-markdown :deep(pre) { background: var(--gtdd-nen-phu); border-radius: var(--gtdd-bo-goc-10); padding: var(--gtdd-khoang-10) var(--gtdd-khoang-12); overflow-x: auto; margin: var(--gtdd-khoang-0-6-em) var(--gtdd-khoang-0); }
.gtdd-markdown :deep(pre code) { background: none; padding: var(--gtdd-khoang-0); }
.gtdd-markdown :deep(a) { text-decoration: underline; }
.gtdd-markdown :deep(hr) { border: var(--gtdd-khoang-0); border-top: var(--gtdd-khoang-1) solid var(--gtdd-vien); margin: var(--gtdd-khoang-1-em) var(--gtdd-khoang-0); }
.gtdd-markdown :deep(blockquote) { border-left: var(--gtdd-khoang-3) solid var(--gtdd-vien); padding-left: var(--gtdd-khoang-10); color: var(--gtdd-chu-phu); }
.gtdd-markdown :deep(.gtdd-md-bang) { overflow-x: auto; margin: var(--gtdd-khoang-0-6-em) var(--gtdd-khoang-0); }
.gtdd-markdown :deep(table) { border-collapse: collapse; font-size: var(--gtdd-co-chu-14); }
.gtdd-markdown :deep(th), .gtdd-markdown :deep(td) { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); padding: var(--gtdd-khoang-4) var(--gtdd-khoang-8); text-align: left; vertical-align: top; }
.gtdd-markdown :deep(th) { background: var(--gtdd-nen-phu); font-weight: var(--gtdd-dam-500); }
.gtdd-markdown :deep(mark) { background: var(--gtdd-nen-danh-dau); color: inherit; border-radius: var(--gtdd-bo-goc-3); }
</style>
