// Nguồn số liệu của trang Tiến độ (pages/tien_do.vue): giao diện trên máy gọi máy chủ giao diện (/api/tien-do/… —
// ui/api/routers/tien_do.py, số tính từ file dưới data/); bản web / app Bá Nin 0.7.0 không có máy chủ đó nên gọi máy chủ trung tâm
// (/api/v1/… — trung_tam/routers/tien_do.py, số tính từ CSDL), CÙNG KHUÔN trả lời nên trang không phải rẽ nhánh khi vẽ.
// Bản web mới có phần số liệu (17/11/2026): tab Theo thời gian (mốc chụp hàng ngày) và tab Báo cáo ngày chỉ ở giao diện trên máy; máy
// chủ trung tâm không nhớ đệm nên không cần `lam_moi` của nút Đọc lại.
import { api, LoiApi } from '../../api/client'
import { laWeb } from '../../api/la-web'
import { trangThai } from '../../api/trang-thai'
import { trungTam } from '../../api/trung-tam'
import { web } from '../../api/web'

/** Tab chưa có trên bản web — trang ẩn hẳn (không để tab bấm vào ra lỗi). */
export const TAB_CHI_TREN_MAY: readonly string[] = ['thoi_gian', 'bao_cao_ngay']

/** Tab của trang ở bản đang chạy: bản web bỏ các tab chỉ có trên máy. */
export function tabCuaBan<T extends { value: string }>(ds: T[]): T[] {
  return laWeb() ? ds.filter(t => !TAB_CHI_TREN_MAY.includes(t.value)) : ds
}

const thamLamMoi = (lamMoi: string) => (lamMoi ? { lam_moi: lamMoi } : undefined)

export const tienDo = {
  /** Địa bàn đang chọn: ô số, thanh, tab Quy chủ và tab Hồ sơ OCR. */
  diaBan<T>(lamMoi = ''): Promise<T> {
    if (!laWeb()) return api.get<T>('/api/tien-do/dia-ban', thamLamMoi(lamMoi))
    const id = web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)?.id
    if (id === undefined) return Promise.reject(new LoiApi(404, 'khong_co', 'Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại.'))
    return trungTam.get<T>(`/api/v1/dia-ban/${id}/tien-do`)
  },
  /** Bảng Mọi địa bàn (bản web: các địa bàn tài khoản được cấp). */
  tongQuan<T>(lamMoi = ''): Promise<T> {
    return laWeb() ? trungTam.get<T>('/api/v1/tien-do/tong-quan') : api.get<T>('/api/tien-do/tong-quan', thamLamMoi(lamMoi))
  },
}
