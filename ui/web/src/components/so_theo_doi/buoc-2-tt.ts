// Bước 2 trên MÁY CHỦ TRUNG TÂM (trung_tam/buoc_2.py, routers/so_theo_doi.py — docs/may-chu-trung-tam.md mục 5h): thêm thửa của một
// phiên Bước 1 vào sổ theo dõi là một VIỆC máy chủ tự làm; trang xếp việc rồi hỏi lại tới khi xong (choViec của bao-cao-tt.ts).
// Thuần TS, có test Vitest (tests/buoc-2-tt.test.ts); phần hiển thị ở Buoc2TrungTam.vue.
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import type { ViecTt } from '../ra_soat_ocr/bao-cao-tt'

export interface PhienBuoc1 { ma: string; sua_luc: string }
export interface TrangThaiBuoc2 { phien: PhienBuoc1[]; viec: ViecTt | null }
export interface KetQuaBuoc2 {
  so_theo_doi: { sua: number; them: number; giu_cua_nguoi_khac: number; so_moi: boolean }
  xung_dot: { tong: number; khong_con_trong_nguon: number; cot: string[]; dong: string[][] }
}

/** Sổ một xã ~30.000 dòng: Bước 2 chạy vài phút trên máy chủ. Quá ngần này thì thôi hỏi (việc vẫn chạy). */
export const HAN_CHO_BUOC_2_MS = 20 * 60_000
export const CAU_QUA_HAN_BUOC_2 = 'Máy chủ chưa chạy xong Bước 2 sau 20 phút — đóng hộp này rồi mở lại sau để xem; báo quản trị viên nếu vẫn chưa xong.'
export const CAU_CHUA_CO_PHIEN = 'Máy chủ chưa có danh sách phân loại của phiên nào — chạy Bước 1 trước.'

const nghin = (n: number) => n.toLocaleString('vi-VN')

export const xemBuoc2 = (diaBanId: number) => trungTam.get<TrangThaiBuoc2>(`/api/v1/dia-ban/${diaBanId}/buoc-2`)

/** Xếp việc Bước 2 cho phiên `dot`. Địa bàn đang có việc Bước 2 (ai đó vừa bấm) → trả chính việc đó để theo dõi, không báo lỗi. */
export async function xepBuoc2(diaBanId: number, dot: string): Promise<ViecTt> {
  try {
    return await trungTam.post<ViecTt>(`/api/v1/dia-ban/${diaBanId}/buoc-2`, { dot })
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'da_co' && e.than.hien_tai) return e.than.hien_tai as ViecTt
    throw e
  }
}

export const cauViecBuoc2 = (v: ViecTt) => (v.trang_thai === 'cho' ? 'Đang chờ máy chủ nhận việc…' : 'Máy chủ đang chạy Bước 2…')
export const phienCuaViec = (v: ViecTt) => String((v as ViecTt & { tham_so?: { dot?: string } }).tham_so?.dot ?? '')

/** Kết quả của một việc Bước 2 đã xong, hoặc null (việc chưa xong / lỗi / kết quả không đúng dạng). */
export function ketQuaBuoc2(v: ViecTt | null): KetQuaBuoc2 | null {
  const kq = v?.trang_thai === 'xong' ? v.ket_qua as Partial<KetQuaBuoc2> | null : null
  return kq?.so_theo_doi && kq.xung_dot ? kq as KetQuaBuoc2 : null
}

/** Câu tóm tắt lần chạy: thêm bao nhiêu thửa, điền ô ở bao nhiêu dòng. */
export function cauKetQua(kq: KetQuaBuoc2): string {
  const s = kq.so_theo_doi
  if (!s.them && !s.sua) return 'Sổ đã có đủ thửa của phiên này — không thêm gì.'
  const y = []
  if (s.them) y.push(s.so_moi ? `Đã tạo sổ với ${nghin(s.them)} thửa` : `Đã thêm ${nghin(s.them)} thửa mới vào sổ`)
  if (s.sua) y.push(`${s.them ? 'điền' : 'Đã điền'} ô xã / tờ-thửa 3 cấp còn trống ở ${nghin(s.sua)} dòng`)
  return `${y.join('; ')}.`
}

/** Câu về "Xung đột nguồn" (rỗng khi không có dòng nào). */
export function cauXungDot(kq: KetQuaBuoc2): string {
  const x = kq.xung_dot
  if (!x.tong) return ''
  const khac = x.tong - x.khong_con_trong_nguon
  const y = []
  if (khac) y.push(`${nghin(khac)} ô nguồn khác sổ (sổ không tự ghi đè)`)
  if (x.khong_con_trong_nguon) y.push(`${nghin(x.khong_con_trong_nguon)} thửa của sổ không có trong phiên này`)
  return `Xung đột nguồn: ${y.join('; ')}.${x.dong.length < x.tong ? ` Bảng dưới hiện ${nghin(x.dong.length)} dòng đầu.` : ''}`
}

/** Dòng "Xung đột nguồn" (mảng theo thứ tự `cot`) → dòng cho bảng: khóa c0, c1…, kèm `id`. */
export const dongXungDot = (kq: KetQuaBuoc2) =>
  kq.xung_dot.dong.map((d, i) => ({ id: i, ...Object.fromEntries(d.map((v, j) => [`c${j}`, v])) }) as Record<string, string | number>)
