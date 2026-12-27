// Lỗi không nơi nào bắt (28/11/2026): lỗi trong component (app.config.errorHandler) và lời hứa bị từ chối không ai nhận
// (unhandledrejection) trước đây chỉ ra console — người dùng bấm mà không thấy gì. Nay thành MỘT thông báo lỗi có nút Chép lỗi:
// - LoiApi (lỗi gọi máy chủ mà trang quên bắt) → nguyên câu của lỗi, như baoLoi;
// - lỗi khác → CAU_LOI_LA; nút Chép lỗi chép kèm tên lỗi + nơi phát sinh để gửi quản trị viên (không hiện trên màn hình).
// Không báo: yêu cầu bị hủy (AbortError), 401 (đã về màn đăng nhập — trung-tam.ts), lỗi tải chunk (tai-lai-chunk.ts tự tải lại trang).
// Chống lặp: cùng một lỗi trong CACH_LAP_MS chỉ báo một lần; thông báo cùng câu đang mở thì không mở thêm (id).
import type { App } from 'vue'
import { LoiApi } from './client'
import { laLoiTaiChunk } from './tai-lai-chunk'
import { baoLoi, thongBao } from './thong-bao'
import { chu, type KhoaChu } from '../ngon-ngu'
import { KY_TU_CHEP_LOI_TOI_DA } from '../gioi-han'
import { GIAY_THONG_BAO_DAI } from '../thoi-gian'

/** Khóa i18n (#1046 đợt 54): hiện qua chu(CAU_LOI_LA). */
export const CAU_LOI_LA: KhoaChu = 'chung.loi_ngoai_du_kien'
export const CACH_LAP_MS = 5000

const vuaBao = new Map<string, number>()                 // lỗi → lúc báo gần nhất

/** Chỉ cho test: quên các lỗi vừa báo. */
export function _quenLoiVuaBao() {
  vuaBao.clear()
}

/** Báo một lỗi chưa ai bắt → đã hiện thông báo chưa. */
export function baoLoiChuaBat(e: unknown, bay = Date.now()): boolean {
  if ((e as { name?: unknown } | null)?.name === 'AbortError' || laLoiTaiChunk(e) || (e instanceof LoiApi && e.status === 401)) return false
  const chiTiet = e instanceof LoiApi ? e.loi : e instanceof Error ? `${e.name}: ${e.message}` : String(e)
  for (const [k, luc] of vuaBao) if (bay - luc >= CACH_LAP_MS) vuaBao.delete(k)
  if (vuaBao.has(chiTiet)) return false
  vuaBao.set(chiTiet, bay)
  if (e instanceof LoiApi) baoLoi(e, { id: `loi:${e.loi}` })
  else thongBao(chu(CAU_LOI_LA), 'error', GIAY_THONG_BAO_DAI, [], { id: 'loi_la', chep: [chu(CAU_LOI_LA), chiTiet, e instanceof Error ? e.stack ?? '' : ''].join('\n').trim().slice(0, KY_TU_CHEP_LOI_TOI_DA) })
  return true
}

/** Gắn vào app + cửa sổ. Lỗi vẫn ra console như trước (đặt errorHandler thì Vue thôi tự in; unhandledrejection không bị chặn). */
export function ganBatLoi(app: Pick<App, 'config'>, w: Pick<Window, 'addEventListener'> = window) {
  app.config.errorHandler = e => {
    console.error(e)
    baoLoiChuaBat(e)
  }
  w.addEventListener('unhandledrejection', ev => { baoLoiChuaBat((ev as PromiseRejectionEvent).reason) })
}
