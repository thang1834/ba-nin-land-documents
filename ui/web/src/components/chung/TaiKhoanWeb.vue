<script setup lang="ts">
// Bản web (api/web.ts): Gmail đang đăng nhập + nút Đăng xuất, ở thanh bên khi mở. Đăng xuất = kết thúc phiên trên máy chủ
// (POST /api/v1/dang-xuat) rồi bỏ phiên của thẻ → vỏ về màn đăng nhập. Máy chủ không tới được thì vẫn bỏ phiên của thẻ.
import { useHanhDong } from '../../api/hanh-dong'
import { layPhien, trungTam } from '../../api/trung-tam'
import { datPhienWeb, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'

const dangXuat = useHanhDong(async () => {
  try {
    await trungTam.post('/api/v1/dang-xuat')
  } finally {
    datPhienWeb(null)
    await layPhien(true)
  }
}, { imLang: true })
</script>

<template>
  <div class="flex flex-col items-start gap-2 text-sm">
    <span v-if="web.email" class="max-w-full truncate text-[var(--gtdd-chu-phu)]" :title="web.email">{{ web.email }}</span>
    <UButton label="Đăng xuất" :icon="bieuTuong('logout')" color="neutral" variant="outline" size="sm" :loading="dangXuat.dang.value"
             @click="dangXuat.chay()" />
  </div>
</template>
