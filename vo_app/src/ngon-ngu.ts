// Ngôn ngữ vi/en của trang gói trong app (#1046 đợt 149) — cùng quy ước bản web (ui/web/src/ngon-ngu.ts):
// tiếng Việt là bản gốc/mặc định, khóa vo.*, lựa chọn lưu localStorage của chính origin vỏ (gtdd_ngon_ngu —
// cùng tên khóa với bản web nhưng khác origin tauri.localhost nên không đọc được lựa chọn tay trên bản web,
// như gtdd_che_do ở sang-toi.ts). Câu lỗi phần Rust trả về là một câu tiếng Việt cố định (không mã lỗi):
// localizeShellError khớp nguyên văn sang khóa vo.loi_* lúc hiện (#1046 rà cuối 30/12/2026, cùng cách nhanLoiApp bản web);
// câu lạ/mới (app bản sau, câu máy chủ ngoài danh sách) hiện nguyên văn. Giữ câu gốc trong trạng thái dung-vo
// (so CONNECTION_ERROR quyết định mở bản đồ ngoại tuyến) — chỉ dịch lúc vẽ, đổi ngôn ngữ là vẽ lại đúng.
import { ref } from 'vue'

export type Language = 'vi' | 'en'
const STORAGE_KEY = 'gtdd_ngon_ngu'

const TEXT_VI = {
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
  'vo.loi_hoi_ban_moi': 'Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.',
  'vo.loi_tai_ban_moi': 'Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.',
  'vo.loi_khong_con_ban_moi': 'Không còn bản mới nào để cài.',
  'vo.loi_chua_nhap_may_chu': 'Chưa nhập địa chỉ máy chủ trung tâm — nhập ở thẻ Cài đặt rồi bấm Lưu.',
  'vo.loi_mat_ket_noi': 'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.',
  'vo.loi_chua_cau_hinh_google': 'Bản app này chưa cấu hình đăng nhập Google — báo quản trị dựng lại app.',
  'vo.loi_cong_cho': 'Không mở được cổng chờ đăng nhập trên máy.',
  'vo.loi_da_huy_dang_nhap': 'Đã hủy đăng nhập.',
  'vo.loi_het_thoi_gian_dang_nhap': 'Hết thời gian chờ đăng nhập — bấm Đăng nhập để làm lại.',
  'vo.loi_chua_cho_phep': 'Bạn chưa cho phép đăng nhập ở trang Google — bấm Đăng nhập để thử lại.',
  'vo.loi_google_tu_choi': 'Google từ chối lượt đăng nhập này — bấm Đăng nhập để làm lại.',
  'vo.loi_mat_ket_noi_google': 'Không kết nối được Google — kiểm tra mạng rồi thử lại.',
  'vo.loi_google_khong_tra': 'Google không trả thông tin đăng nhập — thử lại.',
  'vo.loi_may_chu_tra_khong_doc': 'Máy chủ trung tâm trả lời không đọc được — thử lại sau.',
  'vo.loi_dang_cho_dang_nhap': 'Đang chờ đăng nhập ở trình duyệt — làm xong ở đó, hoặc bấm Hủy rồi đăng nhập lại.',
  'vo.loi_khong_mo_trinh_duyet': 'Không mở được trình duyệt để đăng nhập.',
  'vo.loi_thieu_phien': 'Máy chủ trung tâm trả lời thiếu phiên đăng nhập — thử lại sau.',
  'vo.loi_may_chu_bao_loi': 'Máy chủ trung tâm báo lỗi (mã {ma}) — thử lại sau.',
  'vo.loi_dia_chi_dang': 'Địa chỉ máy chủ phải có dạng https://tên-miền (ví dụ https://banin.example.vn).',
  'vo.loi_dia_chi_https': 'Địa chỉ máy chủ phải bắt đầu bằng https:// (http chỉ dùng được với 127.0.0.1 khi thử trên máy).',
  'vo.loi_chua_dat_may_chu': 'Chưa đặt địa chỉ máy chủ trung tâm.',
  'vo.loi_dia_chi_khong_dung': 'Địa chỉ máy chủ không dùng được — kiểm lại ở trang Quản trị.',
  'vo.loi_khong_thay_cua_so': 'Không thấy cửa sổ Bá Nin — mở lại app.',
  'vo.loi_khong_mo_web': 'Không mở được bản web — thử lại.',
  'vo.loi_viec_vo': 'Việc này không làm ở cửa sổ Bá Nin được.',
  'vo.loi_khong_thay_trang_app': 'Không thấy trang của app — tắt hẳn app rồi mở lại.',
  'vo.loi_khong_chuyen_ve_app': 'Không chuyển được về trang của app — thử lại.',
  'vo.loi_kho_mat_khau': 'Không đọc / ghi được kho mật khẩu của Windows — thử đăng nhập lại.',
  'vo.loi_may_chu_chua_cau_hinh': 'Máy chủ chưa cấu hình client đăng nhập Google — báo quản trị.',
  'vo.loi_token_sai': 'Đăng nhập Google không hợp lệ hoặc đã hết hạn — đăng nhập lại.',
  'vo.loi_email_chua_xac_minh': 'Tài khoản Google chưa xác minh email — không dùng được.',
  'vo.loi_can_cap_nhat': 'App đã cũ — cập nhật bản mới rồi mở lại.',
  'vo.loi_chua_duoc_cap': 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.',
  'vo.loi_bi_khoa': 'Tài khoản đã bị khóa — liên hệ quản trị.',
  'vo.che_do': 'Chế độ giao diện: {che_do} (bấm để đổi)',
  'vo.che_do_he_thong': 'theo hệ thống',
  'vo.che_do_sang': 'sáng',
  'vo.che_do_toi': 'tối',
} as const

