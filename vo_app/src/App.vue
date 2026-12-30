<script setup lang="ts">
// Trang gói trong app (docs/app-windows.md mục 1) — hiện trong CỬA SỔ CHÍNH của app. App 0.7.0 là cửa sổ của bản web (16/11/2026, người
// dùng chọn "Chỉ mở bản web"): đăng nhập Gmail ở đây (trình duyệt hệ thống), xong (hay mở app còn phiên) chính cửa sổ này chuyển trang
// sang bản web của máy chủ trung tâm. Trang này hiện lại khi phải đăng nhập, có lỗi, đang cập nhật app, hoặc bản web xin (đăng nhập lại,
// đăng xuất, cập nhật, đổi máy chủ — ?viec=…, dung-vo.ts lamYeuCau). Tài khoản, bản app ở trang Cài đặt của bản web.
import { computed, onMounted } from 'vue'
import { MAY_CHU_MAC_DINH, taoVo } from './dung-vo'
import { docYeuCau } from './tauri'
import { chu, doiNgonNgu, ngonNgu, nhanLoiVo } from './ngon-ngu'
import { cheDo, cheDoKeTiep, datCheDo } from './sang-toi'

const vo = taoVo()
const { tt } = vo

// Nút sáng/tối ở đầu trang (#1047): theo hệ thống → sáng → tối, lưu ở origin vỏ (sang-toi.ts)
const bieuTuongCheDo = computed(() => ({ 'he-thong': 'lucide:monitor', sang: 'lucide:sun', toi: 'lucide:moon' }[cheDo.value]))
const KHOA_CHE_DO = { 'he-thong': 'vo.che_do_he_thong', sang: 'vo.che_do_sang', toi: 'vo.che_do_toi' } as const
const nhanCheDo = computed(() => chu('vo.che_do', { che_do: chu(KHOA_CHE_DO[cheDo.value]) }))

onMounted(async () => {
  // bản web xin việc (ve_vo): cửa sổ vừa chuyển về đây kèm ?viec=… — đọc rồi xóa khỏi địa chỉ (F5 không làm lại)
  const yeuCau = docYeuCau(location.search)
  if (yeuCau) history.replaceState(null, '', location.pathname)
  await vo.nap(yeuCau)
})
</script>

<template>
  <UApp>
    <main class="mx-auto flex min-h-full max-w-md flex-col justify-center gap-5 p-6">
      <div class="flex items-center justify-between">
        <UButton variant="outline" color="neutral" size="sm" class="w-14" :icon="bieuTuongCheDo" :aria-label="nhanCheDo" data-thu="nut-che-do" @click="datCheDo(cheDoKeTiep(cheDo))" />
        <h1 class="text-center text-xl font-semibold">Bá Nin Land Documents</h1>
        <UButton variant="outline" color="neutral" size="sm" class="w-14" :aria-label="chu('vo.doi_ngon_ngu', { ngon_ngu: ngonNgu === 'vi' ? 'English' : 'Tiếng Việt' })" @click="doiNgonNgu">{{ ngonNgu === 'vi' ? 'EN' : 'VI' }}</UButton>
      </div>

      <!-- Đang mở / đang vào: chỉ dòng chờ -->
      <div v-if="tt.man === 'dang_mo' || tt.man === 'da_vao'" class="flex justify-center text-muted" data-thu="dang-mo">
        <UIcon name="lucide:loader-circle" class="size-6 animate-spin" />
      </div>

      <!-- Đăng nhập -->
      <UCard v-else-if="tt.man === 'dang_nhap'" data-thu="man-dang-nhap">
        <div class="flex flex-col gap-3">
          <p class="text-sm text-muted">{{ chu('vo.dang_nhap_mo_ta') }}</p>
          <p v-if="tt.dangDangNhap" class="text-sm text-muted">{{ chu('vo.dang_nhap_tiep') }}</p>
          <UAlert v-if="tt.loiTaiKhoan" color="error" variant="subtle" icon="lucide:circle-alert" :description="nhanLoiVo(tt.loiTaiKhoan)" />
          <div class="flex gap-2">
            <UButton icon="lucide:log-in" :loading="tt.dangDangNhap" @click="vo.dangNhap">{{ chu('vo.dang_nhap_gmail') }}</UButton>
            <UButton v-if="tt.dangDangNhap" color="neutral" variant="outline" @click="vo.huyDangNhap">{{ chu('vo.huy') }}</UButton>
          </div>
          <div v-if="tt.mayChu !== MAY_CHU_MAC_DINH" class="flex items-center justify-between text-sm text-muted" data-thu="may-chu-khac">
            <span class="truncate">{{ chu('vo.may_chu', { may_chu: tt.mayChu }) }}</span>
            <UButton variant="link" color="neutral" size="sm" @click="vo.veMayChuMacDinh">{{ chu('vo.ve_may_chu_mac_dinh') }}</UButton>
          </div>
        </div>
      </UCard>

      <!-- Cập nhật -->
      <UCard v-else-if="tt.man === 'cap_nhat'" data-thu="man-cap-nhat">
        <div class="flex flex-col gap-3 text-sm">
          <div v-if="tt.dangCapNhat" class="flex items-center gap-2 text-muted">
            <UIcon name="lucide:loader-circle" class="size-5 animate-spin" />
            <span>{{ tt.tienDo || chu('vo.dang_cap_nhat') }}</span>
          </div>
          <UAlert v-if="tt.loiCapNhat" color="error" variant="subtle" icon="lucide:circle-alert" :description="nhanLoiVo(tt.loiCapNhat)" />
          <div v-if="!tt.dangCapNhat" class="flex gap-2">
            <UButton icon="lucide:refresh-cw" @click="vo.capNhat">{{ chu('vo.thu_lai') }}</UButton>
            <UButton color="neutral" variant="outline" @click="vo.vao">{{ chu('vo.vao_ban_web') }}</UButton>
          </div>
        </div>
      </UCard>

      <!-- Lỗi khác (không mở được bản web, địa chỉ máy chủ sai…) -->
      <UCard v-else data-thu="man-loi">
        <div class="flex flex-col gap-3">
          <UAlert color="error" variant="subtle" icon="lucide:circle-alert" :description="nhanLoiVo(tt.loi) || chu('vo.loi_khong_luong_truoc')" />
          <div class="flex gap-2">
            <UButton icon="lucide:refresh-cw" @click="vo.vao">{{ chu('vo.thu_lai') }}</UButton>
            <UButton color="neutral" variant="outline" @click="vo.dangXuat">{{ chu('vo.dang_xuat') }}</UButton>
          </div>
        </div>
      </UCard>

      <p v-if="tt.banNay" class="text-center text-xs text-muted" data-thu="ban-nay">{{ chu('vo.app_ban', { ban: tt.banNay }) }}</p>
    </main>
  </UApp>
</template>
