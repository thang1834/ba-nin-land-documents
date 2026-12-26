<script setup lang="ts">
// Câu báo có markdown nhẹ do máy chủ dựng (**đậm**, `mã`, [liên kết](trang_noi_bo)) — 02 B.6. Thoát MỌI ký tự HTML trước rồi mới đổi
// ba dạng trên, nên chuỗi dữ liệu người dùng (tên thôn, tên sheet) không chèn được thẻ (07 B.4). Liên kết chỉ nhận đường dẫn trang nội
// bộ (url cũ: ra_soat_ocr, so_theo_doi…), chuyển trang bằng router, không mở trang ngoài. SafeMarkdown đầy đủ (GFM, bảng): phiên C5.
import { computed } from 'vue'
import { useRouter } from 'vue-router'

const props = defineProps<{ cau: string }>()
const router = useRouter()

function thoat(s: string) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;')
}

const html = computed(() =>
  thoat(props.cau ?? '')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>')
    .replace(/\[([^\]]+)\]\(([a-z0-9_/]+)\)/g, (_m, chu: string, dich: string) => `<a href="/${dich.replace(/^\/+/, '')}" data-noi-bo="1">${chu}</a>`),
)

function bam(e: MouseEvent) {
  const a = (e.target as HTMLElement).closest('a[data-noi-bo]') as HTMLAnchorElement | null
  if (a) {
    e.preventDefault()
    void router.push(a.getAttribute('href') ?? '/')
  }
}
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html -- đã thoát hết HTML ở trên -->
  <span class="gtdd-md" @click="bam" v-html="html" />
</template>

<style scoped>
.gtdd-md :deep(code) { background: var(--gtdd-nen-phu); border-radius: var(--gtdd-bo-goc-nho); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-4); font-size: var(--gtdd-co-chu-0-92-em); }
.gtdd-md :deep(a) { text-decoration: underline; }
</style>
