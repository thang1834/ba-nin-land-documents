// Tải sẵn bản đồ của địa bàn đang chọn trong CỬA SỔ APP Bá Nin (19/11/2026 — ngoai-tuyen.ts): mở app có mạng thì tự đọc tổng quan, thửa
// cần quy chủ, rồi từng tờ (lớp một tờ + lớp tất cả tờ) của cách xem mặc định (tờ 2 cấp nếu có, không thì bộ chính) — trung-tam.ts lưu
// từng lời đáp; mất mạng trang Bản đồ đọc lại các bản đó. Chỉ tải tờ có `phien_ban` khác lần trước (danh sách `ban-do/dien-thoai` của app
// điện thoại — đổi khi bản vẽ, Bước 1 hay quy chủ đổi), nhớ theo địa bàn + cách xem trong localStorage. Xong thì báo app (lệnh
// `bao_ban_do_ngoai_tuyen`, app cũ chưa có thì thôi) để mất mạng lúc mở app, app mở thẳng trang Bản đồ.
import { chu } from '../ngon-ngu'
import { coBanLuu, coNgoaiTuyen, theHeLuu } from './ngoai-tuyen'
import { trungTam } from './trung-tam'

type Get = <T>(duong: string, tham?: Record<string, string>) => Promise<T>
interface DsDienThoai { xem: { cach: string }; to: { to: string; phien_ban: string }[] }

export const LO_NHIEU_TO = 20
export const LUONG = 3
const khoaPhienBan = (id: number, cach: string) => `banin_ngoai_tuyen_to_${id}_${cach || 'bo'}`

function docPhienBan(k: string): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(k) || '{}') as Record<string, string>
  } catch {
    return {}
  }
}
function ghiPhienBan(k: string, v: Record<string, string>) {
  try { localStorage.setItem(k, JSON.stringify(v)) } catch { /* đầy / bị chặn: lần sau tải lại */ }
}

let dang: Promise<number> | null = null

/** Tải sẵn bản đồ địa bàn `id` → số tờ vừa tải (0: không có gì đổi / không trong app). Đang chạy thì trả lượt đang chạy. Lỗi mạng giữa
 *  chừng: tờ đã tải giữ phiên bản, lần sau tải tiếp phần còn lại. Bản lưu bị dọn giữa chừng (đăng xuất, hết phiên — thế hệ của
 *  ngoai-tuyen.ts đổi): dừng, không gửi tiếp, không ghi phiên bản tờ, ném lỗi (nơi gọi không báo app "đã tải sẵn xong"). */
export function taiSanBanDo(id: number, get: Get = trungTam.getMoi, coLuu = coBanLuu): Promise<number> {
  if (!coNgoaiTuyen()) return Promise.resolve(0)
  dang ??= chay(id, get, coLuu).finally(() => { dang = null })
  return dang
}

async function chay(id: number, get: Get, coLuu: typeof coBanLuu): Promise<number> {
  const goc = `/api/v1/dia-ban/${id}/ban-do`
  const he = theHeLuu()
  const conHe = () => theHeLuu() === he
  const kiemHe = () => { if (!conHe()) throw new Error(chu('bdo.ban_luu_bi_don')) }
  const ds = await get<DsDienThoai>(`${goc}/dien-thoai`)
  kiemHe()
  const cach = ds.xem?.cach ?? ''
  const tham: Record<string, string> = cach ? { cach } : {}
  const tq = await get<{ co_buoc_1?: boolean }>(`${goc}/tong-quan`)
  if (tq.co_buoc_1) await get(`${goc}/can-quy-chu`, tham)
  kiemHe()
  const k = khoaPhienBan(id, cach)
  const da = docPhienBan(k)
  const can: { to: string; phien_ban: string }[] = []
  for (const t of ds.to ?? []) if (da[t.to] !== t.phien_ban || !(await coLuu(`${goc}/to`, { so_to: t.to, ...tham }))) can.push(t)
  // lớp tất cả tờ trước (nhẹ, lô 20 tờ), rồi từng tờ; mỗi tờ xong hai phần mới ghi phiên bản
  const xongTatCa = new Set<string>()
  for (let i = 0; i < can.length; i += LO_NHIEU_TO) {
    kiemHe()
    const lo = can.slice(i, i + LO_NHIEU_TO).map(t => t.to)
    await get(`${goc}/nhieu-to`, { so_to: lo.join(','), ...tham })
    lo.forEach(t => xongTatCa.add(t))
  }
  let i = 0, so = 0
  async function luong() {
    while (i < can.length && conHe()) {
      const t = can[i++]!
      await get(`${goc}/to`, { so_to: t.to, ...tham })
      if (!conHe()) return
      if (xongTatCa.has(t.to)) da[t.to] = t.phien_ban
      so++
      if (so % 10 === 0) ghiPhienBan(k, da)
    }
  }
  try {
    await Promise.all(Array.from({ length: LUONG }, luong))
  } finally {
    // tờ không còn trên máy chủ: bỏ khỏi danh sách phiên bản (bản lưu cũ để yên — chỉ dùng khi máy chủ còn tờ đó)
    const con = new Set((ds.to ?? []).map(t => t.to))
    for (const t of Object.keys(da)) if (!con.has(t)) delete da[t]
    if (conHe()) ghiPhienBan(k, da)
  }
  kiemHe()
  return so
}
