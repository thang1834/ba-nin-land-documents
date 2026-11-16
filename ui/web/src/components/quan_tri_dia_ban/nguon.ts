// Nguồn của các mục địa bàn của trang Quản trị (Tổng quan, Tỉnh / thành phố, Xã / phường, Thôn / TDP, Tờ bản đồ): giao diện trên máy gọi
// máy chủ giao diện (/api/quan-tri-dia-ban/… — ui/api/routers/quan_tri_dia_ban.py, file dia_ban.json / thon.json trên máy); bản web / app
// Bá Nin 0.7.0 không có máy chủ đó nên gọi máy chủ trung tâm (/api/v1/quan-tri-dia-ban/… — trung_tam/routers/quan_tri_dia_ban.py, CSDL),
// CÙNG KHUÔN thân gửi và trả lời nên các màn hình không phải rẽ nhánh. Hai chỗ khác:
// - tuyến làm trên "địa bàn đang làm" (/to, /quy-doi-to): máy chủ trung tâm không có địa bàn đang làm → bản web gửi kèm ?dia_ban=<mã>;
// - lệnh ghi của bản trên máy trả ngữ cảnh mới (tên địa bàn ở đầu trang đổi theo); bản web đọc lại danh sách địa bàn được cấp rồi dựng ngữ
//   cảnh từ đó (`apNguCanh`).
import { api } from '../../api/client'
import { laWeb } from '../../api/la-web'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { trungTam, type DiaBanTt } from '../../api/trung-tam'
import { napThonWeb, nguCanhWeb, nhoDiaBan, web } from '../../api/web'

const GOC_MAY = '/api/quan-tri-dia-ban'
const GOC_TT = '/api/v1/quan-tri-dia-ban'

function duongTt(duong: string) {
  const db = trangThai.nguCanh?.dia_ban
  return GOC_TT + duong + (db ? `?dia_ban=${encodeURIComponent(db)}` : '')
}

export const qt = {
  get: <T>(duong: string) => (laWeb() ? trungTam.get<T>(duongTt(duong)) : api.get<T>(GOC_MAY + duong)),
  post: <T>(duong: string, than?: unknown) => (laWeb() ? trungTam.post<T>(duongTt(duong), than) : api.post<T>(GOC_MAY + duong, than)),
  put: <T>(duong: string, than?: unknown) => (laWeb() ? trungTam.put<T>(duongTt(duong), than) : api.put<T>(GOC_MAY + duong, than)),
}

/** Sau một lệnh ghi đổi tên / thêm địa bàn. Trên máy: nhận ngữ cảnh máy chủ trả (`nc`). Bản web: đọc lại danh sách địa bàn của máy chủ
 *  trung tâm, giữ địa bàn đang làm — hoặc chuyển sang `chon` (mã địa bàn vừa tạo) — rồi dựng ngữ cảnh từ đó; thôn đang chọn giữ nguyên
 *  nếu còn trong danh sách thôn vừa đọc lại, vừa bị xóa / đổi tên ở mục Thôn / TDP thì về cả xã (`napThonWeb`). */
export async function apNguCanh(nc: NguCanh | undefined, doi = true, chon?: string) {
  if (!laWeb()) {
    if (nc) datNguCanh(nc, doi)
    return
  }
  web.dsDiaBan = await trungTam.get<DiaBanTt[]>('/api/v1/dia-ban')
  const db = web.dsDiaBan.find(d => d.ma === (chon ?? trangThai.nguCanh?.dia_ban)) ?? web.dsDiaBan[0] ?? null
  if (chon && db?.ma === chon) nhoDiaBan(chon)
  const cu = trangThai.nguCanh
  datNguCanh(db && db.ma === cu?.dia_ban ? nguCanhWeb(db, cu.tdp) : nguCanhWeb(db), doi)
  await napThonWeb(doi).catch(() => {})                    // ô Thôn / TDP: danh sách theo bản vừa ghi (lỗi đọc không làm hỏng lệnh ghi đã xong)
}
