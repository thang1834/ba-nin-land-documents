// Nguồn của các mục địa bàn của trang Quản trị (Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Tờ bản đồ): máy chủ trung tâm
// (/api/v1/quan-tri-dia-ban/… — trung_tam/routers/quan_tri_dia_ban.py, CSDL).
// - tuyến làm trên "địa bàn đang làm" (/to, /quy-doi-to): máy chủ trung tâm không có địa bàn đang làm → gửi kèm ?dia_ban=<mã>;
// - sau lệnh ghi: đọc lại danh sách địa bàn được cấp rồi dựng ngữ cảnh từ đó (`apNguCanh`).
import { datNguCanh, trangThai } from '../../api/trang-thai'
import { trungTam, type DiaBanTt } from '../../api/trung-tam'
import { napThonWeb, nguCanhWeb, nhoDiaBan, web } from '../../api/web'

const GOC_TT = '/api/v1/quan-tri-dia-ban'

function duongTt(duong: string) {
  const db = trangThai.nguCanh?.dia_ban
  return GOC_TT + duong + (db ? `?dia_ban=${encodeURIComponent(db)}` : '')
}

export const qt = {
  get: <T>(duong: string) => trungTam.get<T>(duongTt(duong)),
  post: <T>(duong: string, than?: unknown) => trungTam.post<T>(duongTt(duong), than),
  put: <T>(duong: string, than?: unknown) => trungTam.put<T>(duongTt(duong), than),
}

/** Sau một lệnh ghi đổi tên / thêm / cất địa bàn: đọc lại danh sách địa bàn của máy chủ trung tâm, giữ địa bàn đang làm — hoặc chuyển sang
 *  `chon` (mã địa bàn vừa tạo) — rồi dựng ngữ cảnh từ đó; thôn đang chọn giữ nguyên nếu còn trong danh sách thôn vừa đọc lại, vừa bị
 *  xóa / đổi tên ở mục Thôn / TDP thì về cả xã (`napThonWeb`). */
export async function apNguCanh(doi = true, chon?: string) {
  web.dsDiaBan = await trungTam.get<DiaBanTt[]>('/api/v1/dia-ban')
  const db = web.dsDiaBan.find(d => d.ma === (chon ?? trangThai.nguCanh?.dia_ban)) ?? web.dsDiaBan[0] ?? null
  if (chon && db?.ma === chon) nhoDiaBan(chon)
  const cu = trangThai.nguCanh
  datNguCanh(db && db.ma === cu?.dia_ban ? nguCanhWeb(db, cu.tdp) : nguCanhWeb(db), doi)
  await napThonWeb(doi).catch(() => {})                    // ô Thôn / TDP: danh sách theo bản vừa ghi (lỗi đọc không làm hỏng lệnh ghi đã xong)
}
