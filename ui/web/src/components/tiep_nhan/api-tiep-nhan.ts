// Lời gọi máy chủ trung tâm của trang Tiếp nhận (TiepNhanTrungTam.vue; tách ra 29/11/2026, UX-5): mỗi tuyến một hàm mỏng — đường, thân
// đúng như trang gửi trước đây (trung_tam/routers/tiep_nhan.py + tripod.py, docs/may-chu-trung-tam.md mục 5m). Không giữ trạng thái; trang
// lo khóa nút, đọc lại danh sách, báo lỗi. Hỏi điện thoại tripod: dung-tripod.ts; mã ghép: HopGhepDienThoai.vue.
import { trungTam } from '../../api/trung-tam'
import type { Diem } from './cham-anh'
import { duongAnhTrang, type DsTt, type HoSoTt, type KetQuaChuyen, type TrangTt } from './trung-tam'

const hs = (id: number) => `/api/v1/tiep-nhan/${id}`
const db = (id: number | null | undefined) => `/api/v1/dia-ban/${id}/tiep-nhan`
export type ViecTrang = 'doi_loai' | 'len' | 'xuong'

export const apiTiepNhan = {
  /** Danh sách hồ sơ của một ngày (`ngay` = 'hom-nay' hoặc yyyy-mm-dd), lọc người làm. */
  ds: (diaBan: number, ngay: string, nguoi: string | undefined) => trungTam.get<DsTt>(db(diaBan), { ngay, nguoi }),
  /** Tìm hồ sơ theo mã trên mọi ngày. */
  tim: (diaBan: number | null | undefined, tu: string, nguoi: string | undefined) =>
    trungTam.get<{ ho_so: HoSoTt[] }>(`${db(diaBan)}/tim`, { tu, nguoi }),
  /** Ảnh một trang (nhị phân — thẻ ảnh không gửi được Authorization). */
  anh: (h: HoSoTt, t: TrangTt, chuaNan = false) => trungTam.blob(duongAnhTrang(h.id, t, 1600, chuaNan)),
  luuMa: (h: HoSoTt, ma: string) => trungTam.put(`${hs(h.id)}/ma`, { ma, rev: h.rev, boi: 'tay' }),
  xoay: (h: HoSoTt, t: TrangTt, d: number) => trungTam.post(`${hs(h.id)}/trang/${t.id}/xoay`, { do: d, rev: h.rev }),
  suaTrang: (h: HoSoTt, t: TrangTt, viec: ViecTrang) => trungTam.post(`${hs(h.id)}/trang/${t.id}/sua`, { viec, rev: h.rev }),
  doiNhom: (h: HoSoTt) => trungTam.post(`${hs(h.id)}/doi-nhom`, { rev: h.rev }),
  /** Đọc lại mã chỉ trong vùng khoanh trên bìa (RapidOCR của máy chủ). */
  docVung: (h: HoSoTt, t: TrangTt, vung: [number, number, number, number] | Diem[]) =>
    trungTam.post<{ ma: string; ung_vien: string[] }>(`${hs(h.id)}/trang/${t.id}/doc-vung`, { vung }),
  /** Nắn phẳng theo 4 góc; null = lấy lại ảnh gốc. */
  nan: (h: HoSoTt, t: TrangTt, goc: Diem[] | null) => trungTam.post(`${hs(h.id)}/trang/${t.id}/nan`, { goc, rev: h.rev }),
  /** Thay / thêm trang bằng file (multipart — trang dựng FormData). */
  guiTrang: (h: HoSoTt, form: FormData) => trungTam.guiForm<{ trang: { id: number } }>(`${hs(h.id)}/trang`, form),
  huy: (h: HoSoTt) => trungTam.del(hs(h.id)),
  xoaTrang: (h: HoSoTt, t: TrangTt) => trungTam.del(`${hs(h.id)}/trang/${t.id}`),
  thuHoi: (h: HoSoTt) => trungTam.post<HoSoTt>(`${hs(h.id)}/thu-hoi`, { rev: h.rev }),
  donAnh: (diaBan: number | null | undefined) => trungTam.post<{ ho_so: number; trang: number }>(`${db(diaBan)}/don-anh`, {}),
  chuyen: (diaBan: number | null | undefined, ngay: string, caChuaKiem: boolean, nguoi: string | undefined) =>
    trungTam.post<KetQuaChuyen>(`${db(diaBan)}/chuyen`, { ngay, ca_chua_kiem: caChuaKiem, ...(nguoi ? { nguoi: Number(nguoi) } : {}) }),
  /** Hồ sơ mới (chụp tripod vào đó). */
  taoHoSo: (diaBan: number | null | undefined, thon: string) => trungTam.post<HoSoTt>(db(diaBan), { thon }),
  /** Điện thoại tripod chụp một trang vào hồ sơ; `thay` = id trang chụp lại. */
  chupTripod: (diaBan: number | null | undefined, h: HoSoTt, loai: string, thay: number | null) =>
    trungTam.post<{ trang: TrangTt; anh_goc: { rong: number; cao: number; kieu: string } }>(
      `/api/v1/dia-ban/${diaBan}/tripod/chup`, { kieu: 'ho_so', ho_so_id: h.id, loai, thay }),
}
