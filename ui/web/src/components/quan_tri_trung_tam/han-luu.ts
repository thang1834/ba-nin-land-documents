// Mục Hạn lưu của trang Quản trị (BM-13, người dùng chốt 29/11/2026): Xóa theo hồ sơ (dân yêu cầu / nhập nhầm) và Xóa ảnh hồ sơ đã bàn
// giao quá 12 tháng — tuyến trung_tam/routers/quan_tri_xoa.py, chỉ quản trị viên. Máy chủ mặc định CHỈ ĐẾM (thu: true); trang chỉ gửi
// thu: false sau hai bước hỏi lại (MucHanLuu.vue). Tách khỏi component để test không cần dựng Nuxt UI (tests/han-luu.test.ts).
import { reactive } from 'vue'
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'

export interface DemHoSo {
  ho_so_tiep_nhan: number; trang_tiep_nhan: number; ho_so_ocr: number; ban_quet: number; tep_cay: number; don: number
  dong_ra_soat: number; dong_so_theo_doi: number; dong_da_lam: number; tep: number; dong_nhat_ky?: number; don_mo?: number
  dong_so_chung?: number
}
export interface HoSoBanGiao { ma: string; tep: number }
/** Lý do máy chủ bỏ qua hồ sơ khi xóa ảnh đã bàn giao → số hồ sơ. */
export type BoQua = Partial<Record<'khong_drive' | 'chua_len_drive' | 'dang_ocr', number>>

/** Tên tiếng Việt của từng số đếm (thứ tự hiện). */
export const NHAN_DEM: [keyof DemHoSo, string][] = [
  ['ho_so_tiep_nhan', 'Hồ sơ Tiếp nhận'], ['trang_tiep_nhan', 'Ảnh trang Tiếp nhận'], ['ho_so_ocr', 'Hồ sơ đã OCR'],
  ['ban_quet', 'Bản quét chờ OCR'], ['tep_cay', 'Tệp của địa bàn'], ['don', 'Đơn ĐKĐĐ'], ['don_mo', 'Đơn đang mở'],
  ['dong_ra_soat', 'Dòng rà soát'], ['dong_so_theo_doi', 'Dòng sổ theo dõi'],
  ['dong_so_chung', 'Dòng sổ ghi cả mã khác (chỉ bỏ mã này)'], ['dong_da_lam', 'Dòng danh sách đã làm'],
  ['tep', 'Tệp ảnh / PDF trên máy chủ'], ['dong_nhat_ky', 'Dòng nhật ký / lịch sử bỏ nội dung'],
]

export function coGi(d: DemHoSo | null): boolean {
  return !!d && NHAN_DEM.some(([k]) => (d[k] ?? 0) > 0)
}

/** Câu cho các hồ sơ máy chủ bỏ qua (không xóa) — '' khi không bỏ qua hồ sơ nào. */
export function cauBoQua(bo: BoQua): string {
  if (bo.khong_drive) return `Máy chủ không có Drive giữ bản gốc — không xóa ảnh nào (${bo.khong_drive} hồ sơ quá hạn).`
  const phan = [
    bo.chua_len_drive ? `${bo.chua_len_drive} hồ sơ có tệp chưa lên Drive` : '',
    bo.dang_ocr ? `${bo.dang_ocr} hồ sơ đang có việc OCR` : '',
  ].filter(Boolean)
  return phan.length ? `Bỏ qua: ${phan.join(', ')}.` : ''
}

/** Bước hai của hộp hỏi Xóa theo hồ sơ: phải gõ lại đúng mã (bỏ khoảng trắng hai đầu). */
export function goDungMa(go: string, ma: string): boolean {
  return !!ma.trim() && go.trim() === ma.trim()
}

export function taoHanLuu() {
  const tt = reactive({
    dang: false, loi: '', xong: '',
    ma: '', lyDo: '', dem: null as DemHoSo | null, maDaXem: '',
    banGiao: null as HoSoBanGiao[] | null, thang: 12, boQua: '',
  })

  async function goi<T>(lam: () => Promise<T>): Promise<T | null> {
    tt.dang = true
    tt.loi = ''
    try {
      return await lam()
    } catch (e) {
      tt.loi = e instanceof LoiApi ? e.loi : 'Không gọi được máy chủ trung tâm — thử lại.'
      return null
    } finally {
      tt.dang = false
    }
  }

  /** Xem trước (máy chủ chỉ đếm, không ghi gì). */
  async function xemHoSo(diaBanId: number) {
    tt.xong = ''
    const ma = tt.ma.trim()
    const kq = await goi(() => trungTam.post<{ ma: string; dem: DemHoSo }>(`/api/v1/quan-tri/dia-ban/${diaBanId}/xoa-ho-so`,
      { ma, ly_do: tt.lyDo.trim() || 'xem trước', thu: true }))
    tt.dem = kq?.dem ?? null
    tt.maDaXem = kq ? ma : ''
  }

  async function xoaHoSo(diaBanId: number): Promise<boolean> {
    const kq = await goi(() => trungTam.post<{ cau: string }>(`/api/v1/quan-tri/dia-ban/${diaBanId}/xoa-ho-so`,
      { ma: tt.maDaXem, ly_do: tt.lyDo.trim(), thu: false }))
    if (!kq) return false
    tt.xong = kq.cau
    tt.dem = null
    tt.maDaXem = ''
    return true
  }

  async function xemBanGiao(diaBanId: number) {
    tt.xong = ''
    const kq = await goi(() => trungTam.post<{ thang: number; ho_so: HoSoBanGiao[]; bo_qua?: BoQua }>(
      `/api/v1/quan-tri/dia-ban/${diaBanId}/xoa-anh-ban-giao`, { thu: true }))
    tt.banGiao = kq?.ho_so ?? null
    tt.boQua = kq ? cauBoQua(kq.bo_qua ?? {}) : ''
    if (kq) tt.thang = kq.thang
  }

  async function xoaBanGiao(diaBanId: number): Promise<boolean> {
    const kq = await goi(() => trungTam.post<{ cau: string }>(`/api/v1/quan-tri/dia-ban/${diaBanId}/xoa-anh-ban-giao`, { thu: false }))
    if (!kq) return false
    tt.xong = kq.cau
    tt.banGiao = null
    tt.boQua = ''
    return true
  }

  return { tt, xemHoSo, xoaHoSo, xemBanGiao, xoaBanGiao }
}
