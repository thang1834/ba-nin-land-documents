// Lỗi gọi máy chủ dùng chung cho SPA: mọi lời gọi đi qua máy chủ trung tâm (trung-tam.ts) — giao diện cục bộ 8501 (máy chủ giao diện
// trên máy) đã gỡ 24/11/2026. Lỗi luôn thành LoiApi {status, ma, loi} — câu `loi` do máy chủ dựng (tiếng Việt, không lộ code); trang hiện
// nguyên văn.
export class LoiApi extends Error {
  status: number
  ma: string
  loi: string
  than: Record<string, unknown>
  /** Số giây máy chủ bảo đợi (header Retry-After) — null: không gửi. */
  doi: number | null = null
  /** Mã yêu cầu — header X-Request-Id của trả lời lỗi (docs/may-chu-trung-tam.md mục 11a); '' khi không có trả lời. Nút Chép lỗi chép kèm. */
  maYeuCau = ''

  constructor(status: number, ma: string, loi: string, than: Record<string, unknown> = {}) {
    super(loi)
    this.status = status
    this.ma = ma
    this.loi = loi
    this.than = than
  }
}

function tenTuHeader(cd: string | null, macDinh: string) {
  if (!cd) return macDinh
  const m = /filename\*=utf-8''([^;]+)/i.exec(cd) ?? /filename="?([^";]+)"?/i.exec(cd)
  return m ? decodeURIComponent(m[1]!) : macDinh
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
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}
