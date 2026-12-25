// Logic phía trình duyệt của Chia phiên / Gộp bảng trả về (trang Rà soát OCR — 13/11/2026). Máy chủ trung tâm:
// trung_tam/routers/ra_soat_chia_gop.py (chia-gop-nguon.ts). Trình duyệt chỉ giữ lựa chọn theo khóa mục; giá trị ghi do máy chủ lấy từ bản nó đã đọc.
import { chu } from '../../ngon-ngu'

export interface HoSoChia { ma: string; so_dong: number; chua: number }
export interface NguoiChia { ten: string; so_ho_so: number; so_dong: number; zip: string; thieu_ho_so: string[]; gop: string }
export interface LanChia { id: string; luc: string; bang: string; nguoi: NguoiChia[] }
export interface TongQuan { phien: string; bang: string; ho_so: HoSoChia[]; lan_chia: LanChia[] }

export const KHONG_GIAO = -1

/** Tên một phần (13/11/2026: chia theo số phần, không gõ tên người) — nhãn trên hộp Chia, tên file ZIP, tên cột ở màn hình Gộp. */
export const tenPhan = (i: number) => `Phần ${i + 1}`

/** Chia đều theo thứ tự bảng, mỗi phần một khúc hồ sơ liền nhau, cân theo số dòng phải làm (chiChua: chỉ tính dòng Chưa kiểm; hồ sơ
 *  không còn dòng chưa kiểm thì không giao). → {mã hồ sơ: thứ tự phần | KHONG_GIAO}. */
export function chiaDeu(hoSo: HoSoChia[], soNguoi: number, chiChua: boolean): Record<string, number> {
  const kq: Record<string, number> = {}
  const nang = (h: HoSoChia) => (chiChua ? h.chua : h.so_dong)
  const giao = hoSo.filter(h => nang(h) > 0)
  const tong = giao.reduce((s, h) => s + nang(h), 0)
  for (const h of hoSo) kq[h.ma] = KHONG_GIAO
  if (soNguoi < 1 || !tong) return kq
  let da = 0
  let nguoi = 0
  let cuaNguoi = 0                                       // số hồ sơ người đang nhận đã có
  giao.forEach((h, i) => {
    // sang người kế khi người này đã đủ phần (so ở giữa hồ sơ để khúc nào cũng gần phần đều nhất), hoặc số hồ sơ còn lại chỉ vừa đủ
    // mỗi người sau một hồ sơ
    const du = da + nang(h) / 2 >= (tong * (nguoi + 1)) / soNguoi
    const vuaDu = giao.length - i <= soNguoi - 1 - nguoi
    if (nguoi < soNguoi - 1 && cuaNguoi > 0 && (du || vuaDu)) {
      nguoi++
      cuaNguoi = 0
    }
    kq[h.ma] = nguoi
    cuaNguoi++
    da += nang(h)
  })
  return kq
}

/** Số phần nhiều nhất chia được: mỗi phần ít nhất một hồ sơ có việc (ít nhất 1). */
export function soPhanToiDa(hoSo: HoSoChia[], chiChua: boolean): number {
  return Math.max(1, hoSo.filter(h => (chiChua ? h.chua : h.so_dong) > 0).length)
}

/** Số hồ sơ / số dòng / số dòng chưa kiểm của từng phần theo bảng giao. */
export function demGiao(hoSo: HoSoChia[], gan: Record<string, number>, soNguoi: number): { hoSo: number; dong: number; chua: number }[] {
  const kq = Array.from({ length: soNguoi }, () => ({ hoSo: 0, dong: 0, chua: 0 }))
  for (const h of hoSo) {
    const d = kq[gan[h.ma] ?? KHONG_GIAO]
    if (!d) continue
    d.hoSo++
    d.dong += h.so_dong
    d.chua += h.chua
  }
  return kq
}

/** Câu chặn nút Chia ('' = chia được): chưa giao hồ sơ nào, có phần chưa có hồ sơ. */
export function loiGiao(soPhan: number, hoSo: HoSoChia[], gan: Record<string, number>): string {
  const dem = demGiao(hoSo, gan, soPhan)
  if (!dem.some(d => d.hoSo)) return chu('rscp.loi_chua_giao')
  const trong = dem.flatMap((d, i) => (d.hoSo ? [] : [chu('rscp.phan', { so: i + 1 })]))
  return trong.length ? chu('rscp.loi_phan_trong', { ds: trong.join(', ') }) : ''
}

export function thanGiao(soPhan: number, hoSo: HoSoChia[], gan: Record<string, number>): { ten: string; ma: string[] }[] {
  return Array.from({ length: soPhan }, (_, i) => ({ ten: tenPhan(i), ma: hoSo.filter(h => gan[h.ma] === i).map(h => h.ma) }))
}

