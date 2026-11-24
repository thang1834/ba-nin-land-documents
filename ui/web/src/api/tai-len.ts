// Kiểu chung của ô tải file lên (chung/Uploader.vue): nhiều file hoặc cả thư mục, GIỮ đường dẫn tương đối (webkitRelativePath). Nơi nhận
// (máy chủ trung tâm) do trang truyền vào bằng hàm `gui` — vd ra_soat_ocr/chia-gop-nguon.ts gửi từng file.
import type { LoiApi } from './client'

export interface TepChon {
  file: File
  duongDan: string
}

/** FileList của ô chọn → [{file, đường dẫn}]: chọn thư mục thì lấy webkitRelativePath ('Đợt 1/HS1/GCN.pdf'), không thì tên file. */
export function tuInput(files: FileList | File[] | null | undefined): TepChon[] {
  return Array.from(files ?? []).map(f => ({ file: f, duongDan: (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name }))
}

/** Kết quả một lần gửi: kết quả từng phần đã nhận, file quá lớn không gửi, lỗi (dừng ở lỗi đầu tiên), số file đã gửi. */
export interface KetQuaLo<T> {
  ketQua: T[]
  quaLon: TepChon[]
  loi: LoiApi | null
  daGui: number
}
