// Nguồn số liệu của trang Tiến độ (pages/tien_do.vue): máy chủ trung tâm (/api/v1/… — trung_tam/routers/tien_do.py, số tính từ CSDL).
// 17/11/2026: ô số, thanh, đủ năm tab — Quy chủ và phân loại / Hồ sơ OCR theo thôn / Theo thời gian (mốc chụp hàng ngày nằm ở bảng
// tien_do_moc của máy chủ) / Báo cáo ngày (file BÁO CÁO CÔNG VIỆC trong cây tệp của địa bàn trên máy chủ —
// trung_tam/routers/tien_do_bao_cao_ngay.py) / Mọi địa bàn. Máy chủ trung tâm không nhớ đệm nên không có `lam_moi` của nút Đọc lại.
// Tự nạp lại khi việc ở máy thợ xong / có báo cáo, bàn giao, Bước 1, quy chủ… — tuNapLai nghe luồng sự kiện của máy chủ
// (GET /api/v1/su-kien, từ su_kien_id của lần đọc địa bàn) như trang Bản đồ / Rà soát OCR / Sổ theo dõi, gom sự kiện dồn dập thành một
// lần nạp.
import { LoiApi } from '../../api/client'
import { trangThai } from '../../api/trang-thai'
import { ngheSuKien, type SuKien, trungTam } from '../../api/trung-tam'
import { web } from '../../api/web'
import { chu } from '../../ngon-ngu'

/** Id trên máy chủ trung tâm của địa bàn đang chọn; không còn trong danh sách được cấp → lỗi kèm câu. */
export function idDiaBan(): number {
  const id = web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)?.id
  if (id === undefined) throw new LoiApi(404, 'khong_co', chu('td.khong_co_dia_ban_day'))
  return id
}

export const tienDo = {
  /** Địa bàn đang chọn: ô số, thanh, tab Quy chủ và tab Hồ sơ OCR. */
  async diaBan<T>(): Promise<T> {
    return trungTam.get<T>(`/api/v1/dia-ban/${idDiaBan()}/tien-do`)
  },
  /** Bảng Mọi địa bàn (các địa bàn tài khoản được cấp). */
  tongQuan<T>(): Promise<T> {
    return trungTam.get<T>('/api/v1/tien-do/tong-quan')
  },
  /** Tab Theo thời gian của địa bàn đang chọn: sự kiện theo tuần / tháng + mốc chụp hàng ngày. */
  async theoThoiGian<T>(ky: string): Promise<T> {
    return trungTam.get<T>(`/api/v1/dia-ban/${idDiaBan()}/tien-do/theo-thoi-gian`, { ky })
  },
  /** Chụp mốc hôm nay (các địa bàn tài khoản được xem). */
  chupMoc(): Promise<unknown> {
    return trungTam.post('/api/v1/tien-do/moc')
  },
}

/** Tab Báo cáo ngày (components/tien_do/BaoCaoNgay.vue): `duoi` là phần sau /api/v1/dia-ban/{id}/bao-cao-ngay/ (máy chủ trung tâm). */
export const baoCaoNgay = {
  async get<T>(duoi: string): Promise<T> {
    return trungTam.get<T>(duongBaoCaoNgay(duoi))
  },
  async post<T>(duoi: string, than?: unknown): Promise<T> {
    return trungTam.post<T>(duongBaoCaoNgay(duoi), than)
  },
  async put<T>(duoi: string, than: unknown): Promise<T> {
    return trungTam.put<T>(duongBaoCaoNgay(duoi), than)
  },
  /** Bỏ quyền xem Google Sheet của một Gmail (DELETE …/chia-se?email=). */
  async boChiaSe<T>(email: string): Promise<T> {
    return trungTam.del<T>(duongBaoCaoNgay('chia-se'), { email })
  },
  /** ⬇ Tải file báo cáo (tên máy chủ đặt: BAO_CAO_CONG_VIEC.xlsx). */
  async taiFile(): Promise<void> {
    await trungTam.taiFile(duongBaoCaoNgay('tai-file'), 'BAO_CAO_CONG_VIEC.xlsx')
  },
}

