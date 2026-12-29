// Việc chạy lâu phải thấy được ở mọi trang (12/11/2026): thanh bên luôn thu gọn nên dòng "Đang chạy: … / Việc gần nhất: …" trong phần mở
// không ai thấy — Bước 4 chạy hàng giờ, người đang ở trang khác không biết còn chạy, đã xong hay lỗi. Ở đây: trang của một việc (dấu
// hiệu trên dải thu gọn của thanh bên bấm sang trang đó) và thông báo nổi MỘT lần khi việc kết thúc mà người dùng không ở trang của nó.
// Thanh bên (một bản cho cả SPA) gọi baoViecXong từ onXong của useViec — chỉ chạy khi một việc VỪA kết thúc trong lúc tab đang mở, nên
// lần mở trang đầu tiên (việc đã xong từ trước) không báo.
import { thongBao } from './thong-bao'
import type { Trang } from './trang-thai'
import type { TrangThaiViec } from './viec'
import { chu, type KhoaChu } from '../ngon-ngu'
import { GIAY_THONG_BAO_DAI } from '../thoi-gian'

/** Việc Đọc bản đồ đã có NhacDocBanDo.vue báo riêng (kèm câu kết quả) — ở đây bỏ qua để không báo trùng.
 *  Nhận theo mã loại việc, không theo nhãn: nhãn theo ngôn ngữ đang chọn (#1046 đợt 139 — English "Read DGN map"
 *  không khớp tiền tố tiếng Việt nên trước đây báo trùng). */
export const LOAI_DOC_BAN_DO = 'doc_ban_do'

const KET_QUA: Record<string, KhoaChu> = { xong: 'bv.xong', dung: 'bv.da_dung', loi: 'bv.co_loi' }
const MUC = { xong: 'success', dung: 'warning', loi: 'error' } as const
const daBao = new Set<string>()                 // ma_viec đã báo — mỗi việc một lần cho cả tab, dù bao nhiêu thành phần cùng theo dõi

/** Đường dẫn SPA của trang khởi chạy việc — theo mã trang máy chủ trả (`trang`; bản web: theo loại việc, có thể kèm `duong_dan` cụ thể
 * trong trang); '' khi máy chủ không xác định được hoặc bản này không có trang đó. */
export function duongDanCuaViec(tt: TrangThaiViec | null, dsTrang: Trang[]): string {
  const t = tt?.trang ? dsTrang.find(x => x.ma === tt.trang) : undefined
  return t ? tt!.duong_dan || t.duong_dan : ''
}

/** Câu thông báo nổi cho việc vừa kết thúc: "<nhãn> — xong" / "— đã dừng" / "— có lỗi"; '' = không báo (việc còn chạy / chưa có kết
 * quả, Đọc bản đồ, đang ở đúng trang của việc — trang đó tự hiện kết quả, hoặc việc này đã báo rồi). */
export function cauViecXong(tt: TrangThaiViec, duongDanHien: string, duongDanViec: string, da: ReadonlySet<string> = daBao): string {
  if (tt.dang_chay || !tt.ket_qua || !tt.nhan || tt.loai === LOAI_DOC_BAN_DO) return ''
  if (duongDanViec && duongDanHien === duongDanViec) return ''
  if (da.has(tt.ma_viec)) return ''
  return `${tt.nhan} — ${chu(KET_QUA[tt.ket_qua]!)}`
}

/** Gọi khi một việc vừa kết thúc (onXong của useViec): hiện thông báo nổi nếu cần và ghi nhớ đã báo. 18/11/2026: có `moTrang` và biết
 *  trang của việc → nút Mở trang, thông báo không tự tắt (người rời bàn lúc việc chạy hàng giờ quay lại vẫn thấy). */
export function baoViecXong(tt: TrangThaiViec, duongDanHien: string, dsTrang: Trang[], moTrang?: (duong: string) => void) {
  const duong = duongDanCuaViec(tt, dsTrang)
  const cau = cauViecXong(tt, duongDanHien, duong)
  if (!tt.dang_chay && tt.ket_qua) daBao.add(tt.ma_viec)     // đã xét việc này (kể cả khi không báo vì đang ở trang của nó)
  if (cau) thongBao(cau, MUC[tt.ket_qua!], GIAY_THONG_BAO_DAI, duong && moTrang ? [{ label: chu('bv.mo_trang'), onClick: () => moTrang(duong) }] : [])
}

/** Tiêu đề thẻ trình duyệt khi có việc đang chạy: "⏳ 45% · <tiêu đề>" (không biết % thì "⏳ <tiêu đề>"); không chạy → tiêu đề gốc. */
export function tieuDeKhiChay(goc: string, tt: TrangThaiViec | null): string {
  if (!tt?.dang_chay) return goc
  const { i, n } = tt.tien_do ?? { i: null, n: null }
  return i !== null && n ? `⏳ ${Math.floor((i / n) * 100)}% · ${goc}` : `⏳ ${goc}`
}
