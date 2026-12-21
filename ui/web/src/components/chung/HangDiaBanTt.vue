<script setup lang="ts">
// Hàng đầu trang của các trang làm trên máy chủ trung tâm (địa bàn theo ô Địa bàn làm việc — api/dia-ban-tt.ts). Hàng chỉ có: khe mặc
// định (nút / nhãn riêng của trang — Đọc DGN ở máy thợ, nhãn mất kết nối…) + nút Thử lại khi trang báo lỗi (`co-loi`: chưa đăng nhập, mất
// mạng, địa bàn chưa được cấp — câu lỗi do trang hiện ngay dưới). Không có gì để hiện thì hàng ẩn hẳn (`:not(:has(*))` — khe rỗng chỉ để
// lại chú thích / nút chữ rỗng làm mốc của Vue, không có phần tử con), không chiếm một khe của cột trang. `doi`: ô Địa bàn làm việc đổi
// sang xã khác — trang bỏ dữ liệu, việc nghe sự kiện của địa bàn cũ rồi đọc lại (napDiaBan lấy địa bàn mới). `thu-lai`: người dùng bấm
// Thử lại.
import { watch } from 'vue'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'

defineProps<{ coLoi?: boolean }>()
const emit = defineEmits<{ doi: []; 'thu-lai': [] }>()
watch(() => trangThai.nguCanh?.dia_ban, (moi, cu) => { if (moi !== cu) emit('doi') })
</script>

<template>
  <div class="flex flex-wrap items-center gap-3 [&:not(:has(*))]:hidden">
    <slot />
    <UButton v-if="coLoi" :label="chu('chung.thu_lai')" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" size="sm" @click="emit('thu-lai')" />
  </div>
</template>
