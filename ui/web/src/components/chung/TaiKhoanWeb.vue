<script setup lang="ts">
// Bản web (api/web.ts): Gmail đang đăng nhập + nút Đăng xuất, ở thanh bên khi mở. Đăng xuất = kết thúc phiên trên máy chủ và xóa
// cookie phiên (POST /api/v1/dang-xuat — trung-tam.ts dangXuatWeb) rồi bỏ dấu đăng nhập → vỏ về màn đăng nhập. Máy chủ không xác nhận
// (mất mạng…) thì báo lỗi, VẪN đăng nhập (01/12/2026 — trước đó vẫn bỏ phiên trên máy; nay cookie HttpOnly trang không xóa được, bỏ dấu
// là để lại phiên sống cho người sau).
// Trong app Bá Nin 0.7.0: phiên là của app → xin trang của app đăng xuất (veVo — báo máy chủ + xóa phiên khỏi kho mật khẩu của Windows,
// cửa sổ về màn đăng nhập của app).
import { trongApp, veVo } from '../../api/app-ba-nin'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { xoaNgoaiTuyen } from '../../api/ngoai-tuyen'
import { baoLoi } from '../../api/thong-bao'
import { dangXuatWeb, layPhien } from '../../api/trung-tam'
import { web } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { xoaHetCho } from '../chup/hang-doi-gui'

const dangXuat = useHanhDong(async () => {
  if (trongApp()) {
    await xoaHetCho()                                    // ảnh chờ gửi của trang Điện thoại (IndexedDB) không để lại cho người sau
    await xoaNgoaiTuyen()                                // bản đồ đã lưu trên máy (tên chủ, thửa) không để lại cho phiên sau
    await veVo('dang_xuat')
    return
  }
  try {
    await dangXuatWeb()
  } catch (e) {
    if (e instanceof LoiApi) baoLoi(e)                   // chưa đăng xuất: giữ nguyên, người dùng bấm lại
    return
  }
  await xoaHetCho()
  await layPhien(true)
}, { imLang: true })
</script>

<template>
  <div class="flex flex-col items-start gap-2 text-sm">
    <UTooltip v-if="web.email" :text="web.email">
      <span class="max-w-full truncate text-[var(--gtdd-chu-phu)]">{{ web.email }}</span>
    </UTooltip>
    <UButton :label="chu('chung.dang_xuat')" :icon="bieuTuong('logout')" color="neutral" variant="outline" size="sm" :loading="dangXuat.dang.value"
             @click="dangXuat.chay()" />
  </div>
</template>
