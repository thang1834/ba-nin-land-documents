<script setup lang="ts">
// Tab "💽 Chế độ kho" (07 mục 3, D.18): chỉ đọc — chế độ của máy và nơi đặt; ứng dụng không tự đổi biến môi trường / cấu hình.
import { onMounted, ref } from 'vue'
import { api, LoiApi } from '../../api/client'
import MarkdownNhe from '../chung/MarkdownNhe.vue'

const cau = ref('')
const loi = ref('')
onMounted(async () => {
  try {
    cau.value = (await api.get<{ cau: string }>('/api/quan-tri-kho/che-do')).cau
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : ''
  }
})
const LENH = 'setx KHO_BACKEND drive   # chế độ kho: dữ liệu trên Google Drive chung\nsetx KHO_BACKEND local   # về chế độ máy: data/ trên máy này'
</script>

<template>
  <div class="flex flex-col gap-3 text-sm">
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <p v-if="cau"><MarkdownNhe :cau="cau" /></p>
    <p class="text-xs text-[var(--gtdd-chu-phu)]">Bật / tắt chế độ kho cho tài khoản Windows này (cửa sổ lệnh mới mới thấy; mở lại
      <code>chay_giao_dien.bat</code>):</p>
    <pre class="gtdd-log">{{ LENH }}</pre>
    <p class="text-xs text-[var(--gtdd-chu-phu)]"><MarkdownNhe
      cau="Hoặc ghi `&quot;kho&quot;: &quot;drive&quot;` vào `data/cau_hinh.json` của máy — biến môi trường, nếu có, được ưu tiên. Máy quản trị còn cần token kho: `python -X utf8 scripts/kho_dang_nhap.py --kho`." /></p>
  </div>
</template>
