// Chế độ sáng / tối của trang gói trong app (28/12/2026 — #1047): trước đây vỏ desktop chỉ sáng, nên máy để
// Windows tối vẫn thấy màn đăng nhập / lỗi / cập nhật trắng rồi chuyển sang bản web tối. Nay theo cùng quy ước
// với bản web (ui/web/src/sang-toi.ts): mặc định theo hệ thống (prefers-color-scheme của WebView2), lựa chọn đã
// lưu ở localStorage của chính origin vỏ (gtdd_che_do — cùng tên khóa với bản web nhưng khác origin
// tauri.localhost nên không đọc được lựa chọn tay trên bản web) thì thắng hệ thống. Cách bật: gắn lớp .dark lên
// thẻ html trước khi vẽ (main.ts gọi ganCheDo()); token tối khai ở khối .dark trong main.css, cùng giá trị bản
// web. Nút chuyển ở đầu trang của vỏ (App.vue, cạnh nút ngôn ngữ — 30/12/2026 #1047) cho chọn tay
// theo hệ thống / sáng / tối ngay trên màn đăng nhập / lỗi / cập nhật, vì lựa chọn tay trên bản web nằm ở
// origin khác nên vỏ không đọc được; chọn tay lưu ở chính origin vỏ và thắng hệ thống.
import { computed, ref } from 'vue'

export type CheDo = 'he-thong' | 'sang' | 'toi'
export const DS_CHE_DO: CheDo[] = ['he-thong', 'sang', 'toi']
const KHOA_LUU = 'gtdd_che_do'

/** Lựa chọn đang dùng; mặc định theo hệ thống cho tới khi ganCheDo() đọc lựa chọn đã lưu. */
export const cheDo = ref<CheDo>('he-thong')
/** Hệ thống đang tối hay không (prefers-color-scheme), cập nhật khi hệ điều hành đổi. */
const heThongToi = ref(false)
/** Giao diện đang tối thật hay không sau khi xét lựa chọn + hệ thống. */
export const dangToi = computed(() => cheDo.value === 'toi' || (cheDo.value === 'he-thong' && heThongToi.value))

function laCheDo(v: unknown): v is CheDo {
  return v === 'he-thong' || v === 'sang' || v === 'toi'
}

function apDung(): void {
  const goc = document.documentElement
  goc.classList.toggle('dark', dangToi.value)
  goc.style.colorScheme = dangToi.value ? 'dark' : 'light'
}

let mqDaNghe: MediaQueryList | null = null
function khiHeThongDoi(e: MediaQueryListEvent): void {
  heThongToi.value = e.matches
  apDung()
}

/** Đọc lựa chọn đã lưu, nghe hệ thống đổi sáng/tối (chỉ tác động khi đang để theo hệ thống) và áp lớp .dark ngay. */
export function ganCheDo(): CheDo {
  let luu: string | null = null
  try { luu = localStorage.getItem(KHOA_LUU) } catch { /* WebView chặn lưu trữ: dùng mặc định */ }
  cheDo.value = laCheDo(luu) ? luu : 'he-thong'
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    heThongToi.value = mq.matches
    if (mqDaNghe !== mq) {
      mqDaNghe?.removeEventListener?.('change', khiHeThongDoi)
      mqDaNghe = mq
      mq.addEventListener?.('change', khiHeThongDoi)
    }
  }
  apDung()
  return cheDo.value
}

/** Chọn tay sáng / tối / theo hệ thống: áp ngay và lưu cho lần mở sau (cùng quy ước bản web). */
export function datCheDo(cd: CheDo): void {
  cheDo.value = cd
  apDung()
  try { localStorage.setItem(KHOA_LUU, cd) } catch { /* không lưu được thì chỉ đổi cho phiên này */ }
}

/** Chế độ kế tiếp khi bấm nút chuyển: theo hệ thống → sáng → tối → theo hệ thống. */
export function cheDoKeTiep(cd: CheDo): CheDo {
  return DS_CHE_DO[(DS_CHE_DO.indexOf(cd) + 1) % DS_CHE_DO.length]!
}
