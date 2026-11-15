// Trạng thái và thao tác của cửa sổ vỏ — tách khỏi App.vue để test không cần dựng Nuxt UI.
import { reactive } from 'vue'
import * as tauri from './tauri'

export const NHIP_KIEM_MS = 3000
/** Máy chủ trung tâm gắn sẵn trong app (người dùng chốt 15/11/2026: "Địa chỉ máy chủ trung tâm luôn là https://129-221-140-229.sslip.io").
 *  Máy chưa có cài đặt (hoặc xóa trống ô địa chỉ) dùng địa chỉ này; chỉ quản trị viên thấy ô đổi địa chỉ (thẻ Cài đặt, phần Nâng cao). */
export const MAY_CHU_MAC_DINH = 'https://129-221-140-229.sslip.io'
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
    /** Gói mã của thư mục Bá Nin trên máy so với bản máy chủ đang phát; null = chưa hỏi được. */
    goiMa: null as tauri.GoiMa | null,
    /** Câu tiến độ lúc đang cập nhật thư mục Bá Nin. */
    tienDo: '',
  })

  const cau = (e: unknown) => (typeof e === 'string' ? e : 'Có lỗi không lường trước — thử lại.')

  async function nap() {
    const c = await tauri.docCaiDat()
    tt.thuMuc = c.thuMuc
    tt.mayChu = tt.mayChuNhap = c.mayChu || MAY_CHU_MAC_DINH
    tt.thietBiId = c.thietBiId
    // ghi lại để phần Rust (lệnh phien_trung_tam của cửa sổ giao diện đọc cai_dat.json) cũng thấy địa chỉ mặc định
    if (!c.mayChu) await tauri.ghiCaiDat(caiDat())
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
      await kiemGoi(false)          // gói mã chỉ tải được khi đã đăng nhập
    } catch (e) {
      tt.loiTaiKhoan = cau(e)
    } finally {
      tt.dangDangNhap = false
    }
  }

  const huyDangNhap = () => tauri.huyDangNhap()

  /** Có gì để cập nhật: bản app mới, hay gói mã mới cho thư mục Bá Nin. */
  const coGoiMoi = () => tt.goiMa?.trang_thai === 'co_ban_moi'

  /** Hỏi gói mã của thư mục Bá Nin (thư mục mã nguồn / chưa đăng nhập thì Rust trả trạng thái, không lỗi). */
  async function kiemGoi(tuBam: boolean) {
    if (!tt.mayChu) {
      tt.goiMa = null
      return
    }
    try {
      tt.goiMa = await tauri.kiemGoiMa(tt.mayChu, tt.thuMuc)
    } catch (e) {
      tt.goiMa = null
      if (tuBam) tt.loiCapNhat = cau(e)
    }
  }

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
    const goi = kiemGoi(tuBam)
    try {
      const b = await tauri.kiemCapNhat(tt.mayChu)
      tt.banMoi = b.ban_moi
      tt.ghiChuBan = b.ghi_chu
      tt.daKiemBan = tuBam
    } catch (e) {
      if (tuBam) tt.loiCapNhat = cau(e)
    } finally {
      await goi
      tt.dangKiemBan = false
    }
  }

  const MB = (b: number) => `${(b / 1e6).toFixed(b < 1e7 ? 1 : 0)} MB`
  const CAU_BUOC = { tat: 'Đang tắt giao diện trên máy…', chep: 'Đang chép bản mới vào thư mục Bá Nin…', khoi_dong: 'Đang bật lại giao diện…' }

  /** Một lần bấm Cập nhật: thư mục Bá Nin trước (gói mã — tắt giao diện, thay mã, bật lại), rồi tới app. Cài app xong app tự đóng
   *  rồi mở lại (lệnh không trả về) nên phải làm sau cùng; không có bản app mới thì xong ở đây. */
  async function capNhat() {
    tt.loiCapNhat = ''
    tt.dangCapNhat = true
    try {
      if (coGoiMoi()) {
        const huy = await tauri.ngheTienDo(t => {
          tt.tienDo = t.buoc === 'tai' ? `Đang tải bản mới ${MB(t.da)} / ${MB(t.tong)}…` : CAU_BUOC[t.buoc]
        })
        try {
          await tauri.caiGoiMa(tt.mayChu, tt.thuMuc)
        } finally {
          huy()
          tt.tienDo = ''
        }
        await Promise.all([kiemGoi(false), kiem()])
      }
      if (tt.banMoi) {
        tt.tienDo = 'Đang tải bản app mới — app sẽ tự đóng rồi mở lại.'
        await tauri.caiCapNhat(tt.mayChu)
      }
      tt.dangCapNhat = false
    } catch (e) {
      tt.loiCapNhat = cau(e)
      tt.tienDo = ''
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
    await kiemGoi(false)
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
      moi = (await tauri.kiemDiaChiMayChu(tt.mayChuNhap)) || MAY_CHU_MAC_DINH     // xóa trống ô = về máy chủ mặc định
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

  /** Về máy chủ gắn sẵn trong app (máy đang trỏ máy chủ khác — ai cũng bấm được, để không kẹt khi địa chỉ đã đổi bị sai). */
  async function veMayChuMacDinh() {
    tt.mayChuNhap = MAY_CHU_MAC_DINH
    await luuMayChu()
  }

  return { tt, coGoiMoi, veMayChuMacDinh, nap, kiem, chonThuMuc, khoiDong, mo, luuMayChu, napToi, dangNhap, huyDangNhap, dangXuat, kiemBan, capNhat }
}
