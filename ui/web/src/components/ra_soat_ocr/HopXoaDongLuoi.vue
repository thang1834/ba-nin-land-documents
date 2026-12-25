<script setup lang="ts">
// Hộp hỏi lại trước khi xóa một / nhiều dòng đã chọn trong lưới chế độ Bảng của trang Rà soát OCR (18/11/2026; tách khỏi
// pages/ra_soat_ocr.vue 01/12/2026, UX-5). `dong` rỗng = hộp đóng; `bo-qua` = câu lý do của các dòng đã chọn mà không được xóa
// (luoi-ra-soat.chonDongXoa). Hủy / đóng hộp phát `huy`, nút xóa phát `xoa` — trang xóa lần lượt rồi đóng hộp.
import { chu } from '../../ngon-ngu'
import type { DongRs } from './ra-soat'

const props = defineProps<{ dong: DongRs[]; boQua: string[]; dang: boolean }>()
const emit = defineEmits<{ huy: []; xoa: [] }>()
const moi = (v: boolean) => { if (!v) emit('huy') }
</script>

<template>
  <UModal :open="props.dong.length > 0" :title="dong.length > 1 ? chu('xd.tieu_de_nhieu', { so: dong.length }) : chu('xd.tieu_de_mot')" :ui="{ content: 'max-w-md' }"
          @update:open="moi">
    <template #body>
      <div v-if="dong.length" class="flex flex-col gap-3 text-sm">
        <p>{{ chu('xd.mo_dau') }}</p>
        <ul class="max-h-48 list-disc overflow-auto pl-5">
          <li v-for="r in dong" :key="r._id"><strong>{{ r._id }}</strong> — {{ (r.H as string) || chu('xd.chua_co_ten') }}</li>
        </ul>
        <UAlert v-for="(c, i) in boQua" :key="`bq${i}`" color="warning" variant="subtle" :description="chu('xd.khong_xoa', { ly_do: c })" />
        <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu('xd.luu_y') }}</p>
        <div class="flex justify-end gap-2">
          <UButton :label="chu('chung.huy')" color="neutral" variant="ghost" @click="emit('huy')" />
          <UButton :label="dong.length > 1 ? chu('xd.nut_nhieu', { so: dong.length }) : chu('xd.nut_mot')" color="error" :loading="dang" @click="emit('xoa')" />
        </div>
      </div>
    </template>
  </UModal>
</template>
