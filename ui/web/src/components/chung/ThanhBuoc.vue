<script setup lang="ts">
// Thanh bước (03 mục 3.2, D.41): chọn MỘT trong các bước của luồng, không bỏ chọn được; mỗi bước = biểu tượng trạng thái có màu (từ
// tien_trinh.TRANG_THAI_BUOC do máy chủ trả) + "số · tên". Rãnh xám, bước đang chọn là viên trắng (main.css .gtdd-thanh-buoc).
import { bieuTuong } from '../../bieu-tuong'
import type { BuocThanh } from './thanh-buoc'

defineProps<{ buoc: BuocThanh[] }>()
const chon = defineModel<number>({ required: true })
</script>

<template>
  <div class="gtdd-thanh-buoc" role="radiogroup" aria-label="Bước">
    <button v-for="b in buoc" :key="b.so" type="button" role="radio" :aria-checked="chon === b.so" :title="b.chu" @click="chon = b.so">
      <UIcon :name="bieuTuong(b.bieu_tuong)" class="size-5" :class="`gtdd-mau-${b.mau}`" />
      <span>{{ b.so }} · {{ b.ten }}</span>
    </button>
  </div>
</template>
