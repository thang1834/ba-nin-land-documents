<script setup lang="ts">
// Nút + hộp bật xác nhận (⏹ Dừng → Xác nhận dừng; Xóa hẳn…): bấm nút chỉ mở hộp; hành động chạy khi bấm nút xác nhận, khóa trong lúc
// chờ (chặn bấm lặp), hộp đóng khi xong. Câu mô tả, cảnh báo vàng, ô tích tùy chọn (07 mục 8, 03 T6-102).
import { ref } from 'vue'

const props = defineProps<{
  nhanNut: string
  xacNhan: string
  canhBao?: string
  moTa?: string
  oTich?: string
  khoa?: boolean
  hanhDong: (tich: boolean) => Promise<unknown>
}>()

const mo = ref(false)
const tich = ref(false)
const dang = ref(false)

async function lam() {
  if (dang.value) return
  dang.value = true
  try {
    await props.hanhDong(tich.value)
    mo.value = false
  } finally {
    dang.value = false
  }
}
</script>

<template>
  <UPopover v-model:open="mo">
    <UButton :label="nhanNut" color="neutral" variant="outline" :disabled="khoa" />
    <template #content>
      <div class="flex max-w-sm flex-col gap-3 p-3">
        <p v-if="moTa" class="text-sm">{{ moTa }}</p>
        <UAlert v-if="canhBao" color="warning" variant="subtle" icon="material-symbols-light:warning-outline" :description="canhBao" />
        <UCheckbox v-if="oTich" v-model="tich" :label="oTich" />
        <UButton :label="xacNhan" color="primary" :loading="dang" :disabled="dang" @click="lam" />
      </div>
    </template>
  </UPopover>
</template>
