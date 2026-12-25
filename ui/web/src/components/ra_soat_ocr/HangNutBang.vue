<script setup lang="ts">
// Hàng nút đầu khung trái ở chế độ Bảng của trang Rà soát OCR (tách khỏi pages/ra_soat_ocr.vue 01/12/2026, UX-5 — hành vi ở
// docs/giao-dien.md mục 4): thanh trạng thái + nút vấn đề, rồi bên phải Bảng dọc ↔ ngang, ＋ Thêm dòng + ô số dòng, Đồng bộ thửa,
// Lưu, Đã kiểm cả hồ sơ. Nút chỉ biểu tượng, tên ở tooltip + aria-label (màn cảm ứng 40 px — UX-6). Ô số dòng: v-model `soThem` (chữ,
// trang kẹp 1–SO_THEM_MAX).
import { computed } from 'vue'
import { hienPhim, PHIM_RA_SOAT as KRS } from '../../api/bang-phim'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { NUT_CHAM } from '../chung/man-hep'
import ChipVanDe from './ChipVanDe.vue'
import ThanhTrangThai from './ThanhTrangThai.vue'
import { SO_THEM_MAX } from './bang-ho-so'
import type { DongRs, thongKe } from './ra-soat'

defineProps<{
  tk: ReturnType<typeof thongKe>; dong: DongRs; daLam: string | null; cungLam: string[]; doc: boolean
  dangThem: boolean; dangLuu: boolean; coNhomThua: boolean
}>()
const soThem = defineModel<string>('soThem', { required: true })
const emit = defineEmits<{ doiKieu: []; them: []; dongBo: []; luu: [] }>()
const NHAN_SO_THEM = computed(() => chu('hnb.so_them', { max: SO_THEM_MAX }))
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <ThanhTrangThai :tk="tk" />
    <ChipVanDe :issues="dong._issues" :da-lam="daLam" :cung-lam="cungLam" />
    <span class="flex-1" />
    <UTooltip :text="doc ? chu('hnb.bang_ngang_tooltip') : chu('hnb.bang_doc_tooltip')">
      <UButton :icon="bieuTuong(doc ? 'table_rows' : 'view_column')" color="neutral" variant="outline" size="sm" :class="NUT_CHAM"
               :aria-label="doc ? chu('hnb.bang_ngang') : chu('hnb.bang_doc')" @click="emit('doiKieu')" />
    </UTooltip>
    <!-- như nút ＋ Thêm dòng + ô số của lưới Nhập đơn: dòng mới chép cột người của dòng đang mở, cột thửa trống (GCN nhiều thửa) -->
    <div class="flex items-center gap-1">
      <UTooltip :text="chu('hnb.them_dong_tooltip', { id: dong._id })" :kbds="hienPhim(KRS.them_dong)">
        <UButton :icon="bieuTuong('add')" :aria-label="chu('hnb.them_dong')" color="neutral" variant="outline" size="sm" :class="NUT_CHAM" :loading="dangThem" @click="emit('them')" />
      </UTooltip>
      <UInput v-model="soThem" type="number" min="1" :max="SO_THEM_MAX" size="sm" class="w-16" :aria-label="NHAN_SO_THEM"
              :title="NHAN_SO_THEM" @keydown.enter.prevent="emit('them')" />
    </div>
    <UTooltip :text="chu('hnb.dong_bo_tooltip')" :kbds="hienPhim(KRS.dong_bo)">
      <UButton :aria-label="chu('hnb.dong_bo')" :icon="bieuTuong('swap_vert')" color="neutral" variant="outline" size="sm" :class="NUT_CHAM" :disabled="!coNhomThua"
               @click="emit('dongBo')" />
    </UTooltip>
    <UTooltip :text="chu('hnb.luu_tooltip')" :kbds="KRS.luu">
      <UButton :aria-label="chu('hnb.luu')" :icon="bieuTuong('save')" color="primary" size="sm" :class="NUT_CHAM" :loading="dangLuu" @click="emit('luu')" />
    </UTooltip>
  </div>
</template>
