// Báo cáo Bước 5 và bàn giao trên MÁY CHỦ TRUNG TÂM (trung_tam/routers/bao_cao.py, viec.py, so_sach.py — docs/may-chu-trung-tam.md mục
// 5e–5g): xuất báo cáo là một VIỆC máy chủ tự làm (máy làm việc `banin-tho`), trang xếp việc rồi hỏi lại tới khi xong. Thuần TS, có
// test Vitest (tests/bao-cao-tt.test.ts); phần hiển thị ở BaoCaoTrungTam.vue.
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'

export interface BanGiaoTt { ngay: string; ghi_chu: string; so_ho_so: number }
export interface BaoCaoTt {
  id: number; ten: string; tao_luc: string; so_dong: number | null; so_ho_so: number; chua_dat_chuan: number | null
  dat_kiem_cong_thuc: boolean | null; pham_vi: string | null; ban_giao: BanGiaoTt | null
}
export interface ViecTt {
  id: number; loai: string; phien_ocr_id: number | null; trang_thai: 'cho' | 'dang_lam' | 'xong' | 'loi' | 'huy'
  loi: string | null; thong_bao: string | null; ket_qua: Record<string, unknown> | null
}
export interface ThamSoXuat { bang: string; tach_chua_dat: boolean; pham_vi: string }
export interface SoBanGiao { bao_cao: { bao_cao: string; ngay: string; so_ho_so: number }[]; so_ho_so: number }

export const LOAI_VIEC_BAO_CAO = 'bao_cao'
export const NHIP_HOI_MS = 1500
/** Việc xuất báo cáo thường xong trong một phút; quá ngần này mà chưa xong thì thôi hỏi (việc vẫn chạy trên máy chủ). */
export const HAN_CHO_MS = 10 * 60_000
export const CAU_QUA_HAN = 'Máy chủ chưa xuất xong sau 10 phút — đóng hộp này rồi mở lại sau để xem; báo quản trị viên nếu vẫn chưa có báo cáo.'

export const dangMo = (v: ViecTt | null) => !!v && (v.trang_thai === 'cho' || v.trang_thai === 'dang_lam')
/** Câu trạng thái của việc đang mở (chờ máy chủ nhận / đang xuất). */
export const cauViec = (v: ViecTt) => (v.trang_thai === 'cho' ? 'Đang chờ máy chủ nhận việc…' : 'Máy chủ đang xuất báo cáo…')

export const dsBaoCao = (phienId: number) => trungTam.get<BaoCaoTt[]>(`/api/v1/phien-ocr/${phienId}/bao-cao`)
export const soBanGiao = (diaBanId: number) => trungTam.get<SoBanGiao>(`/api/v1/dia-ban/${diaBanId}/ban-giao`)
export const danhDau = (id: number, ngay: string | null, ghi_chu: string) =>
  trungTam.post<{ so_ho_so: number }>(`/api/v1/bao-cao/${id}/ban-giao`, { ngay, ghi_chu })
export const boDanhDau = (id: number) => trungTam.del<{ so_ho_so: number }>(`/api/v1/bao-cao/${id}/ban-giao`)
export const taiVe = (id: number) => trungTam.blob(`/api/v1/bao-cao/${id}/tai`)

/** Xếp việc xuất báo cáo của phiên. Phiên đang có việc xuất (ai đó vừa bấm) → trả chính việc đó để theo dõi, không báo lỗi. */
export async function xuat(phienId: number, ts: ThamSoXuat): Promise<ViecTt> {
  try {
    return await trungTam.post<ViecTt>(`/api/v1/phien-ocr/${phienId}/bao-cao`, ts)
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'da_co' && e.than.hien_tai) return e.than.hien_tai as ViecTt
    throw e
  }
}

/** Việc xuất báo cáo đang chờ / đang chạy của phiên (người khác vừa bấm, hay mình đóng hộp giữa chừng); không có → null. */
export async function viecDangMo(diaBanId: number, phienId: number): Promise<ViecTt | null> {
  const ds = await trungTam.get<ViecTt[]>(`/api/v1/dia-ban/${diaBanId}/viec`, { gioi_han: 30 })
  return ds.find(v => v.loai === LOAI_VIEC_BAO_CAO && v.phien_ocr_id === phienId && dangMo(v)) ?? null
}

/** Hỏi lại việc tới khi nó không còn mở (xong / lỗi / hủy) → việc cuối. `capNhat` nhận từng lần hỏi; `conTheoDoi()` false (đóng hộp,
 *  đổi phiên) thì thôi hỏi và trả null. Quá hạn chờ → LoiApi 'qua_han'. */
export async function choViec(v: ViecTt, tc: { capNhat?: (v: ViecTt) => void; conTheoDoi?: () => boolean; ngu?: (ms: number) => Promise<void>; han?: number } = {}): Promise<ViecTt | null> {
  const ngu = tc.ngu ?? ((ms: number) => new Promise<void>(r => setTimeout(r, ms)))
  for (let da = 0; dangMo(v); da += NHIP_HOI_MS) {
    if (da >= (tc.han ?? HAN_CHO_MS)) throw new LoiApi(0, 'qua_han', CAU_QUA_HAN)
    await ngu(NHIP_HOI_MS)
    if (tc.conTheoDoi && !tc.conTheoDoi()) return null
    v = await trungTam.get<ViecTt>(`/api/v1/viec/${v.id}`)
    tc.capNhat?.(v)
  }
  return v
}

/** Giờ máy chủ (ISO, có múi giờ) → 'dd/mm/yyyy hh:mm' theo giờ của máy đang xem. */
export function gioMay(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const hai = (n: number) => String(n).padStart(2, '0')
  return `${hai(d.getDate())}/${hai(d.getMonth() + 1)}/${d.getFullYear()} ${hai(d.getHours())}:${hai(d.getMinutes())}`
}
