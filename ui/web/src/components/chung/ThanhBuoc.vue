<script setup lang="ts">
// Thanh bước (03 mục 3.2, D.41), dựng trên UStepper của Nuxt UI: chọn MỘT trong các bước của luồng, không bỏ chọn được, bấm bước nào
// cũng được (không bắt đi lần lượt). Mỗi bước = vòng tròn chứa biểu tượng trạng thái có màu (từ tien_trinh.TRANG_THAI_BUOC do máy chủ
// trả) + "số · tên" bên dưới; bước đang chọn có viền đậm. Vòng tròn và vạch nối KHÔNG tô theo vị trí (bước đứng trước bước đang chọn
// chưa chắc đã chạy) — trạng thái thật chỉ đọc ở màu biểu tượng. Giá trị mục là CHUỖI số bước: UStepper hiểu giá trị số là vị trí mục,
// mà luồng OCR bắt đầu từ bước 4.
import { computed } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import type { BuocThanh } from './thanh-buoc'

const props = defineProps<{ buoc: BuocThanh[] }>()
const chon = defineModel<number>({ required: true })

const muc = computed(() => props.buoc.map(b => ({ value: String(b.so), title: `${b.so} · ${b.ten}`, icon: bieuTuong(b.bieu_tuong), mau: b.mau,
  chu: b.chu })))
const giaTri = computed({ get: () => String(chon.value), set: v => { chon.value = Number(v) } })
const UI = {
  trigger: 'bg-[var(--gtdd-nen-phu)] group-data-[state=completed]:bg-[var(--gtdd-nen-phu)] group-data-[state=active]:bg-white '
    + 'group-data-[state=active]:ring-2 group-data-[state=active]:ring-[var(--gtdd-chinh)] cursor-pointer',
  separator: 'group-data-[state=completed]:bg-accented',
  title: 'whitespace-nowrap group-data-[state=active]:font-semibold',
}
</script>

<template>
  <UStepper v-model="giaTri" :items="muc" :linear="false" size="sm" color="neutral" class="w-full" :ui="UI" aria-label="Bước">
    <template #indicator="{ item }">
      <UTooltip :text="item.chu">
        <!-- tabindex -1: Chrome coi <svg> có trình nghe focus (của UTooltip) là điểm dừng Tab — mỗi bước chỉ dừng một lần ở nút của nó -->
        <UIcon :name="item.icon" class="size-5" :class="`gtdd-mau-${item.mau}`" tabindex="-1" />
      </UTooltip>
    </template>
  </UStepper>
</template>
