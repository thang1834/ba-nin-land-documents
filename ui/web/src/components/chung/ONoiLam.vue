<script setup lang="ts">
// Hàng đầu trang của các trang đã nối máy chủ trung tâm (api/noi-lam.ts) khi đang làm trên máy chủ trung tâm. Không có chữ nào về Nơi làm
// (16/11/2026, người dùng chỉ dòng "Máy chủ trung tâm · Cẩm Lý — Bắc Ninh  Đổi ở Cài đặt": "dòng này này không hiển thị ở các page nữa" —
// Nơi làm chỉ chọn và chỉ thấy ở trang Cài đặt). Hàng chỉ còn: khe mặc định (nút / nhãn riêng của trang — Đọc DGN ở máy thợ, Thêm thửa từ
// Bước 1, nhãn mất kết nối…) + nút Thử lại khi trang báo lỗi (`co-loi`: chưa đăng nhập, mất mạng, địa bàn chưa được cấp — câu lỗi do trang
// hiện ngay dưới). Không có gì để hiện thì hàng ẩn hẳn (`:not(:has(*))` — khe rỗng chỉ để lại chú thích / nút chữ rỗng làm mốc của Vue,
// không có phần tử con), không chiếm một khe của cột trang. Trên máy này / không có phiên máy chủ trung tâm (trình duyệt thường) thì không
// vẽ gì. `doi`: đang làm trên máy chủ trung tâm mà ô Địa bàn làm việc đổi sang xã khác — trang bỏ dữ liệu, việc nghe sự kiện của địa bàn cũ
// rồi đọc lại (napDiaBan lấy địa bàn mới). `thu-lai`: người dùng bấm Thử lại sau khi đăng nhập ở cửa sổ Bá Nin.
import { computed, watch } from 'vue'
import { TRUNG_TAM, type NoiLamDung } from '../../api/noi-lam'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'

const props = defineProps<{ nl: NoiLamDung; coLoi?: boolean }>()
const emit = defineEmits<{ doi: []; 'thu-lai': [] }>()
const tren = computed(() => props.nl.tt.coTrungTam && props.nl.tt.noiLam === TRUNG_TAM)
watch(() => trangThai.nguCanh?.dia_ban, (moi, cu) => { if (tren.value && moi !== cu) emit('doi') })
</script>

<template>
  <div v-if="tren" class="flex flex-wrap items-center gap-3 [&:not(:has(*))]:hidden">
    <slot />
    <UButton v-if="coLoi" label="Thử lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" size="sm" @click="emit('thu-lai')" />
  </div>
</template>
