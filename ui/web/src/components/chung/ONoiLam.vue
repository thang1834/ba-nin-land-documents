<script setup lang="ts">
// Dòng "Nơi làm" CHỈ ĐỌC của các trang đã nối máy chủ trung tâm (api/noi-lam.ts): đang làm trên máy chủ trung tâm thì hiện
// "Máy chủ trung tâm · <xã — tỉnh>" + liên kết Cài đặt (chỗ duy nhất đổi Nơi làm từ 16/11/2026) + nút Thử lại khi lỗi. Địa bàn theo ô
// Địa bàn làm việc góc phải trên — không có ô chọn riêng. Trên máy này / không có phiên máy chủ trung tâm (trình duyệt thường) thì không vẽ
// gì. Khe mặc định: thứ trang muốn đặt cùng hàng (nhãn mất kết nối…). `co-dinh` (trang Tiếp nhận — chỉ có máy chủ trung tâm): không
// có liên kết Cài đặt. `doi`: đang làm trên máy chủ trung tâm mà ô Địa bàn làm việc đổi sang xã khác — trang bỏ dữ liệu, việc nghe sự
// kiện của địa bàn cũ rồi đọc lại (napDiaBan lấy địa bàn mới). `thu-lai`: người dùng bấm Thử lại sau khi đăng nhập ở cửa sổ Bá Nin.
import { computed, watch } from 'vue'
import { TRANG_CAI_DAT, TRUNG_TAM, type NoiLamDung } from '../../api/noi-lam'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'

const props = defineProps<{ nl: NoiLamDung; coLoi?: boolean; coDinh?: boolean }>()
const emit = defineEmits<{ doi: []; 'thu-lai': [] }>()
const tren = computed(() => props.nl.tt.coTrungTam && props.nl.tt.noiLam === TRUNG_TAM)
const tenDiaBan = computed(() => {
  const nc = trangThai.nguCanh
  return nc?.ten_xa ? `${nc.ten_xa} — ${nc.ten_tinh}` : ''
})
watch(() => trangThai.nguCanh?.dia_ban, (moi, cu) => { if (tren.value && moi !== cu) emit('doi') })
</script>

<template>
  <div v-if="tren" class="flex flex-wrap items-center gap-3">
    <span class="flex items-center gap-1.5 text-sm text-muted">
      <UIcon :name="bieuTuong('cloud')" class="size-4" />
      Máy chủ trung tâm<template v-if="tenDiaBan"> · {{ tenDiaBan }}</template>
    </span>
    <ULink v-if="!coDinh" :to="TRANG_CAI_DAT.duong_dan" class="text-sm underline">Đổi ở Cài đặt</ULink>
    <slot />
    <UButton v-if="coLoi" label="Thử lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" size="sm" @click="emit('thu-lai')" />
  </div>
</template>
