// Báo cáo Bước 5 và bàn giao trên MÁY CHỦ TRUNG TÂM (trung_tam/routers/bao_cao.py, viec.py, so_sach.py — docs/may-chu-trung-tam.md mục
// 5e–5g): xuất báo cáo là một VIỆC máy chủ tự làm (máy làm việc `banin-tho`), trang xếp việc rồi hỏi lại tới khi xong. Thuần TS, có
// test Vitest (tests/bao-cao-tt.test.ts); phần hiển thị ở BaoCaoTrungTam.vue.
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import { ngayVn } from '../chay_buoc/bao-cao'

export interface BanGiaoTt { ngay: string; ghi_chu: string; so_ho_so: number }
export interface BaoCaoTt {
  id: number; ten: string; tao_luc: string; so_dong: number | null; so_ho_so: number; chua_dat_chuan: number | null
  dat_kiem_cong_thuc: boolean | null; pham_vi: string | null; ban_giao: BanGiaoTt | null
  thong_bao?: { ten: string; so_ho_so: number | null; so: number[] } | null      // Thông báo kết quả đăng ký xuất kèm (16/11/2026)
}
export interface ViecTt {
  id: number; loai: string; phien_ocr_id: number | null; trang_thai: 'cho' | 'dang_lam' | 'xong' | 'loi' | 'huy'
  loi: string | null; thong_bao: string | null; ket_qua: Record<string, unknown> | null
}
export interface ThamSoXuat {
  bang: string; tach_chua_dat: boolean; pham_vi: string
  thong_bao?: boolean; tb_so_dau?: number | null; tb_ngay?: string | null      // Thông báo kết quả đăng ký (phiên đơn ĐKĐĐ, 16/11/2026)
}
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
export const taiThongBao = (id: number) => trungTam.blob(`/api/v1/bao-cao/${id}/thong-bao`)

// ---- hồ sơ của bảng đối chiếu với sổ bàn giao (16/11/2026 — như thẻ Tiến độ rà soát của Bước 5 trên máy, thêm danh sách từng hồ sơ)
export type TinhTrangBg = 'da_ban_giao' | 'sua_sau_ban_giao' | 'cho_ban_giao' | 'chua_kiem' | 'loai_bo'
export interface HoSoBg {
  ma: string; so_dong: number; da_kiem: number; loai_bo: number; chua_kiem: number; tinh_trang: TinhTrangBg
  bao_cao: string; ngay: string; ghi_chu: string
}
export interface TongBg { ho_so: number; ho_so_chua_kiem_het: number; da_ban_giao: number; cho_ban_giao: number; sua_sau_ban_giao: number; ma_sua: string[] }
export interface BanGiaoPhien { bang: string; ho_so: HoSoBg[]; tong: TongBg }
export const banGiaoPhien = (phienId: number, bang: string) =>
  trungTam.get<BanGiaoPhien>(`/api/v1/phien-ocr/${phienId}/ban-giao`, { bang: bang || undefined })

export const NHAN_TINH_TRANG: Record<TinhTrangBg, string> = {
  da_ban_giao: 'Đã bàn giao', sua_sau_ban_giao: 'Sửa sau bàn giao', cho_ban_giao: 'Chờ bàn giao', chua_kiem: 'Chưa kiểm', loai_bo: 'Loại bỏ',
}
/** Màu nhãn tình trạng (màu của Nuxt UI). */
export const MAU_TINH_TRANG: Record<TinhTrangBg, 'success' | 'warning' | 'info' | 'neutral'> = {
  da_ban_giao: 'success', sua_sau_ban_giao: 'warning', cho_ban_giao: 'info', chua_kiem: 'neutral', loai_bo: 'neutral',
}
const so = (n: number) => n.toLocaleString('vi-VN')
/** "2 đã kiểm · 1 chưa kiểm · 1 loại bỏ" — chỉ phần có dòng. */
export const cauDongHoSo = (h: HoSoBg) =>
  [[h.da_kiem, 'đã kiểm'], [h.chua_kiem, 'chưa kiểm'], [h.loai_bo, 'loại bỏ']].filter(x => x[0]).map(x => `${so(Number(x[0]))} ${x[1]}`).join(' · ')
/** Câu cảnh báo hồ sơ đã bàn giao bị sửa sau đó (cùng chữ với form Bước 5 trên máy). */
export const cauSuaSauBanGiao = (t: TongBg) =>
  `${so(t.sua_sau_ban_giao)} hồ sơ đã bàn giao bị sửa sau đó trong bảng rà soát (${t.ma_sua.slice(0, 10).join(', ')}${t.ma_sua.length > 10 || t.sua_sau_ban_giao > t.ma_sua.length ? '…' : ''}) — chọn Phạm vi "Chỉ hồ sơ sửa sau bàn giao" để xuất bản bổ sung.`
/** Ngày bàn giao của hồ sơ theo kiểu Việt Nam ('' khi chưa bàn giao). */
export const ngayBanGiao = (h: HoSoBg) => ngayVn(h.ngay)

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
