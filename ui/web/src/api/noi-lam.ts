// "Nơi làm" của một trang: dữ liệu ở MÁY NÀY (máy chủ giao diện trên máy) hay ở MÁY CHỦ TRUNG TÂM. Dùng chung cho các trang đã nối máy
// chủ trung tâm (Rà soát OCR, Sổ theo dõi) — phần hiển thị ở components/chung/ONoiLam.vue.
// - Chỉ có khi app Bá Nin trao được phiên máy chủ trung tâm (trung-tam.ts `layPhien`); mở bằng trình duyệt thường thì `coTrungTam` false,
//   trang như cũ.
// - Lựa chọn và địa bàn trên máy chủ nhớ theo trình duyệt, CHUNG cho mọi trang (đổi ở trang này thì trang kia theo).
// - Địa bàn của máy chủ trung tâm là danh sách người đó được cấp quyền — không theo địa bàn ở thanh bên. Chọn sẵn: lần trước → địa bàn
//   trùng mã với địa bàn đang chọn ở thanh bên → địa bàn đầu.
import { reactive } from 'vue'
import { LoiApi } from './client'
import { trangThai } from './trang-thai'
import { layPhien, trungTam, type DiaBanTt } from './trung-tam'

export const TRUNG_TAM = 'trung_tam'
export type NoiLam = 'may' | typeof TRUNG_TAM
export const LUA_CHON_NOI_LAM = [{ label: 'Trên máy này', value: 'may' }, { label: 'Máy chủ trung tâm', value: TRUNG_TAM }]
export const NHO_NOI_LAM = 'gtdd_rs_noi_lam'
export const NHO_DIA_BAN_TT = 'gtdd_rs_dia_ban_tt'
export const CAU_CHUA_CO_DIA_BAN = 'Tài khoản của bạn chưa được cấp địa bàn nào trên máy chủ trung tâm — báo quản trị viên.'

const nho = (k: string) => { try { return localStorage.getItem(k) } catch { return null } }
const ghiNho = (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* trình duyệt chặn lưu */ } }

export function useNoiLam() {
  const tt = reactive({ coTrungTam: false, noiLam: 'may' as NoiLam, dsDiaBan: [] as DiaBanTt[], diaBanId: null as number | null })
  /** Xong khi đã biết có phiên máy chủ trung tâm hay không — trang chờ cái này rồi mới đọc dữ liệu lần đầu. */
  const sanSang = (async () => {
    tt.coTrungTam = !!(await layPhien())
    if (tt.coTrungTam && nho(NHO_NOI_LAM) === TRUNG_TAM) tt.noiLam = TRUNG_TAM
  })()
  /** Đọc danh sách địa bàn được làm trên máy chủ và chọn một địa bàn; chưa được cấp địa bàn nào → LoiApi. */
  async function napDiaBan() {
    tt.dsDiaBan = await trungTam.get<DiaBanTt[]>('/api/v1/dia-ban')
    const ds = tt.dsDiaBan
    if (!ds.length) throw new LoiApi(403, 'chua_co_dia_ban_trung_tam', CAU_CHUA_CO_DIA_BAN)
    if (!ds.some(d => d.id === tt.diaBanId)) {
      tt.diaBanId = (ds.find(d => String(d.id) === nho(NHO_DIA_BAN_TT)) ?? ds.find(d => d.ma === trangThai.nguCanh?.dia_ban) ?? ds[0]!).id
    }
  }
  /** → true khi lựa chọn thật sự đổi (trang bỏ dữ liệu của nơi cũ rồi đọc lại). */
  function chon(v: NoiLam): boolean {
    if (v === tt.noiLam) return false
    tt.noiLam = v
    ghiNho(NHO_NOI_LAM, v)
    return true
  }
  function chonDiaBan(id: number): boolean {
    if (id === tt.diaBanId) return false
    tt.diaBanId = id
    ghiNho(NHO_DIA_BAN_TT, String(id))
    return true
  }
  /** Chưa đăng nhập / hết phiên: sau khi đăng nhập ở cửa sổ Bá Nin, hỏi lại app phiên mới. */
  const hoiLaiApp = () => layPhien(true)
  return { tt, sanSang, napDiaBan, chon, chonDiaBan, hoiLaiApp }
}
export type NoiLamDung = ReturnType<typeof useNoiLam>
