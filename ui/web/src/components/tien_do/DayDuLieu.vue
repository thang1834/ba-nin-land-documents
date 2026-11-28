<script setup lang="ts">
// Nút "Đẩy dữ liệu từ máy quản trị" ở đầu trang Tiến độ (28/11/2026 — docs/ke-hoach-cai-thien.md CN-4): trang chỉ đủ số khi dữ liệu nằm ở
// data/ của máy quản trị (sổ bàn giao, sổ đơn, bản đồ, báo cáo đã xuất…) đã được đẩy lên. Chỉ quản trị viên thấy nút (GET /api/v1/toi);
// bấm là xếp việc `day_len` cho máy thợ trên máy quản trị (POST …/day-len — máy thợ chạy trung_tam/day_len.py trên dữ liệu của chính máy
// đó, đẩy cả bản đồ; việc máy chủ tự xếp sau Bước 1 thì không — may_tho.xep_day_len_sau_buoc_1). Việc hiện ở thanh bên như mọi việc; xong thì trang tự nạp lại (sự kiện `viec` của địa bàn). Chưa có máy thợ nhận → thông báo lỗi
// của máy chủ (cách bật máy thợ).
import { onMounted, ref } from 'vue'
import { tenMay } from '../../api/app-ba-nin'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trungTam } from '../../api/trung-tam'
import { bieuTuong } from '../../bieu-tuong'
import { xepDayLen } from '../may_tho/may-tho'
import { idDiaBan } from './nguon'

const NUT_DAY_DU_LIEU ='Đẩy dữ liệu từ máy quản trị'
const GOI_Y = 'Máy thợ trên máy quản trị đẩy dữ liệu của địa bàn từ thư mục data/ của máy đó lên máy chủ (sổ bàn giao, sổ đơn, bản đồ, '
  + 'báo cáo đã xuất, mốc chụp) — như lệnh đẩy chạy tay. Sổ, đơn, khai báo đã sửa trên máy chủ không bị thay; riêng bản đồ, tờ của máy '
  + 'quản trị thay tờ trên máy chủ — tờ vừa đọc DGN trên web mà máy đó chưa có có thể bị xóa. Bước 1 phân loại xong thì máy chủ tự xếp, '
  + 'lượt đó không đẩy bản đồ.'

const quanTri = ref(false)
onMounted(async () => {
  try {
    quanTri.value = (await trungTam.get<{ nguoi: { vai: string } }>('/api/v1/toi')).nguoi.vai === 'admin'
  } catch { /* mất mạng / hết phiên: không hiện nút */ }
})

const day = useHanhDong(async () => {
  const r = await xepDayLen(idDiaBan(), await tenMay())
  thongBao(r.daCo ? 'Việc đẩy dữ liệu của địa bàn đang chờ hoặc đang chạy rồi — theo dõi ở thanh bên'
    : 'Đã xếp việc đẩy dữ liệu cho máy thợ trên máy quản trị — trang tự cập nhật khi đẩy xong', r.daCo ? 'info' : 'success')
})
</script>

<template>
  <UTooltip v-if="quanTri" :text="GOI_Y" :content="{ side: 'bottom' }" class="max-w-sm">
    <UButton :label="NUT_DAY_DU_LIEU" :icon="bieuTuong('tai_len')" color="neutral" variant="outline" :loading="day.dang.value"
             @click="day.chay()" />
  </UTooltip>
</template>
