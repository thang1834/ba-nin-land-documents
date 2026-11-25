// Địa bàn đang làm trên MÁY CHỦ TRUNG TÂM của một trang (Rà soát OCR, Sổ theo dõi, Bản đồ, Nhập đơn, Chạy bước Excel / OCR, Đổi tên theo
// mã GCN, Tiếp nhận). Từ 24/11/2026 giao diện chỉ còn làm trên máy chủ trung tâm (giao diện cục bộ 8501 và lựa chọn Nơi làm "Trên máy
// này" đã gỡ — docs/ke-hoach-rust.md GĐ6).
// - Địa bàn trên máy chủ = địa bàn đang chọn ở ô Địa bàn làm việc góc phải trên (trangThai.nguCanh.dia_ban), ghép với danh sách địa bàn
//   người đó được cấp trên máy chủ theo MÃ (`bac_ninh/cam_ly`). Địa bàn đó chưa được cấp → báo rõ, không tự chọn địa bàn khác.
import { reactive } from 'vue'
import { LoiApi } from './client'
import { trangThai } from './trang-thai'
import { layPhien, trungTam, type DiaBanTt } from './trung-tam'

export const CAU_CHUA_CO_DIA_BAN = 'Tài khoản chưa được cấp địa bàn nào — báo quản trị viên.'
/** Địa bàn đang chọn ở ô Địa bàn làm việc chưa được cấp cho tài khoản trên máy chủ trung tâm. */
export function cauChuaCapDiaBan(tenXa: string): string {
  return `Địa bàn ${tenXa || 'đang chọn'} chưa được cấp cho tài khoản — chọn địa bàn khác hoặc báo quản trị viên.`
}

export function useDiaBanTt() {
  const tt = reactive({ dsDiaBan: [] as DiaBanTt[], diaBanId: null as number | null })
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
  /** Chưa đăng nhập / hết phiên: hỏi lại phiên (trong app: phiên mới của app sau khi đăng nhập lại). */
  const hoiLaiApp = () => layPhien(true)
  return { tt, napDiaBan, hoiLaiApp }
}
export type DiaBanTtDung = ReturnType<typeof useDiaBanTt>
