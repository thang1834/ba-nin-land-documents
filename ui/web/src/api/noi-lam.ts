// "Nơi làm" của giao diện: dữ liệu ở MÁY NÀY (máy chủ giao diện trên máy) hay ở MÁY CHỦ TRUNG TÂM. Dùng chung cho các trang đã nối máy
// chủ trung tâm (Rà soát OCR, Sổ theo dõi, Bản đồ, Nhập đơn, Chạy bước Excel / OCR, Đổi tên theo mã GCN, Tiếp nhận).
// - Chỉ có khi app Bá Nin trao được phiên máy chủ trung tâm (trung-tam.ts `layPhien`); mở bằng trình duyệt thường thì `coTrungTam` false,
//   trang như cũ.
// - Từ 16/11/2026 (người dùng: "thêm phần chọn nơi làm là máy local hay máy chủ trung tâm vào page setting riêng; còn địa bàn làm việc đã
//   có ở góc phải này rồi nha"): CHỌN Nơi làm chỉ ở trang Cài đặt (pages/cai_dat.vue — trang chỉ có trong app, thêm vào danh sách trang
//   phía trình duyệt bằng `themTrangCaiDat`), áp chung cho cả app, nhớ theo trình duyệt. Trang khác chỉ đọc lựa chọn, không hiện gì về
//   Nơi làm (người dùng 16/11/2026: "dòng này này không hiển thị ở các page nữa" — components/chung/ONoiLam.vue chỉ còn nút / lỗi).
// - Địa bàn trên máy chủ = địa bàn đang chọn ở ô Địa bàn làm việc góc phải trên (trangThai.nguCanh.dia_ban), ghép với danh sách địa bàn
//   người đó được cấp trên máy chủ theo MÃ (`bac_ninh/cam_ly`). Địa bàn đó chưa được cấp → báo rõ, không tự chọn địa bàn khác.
// - Bản web (la-web.ts): Nơi làm luôn = Máy chủ trung tâm (không có máy chủ giao diện trên máy); ô Địa bàn chỉ có địa bàn của máy chủ.
import { reactive } from 'vue'
import { LoiApi } from './client'
import { trongApp } from './app-ba-nin'
import { laWeb } from './la-web'
import { trangThai, type Trang } from './trang-thai'
import { layPhien, trungTam, type DiaBanTt } from './trung-tam'

export const TRUNG_TAM = 'trung_tam'
export type NoiLam = 'may' | typeof TRUNG_TAM
export const LUA_CHON_NOI_LAM = [
  { label: 'Trên máy này', value: 'may', description: 'Dữ liệu ở máy tính này.' },
  { label: 'Máy chủ trung tâm', value: TRUNG_TAM,
    description: 'Dữ liệu ở máy chủ trung tâm, dùng chung với các máy khác. Địa bàn theo ô Địa bàn làm việc ở góc phải trên.' },
]
export const NHO_NOI_LAM = 'gtdd_rs_noi_lam'
export const CAU_CHUA_CO_DIA_BAN = 'Tài khoản của bạn chưa được cấp địa bàn nào trên máy chủ trung tâm — báo quản trị viên.'
/** Địa bàn đang chọn ở ô Địa bàn làm việc chưa được cấp cho tài khoản trên máy chủ trung tâm. */
export function cauChuaCapDiaBan(tenXa: string): string {
  return `Địa bàn ${tenXa || 'đang chọn'} chưa được cấp cho tài khoản của bạn trên máy chủ trung tâm — chọn địa bàn khác ở ô Địa bàn `
    + 'làm việc (góc phải trên) hoặc báo quản trị viên.'
}

/** Trang Cài đặt — không có trong danh sách trang của máy chủ giao diện: chỉ thêm phía trình duyệt khi app trao được phiên máy chủ trung
 *  tâm (mở bằng trình duyệt thường thì không có trang này, gõ thẳng đường dẫn ra trang 404 như trang không có trong bản). */
export const TRANG_CAI_DAT: Trang = { ma: 'cai_dat', tieu_de: 'Cài đặt', nhom: 'Cài đặt', bieu_tuong: 'settings', duong_dan: '/cai_dat',
  mac_dinh: false, can_dia_ban: false, can_kho: false }

/** Gọi một lần lúc vỏ khởi động (sau khi có danh sách trang): có phiên máy chủ trung tâm thì thêm trang Cài đặt vào cuối danh sách. */
export async function themTrangCaiDat() {
  const ds = trangThai.khoiDong?.trang
  if (!ds || ds.some(t => t.ma === TRANG_CAI_DAT.ma)) return
  // bản web: chỉ khi chạy trong app (khối App Bá Nin) — trình duyệt thường đã có Gmail + Đăng xuất ở thanh bên
  if (laWeb() ? trongApp() : await layPhien()) ds.push({ ...TRANG_CAI_DAT })
}

const nho = (k: string) => { try { return localStorage.getItem(k) } catch { return null } }
const ghiNho = (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* trình duyệt chặn lưu */ } }

export function useNoiLam() {
  const tt = reactive({ coTrungTam: false, noiLam: 'may' as NoiLam, dsDiaBan: [] as DiaBanTt[], diaBanId: null as number | null })
  /** Xong khi đã biết có phiên máy chủ trung tâm hay không — trang chờ cái này rồi mới đọc dữ liệu lần đầu. */
  const sanSang = (async () => {
    tt.coTrungTam = !!(await layPhien())
    if (tt.coTrungTam && (laWeb() || nho(NHO_NOI_LAM) === TRUNG_TAM)) tt.noiLam = TRUNG_TAM
  })()
  /** Đọc danh sách địa bàn được làm trên máy chủ, lấy địa bàn trùng mã với ô Địa bàn làm việc. Chưa được cấp địa bàn nào / chưa được cấp
   *  địa bàn đang chọn → LoiApi (diaBanId null). Trang gọi lại mỗi lần ô Địa bàn làm việc đổi. */
  async function napDiaBan() {
    tt.dsDiaBan = await trungTam.get<DiaBanTt[]>('/api/v1/dia-ban')
    const nc = trangThai.nguCanh
    tt.diaBanId = tt.dsDiaBan.find(d => d.ma === nc?.dia_ban)?.id ?? null
    if (tt.diaBanId !== null) return
    if (!tt.dsDiaBan.length) throw new LoiApi(403, 'chua_co_dia_ban_trung_tam', CAU_CHUA_CO_DIA_BAN)
    throw new LoiApi(403, 'chua_cap_dia_ban_trung_tam', cauChuaCapDiaBan(nc?.ten_xa ?? ''))
  }
  /** Chỉ trang Cài đặt gọi. → true khi lựa chọn thật sự đổi. */
  function chon(v: NoiLam): boolean {
    if (v === tt.noiLam) return false
    tt.noiLam = v
    ghiNho(NHO_NOI_LAM, v)
    return true
  }
  /** Chưa đăng nhập / hết phiên: sau khi đăng nhập ở cửa sổ Bá Nin, hỏi lại app phiên mới. */
  const hoiLaiApp = () => layPhien(true)
  return { tt, sanSang, napDiaBan, chon, hoiLaiApp }
}
export type NoiLamDung = ReturnType<typeof useNoiLam>
