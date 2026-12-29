<script setup lang="ts">
// Khối App Bá Nin của trang Cài đặt: tài khoản máy chủ trung tâm (Đăng xuất / Đăng nhập lại), Thư mục Bá Nin (Chọn thư mục), App bản …,
// Kiểm tra bản mới / Cập nhật — trước app 0.5.0 ở cửa sổ vỏ (khoi-app.ts). Chỉ hiện khi trang chạy trong app (mở bằng trình duyệt thường
// thì không có lệnh của app). Bấm Đăng xuất / Chọn thư mục / Cập nhật: cửa sổ chuyển sang trang của app làm việc đó (app 0.6.0).
// App 0.7.0 (cửa sổ của bản web): app không có Thư mục Bá Nin (`thong_tin_app` không trả thu_muc) → không có khối Thư mục, Cập nhật
// chỉ thay app.
import { onMounted } from 'vue'
import { coBanMoi, nhanLoiApp } from '../../api/app-ba-nin'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import HopThongBao from '../chung/HopThongBao.vue'
import { DONG_GOI, TEN_QUYEN, TEN_VAI, useKhoiApp } from './khoi-app'

const { tt, nap, kiem, xin } = useKhoiApp()
onMounted(nap)

const tieuDeBanMoi = () => {
  const b = tt.banMoi
  if (!b) return ''
  const phan = [b.app.ban_moi && `app ${b.app.ban_moi}`, b.goi_ma?.trang_thai === 'co_ban_moi' && chu('app.trang_va_buoc', { ban: b.goi_ma.ban_moi || chu('app.ban_moi') })]
  return chu('app.co_ban_moi', { phan: phan.filter(Boolean).join(', ') })
}
const coThuMuc = () => tt.app?.thu_muc !== undefined                     // app 0.6.x (đã thôi dùng): Thư mục Bá Nin
const moTaBanMoi = () => [tt.banMoi?.app.ghi_chu, tt.banMoi?.goi_ma?.trang_thai === 'co_ban_moi' ? tt.banMoi.goi_ma.ghi_chu : '',
  coThuMuc() ? chu('app.cap_nhat_tat') : chu('app.cai_xong_mo_lai')].filter(Boolean).join(' ')
</script>

<template>
  <div v-if="tt.coApp" class="flex flex-col gap-4" data-thu="khoi-app">
    <HopThongBao v-if="tt.loi" muc="error" :cau="nhanLoiApp(tt.loi)" />

    <UCard>
      <template #header>
        <h2 class="text-lg font-semibold">{{ chu('app.tai_khoan') }}</h2>
      </template>
      <div v-if="tt.toi" class="flex items-start justify-between gap-3" data-thu="tai-khoan">
        <div class="min-w-0 text-sm">
          <p class="font-medium">{{ tt.toi.nguoi.ho_ten || tt.toi.nguoi.email }}</p>
          <p class="text-muted">{{ tt.toi.nguoi.email }} · {{ chu(TEN_VAI[tt.toi.nguoi.vai]) }}</p>
          <p v-if="tt.toi.nguoi.vai === 'admin'" class="mt-1 text-muted">{{ chu('app.moi_dia_ban') }}</p>
          <p v-else-if="!tt.toi.quyen.length" class="mt-1 text-muted">{{ chu('app.chua_giao_dia_ban') }}</p>
          <ul v-else class="mt-1">
            <li v-for="q in tt.toi.quyen" :key="q.dia_ban">{{ q.ten_xa }} — {{ chu(TEN_QUYEN[q.vai]) }}</li>
          </ul>
        </div>
        <UButton :icon="bieuTuong('logout')" :label="chu('chung.dang_xuat')" color="neutral" variant="outline" size="sm" @click="xin('dang_xuat')" />
      </div>
      <div v-else-if="tt.hetPhien" class="flex items-center justify-between gap-3 text-sm">
        <span>{{ chu('app.het_phien') }}</span>
        <UButton :label="chu('app.dang_nhap_lai')" color="neutral" variant="outline" size="sm" @click="xin('dang_nhap')" />
      </div>
    </UCard>

    <UCard v-if="coThuMuc()" data-thu="khoi-thu-muc">
      <template #header>
        <h2 class="text-lg font-semibold">{{ chu('app.thu_muc') }}</h2>
      </template>
      <div class="flex items-center justify-between gap-3 text-sm">
        <div class="min-w-0">
          <p class="break-all" data-thu="thu-muc">{{ tt.app?.thu_muc || chu('app.chua_chon') }}</p>
          <p v-if="tt.banMoi?.goi_ma" class="text-muted" data-thu="goi-ma">
            <template v-if="tt.banMoi.goi_ma.dang_co">{{ tt.banMoi.goi_ma.dang_co }} — </template>{{ chu(DONG_GOI[tt.banMoi.goi_ma.trang_thai]) }}
          </p>
        </div>
        <UButton :icon="bieuTuong('folder_open')" :label="chu('app.chon_thu_muc')" color="neutral" variant="outline" size="sm" @click="xin('chon_thu_muc')" />
      </div>
    </UCard>

    <UCard>
      <template #header>
        <h2 class="text-lg font-semibold">{{ chu('app.ten') }}</h2>
      </template>
      <div class="flex flex-col gap-3">
        <div class="flex items-center justify-between gap-3 text-sm">
          <span data-thu="ban-app">{{ chu('app.ban', { ban: tt.app?.ban ?? '' }) }}<template v-if="tt.daKiem">{{ chu('app.ban_moi_nhat') }}</template></span>
          <UButton :icon="bieuTuong('doc_lai')" :label="chu('app.kiem_ban_moi')" color="neutral" variant="outline" size="sm" :loading="tt.dangKiem"
                   @click="kiem(true)" />
        </div>
        <UAlert v-if="coBanMoi(tt.banMoi)" color="neutral" variant="subtle" :icon="bieuTuong('tai')" :title="tieuDeBanMoi()"
                :description="moTaBanMoi()" :actions="[{ label: chu('app.cap_nhat'), onClick: () => xin('cap_nhat') }]" data-thu="ban-moi" />
      </div>
    </UCard>
  </div>
</template>
