<script setup lang="ts">
// Tab "🔒 Khóa" (07 mục 3, D.15, D.44–D.45, D.100): khóa đang giữ / hết hạn trên toàn kho; Dọn khóa hết hạn (có xác nhận) khóa khi không
// có khóa hết hạn — KHÔNG khóa khi có việc đang chạy (máy chủ cũng cho làm).
import { api } from '../../api/client'
import BangChiDoc from '../chung/BangChiDoc.vue'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { boc, type ThongBaoQT, type TomTatQT } from './kieu'

defineProps<{ tom: TomTatQT }>()
const emit = defineEmits<{ ketQua: [tb: ThongBaoQT[]] }>()
const don = boc(() => api.post('/api/quan-tri-kho/don-khoa-het-han'), tb => emit('ketQua', tb))
const COT = [{ khoa: 'khoa', nhan: 'Khóa' }, { khoa: 'may', nhan: 'Máy' }, { khoa: 'gmail', nhan: 'Gmail' }, { khoa: 'het_han', nhan: 'Hết hạn' },
  { khoa: 'trang_thai', nhan: 'Trạng thái' }]
</script>

<template>
  <div class="flex flex-col gap-3 text-sm">
    <p><MarkdownNhe :cau="`**${tom.so_khoa_con} khóa đang giữ, ${tom.so_khoa_het} khóa hết hạn chưa dọn** (\`_he_thong/khoa/\`). Khóa hết hạn chỉ chủ khóa bỏ được: máy của người đó tự dọn ở lần chạy bước sau, việc nền dọn khóa của kho; muốn người khác làm ngay thì chủ khóa bấm **Giải phóng khóa của máy này** ở thanh bên.`" /></p>
    <BangChiDoc v-if="tom.khoa.length" :cot="COT" :dong="tom.khoa" />
    <p v-else class="text-xs text-[var(--gtdd-chu-phu)]">Không có file khóa nào trên kho.</p>
    <div>
      <ConfirmPopover nhan-nut="Dọn khóa hết hạn" xac-nhan="Xác nhận" :khoa="!tom.so_khoa_het" :hanh-dong="don"
                      mo-ta="Bỏ vào thùng rác các file khóa đã hết hạn mà tài khoản kho (và Gmail đang đăng nhập máy này) sở hữu — như bước dọn của việc nền nhưng không chờ 1 ngày. Khóa hết hạn của người khác giữ nguyên." />
    </div>
  </div>
</template>
