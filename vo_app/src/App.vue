<script setup lang="ts">
// Trang gói trong app (docs/app-windows.md mục 1) — hiện trong CỬA SỔ CHÍNH của app. App 0.7.0 là cửa sổ của bản web (16/11/2026, người
// dùng chọn "Chỉ mở bản web"): đăng nhập Gmail ở đây (trình duyệt hệ thống), xong (hay mở app còn phiên) chính cửa sổ này chuyển trang
// sang bản web của máy chủ trung tâm. Trang này hiện lại khi phải đăng nhập, có lỗi, đang cập nhật app, hoặc bản web xin (đăng nhập lại,
// đăng xuất, cập nhật, đổi máy chủ — ?viec=…, dung-vo.ts handleRequest). Tài khoản, bản app ở trang Cài đặt của bản web.
import { computed, onMounted } from 'vue'
import { DEFAULT_SERVER, createShell } from './dung-vo'
import { readShellRequest } from './tauri'
import { text, toggleLanguage, language, localizeShellError } from './ngon-ngu'
import { appearanceMode, nextAppearanceMode, setAppearanceMode } from './sang-toi'

const shell = createShell()
const { state } = shell

// Nút sáng/tối ở đầu trang (#1047): theo hệ thống → sáng → tối, lưu ở origin vỏ (sang-toi.ts)
const appearanceIcon = computed(() => ({ 'he-thong': 'lucide:monitor', sang: 'lucide:sun', currentUser: 'lucide:moon' }[appearanceMode.value]))
const APPEARANCE_TEXT_KEYS = { 'he-thong': 'vo.che_do_he_thong', sang: 'vo.che_do_sang', currentUser: 'vo.che_do_toi' } as const
const appearanceLabel = computed(() => text('vo.che_do', { che_do: text(APPEARANCE_TEXT_KEYS[appearanceMode.value]) }))

onMounted(async () => {
  // bản web xin việc (ve_vo): cửa sổ vừa chuyển về đây kèm ?viec=… — đọc rồi xóa khỏi địa chỉ (F5 không làm lại)
  const request = readShellRequest(location.search)
  if (request) history.replaceState(null, '', location.pathname)
  await shell.load(request)
})
</script>

<template>
  <UApp>
    <main class="mx-auto flex min-h-full max-w-md flex-col justify-center gap-5 p-6">
      <div class="flex items-center justify-between">
        <UButton variant="outline" color="neutral" size="sm" class="w-14" :icon="appearanceIcon" :aria-label="appearanceLabel" data-thu="nut-che-do" @click="setAppearanceMode(nextAppearanceMode(appearanceMode))" />
        <h1 class="text-center text-xl font-semibold">Bá Nin Land Documents</h1>
        <UButton variant="outline" color="neutral" size="sm" class="w-14" :aria-label="text('vo.doi_ngon_ngu', { ngon_ngu: language === 'vi' ? 'English' : 'Tiếng Việt' })" @click="toggleLanguage">{{ language === 'vi' ? 'EN' : 'VI' }}</UButton>
      </div>

      <!-- Đang mở / đang vào: chỉ dòng chờ -->
      <div v-if="state.screen === 'dang_mo' || state.screen === 'da_vao'" class="flex justify-center text-muted" data-thu="dang-mo">
        <UIcon name="lucide:loader-circle" class="size-6 animate-spin" />
      </div>

      <!-- Đăng nhập -->
      <UCard v-else-if="state.screen === 'dang_nhap'" data-thu="man-dang-nhap">
        <div class="flex flex-col gap-3">
          <p class="text-sm text-muted">{{ text('vo.dang_nhap_mo_ta') }}</p>
          <p v-if="state.signingIn" class="text-sm text-muted">{{ text('vo.dang_nhap_tiep') }}</p>
          <UAlert v-if="state.accountError" color="error" variant="subtle" icon="lucide:circle-alert" :description="localizeShellError(state.accountError)" />
          <div class="flex gap-2">
            <UButton icon="lucide:log-in" :loading="state.signingIn" @click="shell.signIn">{{ text('vo.dang_nhap_gmail') }}</UButton>
            <UButton v-if="state.signingIn" color="neutral" variant="outline" @click="shell.cancelSignIn">{{ text('vo.huy') }}</UButton>
          </div>
          <div v-if="state.server !== DEFAULT_SERVER" class="flex items-center justify-between text-sm text-muted" data-thu="may-chu-khac">
            <span class="truncate">{{ text('vo.may_chu', { may_chu: state.server }) }}</span>
            <UButton variant="link" color="neutral" size="sm" @click="shell.useDefaultServer">{{ text('vo.ve_may_chu_mac_dinh') }}</UButton>
          </div>
        </div>
      </UCard>

      <!-- Cập nhật -->
      <UCard v-else-if="state.screen === 'cap_nhat'" data-thu="man-cap-nhat">
        <div class="flex flex-col gap-3 text-sm">
          <div v-if="state.updating" class="flex items-center gap-2 text-muted">
            <UIcon name="lucide:loader-circle" class="size-5 animate-spin" />
            <span>{{ state.progress || text('vo.dang_cap_nhat') }}</span>
          </div>
          <UAlert v-if="state.updateError" color="error" variant="subtle" icon="lucide:circle-alert" :description="localizeShellError(state.updateError)" />
          <div v-if="!state.updating" class="flex gap-2">
            <UButton icon="lucide:refresh-cw" @click="shell.updateApp">{{ text('vo.thu_lai') }}</UButton>
            <UButton color="neutral" variant="outline" @click="shell.enterWeb">{{ text('vo.vao_ban_web') }}</UButton>
          </div>
        </div>
      </UCard>

      <!-- Lỗi khác (không mở được bản web, địa chỉ máy chủ sai…) -->
      <UCard v-else data-thu="man-loi">
        <div class="flex flex-col gap-3">
          <UAlert color="error" variant="subtle" icon="lucide:circle-alert" :description="localizeShellError(state.error) || text('vo.loi_khong_luong_truoc')" />
          <div class="flex gap-2">
            <UButton icon="lucide:refresh-cw" @click="shell.enterWeb">{{ text('vo.thu_lai') }}</UButton>
            <UButton color="neutral" variant="outline" @click="shell.signOut">{{ text('vo.dang_xuat') }}</UButton>
          </div>
        </div>
      </UCard>

      <p v-if="state.currentVersion" class="text-center text-xs text-muted" data-thu="ban-nay">{{ text('vo.app_ban', { ban: state.currentVersion }) }}</p>
    </main>
  </UApp>
</template>
