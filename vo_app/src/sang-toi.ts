// Chế độ sáng / tối của trang gói trong app (28/12/2026 — #1047): trước đây vỏ desktop chỉ sáng, nên máy để
// Windows tối vẫn thấy màn đăng nhập / lỗi / cập nhật trắng rồi chuyển sang bản web tối. Nay theo cùng quy ước
// với bản web (ui/web/src/sang-toi.ts): mặc định theo hệ thống (prefers-color-scheme của WebView2), lựa chọn đã
// lưu ở localStorage của chính origin vỏ (gtdd_che_do — cùng tên khóa với bản web nhưng khác origin
// tauri.localhost nên không đọc được lựa chọn tay trên bản web) thì thắng hệ thống. Cách bật: gắn lớp .dark lên
// thẻ html trước khi vẽ (main.ts gọi initAppearance()); token tối khai ở khối .dark trong main.css, cùng giá trị bản
// web. Nút chuyển ở đầu trang của vỏ (App.vue, cạnh nút ngôn ngữ — 30/12/2026 #1047) cho chọn tay
// theo hệ thống / sáng / tối ngay trên màn đăng nhập / lỗi / cập nhật, vì lựa chọn tay trên bản web nằm ở
// origin khác nên vỏ không đọc được; chọn tay lưu ở chính origin vỏ và thắng hệ thống.
import { computed, ref } from 'vue'

export type AppearanceMode = 'he-thong' | 'sang' | 'toi'
export const APPEARANCE_MODES: AppearanceMode[] = ['he-thong', 'sang', 'toi']
const STORAGE_KEY = 'gtdd_che_do'

/** Lựa chọn đang dùng; mặc định theo hệ thống cho tới khi initAppearance() đọc lựa chọn đã lưu. */
export const appearanceMode = ref<AppearanceMode>('he-thong')
/** Hệ thống đang tối hay không (prefers-color-scheme), cập nhật khi hệ điều hành đổi. */
const systemDark = ref(false)
/** Giao diện đang tối thật hay không sau khi xét lựa chọn + hệ thống. */
export const isDark = computed(() => appearanceMode.value === 'toi' || (appearanceMode.value === 'he-thong' && systemDark.value))

function isAppearanceMode(v: unknown): v is AppearanceMode {
  return v === 'he-thong' || v === 'sang' || v === 'toi'
}

function applyAppearance(): void {
  const root = document.documentElement
  root.classList.toggle('dark', isDark.value)
  root.style.colorScheme = isDark.value ? 'dark' : 'light'
}

let listenedQuery: MediaQueryList | null = null
function onSystemChange(e: MediaQueryListEvent): void {
  systemDark.value = e.matches
  applyAppearance()
}

/** Đọc lựa chọn đã lưu, nghe hệ thống đổi sáng/tối (chỉ tác động khi đang để theo hệ thống) và áp lớp .dark ngay. */
export function initAppearance(): AppearanceMode {
  let stored: string | null = null
  try { stored = localStorage.getItem(STORAGE_KEY) } catch { /* WebView chặn lưu trữ: dùng mặc định */ }
  appearanceMode.value = isAppearanceMode(stored) ? stored : 'he-thong'
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    systemDark.value = mq.matches
    if (listenedQuery !== mq) {
      listenedQuery?.removeEventListener?.('change', onSystemChange)
      listenedQuery = mq
      mq.addEventListener?.('change', onSystemChange)
    }
  }
  applyAppearance()
  return appearanceMode.value
}

/** Chọn tay sáng / tối / theo hệ thống: áp ngay và lưu cho lần mở sau (cùng quy ước bản web). */
export function setAppearanceMode(mode: AppearanceMode): void {
  appearanceMode.value = mode
  applyAppearance()
  try { localStorage.setItem(STORAGE_KEY, mode) } catch { /* không lưu được thì chỉ đổi cho phiên này */ }
}

/** Chế độ kế tiếp khi bấm nút chuyển: theo hệ thống → sáng → tối → theo hệ thống. */
export function nextAppearanceMode(mode: AppearanceMode): AppearanceMode {
  return APPEARANCE_MODES[(APPEARANCE_MODES.indexOf(mode) + 1) % APPEARANCE_MODES.length]!
}
