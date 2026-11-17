// Nguồn số liệu của trang Tiến độ (pages/tien_do.vue): giao diện trên máy gọi máy chủ giao diện (/api/tien-do/… —
// ui/api/routers/tien_do.py, số tính từ file dưới data/); bản web / app Bá Nin 0.7.0 không có máy chủ đó nên gọi máy chủ trung tâm
// (/api/v1/… — trung_tam/routers/tien_do.py, số tính từ CSDL), CÙNG KHUÔN trả lời nên trang không phải rẽ nhánh khi vẽ.
// Bản web (17/11/2026): ô số, thanh, đủ năm tab — Quy chủ và phân loại / Hồ sơ OCR theo thôn / Theo thời gian (mốc chụp hàng ngày nằm
// ở bảng tien_do_moc của máy chủ) / Báo cáo ngày (file BÁO CÁO CÔNG VIỆC trong cây tệp của địa bàn trên máy chủ —
// trung_tam/routers/tien_do_bao_cao_ngay.py) / Mọi địa bàn. Máy chủ trung tâm không nhớ đệm nên không cần `lam_moi` của nút Đọc lại.
import { api, LoiApi } from '../../api/client'
import { laWeb } from '../../api/la-web'
import { trangThai } from '../../api/trang-thai'
import { trungTam } from '../../api/trung-tam'
import { web } from '../../api/web'

const thamLamMoi = (lamMoi: string) => (lamMoi ? { lam_moi: lamMoi } : undefined)

/** Bản web: id trên máy chủ trung tâm của địa bàn đang chọn; không còn trong danh sách được cấp → lỗi kèm câu. */
function idDiaBan(): number {
  const id = web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)?.id
  if (id === undefined) throw new LoiApi(404, 'khong_co', 'Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại.')
  return id
}

export const tienDo = {
  /** Địa bàn đang chọn: ô số, thanh, tab Quy chủ và tab Hồ sơ OCR. */
  async diaBan<T>(lamMoi = ''): Promise<T> {
    if (!laWeb()) return api.get<T>('/api/tien-do/dia-ban', thamLamMoi(lamMoi))
    return trungTam.get<T>(`/api/v1/dia-ban/${idDiaBan()}/tien-do`)
  },
  /** Bảng Mọi địa bàn (bản web: các địa bàn tài khoản được cấp). */
  tongQuan<T>(lamMoi = ''): Promise<T> {
    return laWeb() ? trungTam.get<T>('/api/v1/tien-do/tong-quan') : api.get<T>('/api/tien-do/tong-quan', thamLamMoi(lamMoi))
  },
  /** Tab Theo thời gian của địa bàn đang chọn: sự kiện theo tuần / tháng + mốc chụp hàng ngày. */
  async theoThoiGian<T>(ky: string): Promise<T> {
    if (!laWeb()) return api.get<T>('/api/tien-do/theo-thoi-gian', { ky })
    return trungTam.get<T>(`/api/v1/dia-ban/${idDiaBan()}/tien-do/theo-thoi-gian`, { ky })
  },
  /** Chụp mốc hôm nay (bản trên máy: mọi địa bàn trong data/; bản web: các địa bàn tài khoản được xem). */
  chupMoc(): Promise<unknown> {
    return laWeb() ? trungTam.post('/api/v1/tien-do/moc') : api.post('/api/tien-do/moc')
  },
}

/** Tab Báo cáo ngày (components/tien_do/BaoCaoNgay.vue): `duoi` là phần sau /bao-cao-ngay/ — bản trên máy /api/bao-cao-ngay/… (8501), bản
 *  web /api/v1/dia-ban/{id}/bao-cao-ngay/… (máy chủ trung tâm), cùng khuôn trả lời. */
export const baoCaoNgay = {
  async get<T>(duoi: string): Promise<T> {
    return laWeb() ? trungTam.get<T>(duongBaoCaoNgay(duoi)) : api.get<T>(`/api/bao-cao-ngay/${duoi}`)
  },
  async post<T>(duoi: string): Promise<T> {
    return laWeb() ? trungTam.post<T>(duongBaoCaoNgay(duoi)) : api.post<T>(`/api/bao-cao-ngay/${duoi}`)
  },
  async put<T>(duoi: string, than: unknown): Promise<T> {
    return laWeb() ? trungTam.put<T>(duongBaoCaoNgay(duoi), than) : api.put<T>(`/api/bao-cao-ngay/${duoi}`, than)
  },
  /** ⬇ Tải file báo cáo (tên máy chủ đặt: BAO_CAO_CONG_VIEC.xlsx). */
  async taiFile(): Promise<void> {
    if (laWeb()) await trungTam.taiFile(duongBaoCaoNgay('tai-file'), 'BAO_CAO_CONG_VIEC.xlsx')
    else await api.taiFile('/api/bao-cao-ngay/tai-file', 'BAO_CAO_CONG_VIEC.xlsx')
  },
}

function duongBaoCaoNgay(duoi: string) {
  return `/api/v1/dia-ban/${idDiaBan()}/bao-cao-ngay/${duoi}`
}
