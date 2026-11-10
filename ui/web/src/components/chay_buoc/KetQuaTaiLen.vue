<script setup lang="ts">
// Câu kết quả một lần 📎 tải hồ sơ (03 D.51, ui/trang/chay_buoc._ket_qua_tai_len_ho_so): ghép ảnh (≤ 30 dòng), đã nhận (≤ 30 mã), hồ sơ đã
// OCR từ trước (≤ 10 mã), bỏ qua (≤ 30 dòng). Tên file / mã hồ sơ là dữ liệu người dùng → chỉ văn bản.
import { computed } from 'vue'
import type { KetQuaTaiLenHoSo } from './kieu'

const props = defineProps<{ kq: KetQuaTaiLenHoSo; quaLon?: string[] }>()
const hs = computed(() => props.kq.ho_so)
const cu = computed(() => props.kq.da_ocr_tu_truoc)
</script>

<template>
  <div class="flex flex-col gap-2">
    <UAlert v-if="kq.ghep.length" color="neutral" variant="subtle">
      <template #description>
        Đã ghép ảnh thành {{ kq.ghep.length }} PDF:
        <ul class="list-disc pl-5">
          <li v-for="(g, i) in kq.ghep.slice(0, 30)" :key="i"><code>{{ g.ten }}</code>: {{ g.ghi_chu }}</li>
          <li v-if="kq.ghep.length > 30">… (+{{ kq.ghep.length - 30 }})</li>
        </ul>
      </template>
    </UAlert>
    <UAlert v-if="kq.so_file" color="success" variant="subtle"
            :description="`Đã nhận ${kq.so_file} file của ${hs.length} hồ sơ vào dau_vao/ho_so_quet/${kq.don_vi}/: ${hs.slice(0, 30).join(', ')}${hs.length > 30 ? ` … (+${hs.length - 30})` : ''}`" />
    <UAlert v-if="cu.length" color="warning" variant="subtle"
            :description="`${cu.length} hồ sơ vừa nhận file đã OCR từ trước (${cu.slice(0, 10).join(', ')}${cu.length > 10 ? ' …' : ''}): ▶ Chạy (OCR mới) KHÔNG OCR lại chúng nên file mới không được đọc — muốn OCR cả file mới: tích Ép chạy lại (OCR lại cả đơn vị).`" />
    <UAlert v-if="kq.bo.length" color="warning" variant="subtle">
      <template #description>
        Bỏ qua {{ kq.bo.length }} file:
        <ul class="list-disc pl-5">
          <li v-for="(b, i) in kq.bo.slice(0, 30)" :key="i"><code>{{ b.ten }}</code>: {{ b.ly_do }}</li>
          <li v-if="kq.bo.length > 30">… (+{{ kq.bo.length - 30 }} file)</li>
        </ul>
      </template>
    </UAlert>
    <UAlert v-if="quaLon?.length" color="warning" variant="subtle"
            :description="`Không tải ${quaLon.length} file quá 1 GB: ${quaLon.slice(0, 10).join(', ')}`" />
  </div>
</template>
