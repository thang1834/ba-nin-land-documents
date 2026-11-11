// Tải file lên máy chủ (Uploader — 03-chay-buoc.md mục 8 "Hai st.file_uploader…"; 10-tong-hop.md mục 3 Uploader): nhiều file hoặc cả thư
// mục, GIỮ đường dẫn tương đối (webkitRelativePath) — file chỉ tên loại "GCN.pdf" trong thư mục <Mã>/ mới lấy được mã. Máy chủ nhận tối
// đa 1 GB và 400 file mỗi yêu cầu (ui/api/tai_len.py) → chia lô, gửi lần lượt, dừng ở lô lỗi đầu tiên (lô trước đó đã lưu thì vẫn báo).
import { api, LoiApi } from './client'

export interface TepChon {
  file: File
  duongDan: string
}

export const TOI_DA_BYTE = 1024 ** 3 - 16 * 1024 ** 2         // chừa phần đầu multipart dưới giới hạn thân của máy chủ
export const TOI_DA_FILE = 400

/** FileList của ô chọn → [{file, đường dẫn}]: chọn thư mục thì lấy webkitRelativePath ('Đợt 1/HS1/GCN.pdf'), không thì tên file. */
export function tuInput(files: FileList | File[] | null | undefined): TepChon[] {
  return Array.from(files ?? []).map(f => ({ file: f, duongDan: (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name }))
}

/** Chia lô theo cỡ và số file; file một mình đã vượt cỡ tối đa → quaLon (không gửi). */
export function chiaLo(ds: TepChon[], toiDaByte = TOI_DA_BYTE, toiDaFile = TOI_DA_FILE): { lo: TepChon[][]; quaLon: TepChon[] } {
  const lo: TepChon[][] = []
  const quaLon: TepChon[] = []
  let hien: TepChon[] = []
  let co = 0
  for (const t of ds) {
    if (t.file.size > toiDaByte) {
      quaLon.push(t)
      continue
    }
    if (hien.length && (co + t.file.size > toiDaByte || hien.length >= toiDaFile)) {
      lo.push(hien)
      hien = []
      co = 0
    }
    hien.push(t)
    co += t.file.size
  }
  if (hien.length) lo.push(hien)
  return { lo, quaLon }
}

export interface KetQuaLo<T> {
  ketQua: T[]
  quaLon: TepChon[]
  loi: LoiApi | null
  daGui: number
}

/** Gửi từng lô tới `url`; tienDo(byte đã gửi, tổng byte). Lỗi một lô → dừng, trả kết quả các lô trước + lỗi. */
export async function taiLenLo<T>(url: string, ds: TepChon[], tienDo?: (da: number, tong: number) => void): Promise<KetQuaLo<T>> {
  const { lo, quaLon } = chiaLo(ds)
  const tong = lo.flat().reduce((s, t) => s + t.file.size, 0)
  const ketQua: T[] = []
  let truoc = 0
  let daGui = 0
  for (const mot of lo) {
    const form = new FormData()
    for (const t of mot) {
      form.append('tep', t.file, t.file.name)
      form.append('duong_dan', t.duongDan)
    }
    try {
      ketQua.push(await api.taiLen<T>(url, form, da => tienDo?.(truoc + Math.min(da, mot.reduce((s, t) => s + t.file.size, 0)), tong)))
    } catch (e) {
      return { ketQua, quaLon, loi: e instanceof LoiApi ? e : new LoiApi(0, 'loi_trinh_duyet', 'Lỗi trên trình duyệt — tải lại trang.'), daGui }
    }
    truoc += mot.reduce((s, t) => s + t.file.size, 0)
    daGui += mot.length
    tienDo?.(truoc, tong)
  }
  return { ketQua, quaLon, loi: null, daGui }
}
