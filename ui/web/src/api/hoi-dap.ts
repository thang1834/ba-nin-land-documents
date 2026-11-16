// Nguồn nội dung trang Hỏi đáp (pages/huong_dan.vue): máy chủ giao diện trên máy (/api/hoi-dap/… — ui/api/routers/huong_dan.py), còn bản
// web / app Bá Nin 0.7.0 không có máy chủ đó nên lấy từ máy chủ trung tâm (/api/v1/hoi-dap/… — trung_tam/routers/hoi_dap.py, cùng khuôn).
import { api } from './client'
import { laWeb } from './la-web'
import { trungTam } from './trung-tam'

export function layHoiDap<T>(duong: 'cau-hoi' | 'huong-dan', tham?: Record<string, string>): Promise<T> {
  return laWeb() ? trungTam.get<T>(`/api/v1/hoi-dap/${duong}`, tham) : api.get<T>(`/api/hoi-dap/${duong}`, tham)
}
