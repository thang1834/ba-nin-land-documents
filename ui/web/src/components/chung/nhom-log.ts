// Gom dòng log để hiển thị — bản TypeScript của ui/core/logview.py (render / nhom_ho_so / nhom_chi_tiet / chi_canh_bao): máy chủ gắn
// sẵn lớp màu, cờ nhiễu, mã hồ sơ và loại dòng (api/viec.py dong_log), ở đây chỉ gom.
// - ẩn dòng nhiễu (`an`);
// - lọc "Chỉ cảnh báo & lỗi": giữ dòng lỗi / cảnh báo / bước / đạt / xong; dòng ↳ giữ theo dòng nó thuộc về;
// - Bước 4 chạy song song nên dòng của các hồ sơ xen kẽ: gom mọi dòng của một hồ sơ vào một khối, đặt ở vị trí dòng đầu tiên của hồ sơ;
//   tiêu đề = dòng tổng kết "• [i/N] <Mã>: …" (+ "(K/N trang chưa OCR — nguyên nhân)"), chưa xong thì "• <Mã>: đang đọc… x/y trang";
//   khối chỉ có dòng ✗ (đang lọc) hiện như dòng thường;
// - dòng ↳ … gom vào khối của dòng chung ngay trên (tiêu đề thêm "(N mục — bấm ▸ để xem)").
import type { DongLog } from '../../api/viec'

export interface NhomHoSo {
  ma: string
  dong: DongLog[]
  xong: DongLog | null
  trang: number
  loi: number
  tong: number | null
  err: number
  errTail: string
}

export type MucLog =
  | { loai: 'dong'; d: DongLog }
  | { loai: 'ho_so'; khoa: string; g: NhomHoSo }
  | { loai: 'ds'; khoa: string; dau: DongLog; con: DongLog[] }

const GIU = new Set(['err', 'warn', 'step', 'ok', 'done'])

export function locCanhBao(ds: DongLog[]): DongLog[] {
  const out: DongLog[] = []
  let giu = false
  for (const d of ds) {
    if (d.lop === 'sub') {
      if (giu) out.push(d)
      continue
    }
    giu = GIU.has(d.lop)
    if (giu) out.push(d)
  }
  return out
}

export function nhomLog(ds: DongLog[], chiLoi = false, gom = true): MucLog[] {
  let dong = ds.filter(d => !d.an)
  if (chiLoi) dong = locCanhBao(dong)
  const muc: MucLog[] = []
  const nhom = new Map<string, NhomHoSo>()
  for (const d of dong) {
    if (!gom || !d.ma) {
      muc.push({ loai: 'dong', d })
      continue
    }
    let g = nhom.get(d.ma)
    if (!g) {
      g = { ma: d.ma, dong: [], xong: null, trang: 0, loi: 0, tong: null, err: 0, errTail: '' }
      nhom.set(d.ma, g)
      muc.push({ loai: 'ho_so', khoa: `hs:${d.ma}`, g })
    }
    if (d.nhom === 'done') {
      g.xong = d
      continue
    }
    g.dong.push(d)
    if (d.nhom === 'err') {
      g.err = d.err_k ?? 1
      g.errTail = d.err_tail ?? ''
    } else if (d.nhom === 'start') g.tong = d.tong ?? null
    else if (d.nhom === 'page') g.trang++
    else if (d.nhom === 'page_loi') g.loi++
  }
  // khối chỉ có dòng ✗ (đang lọc "Chỉ cảnh báo & lỗi"), chưa xong: dòng thường — không khối "đang đọc… 0 trang"
  const phang: MucLog[] = []
  for (const m of muc) {
    if (m.loai === 'ho_so' && !m.g.xong && m.g.dong.every(d => d.nhom === 'err')) phang.push(...m.g.dong.map(d => ({ loai: 'dong' as const, d })))
    else phang.push(m)
  }
  // ↳ dưới dòng chung ngay trên
  const out: MucLog[] = []
  for (const m of phang) {
    const truoc = out[out.length - 1]
    if (m.loai === 'dong' && m.d.lop === 'sub' && truoc && truoc.loai !== 'ho_so') {
      if (truoc.loai === 'dong') out[out.length - 1] = { loai: 'ds', khoa: `ds:${truoc.d.chu.trim().slice(0, 120)}`, dau: truoc.d, con: [m.d] }
      else truoc.con.push(m.d)
    } else out.push(m)
  }
  return out
}
