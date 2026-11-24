// Nguồn nội dung trang Hỏi đáp (pages/huong_dan.vue): máy chủ trung tâm (/api/v1/hoi-dap/… — trung_tam/routers/hoi_dap.py).
import { trungTam } from './trung-tam'

export function layHoiDap<T>(duong: 'cau-hoi' | 'huong-dan', tham?: Record<string, string>): Promise<T> {
  return trungTam.get<T>(`/api/v1/hoi-dap/${duong}`, tham)
}
