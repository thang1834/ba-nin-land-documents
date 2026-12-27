// Lỗi gọi máy chủ dùng chung cho SPA: mọi lời gọi đi qua máy chủ trung tâm (trung-tam.ts) — giao diện cục bộ 8501 (máy chủ giao diện
// trên máy) đã gỡ 24/11/2026. Lỗi luôn thành LoiApi {status, ma, loi} — câu `loi` do máy chủ dựng (tiếng Việt, không lộ code); trang hiện
// nguyên văn ở tiếng Việt; English dịch theo mã `ma` ổn định (#1046, cauLoiMayChu), mã chưa dịch giữ câu gốc.
import { cauLoiMayChu } from '../ngon-ngu'
import { TRE_THU_HOI_URL_MS } from '../thoi-gian'
export class LoiApi extends Error {
  status: number
  ma: string
  /** Câu gốc tiếng Việt của máy chủ/nơi gọi — giữ để chép lỗi và fallback mã chưa dịch. */
  loiGoc: string
  than: Record<string, unknown>
  /** Số giây máy chủ bảo đợi (header Retry-After) — null: không gửi. */
  doi: number | null = null
  /** Mã yêu cầu — header X-Request-Id của trả lời lỗi (docs/may-chu-trung-tam.md mục 11a); '' khi không có trả lời. Nút Chép lỗi chép kèm. */
  maYeuCau = ''

  constructor(status: number, ma: string, loi: string, than: Record<string, unknown> = {}) {
    super(loi)
    this.status = status
    this.ma = ma
    this.loiGoc = loi
    this.than = than
    // Error tự tạo message riêng; bỏ để getter message/loi luôn theo ngôn ngữ hiện tại.
    delete (this as { message?: string }).message
  }

  /** Câu hiển thị theo ngôn ngữ hiện tại; đổi ngôn ngữ sau khi lỗi đã tạo vẫn đọc đúng bản dịch. */
  get loi(): string {
    return cauLoiMayChu(this.ma, this.status, this.loiGoc, this.than, this.doi)
  }

  override get message(): string {
    return this.loi
  }
}

/** Tên file từ Content-Disposition: ưu tiên `filename*=UTF-8''…` (tên có dấu, RFC 5987 — #1041),
 * thiếu/hỏng thì `filename="…"` ASCII, không có nữa thì `macDinh`. `%` không hợp lệ trong tên thường
 * (ví dụ `100%.xlsx`) giữ nguyên văn thay vì để decodeURIComponent ném lỗi làm hỏng lượt tải. */
export function tenTuHeader(cd: string | null, macDinh: string) {
  if (!cd) return macDinh
  const m = /filename\*=utf-8''([^;]+)/i.exec(cd) ?? /filename="?([^";]+)"?/i.exec(cd)
  if (!m) return macDinh
  try {
    return decodeURIComponent(m[1]!) || macDinh
  } catch {
    return m[1]! || macDinh
  }
}

/** Lưu phản hồi tải file bằng tên máy chủ đặt (Content-Disposition), không có thì `macDinh`. */
export async function luuFile(r: Response, macDinh: string) {
  const blob = await r.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = tenTuHeader(r.headers.get('Content-Disposition'), macDinh)
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), TRE_THU_HOI_URL_MS)
}
