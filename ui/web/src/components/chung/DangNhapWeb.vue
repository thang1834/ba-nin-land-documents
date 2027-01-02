<script setup lang="ts">
// Bản web (api/web.ts, docs/ban-web.md): màn đăng nhập khi thẻ chưa có phiên. Nút "Đăng nhập bằng Google" do thư viện Google Identity
// Services vẽ (https://accounts.google.com/gsi/client — CSP của /lam-viec/ chỉ cho script này ngoài trang), client OAuth Web lấy từ
// /api/v1/web/cau-hinh. Chọn Gmail xong → ID token → POST /api/v1/dang-nhap/google → phiên nhớ trên máy → vỏ khởi động (AppShell theo dõi canDangNhap).
// Gmail chưa được cấp quyền → câu của máy chủ (403). Máy chủ chưa bật đăng nhập web (chưa cấu hình client) → báo, không hiện nút.
// Trong app Bá Nin 0.7.0 (app chưa có phiên / phiên vừa hết): KHÔNG nạp Google Identity Services (Google chặn đăng nhập trong webview
// nhúng) — một nút xin trang của app đăng nhập (veVo: trình duyệt hệ thống + PKCE, rồi app tự mở lại bản web).
import { onMounted, ref, watch } from 'vue'
import { nhanLoiApp, trongApp as laTrongApp, veVo } from '../../api/app-ba-nin'
import { LoiApi } from '../../api/client'
import { clientGoogle, dangNhapGoogle } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu, ngonNgu } from '../../ngon-ngu'
import { dangToi } from '../../sang-toi'
import { CO_LOGO_DANG_NHAP } from '../../kich-thuoc'

interface Gsi {
  accounts: { id: {
    initialize(c: { client_id: string; callback: (r: { credential?: string }) => void; ux_mode?: string; auto_select?: boolean }): void
    renderButton(el: HTMLElement, o: Record<string, unknown>): void
  } }
}

// logo tương đối theo <base href> (public/favicon.svg): đúng cả ở '/' lẫn '/lam-viec/'; viết qua biến để trình dịch không coi là import
// Rộng nút Google đợt 70 (#1049): Google Identity Services nhận số trực tiếp (không đọc var() CSS).
const RONG_NUT_GOOGLE = 280
const LOGO = 'favicon.svg'
const THU_VIEN = 'https://accounts.google.com/gsi/client'
const oNut = ref<HTMLElement | null>(null)
const loi = ref('')
const dang = ref(true)
const dangVao = ref(false)
const trongApp = laTrongApp()
let thuVienGoogle: Gsi | null = null

async function xinAppDangNhap() {
  dangVao.value = true
  loi.value = ''
  try {
    await veVo('dang_nhap')
  } catch (e) {
    loi.value = e instanceof Error ? e.message : chu('dn.app_khong_tra_loi')
    dangVao.value = false
  }
}

function napThuVien(): Promise<Gsi> {
  const co = (window as unknown as { google?: Gsi }).google
  if (co?.accounts?.id) return Promise.resolve(co)
  return new Promise((ok, hong) => {
    const s = document.createElement('script')
    s.src = THU_VIEN
    s.async = true
    s.onload = () => {
      const g = (window as unknown as { google?: Gsi }).google
      if (g?.accounts?.id) ok(g)
      else hong(new Error('gsi'))
    }
    s.onerror = () => hong(new Error('gsi'))
    document.head.appendChild(s)
  })
}

async function nhanToken(r: { credential?: string }) {
  if (!r.credential) return
  dangVao.value = true
  loi.value = ''
  try {
    await dangNhapGoogle(r.credential)            // ghi phiên → canDangNhap = false → vỏ (AppShell) tự khởi động
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : chu('dn.khong_duoc')
  } finally {
    dangVao.value = false
  }
}

// Nút do Google vẽ trong iframe của họ nên không đọc token --gtdd-* được: sáng/tối chọn theme của chính
// Google Identity Services (#1047) — 'outline' nền trắng chói trên nền tối #212121, 'filled_black' là bản
// tối của Google. Đổi sáng/tối (hệ thống đổi, tab khác đổi lựa chọn) hoặc ngôn ngữ khi đang ở màn đăng
// nhập thì vẽ lại nút; xoá nút cũ trước để không chồng hai iframe.
function veNutGoogle(): void {
  if (!thuVienGoogle || !oNut.value) return
  oNut.value.replaceChildren()
  thuVienGoogle.accounts.id.renderButton(oNut.value, { theme: dangToi.value ? 'filled_black' : 'outline', size: 'large', shape: 'pill', text: 'signin_with', locale: ngonNgu.value, width: RONG_NUT_GOOGLE })
}
watch([dangToi, ngonNgu], veNutGoogle)

onMounted(async () => {
  if (trongApp) {
    dang.value = false
    return
  }
  try {
    const client = await clientGoogle()
    if (!client) {
      loi.value = chu('dn.chua_bat')
      return
    }
    thuVienGoogle = await napThuVien()
    thuVienGoogle.accounts.id.initialize({ client_id: client, callback: r => void nhanToken(r), ux_mode: 'popup', auto_select: false })
    veNutGoogle()
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : chu('dn.khong_tai_nut')
  } finally {
    dang.value = false
  }
})
</script>

<template>
  <section class="gtdd-dnw">
    <div class="gtdd-dnw__the">
      <div class="flex items-center gap-3">
        <img :src="LOGO" alt="" :width="CO_LOGO_DANG_NHAP" :height="CO_LOGO_DANG_NHAP">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Bá Nin</h1>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('dn.mo_ta') }}</p>
        </div>
      </div>
      <template v-if="trongApp">
        <UButton :label="chu('dn.bang_gmail')" :icon="bieuTuong('login')" size="lg" class="self-start" :loading="dangVao"
                 data-thu="dang-nhap-app" @click="xinAppDangNhap" />
        <UAlert v-if="loi" color="error" variant="subtle" :icon="bieuTuong('error')" :description="nhanLoiApp(loi)" />
        <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu('dn.chon_gmail_app') }}</p>
      </template>
      <template v-else>
        <div ref="oNut" class="gtdd-dnw__nut" :class="{ 'opacity-[var(--gtdd-do-mo-50)] pointer-events-none': dangVao }" />
        <p v-if="dang" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('dn.dang_tai_nut') }}</p>
        <p v-if="dangVao" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('dn.dang_dang_nhap') }}</p>
        <UAlert v-if="loi" color="error" variant="subtle" :icon="bieuTuong('error')" :description="nhanLoiApp(loi)" />
        <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu('dn.can_cap_quyen') }}</p>
        <UButton :label="chu('dn.tai_app')" :icon="bieuTuong('tai')" color="neutral" variant="link" href="/" external class="self-start px-0" />
      </template>
    </div>
  </section>
</template>

<style scoped>
.gtdd-dnw { min-height: var(--gtdd-trang-dang-nhap-cao-toi-thieu); display: flex; align-items: center; justify-content: center; padding: var(--gtdd-khoang-24) var(--gtdd-khoang-16); }
.gtdd-dnw__the { width: var(--gtdd-khoang-100-phan-tram); max-width: var(--gtdd-the-dang-nhap-rong-toi-da); display: flex; flex-direction: column; gap: var(--gtdd-khoang-16); }
.gtdd-dnw__nut { min-height: var(--gtdd-nut-dang-nhap-cao-toi-thieu); }
</style>
