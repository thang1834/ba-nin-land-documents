// Ngôn ngữ vi/en của trang gói trong app (#1046 đợt 149) — cùng quy ước bản web (ui/web/src/ngon-ngu.ts):
// tiếng Việt là bản gốc/mặc định, khóa vo.*, lựa chọn lưu localStorage của chính origin vỏ (gtdd_ngon_ngu —
// cùng tên khóa với bản web nhưng khác origin tauri.localhost nên không đọc được lựa chọn tay trên bản web,
// như gtdd_che_do ở sang-toi.ts). Câu lỗi phần Rust trả về vẫn tiếng Việt (chưa có mã lỗi để dịch).
import { ref } from 'vue'

export type NgonNgu = 'vi' | 'en'
const KHOA_LUU = 'gtdd_ngon_ngu'

const CHU_VI = {
  'vo.dang_nhap_mo_ta': 'Đăng nhập bằng Gmail đã được quản trị cho phép.',
  'vo.dang_nhap_tiep': 'Làm tiếp ở trình duyệt vừa mở: chọn Gmail của bạn. Xong thì quay lại đây.',
  'vo.dang_nhap_gmail': 'Đăng nhập bằng Gmail',
  'vo.huy': 'Hủy',
  'vo.may_chu': 'Máy chủ: {may_chu}',
  'vo.ve_may_chu_mac_dinh': 'Về máy chủ mặc định',
  'vo.dang_cap_nhat': 'Đang cập nhật…',
  'vo.thu_lai': 'Thử lại',
  'vo.vao_ban_web': 'Vào bản web',
  'vo.loi_khong_luong_truoc': 'Có lỗi không lường trước — thử lại.',
  'vo.dang_xuat': 'Đăng xuất',
  'vo.app_ban': 'App bản {ban}',
  'vo.hoi_ban_moi': 'Đang hỏi bản mới…',
  'vo.tai_ban_moi': 'Đang tải bản app mới — app sẽ tự đóng rồi mở lại.',
  'vo.doi_ngon_ngu': 'Đổi ngôn ngữ sang {ngon_ngu}',
  'vo.che_do': 'Chế độ giao diện: {che_do} (bấm để đổi)',
  'vo.che_do_he_thong': 'theo hệ thống',
  'vo.che_do_sang': 'sáng',
  'vo.che_do_toi': 'tối',
} as const

export type KhoaChu = keyof typeof CHU_VI

const CHU_EN: Record<KhoaChu, string> = {
  'vo.dang_nhap_mo_ta': 'Sign in with a Gmail account granted access by an administrator.',
  'vo.dang_nhap_tiep': 'Continue in the browser that just opened: choose your Gmail account. Then come back here.',
  'vo.dang_nhap_gmail': 'Sign in with Gmail',
  'vo.huy': 'Cancel',
  'vo.may_chu': 'Server: {may_chu}',
  'vo.ve_may_chu_mac_dinh': 'Back to the default server',
  'vo.dang_cap_nhat': 'Updating…',
  'vo.thu_lai': 'Try again',
  'vo.vao_ban_web': 'Open the web app',
  'vo.loi_khong_luong_truoc': 'An unexpected error occurred — please try again.',
  'vo.dang_xuat': 'Sign out',
  'vo.app_ban': 'App version {ban}',
  'vo.hoi_ban_moi': 'Checking for a new version…',
  'vo.tai_ban_moi': 'Downloading the new app version — the app will close and reopen itself.',
  'vo.doi_ngon_ngu': 'Switch language to {ngon_ngu}',
  'vo.che_do': 'Appearance: {che_do} (click to change)',
  'vo.che_do_he_thong': 'system',
  'vo.che_do_sang': 'light',
  'vo.che_do_toi': 'dark',
}

function docLuu(): NgonNgu {
  try {
    return localStorage.getItem(KHOA_LUU) === 'en' ? 'en' : 'vi'
  } catch { return 'vi' }   // WebView chặn lưu trữ: mặc định tiếng Việt như bản web
}

export const ngonNgu = ref<NgonNgu>(docLuu())

export function chu(khoa: KhoaChu, thamSo: Record<string, string> = {}): string {
  let s: string = (ngonNgu.value === 'en' ? CHU_EN : CHU_VI)[khoa]
  for (const [ten, giaTri] of Object.entries(thamSo)) s = s.replaceAll(`{${ten}}`, giaTri)
  return s
}

export function doiNgonNgu(): NgonNgu {
  ngonNgu.value = ngonNgu.value === 'vi' ? 'en' : 'vi'
  try { localStorage.setItem(KHOA_LUU, ngonNgu.value) } catch { /* không lưu được thì giữ trong phiên này */ }
  return ngonNgu.value
}
