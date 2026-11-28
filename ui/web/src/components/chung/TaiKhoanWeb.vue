<script setup lang="ts">
// Bản web (api/web.ts): Gmail đang đăng nhập + nút Đăng xuất, ở thanh bên khi mở. Đăng xuất = kết thúc phiên trên máy chủ
// (POST /api/v1/dang-xuat) rồi bỏ phiên nhớ trên máy → vỏ về màn đăng nhập. Máy chủ không tới được thì vẫn bỏ phiên trên máy.
// Trong app Bá Nin 0.7.0: phiên là của app → xin trang của app đăng xuất (veVo — báo máy chủ + xóa phiên khỏi kho mật khẩu của Windows,
// cửa sổ về màn đăng nhập của app).
import { trongApp, veVo } from '../../api/app-ba-nin'
import { useHanhDong } from '../../api/hanh-dong'
import { xoaNgoaiTuyen } from '../../api/ngoai-tuyen'
import { layPhien, trungTam } from '../../api/trung-tam'
import { datPhienWeb, web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { xoaHetCho } from '../chup/hang-doi-gui'

const dangXuat = useHanhDong(async () => {
  await xoaHetCho()                                      // ảnh chờ gửi của trang Điện thoại (IndexedDB) không để lại cho người sau
  if (trongApp()) {
    await xoaNgoaiTuyen()                                // bản đồ đã lưu trên máy (tên chủ, thửa) không để lại cho phiên sau
    await veVo('dang_xuat')
    return
  }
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
    <UTooltip v-if="web.email" :text="web.email">
      <span class="max-w-full truncate text-[var(--gtdd-chu-phu)]">{{ web.email }}</span>
    </UTooltip>
    <UButton label="Đăng xuất" :icon="bieuTuong('logout')" color="neutral" variant="outline" size="sm" :loading="dangXuat.dang.value"
             @click="dangXuat.chay()" />
  </div>
</template>
