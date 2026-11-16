<script setup lang="ts">
// Bản web (api/web.ts, docs/ban-web.md): màn đăng nhập khi thẻ chưa có phiên. Nút "Đăng nhập bằng Google" do thư viện Google Identity
// Services vẽ (https://accounts.google.com/gsi/client — CSP của /lam-viec/ chỉ cho script này ngoài trang), client OAuth Web lấy từ
// /api/v1/web/cau-hinh. Chọn Gmail xong → ID token → POST /api/v1/dang-nhap/google → phiên của thẻ → emit `xong` (vỏ khởi động).
// Gmail chưa được cấp quyền → câu của máy chủ (403). Máy chủ chưa bật đăng nhập web (chưa cấu hình client) → báo, không hiện nút.
import { onMounted, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { CHUA_BAT_DANG_NHAP, clientGoogle, dangNhapGoogle } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'

interface Gsi {
  accounts: { id: {
    initialize(c: { client_id: string; callback: (r: { credential?: string }) => void; ux_mode?: string; auto_select?: boolean }): void
    renderButton(el: HTMLElement, o: Record<string, unknown>): void
  } }
}

// logo tương đối theo <base href> (public/favicon.svg): đúng cả ở '/' lẫn '/lam-viec/'; viết qua biến để trình dịch không coi là import
const LOGO = 'favicon.svg'
const emit = defineEmits<{ xong: [] }>()
const THU_VIEN = 'https://accounts.google.com/gsi/client'
const oNut = ref<HTMLElement | null>(null)
const loi = ref('')
const dang = ref(true)
const dangVao = ref(false)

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
    await dangNhapGoogle(r.credential)
    emit('xong')
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Đăng nhập không được — tải lại trang rồi thử lại.'
  } finally {
    dangVao.value = false
  }
}

onMounted(async () => {
  try {
    const client = await clientGoogle()
    if (!client) {
      loi.value = CHUA_BAT_DANG_NHAP
      return
    }
    const g = await napThuVien()
    g.accounts.id.initialize({ client_id: client, callback: r => void nhanToken(r), ux_mode: 'popup', auto_select: false })
    if (oNut.value) g.accounts.id.renderButton(oNut.value, { theme: 'outline', size: 'large', shape: 'pill', text: 'signin_with', locale: 'vi', width: 280 })
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : 'Không tải được nút đăng nhập của Google — kiểm mạng rồi tải lại trang.'
  } finally {
    dang.value = false
  }
})
</script>

<template>
  <section class="gtdd-dnw">
    <div class="gtdd-dnw__the">
      <div class="flex items-center gap-3">
        <img :src="LOGO" alt="" width="40" height="40">
        <div>
          <h1 class="text-xl font-semibold tracking-tight">Bá Nin</h1>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">Đăng nhập bằng Gmail để làm việc trên máy chủ trung tâm.</p>
        </div>
      </div>
      <div ref="oNut" class="gtdd-dnw__nut" :class="{ 'opacity-50 pointer-events-none': dangVao }" />
      <p v-if="dang" class="text-sm text-[var(--gtdd-chu-phu)]">Đang tải nút đăng nhập…</p>
      <p v-if="dangVao" class="text-sm text-[var(--gtdd-chu-phu)]">Đang đăng nhập…</p>
      <UAlert v-if="loi" color="error" variant="subtle" :icon="bieuTuong('error')" :description="loi" />
      <p class="text-xs text-[var(--gtdd-chu-phu)]">
        Gmail phải được quản trị viên cấp quyền trước. Phiên đăng nhập hết khi đóng thẻ trình duyệt hoặc sau 12 giờ.
      </p>
      <UButton label="Tải app Bá Nin" :icon="bieuTuong('tai')" color="neutral" variant="link" href="/" external class="self-start px-0" />
    </div>
  </section>
</template>

<style scoped>
.gtdd-dnw { min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 24px 16px; }
.gtdd-dnw__the { width: 100%; max-width: 400px; display: flex; flex-direction: column; gap: 16px; }
.gtdd-dnw__nut { min-height: 44px; }
</style>
