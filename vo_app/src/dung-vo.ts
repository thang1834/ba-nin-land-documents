// Trạng thái và thao tác của trang gói trong app — tách khỏi App.vue để test không cần dựng Nuxt UI.
//
// App 0.7.0 là cửa sổ của BẢN WEB (16/11/2026, người dùng chọn "Chỉ mở bản web" — không còn máy chủ giao diện 8501, Thư mục Bá Nin, gói
// BaNin trên máy): mở app còn phiên, hay vừa đăng nhập xong, là cửa sổ chuyển thẳng sang bản web của máy chủ trung tâm
// (`<máy chủ>/lam-viec/` — src-tauri/src/vao.rs). Trang này chỉ hiện khi phải đăng nhập, có lỗi, đang cập nhật app, hoặc bản web xin làm
// việc (`lamYeuCau`: đăng nhập lại, đăng xuất, cập nhật, đổi máy chủ). Tài khoản, bản app, quản trị nằm ở bản web.
import { reactive } from 'vue'
import * as tauri from './tauri'

/** Máy chủ trung tâm gắn sẵn trong app (người dùng chốt 15/11/2026: "Địa chỉ máy chủ trung tâm luôn là https://129-221-140-229.sslip.io";
 *  16/11/2026 có tên miền riêng banin.id.vn → app.banin.id.vn, cùng máy chủ). Máy chưa có cài đặt (hoặc xóa trống ô địa chỉ) dùng địa chỉ
 *  này. Bản web của nó ở `/lam-viec/` (máy chủ chuyển sang banin.id.vn). */
export const MAY_CHU_MAC_DINH = 'https://app.banin.id.vn'
/** Địa chỉ mặc định cũ của cùng máy chủ: máy đang lưu địa chỉ này tự chuyển sang MAY_CHU_MAC_DINH lúc mở app — không phải đăng nhập lại,
 *  phần Rust chép phiên đã lưu sang địa chỉ mới (src-tauri/src/phien.rs BI_DANH). Máy đã tự đặt địa chỉ khác thì giữ nguyên. */
export const MAY_CHU_CU = ['https://129-221-140-229.sslip.io']

/** Màn đang hiện ở trang của app. da_vao: đã chuyển sang bản web. */
export type Man = 'dang_mo' | 'dang_nhap' | 'loi' | 'cap_nhat' | 'da_vao'

export function taoVo() {
  const tt = reactive({
    man: 'dang_mo' as Man,
    mayChu: '',
    thietBiId: null as number | null,
    /** Câu lỗi của màn loi. */
    loi: '',
    /** null: chưa đăng nhập (hoặc chưa hỏi được máy chủ). */
    toi: null as tauri.Toi | null,
    dangDangNhap: false,
    loiTaiKhoan: '',
    banNay: '',
    /** Bản app mới hơn đang có trên máy chủ trung tâm; null = không có. */
    banMoi: null as string | null,
    dangCapNhat: false,
    loiCapNhat: '',
    /** Câu tiến độ lúc đang cập nhật. */
    tienDo: '',
  })

  const cau = (e: unknown) => (typeof e === 'string' ? e : 'Có lỗi không lường trước — thử lại.')
  const caiDat = () => ({ mayChu: tt.mayChu, thietBiId: tt.thietBiId })

  /** Mở trang: đọc cài đặt; bản web xin việc (`yeuCau` — cửa sổ vừa chuyển về đây) thì làm việc đó; không thì còn phiên → vào thẳng bản
   *  web, hết phiên → màn đăng nhập. Máy lên từ 0.6.x giữ phiên và mã thiết bị (cùng máy chủ), Thư mục Bá Nin cũ để yên. */
  async function nap(yeuCau: tauri.YeuCauVo | null = null) {
    const c = await tauri.docCaiDat()
    const doi = !c.mayChu || MAY_CHU_CU.includes(c.mayChu)          // chưa có / địa chỉ mặc định cũ → địa chỉ mặc định hiện hành
    tt.mayChu = doi ? MAY_CHU_MAC_DINH : c.mayChu
    tt.thietBiId = c.thietBiId                                       // cùng máy chủ nên mã thiết bị vẫn dùng được
    // ghi lại để phần Rust (vao_giao_dien, phien_trung_tam, thong_tin_app, kiem_ban_moi đọc cai_dat.json) cũng thấy địa chỉ mặc định
    if (doi) await tauri.ghiCaiDat(caiDat())
    tt.banNay = await tauri.banApp().catch(() => '')
    if (yeuCau) return lamYeuCau(yeuCau)
    await napToi()
    if (tt.toi) await vao()
    // mất mạng (còn phiên trên máy — lệnh toi chỉ báo câu này khi có phiên) mà bản web đã tải sẵn bản đồ: mở thẳng trang Bản đồ đã lưu
    // (app 0.8.0 — src-tauri/src/ngoai_tuyen.rs). Chưa tải sẵn lần nào thì giữ màn đăng nhập kèm câu lỗi như cũ.
    else if (tt.loiTaiKhoan === tauri.MAT_KET_NOI && c.banDoNgoaiTuyen) await moWeb('ban_do')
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

  /** Cửa sổ chuyển sang bản web của máy chủ trung tâm (`trang` 'ban_do': thẳng trang Bản đồ). */
  async function moWeb(trang?: 'ban_do') {
    tt.loi = ''
    try {
      await (trang ? tauri.vaoGiaoDien(trang) : tauri.vaoGiaoDien())
      tt.man = 'da_vao'
    } catch (e) {
      tt.loi = cau(e)
      tt.man = 'loi'
    }
  }
  /** Gốc bản web (App.vue gắn thẳng vào nút — tham số sự kiện chuột bỏ qua). */
  const vao = () => moWeb()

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
    await tauri.xoaBanDoNgoaiTuyen().catch(() => {})    // bản đồ đã lưu là của phiên này (bản web đã xóa dữ liệu trước khi xin)
    tt.toi = null
    tt.man = 'dang_nhap'
  }

  /** Cập nhật app (bản web xin — trang Cài đặt): cài xong app tự đóng rồi mở lại (lệnh không trả về); không có bản mới thì vào lại bản
   *  web. App 0.7.0 không còn gói mã của Thư mục Bá Nin để cập nhật. */
  async function capNhat() {
    tt.man = 'cap_nhat'
    tt.loiCapNhat = ''
    tt.dangCapNhat = true
    tt.tienDo = 'Đang hỏi bản mới…'
    try {
      tt.banMoi = (await tauri.kiemCapNhat(tt.mayChu)).ban_moi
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

  /** Đổi địa chỉ máy chủ trung tâm (bản web xin). Rỗng = về máy chủ gắn sẵn. Có phiên ở máy chủ mới thì vào lại
   *  bản web, không thì màn đăng nhập. */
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

  /** Việc bản web xin (lệnh ve_vo — cửa sổ đã chuyển về trang của app kèm ?viec=…). */
  async function lamYeuCau(y: tauri.YeuCauVo) {
    tt.loi = ''
    if (y.viec === 'dang_nhap') {
      await napToi()
      if (tt.toi) await vao()
      else tt.man = 'dang_nhap'
    } else if (y.viec === 'dang_xuat') await dangXuat()
    else if (y.viec === 'cap_nhat') await capNhat()
    else if (y.viec === 'doi_may_chu') await doiMayChu(y.du_lieu)
  }

  return { tt, nap, napToi, vao, dangNhap, huyDangNhap, dangXuat, capNhat, doiMayChu, veMayChuMacDinh, lamYeuCau }
}
