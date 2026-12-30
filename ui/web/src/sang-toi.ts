// Chế độ sáng / tối (15/12/2026 — #1047, đợt 3 ui-review): mặc định theo hệ thống, chọn tay thì lưu ở localStorage
// (gtdd_che_do) của trình duyệt này. Cách bật: gắn lớp .dark lên thẻ html — CSS của Nuxt UI đã có sẵn biến tối và
// biến thể dark: theo lớp đó (kiểm trên @nuxt/ui 4.13.1), token --gtdd-*/--ui-* của mình khai bản tối ở khối .dark
// trong assets/main.css. vite.config.ts vẫn colorMode: false (không dùng useColorMode của plugin, không thêm script
// của @nuxtjs/color-mode): lớp .dark do tệp này quản duy nhất (script nhỏ trong index.html chỉ gắn trước khi gói
// giao diện tải xong để khỏi nháy sáng — #1047). Màu trạng thái thửa / chip nghiệp vụ không đổi ý nghĩa; bản đồ
// Leaflet và biểu đồ dùng cùng token tối (#1047). Tab khác đổi lựa chọn thì tab này theo ngay (sự kiện storage).
// In ấn luôn ra bản sáng: beforeprint gỡ lớp .dark (chữ sáng trên giấy trắng là không đọc được, nền tối tốn mực),
// afterprint áp lại đúng lựa chọn đang dùng — lựa chọn lưu không đổi (#1047).
import { computed, ref } from 'vue'
import { MAU_NEN_SANG, MAU_NEN_TOI } from './mau-du-lieu'

export type CheDo = 'he-thong' | 'sang' | 'toi'
export const DS_CHE_DO: CheDo[] = ['he-thong', 'sang', 'toi']
const KHOA_LUU = 'gtdd_che_do'

/** Lựa chọn của người dùng; mặc định theo hệ thống cho tới khi ganCheDo() đọc lựa chọn đã lưu (main.ts gọi trước khi vẽ). */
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
  goc.style.backgroundColor = ''   // bỏ nền script chống nháy trong index.html đặt: từ đây main.css (--gtdd-nen) quyết
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')
  if (meta) meta.content = dangToi.value ? MAU_NEN_TOI : MAU_NEN_SANG   // khớp --gtdd-nen hai chế độ (index.html đặt trước)
}

let daGanNghe = false

/** Đọc lựa chọn đã lưu, nghe hệ thống đổi sáng/tối (chỉ tác động khi đang để theo hệ thống), nghe tab khác đổi lựa
 *  chọn (storage — key null là tab kia xóa sạch localStorage) và áp lớp .dark ngay. */
export function ganCheDo(): CheDo {
  let luu: string | null = null
  try { luu = localStorage.getItem(KHOA_LUU) } catch { /* trình duyệt chặn lưu trữ: dùng mặc định */ }
  cheDo.value = laCheDo(luu) ? luu : 'he-thong'
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    heThongToi.value = mq.matches
    if (!daGanNghe) {
      daGanNghe = true
      mq.addEventListener?.('change', e => { heThongToi.value = e.matches; apDung() })
      window.addEventListener('storage', e => {
        if (e.key !== null && e.key !== KHOA_LUU) return
        cheDo.value = laCheDo(e.newValue) ? e.newValue : 'he-thong'
        apDung()
      })
      window.addEventListener('beforeprint', () => {
        const goc = document.documentElement
        goc.classList.remove('dark')
        goc.style.colorScheme = 'light'
      })
      window.addEventListener('afterprint', apDung)
    }
  }
  apDung()
  return cheDo.value
}

/** Chọn tay sáng / tối / theo hệ thống: áp ngay và lưu cho lần mở sau. */
export function datCheDo(cd: CheDo): void {
  cheDo.value = cd
  apDung()
  try { localStorage.setItem(KHOA_LUU, cd) } catch { /* không lưu được thì chỉ đổi cho phiên này */ }
}

/** Chế độ kế tiếp khi bấm nút chuyển: theo hệ thống → sáng → tối → theo hệ thống. */
export function cheDoKeTiep(cd: CheDo): CheDo {
  return DS_CHE_DO[(DS_CHE_DO.indexOf(cd) + 1) % DS_CHE_DO.length]!
}
