// Nút Lịch sử (23/11/2026, chỉ máy chủ trung tâm — trung_tam/routers/lich_su.py): kiểu dữ liệu, lời gọi và phần thuần của LichSu.vue
// (gộp trang, lọc, chữ hiển thị) cùng dấu "ô đã sửa" của trang Rà soát OCR.
import { trungTam } from '../../api/trung-tam'

export interface OLs { cot: string; ten: string; cu: string; moi: string }
export interface DongLs {
  lich_su_id: number; viec: 'them' | 'sua' | 'xoa'; ma_dong: string; ma_ho_so: string; ban_ghi_id: number | null; nhom: string
  phien_ocr_id: number | null; o: OLs[]
}
export interface LuotLs { luot: string; luc: string; email: string; ten: string; nguon: string; thiet_bi: string; cac_dong: DongLs[] }
export interface TrangLs { luot: LuotLs[]; truoc_id: number | null; duoc_sua: boolean }
export interface DongDaXoa {
  lich_su_id: number; luc: string; email: string; ten: string; nguon: string; ma_dong: string; ma_ho_so: string; ho_ten: string; o: OLs[]
}
/** Lần sửa cuối (không phải máy đọc) của một ô. */
export interface DauO { luc: string; ai: string; nguon: string; cu: string }
export type DauDong = Record<string, DauO>               // {cột: dấu}
export type DauBang = Record<string, DauDong>            // {mã dòng: {cột: dấu}}

/** Một phạm vi xem (thẻ) của LichSu.vue: dòng thời gian (`nap`) hoặc danh sách dòng đã xóa (`napXoa`). */
export interface PhamVi {
  ma: string; nhan: string
  nap?: (truocId: number | null) => Promise<TrangLs>
  napXoa?: () => Promise<{ dong: DongDaXoa[]; duoc_sua: boolean }>
  /** Nhiều dòng trong phạm vi: hiện mã dòng ở từng dòng và nút khôi phục cả lượt. */
  nhieuDong?: boolean
}
/** Các lệnh khôi phục của trang Rà soát OCR (trang khác chỉ xem: không truyền). Mỗi lệnh trả câu báo. */
export interface KhoiPhuc {
  /** Dòng của lần sửa còn trong bảng đang xem. */
  conDong(d: Pick<DongLs, 'ban_ghi_id' | 'ma_dong'>): boolean
  o(d: DongLs, cot: string[] | null, dongY: boolean): Promise<string>
  luot(luot: string): Promise<string>
  dong(lichSuId: number): Promise<string>
}

export const TEN_NGUON: Record<string, string> = {
  tay: 'Sửa tay', ocr: 'Máy đọc', gop: 'Gộp bảng', nhap_don: 'Nhập đơn', thu_hoi: 'Thu hồi', day_len: 'Đẩy dữ liệu', khoi_phuc: 'Khôi phục',
  tu_dong: 'Tự động', khac: 'Sửa thẳng máy chủ',
}
export const tenNguon = (n: string) => TEN_NGUON[n] ?? n
export const mauNguon = (n: string) => (n === 'khoi_phuc' ? 'info' : n === 'thu_hoi' || n === 'khac' ? 'warning' : 'neutral') as 'info' | 'warning' | 'neutral'
export const tenNguoi = (l: Pick<LuotLs, 'ten' | 'nguon'>) => l.ten || (l.nguon === 'ocr' ? 'Máy thợ' : 'Máy chủ')

/** '2026-11-23T08:05:09' (giờ Việt Nam) → '08:05 23/11/2026'. */
export function gioLs(luc: string): string {
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(luc)
  return m ? `${m[4]} ${m[3]}/${m[2]}/${m[1]}` : luc
}
/** Tên ô: cột Excel của bảng rà soát kèm chữ cột ('H · Họ và tên'), còn lại chỉ tên. */
export const tenO = (o: Pick<OLs, 'cot' | 'ten'>) => (/^[A-Z]{1,2}$/.test(o.cot) ? `${o.cot} · ${o.ten}` : o.ten)

