// Trạng thái và thao tác của trang gói trong app — tách khỏi App.vue để test không cần dựng Nuxt UI.
//
// App 0.7.0 là cửa sổ của BẢN WEB (16/11/2026, người dùng chọn "Chỉ mở bản web" — không còn máy chủ giao diện 8501, Thư mục Bá Nin, gói
// BaNin trên máy): mở app còn phiên, hay vừa đăng nhập xong, là cửa sổ chuyển thẳng sang bản web của máy chủ trung tâm
// (`<máy chủ>/lam-viec/` — src-tauri/src/vao.rs). Trang này chỉ hiện khi phải đăng nhập, có lỗi, đang cập nhật app, hoặc bản web xin làm
// việc (`handleRequest`: đăng nhập lại, đăng xuất, cập nhật, đổi máy chủ). Tài khoản, bản app, quản trị nằm ở bản web.
import { reactive } from 'vue'
import * as tauri from './tauri'
import { text } from './ngon-ngu'

/** Máy chủ trung tâm gắn sẵn trong app (người dùng chốt 15/11/2026: "Địa chỉ máy chủ trung tâm luôn là https://129-221-140-229.sslip.io";
 *  16/11/2026 có tên miền riêng banin.id.vn → app.banin.id.vn, cùng máy chủ). Máy chưa có cài đặt (hoặc xóa trống ô địa chỉ) dùng địa chỉ
 *  này. Bản web của nó ở `/lam-viec/` (máy chủ chuyển sang banin.id.vn). */
export const DEFAULT_SERVER = 'https://app.banin.id.vn'
/** Địa chỉ mặc định cũ của cùng máy chủ: máy đang lưu địa chỉ này tự chuyển sang DEFAULT_SERVER lúc mở app — không phải đăng nhập lại,
 *  phần Rust chép phiên đã lưu sang địa chỉ mới (src-tauri/src/phien.rs ALIASES). Máy đã tự đặt địa chỉ khác thì giữ nguyên. */
export const OLD_SERVERS = ['https://129-221-140-229.sslip.io']

/** Màn đang hiện ở trang của app. da_vao: đã chuyển sang bản web. */
export type Screen = 'dang_mo' | 'dang_nhap' | 'loi' | 'cap_nhat' | 'da_vao'

