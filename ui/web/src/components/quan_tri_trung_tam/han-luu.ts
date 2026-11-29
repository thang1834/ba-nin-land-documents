// Mục Hạn lưu của trang Quản trị (BM-13, người dùng chốt 29/11/2026): Xóa theo hồ sơ (dân yêu cầu / nhập nhầm) và Xóa ảnh hồ sơ đã bàn
// giao quá 12 tháng — tuyến trung_tam/routers/quan_tri_xoa.py, chỉ quản trị viên. Máy chủ mặc định CHỈ ĐẾM (thu: true); trang chỉ gửi
// thu: false sau hai bước hỏi lại (MucHanLuu.vue). Tách khỏi component để test không cần dựng Nuxt UI (tests/han-luu.test.ts).
import { reactive } from 'vue'
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'

export interface DemHoSo {
  ho_so_tiep_nhan: number; trang_tiep_nhan: number; ho_so_ocr: number; ban_quet: number; tep_cay: number; don: number
  dong_ra_soat: number; dong_so_theo_doi: number; dong_da_lam: number; tep: number; dong_nhat_ky?: number
}
export interface HoSoBanGiao { ma: string; tep: number }

/** Tên tiếng Việt của từng số đếm (thứ tự hiện). */
export const NHAN_DEM: [keyof DemHoSo, string][] = [
  ['ho_so_tiep_nhan', 'Hồ sơ Tiếp nhận'], ['trang_tiep_nhan', 'Ảnh trang Tiếp nhận'], ['ho_so_ocr', 'Hồ sơ đã OCR'],
  ['ban_quet', 'Bản quét chờ OCR'], ['tep_cay', 'Tệp của địa bàn'], ['don', 'Đơn ĐKĐĐ'], ['dong_ra_soat', 'Dòng rà soát'],
  ['dong_so_theo_doi', 'Dòng sổ theo dõi'], ['dong_da_lam', 'Dòng danh sách đã làm'], ['tep', 'Tệp ảnh / PDF trên máy chủ'],
  ['dong_nhat_ky', 'Dòng nhật ký / lịch sử bỏ nội dung'],
]

export function coGi(d: DemHoSo | null): boolean {
  return !!d && NHAN_DEM.some(([k]) => (d[k] ?? 0) > 0)
}

/** Bước hai của hộp hỏi Xóa theo hồ sơ: phải gõ lại đúng mã (bỏ khoảng trắng hai đầu). */
export function goDungMa(go: string, ma: string): boolean {
  return !!ma.trim() && go.trim() === ma.trim()
}

export function taoHanLuu() {
  const tt = reactive({
    dang: false, loi: '', xong: '',
    ma: '', lyDo: '', dem: null as DemHoSo | null, maDaXem: '',
    banGiao: null as HoSoBanGiao[] | null, thang: 12,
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
    const kq = await goi(() => trungTam.post<{ thang: number; ho_so: HoSoBanGiao[] }>(
      `/api/v1/quan-tri/dia-ban/${diaBanId}/xoa-anh-ban-giao`, { thu: true }))
    tt.banGiao = kq?.ho_so ?? null
    if (kq) tt.thang = kq.thang
  }

  async function xoaBanGiao(diaBanId: number): Promise<boolean> {
    const kq = await goi(() => trungTam.post<{ cau: string }>(`/api/v1/quan-tri/dia-ban/${diaBanId}/xoa-anh-ban-giao`, { thu: false }))
    if (!kq) return false
    tt.xong = kq.cau
    tt.banGiao = null
    return true
  }

  return { tt, xemHoSo, xoaHoSo, xemBanGiao, xoaBanGiao }
}