export type TextKey = keyof typeof TEXT_VI

const TEXT_EN: Record<TextKey, string> = {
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
  'vo.loi_hoi_ban_moi': 'Could not ask the server about updates — check your network and try again.',
  'vo.loi_tai_ban_moi': 'Could not download or install the new version — try again; if it still fails, tell an administrator.',
  'vo.loi_khong_con_ban_moi': 'There is no new version left to install.',
  'vo.loi_chua_nhap_may_chu': 'No central server address entered yet — enter it in the Settings tab and press Save.',
  'vo.loi_mat_ket_noi': 'Could not connect to the central server — check your network and the address in the Settings tab.',
  'vo.loi_chua_cau_hinh_google': 'This app build is not configured for Google sign-in — ask an administrator to rebuild the app.',
  'vo.loi_cong_cho': 'Could not open the sign-in waiting port on this computer.',
  'vo.loi_da_huy_dang_nhap': 'Sign-in cancelled.',
  'vo.loi_het_thoi_gian_dang_nhap': 'Sign-in timed out — press Sign in to start again.',
  'vo.loi_chua_cho_phep': 'You did not allow sign-in on the Google page — press Sign in to try again.',
  'vo.loi_google_tu_choi': 'Google rejected this sign-in attempt — press Sign in to start again.',
  'vo.loi_mat_ket_noi_google': 'Could not connect to Google — check your network and try again.',
  'vo.loi_google_khong_tra': 'Google did not return sign-in information — try again.',
  'vo.loi_may_chu_tra_khong_doc': 'The central server replied with something unreadable — try again later.',
  'vo.loi_dang_cho_dang_nhap': 'Waiting for sign-in in the browser — finish there, or press Cancel and sign in again.',
  'vo.loi_khong_mo_trinh_duyet': 'Could not open the browser to sign in.',
  'vo.loi_thieu_phien': 'The central server reply is missing the sign-in session — try again later.',
  'vo.loi_may_chu_bao_loi': 'The central server reported an error (code {ma}) — try again later.',
  'vo.loi_dia_chi_dang': 'The server address must look like https://domain (for example https://banin.example.vn).',
  'vo.loi_dia_chi_https': 'The server address must start with https:// (http only works with 127.0.0.1 for local testing).',
  'vo.loi_chua_dat_may_chu': 'No central server address set yet.',
  'vo.loi_dia_chi_khong_dung': 'The server address cannot be used — check it on the Admin page.',
  'vo.loi_khong_thay_cua_so': 'Bá Nin window not found — reopen the app.',
  'vo.loi_khong_mo_web': 'Could not open the web app — try again.',
  'vo.loi_viec_vo': 'This cannot be done in the Bá Nin window.',
  'vo.loi_khong_thay_trang_app': 'App page not found — fully quit the app and reopen it.',
  'vo.loi_khong_chuyen_ve_app': 'Could not switch back to the app page — try again.',
  'vo.loi_kho_mat_khau': 'Could not read or write the Windows credential store — try signing in again.',
  'vo.loi_may_chu_chua_cau_hinh': 'The server is not configured with a Google sign-in client — tell an administrator.',
  'vo.loi_token_sai': 'Google sign-in is invalid or has expired — sign in again.',
  'vo.loi_email_chua_xac_minh': 'The Google account email is not verified — it cannot be used.',
  'vo.loi_can_cap_nhat': 'The app is too old — update to the new version and reopen it.',
  'vo.loi_chua_duoc_cap': 'This Gmail account has not been granted access to the system — ask an administrator to add it.',
  'vo.loi_bi_khoa': 'The account has been locked — contact an administrator.',
  'vo.che_do': 'Appearance: {che_do} (click to change)',
  'vo.che_do_he_thong': 'system',
  'vo.che_do_sang': 'light',
  'vo.che_do_toi': 'dark',
}

function readStoredLanguage(): Language {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'en' ? 'en' : 'vi'
  } catch { return 'vi' }   // WebView chặn lưu trữ: mặc định tiếng Việt như bản web
}

export const language = ref<Language>(readStoredLanguage())

export function text(key: TextKey, params: Record<string, string> = {}): string {
  let s: string = (language.value === 'en' ? TEXT_EN : TEXT_VI)[key]
  for (const [name, value] of Object.entries(params)) s = s.replaceAll(`{${name}}`, value)
  return s
}