export function createShell() {
  const state = reactive({
    screen: 'dang_mo' as Screen,
    server: '',
    deviceId: null as number | null,
    /** Câu lỗi của màn loi. */
    error: '',
    /** null: chưa đăng nhập (hoặc chưa hỏi được máy chủ). */
    currentUser: null as tauri.CurrentUser | null,
    signingIn: false,
    accountError: '',
    currentVersion: '',
    /** Bản app mới hơn đang có trên máy chủ trung tâm; null = không có. */
    newVersion: null as string | null,
    updating: false,
    updateError: '',
    /** Câu tiến độ lúc đang cập nhật. */
    progress: '',
  })

  const errorMessage = (e: unknown) => (typeof e === 'string' ? e : text('vo.loi_khong_luong_truoc'))
  const settingsSnapshot = () => ({ server: state.server, deviceId: state.deviceId })

  /** Mở trang: đọc cài đặt; bản web xin việc (`yeuCau` — cửa sổ vừa chuyển về đây) thì làm việc đó; không thì còn phiên → vào thẳng bản
   *  web, hết phiên → màn đăng nhập. Máy lên từ 0.6.x giữ phiên và mã thiết bị (cùng máy chủ), Thư mục Bá Nin cũ để yên. */
  async function load(request: tauri.ShellRequest | null = null) {
    const c = await tauri.readSettings()
    const useDefault = !c.server || OLD_SERVERS.includes(c.server)          // chưa có / địa chỉ mặc định cũ → địa chỉ mặc định hiện hành
    state.server = useDefault ? DEFAULT_SERVER : c.server
    state.deviceId = c.deviceId                                       // cùng máy chủ nên mã thiết bị vẫn dùng được
    // ghi lại để phần Rust (vao_giao_dien, phien_trung_tam, thong_tin_app, kiem_ban_moi đọc cai_dat.json) cũng thấy địa chỉ mặc định
    if (useDefault) await tauri.writeSettings(settingsSnapshot())
    state.currentVersion = await tauri.appVersion().catch(() => '')
    if (request) return handleRequest(request)
    await loadCurrentUser()
    if (state.currentUser) await enterWeb()
    // mất mạng (còn phiên trên máy — lệnh toi chỉ báo câu này khi có phiên) mà bản web đã tải sẵn bản đồ: mở thẳng trang Bản đồ đã lưu
    // (app 0.8.0 — src-tauri/src/ngoai_tuyen.rs). Chưa tải sẵn lần nào thì giữ màn đăng nhập kèm câu lỗi như cũ.
    else if (state.accountError === tauri.CONNECTION_ERROR && c.offlineMapAt) await openWeb('ban_do')
    else state.screen = 'dang_nhap'
  }

  /** Hỏi máy chủ trung tâm "tôi là ai" bằng phiên đã lưu; phiên hết / thiết bị bị thu hồi thì về chưa đăng nhập. */
  async function loadCurrentUser() {
    state.accountError = ''
    try {
      state.currentUser = await tauri.currentUser(state.server)
    } catch (e) {
      state.currentUser = null
      state.accountError = errorMessage(e)
    }
  }

  /** Cửa sổ chuyển sang bản web của máy chủ trung tâm (`trang` 'ban_do': thẳng trang Bản đồ). */
  async function openWeb(page?: 'ban_do') {
    state.error = ''
    try {
      await (page ? tauri.openWebApp(page) : tauri.openWebApp())
      state.screen = 'da_vao'
    } catch (e) {
      state.error = errorMessage(e)
      state.screen = 'loi'
    }
  }
  /** Gốc bản web (App.vue gắn thẳng vào nút — tham số sự kiện chuột bỏ qua). */
  const enterWeb = () => openWeb()

  async function signIn() {
    state.accountError = ''
    state.signingIn = true
    try {
      const result = await tauri.signIn(state.server, state.deviceId)
      state.deviceId = result.thiet_bi_id
      await tauri.writeSettings(settingsSnapshot())
      await loadCurrentUser()
    } catch (e) {
      state.accountError = errorMessage(e)
    } finally {
      state.signingIn = false
    }
    if (state.currentUser) await enterWeb()
  }

  const cancelSignIn = () => tauri.cancelSignIn()

  async function signOut() {
    state.accountError = ''
    try {
      await tauri.signOut(state.server)
    } catch (e) {
      state.accountError = errorMessage(e)
    }
    await tauri.clearOfflineMap().catch(() => {})    // bản đồ đã lưu là của phiên này (bản web đã xóa dữ liệu trước khi xin)
    state.currentUser = null
    state.screen = 'dang_nhap'
  }

  /** Cập nhật app (bản web xin — trang Cài đặt): cài xong app tự đóng rồi mở lại (lệnh không trả về); không có bản mới thì vào lại bản
   *  web. App 0.7.0 không còn gói mã của Thư mục Bá Nin để cập nhật. */
  async function updateApp() {
    state.screen = 'cap_nhat'
    state.updateError = ''
    state.updating = true
    state.progress = text('vo.hoi_ban_moi')
    try {
      state.newVersion = (await tauri.checkForUpdate(state.server)).ban_moi
      if (state.newVersion) {
        state.progress = text('vo.tai_ban_moi')
        await tauri.installUpdate(state.server)
      }
    } catch (e) {
      state.updateError = errorMessage(e)
      state.progress = ''
      state.updating = false
      return
    }
    state.progress = ''
    state.updating = false
    await enterWeb()
  }

  /** Đổi địa chỉ máy chủ trung tâm (bản web xin). Rỗng = về máy chủ gắn sẵn. Có phiên ở máy chủ mới thì vào lại
   *  bản web, không thì màn đăng nhập. */
  async function changeServer(address: string) {
    let normalized: string
    try {
      normalized = (await tauri.validateServerAddress(address)) || DEFAULT_SERVER
    } catch (e) {
      state.error = errorMessage(e)
      state.screen = 'loi'
      return
    }
    if (normalized !== state.server) state.deviceId = null          // mã thiết bị là của máy chủ cũ
    state.server = normalized
    await tauri.writeSettings(settingsSnapshot())
    await loadCurrentUser()
    if (state.currentUser) await enterWeb()
    else state.screen = 'dang_nhap'
  }

  /** Về máy chủ gắn sẵn trong app (màn đăng nhập của máy đang trỏ máy chủ khác — để không kẹt khi địa chỉ đã đổi bị sai). */
  const useDefaultServer = () => changeServer(DEFAULT_SERVER)

  /** Việc bản web xin (lệnh ve_vo — cửa sổ đã chuyển về trang của app kèm ?viec=…). */
  async function handleRequest(request: tauri.ShellRequest) {
    state.error = ''
    if (request.task === 'dang_nhap') {
      await loadCurrentUser()
      if (state.currentUser) await enterWeb()
      else state.screen = 'dang_nhap'
    } else if (request.task === 'dang_xuat') await signOut()
    else if (request.task === 'cap_nhat') await updateApp()
    else if (request.task === 'doi_may_chu') await changeServer(request.data)
  }

  return { state, load, loadCurrentUser, enterWeb, signIn, cancelSignIn, signOut, updateApp, changeServer, useDefaultServer, handleRequest }
}
