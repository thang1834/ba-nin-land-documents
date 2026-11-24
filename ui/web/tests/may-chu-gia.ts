// Máy chủ trung tâm giả cho test trang: đăng nhập web sẵn (phiên giả), GET /api/v1/dia-ban trả danh sách địa bàn, còn lại gọi `ham` với
// đường dẫn đã bỏ tiền tố địa bàn (/api/v1/dia-ban/1/ban-do/to → /api/ban-do/to) và tham số query. `ham` ném lỗi → như mất mạng.
import { _datMoiTruong, layPhien } from '../src/api/trung-tam'
import { datPhienWeb } from '../src/api/web'

export type HamGia = (url: string, tham: Record<string, string>, init?: RequestInit) => unknown
export const DB_GIA = { id: 1, ma: 't/p', ten_tinh: 'T', ten_xa: 'P' }

const json = (than: unknown) => new Response(JSON.stringify(than ?? {}), { status: 200, headers: { 'Content-Type': 'application/json' } })

export async function datMayChuGia(ham: HamGia, ds = [DB_GIA]) {
  datPhienWeb('p-gia', 'a@gmail.com')
  _datMoiTruong(async (url, init) => {
    const u = new URL(String(url), location.origin)
    if (u.pathname === '/api/v1/dia-ban') return json(ds)
    let than: unknown
    try {
      than = await ham(u.pathname.replace(/^\/api\/v1\/dia-ban\/\d+/, '/api'), Object.fromEntries(u.searchParams), init)
    } catch {
      throw new TypeError('mất kết nối')
    }
    return json(than)
  }, null)
  await layPhien(true)
}

export function boMayChuGia() {
  datPhienWeb(null)
  _datMoiTruong((...a) => fetch(...a), null)
}
