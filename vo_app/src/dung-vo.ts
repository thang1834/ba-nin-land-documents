// Trạng thái và thao tác của cửa sổ vỏ — tách khỏi App.vue để test không cần dựng Nuxt UI.
//
// Vỏ chỉ còn màn đăng nhập (16/11/2026, người dùng: "mở giao diện là sao, sau này đăng nhập vào thẳng giao diện luôn, ở ngoài chỉ đăng
// nhập thôi vào giao diện chính có page của quản trị chứ không để ở màn chờ này nha"): mở app còn phiên, hay vừa đăng nhập xong, là tự
// bật giao diện trên máy rồi vào thẳng (cửa sổ vỏ ẩn đi — src-tauri/src/vao.rs). Vỏ chỉ hiện khi phải đăng nhập, chưa có / sai thư mục
// Bá Nin, giao diện không bật được, hoặc trang giao diện xin vỏ làm việc (`lamYeuCau`: đăng nhập lại, đăng xuất, cập nhật, đổi thư mục,
// đổi máy chủ). Tài khoản, bản app, thư mục, quản trị máy chủ trung tâm nằm ở trang Cài đặt / Quản trị của giao diện.
import { reactive } from 'vue'
import * as tauri from './tauri'

export const NHIP_KIEM_MS = 3000
/** Máy chủ trung tâm gắn sẵn trong app (người dùng chốt 15/11/2026: "Địa chỉ máy chủ trung tâm luôn là https://129-221-140-229.sslip.io";
 *  16/11/2026 có tên miền riêng banin.id.vn → app.banin.id.vn, cùng máy chủ). Máy chưa có cài đặt (hoặc xóa trống ô địa chỉ) dùng địa chỉ
 *  này; quản trị viên đổi ở trang Quản trị của giao diện. */
export const MAY_CHU_MAC_DINH = 'https://app.banin.id.vn'
/** Địa chỉ mặc định cũ của cùng máy chủ: máy đang lưu địa chỉ này tự chuyển sang MAY_CHU_MAC_DINH lúc mở app — không phải đăng nhập lại,
 *  phần Rust chép phiên đã lưu sang địa chỉ mới (src-tauri/src/phien.rs BI_DANH). Máy đã tự đặt địa chỉ khác thì giữ nguyên. */
export const MAY_CHU_CU = ['https://129-221-140-229.sslip.io']
/** Chờ máy chủ giao diện lên tối đa ngần này (lần đầu Python nạp thư viện mất vài chục giây). */
export const CHO_KHOI_DONG_MS = 90_000

/** Màn đang hiện ở cửa sổ vỏ. da_vao: đã vào giao diện, vỏ ẩn. */
export type Man = 'dang_mo' | 'dang_nhap' | 'thu_muc' | 'khac_thu_muc' | 'dang_vao' | 'loi' | 'cap_nhat' | 'da_vao'