// ---------------------------------------------------------------- gộp
export interface BanNap { ten_tep: string; nguoi: string; so_dong: number; can_goc: boolean; da_gop: string }
export interface KetQuaNap { token: string; ban: BanNap[]; bo_qua: { ten: string; ly_do: string }[]; ung_vien: { khoa: string; nhan: string }[] }
export interface OGop {
  khoa: string; id: string; ma: string; cot: string; goc: string; chinh: string; ban: Record<string, string>
  loai: 'tu_gop' | 'xung_dot'; chon: string | null
}
export interface DongThem { khoa: string; nguon: string; nguoi: string; id: string; ma: string; trang_thai: string; o: [string, string][] }
export interface DongXoa { khoa: string; id: string; ma: string; ten: string; nguoi: string[]; chinh_da_sua: boolean; ly_do: string; chon: 'xoa' | 'giu' | null }
export interface KetQuaSo {
  token: string; phien: string; bang: string; nguon: { ma: string; nhan: string }[]; so_thang: boolean; o: OGop[]; them: DongThem[]; xoa: DongXoa[]
  canh_bao: string[]; thong_ke: { tu_gop: number; xung_dot: number; them: number; xoa: number }
}
export type Chon = Record<string, string | boolean>

export const GOC = 'goc'
export const CHINH = 'chinh'

/** Lựa chọn đang có hiệu lực của một ô / dòng xóa: người dùng chọn, không thì mặc định của máy chủ (null = xung đột chưa chọn). */
export function chonCua(muc: { khoa: string; chon: string | null }, chon: Chon): string | null {
  const c = chon[muc.khoa]
  return typeof c === 'string' ? c : muc.chon
}

export function themKhong(t: DongThem, chon: Chon): boolean {
  return chon[t.khoa] !== false
}

/** Số chỗ xung đột chưa chọn (ô + dòng xóa) — còn thì chưa ghi được. */
export function conThieu(kq: KetQuaSo, chon: Chon): number {
  return kq.o.filter(o => chonCua(o, chon) === null).length + kq.xoa.filter(x => chonCua(x, chon) === null).length
}

/** "Lấy hết theo <nguồn>": mọi ô XUNG ĐỘT mà nguồn đó có giá trị ('goc' / 'chinh' thì ô nào cũng có) → chọn nguồn đó. */
export function layHetTheo(kq: KetQuaSo, chon: Chon, nguon: string): Chon {
  const moi = { ...chon }
  for (const o of kq.o) if (o.loai === 'xung_dot' && (nguon === GOC || nguon === CHINH || nguon in o.ban)) moi[o.khoa] = nguon
  return moi
}

// ---- màn hình Gộp theo tab (13/11/2026): Ô khác nhau · Dòng thêm · Dòng xóa
export type TabGop = 'o' | 'them' | 'xoa'
export type LocO = 'tat_ca' | 'xung_dot' | 'tu_gop'

export function locO(o: OGop[], loc: LocO): OGop[] {
  return loc === 'tat_ca' ? o : o.filter(x => x.loai === loc)
}

/** Số chỗ xung đột chưa chọn của từng tab (tab Dòng thêm không có xung đột). */
export function thieuTheoTab(kq: KetQuaSo, chon: Chon): Record<TabGop, number> {
  return { o: kq.o.filter(o => chonCua(o, chon) === null).length, them: 0, xoa: kq.xoa.filter(x => chonCua(x, chon) === null).length }
}

/** Tab mở đầu sau khi so: tab còn chỗ chưa chọn → tab có dòng → Ô khác nhau. */
export function tabDau(kq: KetQuaSo, chon: Chon): TabGop {
  const thieu = thieuTheoTab(kq, chon)
  const so: Record<TabGop, number> = { o: kq.o.length, them: kq.them.length, xoa: kq.xoa.length }
  const thuTu: TabGop[] = ['o', 'them', 'xoa']
  return thuTu.find(t => thieu[t] > 0) ?? thuTu.find(t => so[t] > 0) ?? 'o'
}

/** Nút "Thêm hết" / "Bỏ hết" của tab Dòng thêm. */
export function datHetThem(kq: KetQuaSo, chon: Chon, them: boolean): Chon {
  return { ...chon, ...Object.fromEntries(kq.them.map(t => [t.khoa, them])) }
}

/** Nút "Xóa hết" / "Giữ hết" của tab Dòng xóa — dòng không xóa được (ly_do) luôn Giữ. */
export function datHetXoa(kq: KetQuaSo, chon: Chon, v: 'xoa' | 'giu'): Chon {
  return { ...chon, ...Object.fromEntries(kq.xoa.map(x => [x.khoa, x.ly_do ? 'giu' : v])) }
}

/** Giá trị sẽ nằm trong bảng chính sau khi ghi ô này (null = chưa chọn). */
export function giaTriSau(o: OGop, chon: Chon): string | null {
  const c = chonCua(o, chon)
  return c === null ? null : c === GOC ? o.goc : c === CHINH ? o.chinh : (o.ban[c] ?? null)
}

/** Số việc sẽ ghi theo lựa chọn hiện tại: ô đổi so với bảng chính (không tính ô của dòng sẽ xóa), dòng thêm, dòng xóa. */
export function tomTatGhi(kq: KetQuaSo, chon: Chon): { o: number; them: number; xoa: number } {
  const xoa = new Set(kq.xoa.filter(x => chonCua(x, chon) === 'xoa').map(x => x.id))
  return {
    o: kq.o.filter(o => !xoa.has(o.id) && giaTriSau(o, chon) !== null && giaTriSau(o, chon) !== o.chinh).length,
    them: kq.them.filter(t => themKhong(t, chon)).length,
    xoa: xoa.size,
  }
}