/** Nối trang sau vào các lượt đang có: lượt bị cắt giữa hai trang (cùng mã) gộp lại. */
export function noiTrang(cu: LuotLs[], moi: LuotLs[]): LuotLs[] {
  const ra = cu.map(l => ({ ...l, cac_dong: [...l.cac_dong] }))
  const theoMa = new Map(ra.map(l => [l.luot, l]))
  for (const l of moi) {
    const co = theoMa.get(l.luot)
    if (co) co.cac_dong.push(...l.cac_dong)
    else ra.push(l)
  }
  return ra
}

export const TAT_CA = '(tất cả)'                        // ô chọn không nhận giá trị rỗng
export function locLuot(ds: LuotLs[], nguoi: string, nguon: string): LuotLs[] {
  return ds.filter(l => (nguoi === TAT_CA || tenNguoi(l) === nguoi) && (nguon === TAT_CA || l.nguon === nguon))
}
export function dsNguoi(ds: LuotLs[]) {
  return [{ label: 'Mọi người', value: TAT_CA }, ...[...new Set(ds.map(tenNguoi))].sort().map(t => ({ label: t, value: t }))]
}
export function dsNguon(ds: LuotLs[]) {
  return [{ label: 'Mọi nguồn', value: TAT_CA }, ...[...new Set(ds.map(l => l.nguon))].map(n => ({ label: tenNguon(n), value: n }))]
}

/** Chú thích của ô đã sửa: 'An · 08:05 23/11/2026 · cũ: NGUYỄN VĂN A'. */
export function cauDau(d: DauO): string {
  return `${d.ai || tenNguon(d.nguon)} · ${gioLs(d.luc)} · cũ: ${d.cu || '(trống)'}`
}
/** Dấu của các dòng đang hiện → {'ID|cột': chú thích} cho lưới. Trạng thái không đánh dấu (dòng nào kiểm xong cũng đổi); ghi chú là cột _gc. */
export function dauLuoi(dau: DauBang, ids: string[]): Map<string, string> {
  const ra = new Map<string, string>()
  for (const id of ids) {
    for (const [c, d] of Object.entries(dau[id] ?? {})) if (c !== 'trang_thai') ra.set(`${id}|${c === 'ghi_chu' ? '_gc' : c}`, cauDau(d))
  }
  return ra
}

// ------------------------------------------------------------------------------------------------ lời gọi
type Tham = Record<string, string | number | null>
export const lichSuPhien = (phienId: number, tham: Tham) => trungTam.get<TrangLs>(`/api/v1/phien-ocr/${phienId}/lich-su`, tham)
export const dongDaXoa = (phienId: number, bang: string) =>
  trungTam.get<{ dong: DongDaXoa[]; duoc_sua: boolean }>(`/api/v1/phien-ocr/${phienId}/dong-da-xoa`, { bang })
export const oDaSua = (phienId: number, bang: string) => trungTam.get<DauBang>(`/api/v1/phien-ocr/${phienId}/o-da-sua`, { bang })
export const khoiPhucO = (dongId: number, than: { phien_ban: number; lich_su_id: number; o: string[] | null; dong_y: boolean }) =>
  trungTam.post<{ thong_bao: string }>(`/api/v1/ra-soat-dong/${dongId}/khoi-phuc`, than)
export const khoiPhucLuot = (phienId: number, luot: string) => trungTam.post<{ thong_bao: string }>(`/api/v1/phien-ocr/${phienId}/khoi-phuc-luot`, { luot })
export const khoiPhucDong = (phienId: number, lichSuId: number) =>
  trungTam.post<{ thong_bao: string }>(`/api/v1/phien-ocr/${phienId}/khoi-phuc-dong`, { lich_su_id: lichSuId })

/** Phạm vi chỉ xem của một thửa sổ theo dõi / thẻ quy chủ / đơn đã lưu. */
export function phamViDiaBan(diaBan: number, tham: { loai: 'theo_doi' | 'quy_chu' | 'don'; ma: string; tab?: string; don_id?: number }): PhamVi[] {
  return [{ ma: tham.loai, nhan: '', nap: truoc_id => trungTam.get<TrangLs>(`/api/v1/dia-ban/${diaBan}/lich-su`, { ...tham, truoc_id }) }]
}
