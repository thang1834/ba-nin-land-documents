// Mục Hạn lưu của trang Quản trị (BM-13, người dùng chốt 29/11/2026): Xóa theo hồ sơ (dân yêu cầu / nhập nhầm) và Xóa ảnh hồ sơ đã bàn
// giao quá 12 tháng — tuyến trung_tam/routers/quan_tri_xoa.py, chỉ quản trị viên. Máy chủ mặc định CHỈ ĐẾM (thu: true); trang chỉ gửi
// thu: false sau hai bước hỏi lại (MucHanLuu.vue). Tách khỏi component để test không cần dựng Nuxt UI (tests/han-luu.test.ts).
import { reactive } from 'vue'
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'

export interface DemHoSo {
  ho_so_tiep_nhan: number; trang_tiep_nhan: number; ho_so_ocr: number; ban_quet: number; tep_cay: number; don: number
  dong_ra_soat: number; dong_so_theo_doi: number; dong_da_lam: number; tep: number; dong_nhat_ky?: number; don_mo?: number
  dong_so_chung?: number
}
export interface HoSoBanGiao { ma: string; tep: number }
/** Lý do máy chủ bỏ qua hồ sơ khi xóa ảnh đã bàn giao → số hồ sơ. */
export type BoQua = Partial<Record<'khong_drive' | 'chua_len_drive' | 'dang_ocr', number>>

/** Khóa nhãn của từng số đếm (thứ tự hiện; MucHanLuu.vue gọi chu() trong template nên đổi ngôn ngữ vẽ lại). */
export const NHAN_DEM: [keyof DemHoSo, KhoaChu][] = [
  ['ho_so_tiep_nhan', 'qthl.dem_ho_so_tiep_nhan'], ['trang_tiep_nhan', 'qthl.dem_trang_tiep_nhan'],
  ['ho_so_ocr', 'qthl.dem_ho_so_ocr'], ['ban_quet', 'qthl.dem_ban_quet'], ['tep_cay', 'qthl.dem_tep_cay'],
  ['don', 'qthl.dem_don'], ['don_mo', 'qthl.dem_don_mo'], ['dong_ra_soat', 'qthl.dem_dong_ra_soat'],
  ['dong_so_theo_doi', 'qthl.dem_dong_so_theo_doi'], ['dong_so_chung', 'qthl.dem_dong_so_chung'],
  ['dong_da_lam', 'qthl.dem_dong_da_lam'], ['tep', 'qthl.dem_tep'], ['dong_nhat_ky', 'qthl.dem_dong_nhat_ky'],
]

export function coGi(d: DemHoSo | null): boolean {
  return !!d && NHAN_DEM.some(([k]) => (d[k] ?? 0) > 0)
}

/** Câu cho các hồ sơ máy chủ bỏ qua (không xóa) — '' khi không bỏ qua hồ sơ nào. */
export function cauBoQua(bo: BoQua): string {
  if (bo.khong_drive) return chu('qthl.bo_qua_khong_drive', { so: bo.khong_drive })
  const phan = [
    bo.chua_len_drive ? chu('qthl.bo_qua_chua_len_drive', { so: bo.chua_len_drive }) : '',
    bo.dang_ocr ? chu('qthl.bo_qua_dang_ocr', { so: bo.dang_ocr }) : '',
  ].filter(Boolean)
  return phan.length ? chu('qthl.bo_qua', { ds: phan.join(', ') }) : ''
}

/** Câu kết quả xóa máy chủ trả (routers/quan_tri_xoa — #1046 đợt 86): mã hồ sơ giữ nguyên, số định dạng theo
 *  ngôn ngữ, câu lạ/mới hiện nguyên văn. tt.xong giữ câu gốc, trang hiện qua hàm này nên đổi ngôn ngữ vẽ lại. */
export function nhanCauXoaHanLuu(v: string | null | undefined): string {
  if (!v) return ''
  const drive = 'Bản trên Drive (kho tệp, sao lưu) và trong data/ của máy quản trị không bị xóa — xóa tay nếu cần.'
  let m = v.match(/^Đã xóa dữ liệu cá nhân của hồ sơ "(.+)" trên máy chủ \((\d+) tệp\)\.(?: (\d+) tệp còn hồ sơ \/ địa bàn khác dùng nên giữ\.)? (.+)$/)
  if (m && m[4] === drive)
    return chu('qthl.cau_da_xoa_ho_so', { ma: m[1]!, so: dinhDangSo(Number(m[2])),
      giu: m[3] ? chu('qthl.cau_tep_giu', { so: dinhDangSo(Number(m[3])) }) : '', drive: chu('qthl.cau_drive') })
  m = v.match(/^Đã xóa (\d+) tệp của (\d+) hồ sơ trên máy chủ\. (.+)$/)
  if (m && m[3] === drive)
    return chu('qthl.cau_da_xoa_anh', { so: dinhDangSo(Number(m[1])), ho_so: dinhDangSo(Number(m[2])), drive: chu('qthl.cau_drive') })
  return v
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
      tt.loi = e instanceof LoiApi ? e.loi : chu('qthl.loi_khong_goi')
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