function duongBaoCaoNgay(duoi: string) {
  return `/api/v1/dia-ban/${idDiaBan()}/bao-cao-ngay/${duoi}`
}

// ------------------------------------------------------------------------------------------------ tự nạp lại
/** Đối tượng sự kiện làm đổi số của trang (trung_tam/routers/tien_do.py đọc các bảng này): Bước 1 / bản đồ đẩy lên hoặc máy thợ chạy
 *  xong (ban_do), quy chủ, báo cáo Bước 5, sổ bàn giao, sổ theo dõi (đẩy lên / sửa ô), hồ sơ quét, kết quả OCR của phiên, bảng / dòng rà
 *  soát, khai báo thôn / địa bàn. */
export const DOI_TUONG_TIEN_DO: ReadonlySet<string> = new Set(['ban_do', 'quy_chu', 'bao_cao', 'ban_giao', 'theo_doi', 'theo_doi_thua',
  'ho_so_quet', 'ho_so_phien', 'ra_soat_bang', 'ra_soat_dong', 'thon', 'dia_ban'])
const VIEC_KET_THUC = new Set(['xong', 'loi', 'huy'])
/** Gom: sự kiện đầu hẹn một lần nạp sau GOM_MS, sự kiện tới trong lúc chờ / lúc đang nạp chỉ thêm (nhiều nhất) một lần nạp sau đó. */
export const GOM_MS = 5000

/** Sự kiện `sk` có làm đổi số Tiến độ của địa bàn `diaBanId` không — việc ('viec') chỉ tính lúc kết thúc (xong / lỗi / hủy), không tính
 *  các lần báo phần trăm giữa chừng. */
export function doiTienDo(sk: SuKien, diaBanId: number): boolean {
  if (sk.dia_ban_id !== diaBanId) return false
  if (sk.doi_tuong === 'viec') return VIEC_KET_THUC.has(String(sk.du_lieu?.trang_thai ?? ''))
  return DOI_TUONG_TIEN_DO.has(sk.doi_tuong)
}

export interface TuyChonTuNap {
  gomMs?: number
  /** Thay ngheSuKien (test). */
  nghe?: (tu: number, nhan: (sk: SuKien) => void) => () => void
  /** Trang đang hiện trên màn hình? Mặc định theo document.visibilityState — thẻ trình duyệt ẩn thì hoãn tới lúc hiện lại. */
  hien?: () => boolean
}

/** Nghe sự kiện của địa bàn `diaBanId` từ sau sự kiện `tu` (su_kien_id của lần đọc địa bàn) và gọi `nap` khi số có thể đã đổi — gom lại,
 *  không nạp chồng (đang nạp thì nạp thêm một lần sau khi xong), thẻ ẩn thì nạp khi hiện lại. → hàm dừng (rời trang, đổi địa bàn). */
export function tuNapLai(tu: number, diaBanId: number, nap: () => Promise<void>, tc: TuyChonTuNap = {}): () => void {
  const gom = tc.gomMs ?? GOM_MS
  const hien = tc.hien ?? (() => typeof document === 'undefined' || document.visibilityState !== 'hidden')
  let hen: ReturnType<typeof setTimeout> | undefined
  let dangNap = false, con = false, dung = false
  async function chay() {
    hen = undefined
    if (dung) return
    if (!hien()) { con = true; return }
    dangNap = true
    con = false
    try {
      await nap()
    } catch { /* lỗi đọc đã hiện trên trang; lần sự kiện sau thử lại */ } finally {
      dangNap = false
    }
    if (con && !dung) henNap()
  }
  function henNap() {
    if (dangNap) { con = true; return }
    if (hen === undefined) hen = setTimeout(() => { void chay() }, gom)
  }
  const khiHien = () => { if (con && hien()) henNap() }
  if (typeof document !== 'undefined') document.addEventListener('visibilitychange', khiHien)
  const dungNghe = (tc.nghe ?? ngheSuKien)(tu, sk => { if (doiTienDo(sk, diaBanId)) henNap() })
  return () => {
    dung = true
    clearTimeout(hen)
    if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', khiHien)
    dungNghe()
  }
}
