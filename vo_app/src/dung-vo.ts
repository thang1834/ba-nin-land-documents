// Trạng thái và thao tác của cửa sổ vỏ — tách khỏi App.vue để test không cần dựng Nuxt UI.
import { reactive } from 'vue'
import * as tauri from './tauri'

export const NHIP_KIEM_MS = 3000
/** Sau khi bấm Khởi động: chờ máy chủ giao diện lên tối đa ngần này (lần đầu Python nạp thư viện mất vài chục giây). */
export const CHO_KHOI_DONG_MS = 90_000

export type TrangThai = 'dang_kiem' | 'chay' | 'tat' | 'dang_khoi_dong'

export function taoVo(ngu: (ms: number) => Promise<void> = ms => new Promise(r => setTimeout(r, ms))) {
  const tt = reactive({
    trangThai: 'dang_kiem' as TrangThai,
    thuMuc: '',
    mayChu: '',
    mayChuNhap: '',
    loi: '',
    loiCaiDat: '',
    daLuu: false,
    thietBiId: null as number | null,
    /** null: chưa đăng nhập (hoặc chưa hỏi được máy chủ). */
    toi: null as tauri.Toi | null,
    dangDangNhap: false,
    loiTaiKhoan: '',
    banNay: '',
    /** Bản mới hơn đang có trên máy chủ trung tâm; null = không có. */
    banMoi: null as string | null,
    ghiChuBan: '',
    dangKiemBan: false,
    /** Người dùng vừa tự bấm kiểm và không có bản mới → hiện "đang dùng bản mới nhất". */
    daKiemBan: false,
    dangCapNhat: false,
    loiCapNhat: '',
  })

  const cau = (e: unknown) => (typeof e === 'string' ? e : 'Có lỗi không lường trước — thử lại.')

  async function nap() {
    const c = await tauri.docCaiDat()
    tt.thuMuc = c.thuMuc
    tt.mayChu = tt.mayChuNhap = c.mayChu
    tt.thietBiId = c.thietBiId
    tt.banNay = await tauri.banApp().catch(() => '')
    await Promise.all([kiem(), napToi(), kiemBan()])
  }

  const caiDat = () => ({ thuMuc: tt.thuMuc, mayChu: tt.mayChu, thietBiId: tt.thietBiId })

  /** Hỏi máy chủ trung tâm "tôi là ai" bằng phiên đã lưu; phiên hết / thiết bị bị thu hồi thì về chưa đăng nhập. */
  async function napToi() {
    tt.loiTaiKhoan = ''
    if (!tt.mayChu) {
      tt.toi = null
      return
    }
    try {
      tt.toi = await tauri.toi(tt.mayChu)
    } catch (e) {
      tt.toi = null
      tt.loiTaiKhoan = cau(e)
    }
  }

  async function dangNhap() {
    tt.loiTaiKhoan = ''
    tt.dangDangNhap = true
    try {
      const kq = await tauri.dangNhap(tt.mayChu, tt.thietBiId)
      tt.thietBiId = kq.thiet_bi_id
      await tauri.ghiCaiDat(caiDat())
      await napToi()
    } catch (e) {
      tt.loiTaiKhoan = cau(e)
    } finally {
      tt.dangDangNhap = false
    }
  }

  const huyDangNhap = () => tauri.huyDangNhap()

  /** Hỏi máy chủ trung tâm có bản app mới không. `tuBam`: người dùng bấm Kiểm tra bản mới — báo cả lỗi lẫn "đang dùng bản mới
   *  nhất"; lúc mở app thì lặng lẽ (mất mạng không phải chuyện của phần cập nhật). */
  async function kiemBan(tuBam = false) {
    tt.loiCapNhat = ''
    tt.daKiemBan = false
    if (!tt.mayChu) {
      tt.banMoi = null
      return
    }
    tt.dangKiemBan = true
    try {
      const b = await tauri.kiemCapNhat(tt.mayChu)
      tt.banMoi = b.ban_moi
      tt.ghiChuBan = b.ghi_chu
      tt.daKiemBan = tuBam
    } catch (e) {
      if (tuBam) tt.loiCapNhat = cau(e)
    } finally {
      tt.dangKiemBan = false
    }
  }

  /** Tải và cài bản mới: xong thì app tự đóng rồi mở lại (lệnh không trả về), nên chỉ có nhánh lỗi mới chạy tiếp ở đây. */
  async function capNhat() {
    tt.loiCapNhat = ''
    tt.dangCapNhat = true
    try {
      await tauri.caiCapNhat(tt.mayChu)
    } catch (e) {
      tt.loiCapNhat = cau(e)
      tt.dangCapNhat = false
    }
  }

  async function dangXuat() {
    tt.loiTaiKhoan = ''
    try {
      await tauri.dangXuat(tt.mayChu)
      tt.toi = null
    } catch (e) {
      tt.loiTaiKhoan = cau(e)
    }
  }

  /** Hỏi máy chủ giao diện trên máy còn sống không; đang chờ khởi động thì chỉ đổi khi đã lên. */
  async function kiem() {
    const chay = await tauri.trangThaiMay().catch(() => false)
    if (chay) tt.trangThai = 'chay'
    else if (tt.trangThai !== 'dang_khoi_dong') tt.trangThai = 'tat'
    return chay
  }

  async function chonThuMuc() {
    const chon = await tauri.chonThuMuc()
    if (!chon) return
    tt.thuMuc = chon
    tt.loi = ''
    await tauri.ghiCaiDat(caiDat())
  }

  async function khoiDong() {
    tt.loi = ''
    if (!tt.thuMuc) {
      tt.loi = 'Chưa chọn thư mục Bá Nin — bấm Chọn thư mục trước.'
      return
    }
    tt.trangThai = 'dang_khoi_dong'
    try {
      await tauri.khoiDongGiaoDien(tt.thuMuc)
    } catch (e) {
      tt.trangThai = 'tat'
      tt.loi = cau(e)
      return
    }
    for (let da = 0; da < CHO_KHOI_DONG_MS; da += NHIP_KIEM_MS) {
      if (await kiem()) return
      await ngu(NHIP_KIEM_MS)
    }
    tt.trangThai = 'tat'
    tt.loi = 'Giao diện chưa lên sau 90 giây — xem biểu tượng Bá Nin ở khay hệ thống, hoặc chạy chay_giao_dien.bat để xem lỗi.'
  }

  async function mo() {
    tt.loi = ''
    try {
      await tauri.moGiaoDien()
    } catch (e) {
      tt.loi = cau(e)
      await kiem()
    }
  }

  async function luuMayChu() {
    tt.loiCaiDat = ''
    tt.daLuu = false
    let moi: string
    try {
      moi = await tauri.kiemDiaChiMayChu(tt.mayChuNhap)
    } catch (e) {
      tt.loiCaiDat = cau(e)
      return
    }
    if (moi !== tt.mayChu) tt.thietBiId = null          // mã thiết bị là của máy chủ cũ
    tt.mayChu = tt.mayChuNhap = moi
    await tauri.ghiCaiDat(caiDat())
    tt.daLuu = true
    await Promise.all([napToi(), kiemBan()])
  }

  return { tt, nap, kiem, chonThuMuc, khoiDong, mo, luuMayChu, napToi, dangNhap, huyDangNhap, dangXuat, kiemBan, capNhat }
}