/** Hai đường dẫn thư mục trên Windows có là một không (không phân biệt hoa thường, / và \, dấu \ cuối). */
export function cungThuMuc(a: string, b: string) {
  const chuan = (s: string) => s.trim().replace(/\//g, '\\').replace(/\\+$/, '').toLowerCase()
  return chuan(a) === chuan(b)
}

export function taoVo(ngu: (ms: number) => Promise<void> = ms => new Promise(r => setTimeout(r, ms))) {
  const tt = reactive({
    man: 'dang_mo' as Man,
    thuMuc: '',
    mayChu: '',
    thietBiId: null as number | null,
    /** Câu lỗi của màn thu_muc / loi. */
    loi: '',
    /** Thư mục của giao diện đang chạy khi khác thư mục đã chọn (màn khac_thu_muc). */
    thuMucChay: '',
    /** null: chưa đăng nhập (hoặc chưa hỏi được máy chủ). */
    toi: null as tauri.Toi | null,
    dangDangNhap: false,
    loiTaiKhoan: '',
    banNay: '',
    /** Bản app mới hơn đang có trên máy chủ trung tâm; null = không có. */
    banMoi: null as string | null,
    /** Gói mã của thư mục Bá Nin trên máy so với bản máy chủ đang phát; null = chưa hỏi được. */
    goiMa: null as tauri.GoiMa | null,
    dangCapNhat: false,
    loiCapNhat: '',
    /** Câu tiến độ lúc đang cập nhật. */
    tienDo: '',
  })

  const cau = (e: unknown) => (typeof e === 'string' ? e : 'Có lỗi không lường trước — thử lại.')
  const caiDat = () => ({ thuMuc: tt.thuMuc, mayChu: tt.mayChu, thietBiId: tt.thietBiId })

  /** Mở trang: đọc cài đặt; trang giao diện xin việc (`yeuCau` — app 0.6.0, cửa sổ vừa chuyển về đây) thì làm việc đó; không thì còn
   *  phiên → vào thẳng giao diện, hết phiên → màn đăng nhập. */
  async function nap(yeuCau: tauri.YeuCauVo | null = null) {
    const c = await tauri.docCaiDat()
    tt.thuMuc = c.thuMuc
    const doi = !c.mayChu || MAY_CHU_CU.includes(c.mayChu)          // chưa có / địa chỉ mặc định cũ → địa chỉ mặc định hiện hành
    tt.mayChu = doi ? MAY_CHU_MAC_DINH : c.mayChu
    tt.thietBiId = c.thietBiId                                       // cùng máy chủ nên mã thiết bị vẫn dùng được
    // ghi lại để phần Rust (phien_trung_tam, thong_tin_app, kiem_ban_moi đọc cai_dat.json) cũng thấy địa chỉ mặc định
    if (doi) await tauri.ghiCaiDat(caiDat())
    tt.banNay = await tauri.banApp().catch(() => '')
    if (yeuCau) return lamYeuCau(yeuCau)
    await napToi()
    if (tt.toi) await vao()
    else tt.man = 'dang_nhap'
  }

  /** Hỏi máy chủ trung tâm "tôi là ai" bằng phiên đã lưu; phiên hết / thiết bị bị thu hồi thì về chưa đăng nhập. */
  async function napToi() {
    tt.loiTaiKhoan = ''
    try {
      tt.toi = await tauri.toi(tt.mayChu)
    } catch (e) {
      tt.toi = null
      tt.loiTaiKhoan = cau(e)
    }
  }

  /** Bật giao diện trên máy (nếu chưa chạy) rồi vào thẳng. Thư mục chưa chọn / sai, giao diện của thư mục khác đang giữ cổng, hay không
   *  bật được thì dừng ở màn tương ứng. */
  async function vao() {
    tt.loi = ''
    try {
      await tauri.kiemThuMuc(tt.thuMuc)
    } catch (e) {
      tt.loi = cau(e)
      tt.man = 'thu_muc'
      return
    }
    const dangChay = await tauri.thuMucDangChay().catch(() => null)
    if (dangChay && !cungThuMuc(dangChay, tt.thuMuc)) {
      tt.thuMucChay = dangChay
      tt.man = 'khac_thu_muc'
      return
    }
    if (dangChay === null) {
      tt.man = 'dang_vao'
      try {
        await tauri.khoiDongGiaoDien(tt.thuMuc)
      } catch (e) {
        tt.loi = cau(e)
        tt.man = 'loi'
        return
      }
      if (!(await choLen())) {
        tt.loi = 'Giao diện chưa lên sau 90 giây — xem biểu tượng Bá Nin ở khay hệ thống, hoặc chạy chay_giao_dien.bat trong thư mục Bá Nin để xem lỗi.'
        tt.man = 'loi'
        return
      }
    }
    try {
      await tauri.vaoGiaoDien()
      tt.man = 'da_vao'
    } catch (e) {
      tt.loi = cau(e)
      tt.man = 'loi'
    }
  }

  async function choLen() {
    for (let da = 0; da < CHO_KHOI_DONG_MS; da += NHIP_KIEM_MS) {
      if (await tauri.trangThaiMay().catch(() => false)) return true
      await ngu(NHIP_KIEM_MS)
    }
    return false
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
    if (tt.toi) await vao()
  }

  const huyDangNhap = () => tauri.huyDangNhap()

  async function dangXuat() {
    tt.loiTaiKhoan = ''
    try {
      await tauri.dangXuat(tt.mayChu)
    } catch (e) {
      tt.loiTaiKhoan = cau(e)
    }
    tt.toi = null
    tt.man = 'dang_nhap'
  }

  /** Chọn thư mục Bá Nin rồi vào lại. Bấm Hủy: đang có thư mục dùng được thì vào lại như cũ, không thì ở yên màn chọn thư mục. */
  async function chonThuMuc() {
    const chon = await tauri.chonThuMuc()
    if (chon) {
      tt.thuMuc = chon
      await tauri.ghiCaiDat(caiDat())
    }
    await vao()
  }

  /** Màn khac_thu_muc: dùng luôn thư mục của giao diện đang chạy. */
  async function dungThuMucDangChay() {
    tt.thuMuc = tt.thuMucChay
    await tauri.ghiCaiDat(caiDat())
    await vao()
  }

  /** Màn khac_thu_muc: tắt giao diện của thư mục kia rồi bật giao diện của thư mục đã chọn. */
  async function tatThuMucKia() {
    tt.loi = ''
    try {
      await tauri.tatGiaoDien(tt.thuMucChay)
    } catch (e) {
      tt.loi = cau(e)
      return
    }
    await vao()
  }

  /** Cập nhật (trang Cài đặt của giao diện xin): thư mục Bá Nin trước (gói mã — tắt giao diện, thay mã, bật lại), rồi tới app. Cài app
   *  xong app tự đóng rồi mở lại (lệnh không trả về) nên làm sau cùng; không có bản app mới thì vào lại giao diện. */
  async function capNhat() {
    tt.man = 'cap_nhat'
    tt.loiCapNhat = ''
    tt.dangCapNhat = true
    tt.tienDo = 'Đang hỏi bản mới…'
    try {
      const [app, goi] = await Promise.all([tauri.kiemCapNhat(tt.mayChu), tauri.kiemGoiMa(tt.mayChu, tt.thuMuc)])
      tt.banMoi = app.ban_moi
      tt.goiMa = goi
      if (goi.trang_thai === 'co_ban_moi') {
        const huy = await tauri.ngheTienDo(t => {
          tt.tienDo = t.buoc === 'tai' ? `Đang tải bản mới ${MB(t.da)} / ${MB(t.tong)}…` : CAU_BUOC[t.buoc]
        })
        try {
          await tauri.caiGoiMa(tt.mayChu, tt.thuMuc)
        } finally {
          huy()
        }
      }
      if (tt.banMoi) {
        tt.tienDo = 'Đang tải bản app mới — app sẽ tự đóng rồi mở lại.'
        await tauri.caiCapNhat(tt.mayChu)
      }
    } catch (e) {
      tt.loiCapNhat = cau(e)
      tt.tienDo = ''
      tt.dangCapNhat = false
      return
    }
    tt.tienDo = ''
    tt.dangCapNhat = false
    await vao()
  }

  const MB = (b: number) => `${(b / 1e6).toFixed(b < 1e7 ? 1 : 0)} MB`
  const CAU_BUOC = { tat: 'Đang tắt giao diện trên máy…', chep: 'Đang chép bản mới vào thư mục Bá Nin…', khoi_dong: 'Đang bật lại giao diện…' }

  /** Đổi địa chỉ máy chủ trung tâm (trang Quản trị của giao diện xin). Rỗng = về máy chủ gắn sẵn. Có phiên ở máy chủ mới thì vào lại
   *  giao diện, không thì màn đăng nhập. */
  async function doiMayChu(diaChi: string) {
    let moi: string
    try {
      moi = (await tauri.kiemDiaChiMayChu(diaChi)) || MAY_CHU_MAC_DINH
    } catch (e) {
      tt.loi = cau(e)
      tt.man = 'loi'
      return
    }
    if (moi !== tt.mayChu) tt.thietBiId = null          // mã thiết bị là của máy chủ cũ
    tt.mayChu = moi
    await tauri.ghiCaiDat(caiDat())
    await napToi()
    if (tt.toi) await vao()
    else tt.man = 'dang_nhap'
  }

  /** Về máy chủ gắn sẵn trong app (màn đăng nhập của máy đang trỏ máy chủ khác — để không kẹt khi địa chỉ đã đổi bị sai). */
  const veMayChuMacDinh = () => doiMayChu(MAY_CHU_MAC_DINH)

  /** Việc trang giao diện xin (lệnh ve_vo — cửa sổ đã chuyển về trang của app kèm ?viec=…). */
  async function lamYeuCau(y: tauri.YeuCauVo) {
    tt.loi = ''
    if (y.viec === 'dang_nhap') {
      await napToi()
      if (tt.toi) await vao()
      else tt.man = 'dang_nhap'
    } else if (y.viec === 'dang_xuat') await dangXuat()
    else if (y.viec === 'cap_nhat') await capNhat()
    else if (y.viec === 'chon_thu_muc') await chonThuMuc()
    else if (y.viec === 'doi_may_chu') await doiMayChu(y.du_lieu)
  }

  return { tt, nap, napToi, vao, dangNhap, huyDangNhap, dangXuat, chonThuMuc, dungThuMucDangChay, tatThuMucKia, capNhat, doiMayChu,
    veMayChuMacDinh, lamYeuCau }
}