/** Câu lỗi cố định phần Rust/máy chủ (nguyên văn tiếng Việt) → khóa vo.loi_* (#1046 rà cuối). */
const ERROR_TEXT_KEYS: Record<string, TextKey> = {
  'Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.': 'vo.loi_hoi_ban_moi',
  'Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.': 'vo.loi_tai_ban_moi',
  'Không còn bản mới nào để cài.': 'vo.loi_khong_con_ban_moi',
  'Chưa nhập địa chỉ máy chủ trung tâm — nhập ở thẻ Cài đặt rồi bấm Lưu.': 'vo.loi_chua_nhap_may_chu',
  'Không kết nối được máy chủ trung tâm — kiểm tra mạng và địa chỉ ở thẻ Cài đặt.': 'vo.loi_mat_ket_noi',
  'Bản app này chưa cấu hình đăng nhập Google — báo quản trị dựng lại app.': 'vo.loi_chua_cau_hinh_google',
  'Không mở được cổng chờ đăng nhập trên máy.': 'vo.loi_cong_cho',
  'Đã hủy đăng nhập.': 'vo.loi_da_huy_dang_nhap',
  'Hết thời gian chờ đăng nhập — bấm Đăng nhập để làm lại.': 'vo.loi_het_thoi_gian_dang_nhap',
  'Bạn chưa cho phép đăng nhập ở trang Google — bấm Đăng nhập để thử lại.': 'vo.loi_chua_cho_phep',
  'Google từ chối lượt đăng nhập này — bấm Đăng nhập để làm lại.': 'vo.loi_google_tu_choi',
  'Không kết nối được Google — kiểm tra mạng rồi thử lại.': 'vo.loi_mat_ket_noi_google',
  'Google không trả thông tin đăng nhập — thử lại.': 'vo.loi_google_khong_tra',
  'Máy chủ trung tâm trả lời không đọc được — thử lại sau.': 'vo.loi_may_chu_tra_khong_doc',
  'Đang chờ đăng nhập ở trình duyệt — làm xong ở đó, hoặc bấm Hủy rồi đăng nhập lại.': 'vo.loi_dang_cho_dang_nhap',
  'Không mở được trình duyệt để đăng nhập.': 'vo.loi_khong_mo_trinh_duyet',
  'Máy chủ trung tâm trả lời thiếu phiên đăng nhập — thử lại sau.': 'vo.loi_thieu_phien',
  'Địa chỉ máy chủ phải có dạng https://tên-miền (ví dụ https://banin.example.vn).': 'vo.loi_dia_chi_dang',
  'Địa chỉ máy chủ phải bắt đầu bằng https:// (http chỉ dùng được với 127.0.0.1 khi thử trên máy).': 'vo.loi_dia_chi_https',
  'Chưa đặt địa chỉ máy chủ trung tâm.': 'vo.loi_chua_dat_may_chu',
  'Địa chỉ máy chủ không dùng được — kiểm lại ở trang Quản trị.': 'vo.loi_dia_chi_khong_dung',
  'Không thấy cửa sổ Bá Nin — mở lại app.': 'vo.loi_khong_thay_cua_so',
  'Không mở được bản web — thử lại.': 'vo.loi_khong_mo_web',
  'Việc này không làm ở cửa sổ Bá Nin được.': 'vo.loi_viec_vo',
  'Không thấy trang của app — tắt hẳn app rồi mở lại.': 'vo.loi_khong_thay_trang_app',
  'Không chuyển được về trang của app — thử lại.': 'vo.loi_khong_chuyen_ve_app',
  'Không đọc / ghi được kho mật khẩu của Windows — thử đăng nhập lại.': 'vo.loi_kho_mat_khau',
  'Máy chủ chưa cấu hình client đăng nhập Google — báo quản trị.': 'vo.loi_may_chu_chua_cau_hinh',
  'Đăng nhập Google không hợp lệ hoặc đã hết hạn — đăng nhập lại.': 'vo.loi_token_sai',
  'Tài khoản Google chưa xác minh email — không dùng được.': 'vo.loi_email_chua_xac_minh',
  'App đã cũ — cập nhật bản mới rồi mở lại.': 'vo.loi_can_cap_nhat',
  'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.': 'vo.loi_chua_duoc_cap',
  'Tài khoản đã bị khóa — liên hệ quản trị.': 'vo.loi_bi_khoa',
}

/** Hiện câu lỗi của vỏ theo ngôn ngữ đang chọn; câu lạ giữ nguyên văn. */
export function localizeShellError(message: string | null | undefined): string {
  if (!message) return ''
  const match = message.match(/^Máy chủ trung tâm báo lỗi \(mã (\d+)\) — thử lại sau\.$/)
  if (match) return text('vo.loi_may_chu_bao_loi', { ma: match[1]! })
  const key = ERROR_TEXT_KEYS[message]
  return key ? text(key) : message
}

export function toggleLanguage(): Language {
  language.value = language.value === 'vi' ? 'en' : 'vi'
  try { localStorage.setItem(STORAGE_KEY, language.value) } catch { /* không lưu được thì giữ trong phiên này */ }
  return language.value
}
