<script setup lang="ts">
// Khung chờ lúc trang nạp dữ liệu lần đầu (USkeleton của Nuxt UI): giữ chỗ đúng dáng phần sắp hiện để trang không nhảy khi dữ liệu về.
// `kieu`: bang (bảng; thêm `loc` thì có hàng ô lọc phía trên), tong-quan (ô số + thanh + bảng — trang Tiến độ), chia (hai khối cạnh
// nhau — Rà soát, Nhập đơn, Tiếp nhận), chu (đoạn văn — Hướng dẫn), form (các ô nhập — Chạy bước). `cau` (ví dụ "Đang đọc sổ trên
// kho…") hiện nhỏ bên dưới và là tên đọc cho trình đọc màn hình.
import { computed } from 'vue'
import { chu } from '../../ngon-ngu'
import { DONG_CHO_3, DONG_CHO_4, DONG_CHO_6, DONG_CHO_MAC_DINH, RONG_CHO_CHU_BUOC, RONG_CHO_CHU_NEN, RONG_CHO_CHU_VONG } from '../../gioi-han'

const props = withDefaults(defineProps<{ kieu?: 'bang' | 'tong-quan' | 'chia' | 'chu' | 'form'; dong?: number; cau?: string; loc?: boolean }>(),
  { kieu: 'bang', dong: DONG_CHO_MAC_DINH, loc: false })
// Câu mặc định theo khóa i18n chung.dang_tai (#1046); trang truyền `cau` riêng thì giữ nguyên câu đó (chuyển dần theo trang).
const cauHien = computed(() => props.cau ?? chu('chung.dang_tai'))
</script>

<template>
  <div class="flex flex-col gap-4" role="status" aria-busy="true" :aria-label="cauHien">
    <template v-if="kieu === 'tong-quan'">
      <div class="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <div v-for="i in DONG_CHO_6" :key="i" class="flex flex-col gap-2"><USkeleton class="h-4 w-24" /><USkeleton class="h-8 w-16" /></div>
      </div>
      <div class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <div v-for="i in DONG_CHO_4" :key="i" class="flex flex-col gap-2"><USkeleton class="h-4 w-40" /><USkeleton class="h-1.5 w-full" /></div>
      </div>
    </template>

    <template v-if="kieu === 'bang' || kieu === 'tong-quan'">
      <div v-if="loc" class="flex flex-wrap gap-3">
        <USkeleton v-for="i in DONG_CHO_3" :key="i" class="h-8 w-56" /><USkeleton class="h-8 min-w-[var(--gtdd-khung-cho-loc-rong-toi-thieu)] flex-1" />
      </div>
      <div class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-3">
        <USkeleton class="h-6 w-full" />
        <USkeleton v-for="i in dong" :key="i" class="h-5" :style="{ width: `${96 - (i % 4) * 9}%` }" />
      </div>
    </template>

    <div v-else-if="kieu === 'chia'" class="grid h-[var(--gtdd-khung-cho-chia-cao)] min-h-[var(--gtdd-khung-cho-chia-cao-toi-thieu)] grid-cols-1 gap-3 md:grid-cols-[var(--gtdd-phan-2)_var(--gtdd-phan-3)]">
      <div class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
        <USkeleton v-for="i in dong" :key="i" class="h-8 w-full" />
      </div>
      <USkeleton class="hidden rounded-xl md:block" />
    </div>

    <div v-else-if="kieu === 'chu'" class="flex max-w-3xl flex-col gap-3">
      <USkeleton class="h-7 w-72" />
      <USkeleton v-for="i in dong" :key="i" class="h-4" :style="{ width: `${RONG_CHO_CHU_NEN - (i % RONG_CHO_CHU_VONG) * RONG_CHO_CHU_BUOC}%` }" />
    </div>

    <div v-else-if="kieu === 'form'" class="flex flex-col gap-4">
      <USkeleton class="h-12 w-full rounded-full" />
      <div class="grid grid-cols-1 gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4 md:grid-cols-2">
        <div v-for="i in dong" :key="i" class="flex flex-col gap-2"><USkeleton class="h-4 w-32" /><USkeleton class="h-8 w-full" /></div>
      </div>
    </div>

    <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ cauHien }}</p>
  </div>
</template>
