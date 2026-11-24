// Phiếu kê thửa của trang Nhập đơn (24/11/2026 — người dùng: phiếu in cho bà con tự ghi STT, Tờ, Thửa, Diện tích, Xứ đồng rồi đọc lại
// để đỡ gõ Tờ / Thửa của đơn nhiều thửa). Máy chủ: /api/nhap-don/phieu-ke-thua* (8501, ui/api/routers/nhap_don_phieu.py) — bản web:
// /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua* (trung_tam/routers/nhap_don_phieu.py), cùng khuôn. Hộp: PhieuKeThua.vue.
import { api, LoiApi } from '../../api/client'
import { laWeb } from '../../api/la-web'
import { trungTam } from '../../api/trung-tam'
import { CAU_DOC_DIA_BAN } from './don-tt'
import { type DongThua, dongCoChu, khoaThua, type MaMau } from './don'

export interface DongPhieu { trang: number; stt: number | null; to: string; thua: string; nghi: string[] }
export interface KetQuaDoc { dong: DongPhieu[]; nguon: 'llm' | 'rapidocr' | 'ca_hai'; canh_bao: string[]; so_trang: number }
export interface ThanPhieu { ho_ten: string; so_trang: number }

export const TIEU_DE_PHIEU = 'Phiếu kê thửa'
export const SO_TRANG_TOI_DA = 10
export const SO_DONG_TRANG_DAU = 15                 // = core/phieu_ke_thua.SO_DONG_TRANG_DAU
export const SO_DONG_TRANG_SAU = 18
export const soDong = (soTrang: number) => SO_DONG_TRANG_DAU + SO_DONG_TRANG_SAU * (Math.max(1, soTrang) - 1)

function duong(diaBan: number | null, duoi: string): string {
  if (!laWeb()) return `/api/nhap-don/phieu-ke-thua${duoi}`
  if (diaBan == null) throw new LoiApi(0, 'chua_dia_ban', CAU_DOC_DIA_BAN)
  return `/api/v1/dia-ban/${diaBan}/nhap-don/phieu-ke-thua${duoi}`
}

/** HTML phiếu trắng để in (khung in như đơn). */
export function layPhieu(diaBan: number | null, than: ThanPhieu): Promise<{ html: string; ten_file: string }> {
  const d = duong(diaBan, '')
  return laWeb() ? trungTam.post(d, than) : api.post(d, than)
}

/** Tải phiếu Word / PDF. */
export function taiPhieu(diaBan: number | null, kieu: 'word' | 'pdf', than: ThanPhieu): Promise<void> {
  const d = duong(diaBan, `/${kieu}`)
  const ten = kieu === 'word' ? 'Phieu_ke_thua.docx' : 'Phieu_ke_thua.pdf'
  return laWeb() ? trungTam.taiFilePost(d, than, ten) : api.taiFilePost(d, than, ten)
}

/** Đọc các ảnh / PDF phiếu đã ghi → các dòng Tờ / Thửa. */
export function docPhieu(diaBan: number | null, tep: File[]): Promise<KetQuaDoc> {
  const form = new FormData()
  for (const t of tep) form.append('tep', t, t.name)
  const d = duong(diaBan, '/doc')
  return laWeb() ? trungTam.guiForm<KetQuaDoc>(d, form) : api.taiLen<KetQuaDoc>(d, form)
}

/** Ô (dòng, 'to' | 'thua') đọc không chắc → tô màu. Người nhập sửa ô thì thôi tô (giá trị khác lúc đọc). */
export const nghiNgo = (d: DongPhieu, goc: DongPhieu | undefined, o: 'to' | 'thua'): boolean => !!goc && d.nghi.includes(o) && d[o] === goc[o]

export const CAU_KHOA_MAU_PHIEU = 'Đang sửa đơn đã lưu một thửa — không đổi được sang đơn nhiều thửa; chỉ áp dụng được phiếu có một dòng.'

/** Phần form mà áp dụng phiếu đụng tới (taoDon của don.ts). */
export interface FormPhieu {
  f: { mau: MaMau; to: string; thua: string; bang: DongThua[] }
  dangSua: boolean
  themDong: () => DongThua
  dienDiaChiDong: (r: DongThua) => boolean
}

/** Câu hỏi lại trước khi áp (kiểm chéo #713 — áp phiếu không được lặng lẽ đè / bỏ thửa người đã gõ): đơn một thửa đã có Tờ hoặc Thửa mà
 *  phiếu một dòng khác thửa đó (sẽ thay), hay phiếu nhiều dòng (đơn chuyển sang nhiều thửa — thửa đang có không vào bảng các thửa, chọn
 *  lại tab mẫu cũ thì vẫn còn). Không có gì bị đè → ''. */
export function cauDeThua(o: Pick<FormPhieu, 'f' | 'dangSua'>, dong: Pick<DongPhieu, 'to' | 'thua'>[]): string {
  const { f } = o
  const ds = dong.map(d => ({ to: d.to.trim(), thua: d.thua.trim() })).filter(d => d.to && d.thua)
  if (f.mau === 'nnN' || !ds.length || !(f.to.trim() || f.thua.trim())) return ''
  const cu = `tờ ${f.to.trim() || '…'}, thửa ${f.thua.trim() || '…'}`
  if (ds.length === 1) {
    return khoaThua(f.to, f.thua) === khoaThua(ds[0]!.to, ds[0]!.thua) ? ''
      : `Đơn đang có ${cu} — áp dụng sẽ thay bằng tờ ${ds[0]!.to}, thửa ${ds[0]!.thua}.`
  }
  if (o.dangSua) return ''                                   // apDungPhieu báo không đổi được mẫu
  return `Đơn đang có ${cu} (đơn một thửa) — áp dụng ${ds.length} dòng sẽ chuyển đơn sang Nông nghiệp nhiều thửa; thửa đang có không nằm `
    + 'trong bảng các thửa (chọn lại tab mẫu cũ thì vẫn còn).'
}

/** Áp các dòng đã soát vào form: một dòng và đơn đang là đơn một thửa → ô Tờ / Thửa của đơn; nhiều dòng → đơn chuyển sang Nông nghiệp
 *  nhiều thửa (đơn đã lưu đang sửa thì không đổi được mẫu → lỗi) và từng dòng vào dòng trống kế tiếp của bảng thửa (thiếu thì thêm dòng),
 *  bỏ dòng có tờ + thửa đã có trong bảng. Ô địa chỉ dòng điền như khi gõ tay (dienDiaChiDong); diện tích, mục đích do trang tự điền theo
 *  danh sách phân loại (tra thửa) như khi gõ tay. Dòng thiếu tờ hoặc thửa không áp. → câu báo kết quả. */
export function apDungPhieu(o: FormPhieu, dong: Pick<DongPhieu, 'to' | 'thua'>[]): { them: number; trung: number; doiMau: boolean; cau: string } {
  const ds = dong.map(d => ({ to: d.to.trim(), thua: d.thua.trim() })).filter(d => d.to && d.thua)
  if (!ds.length) throw new LoiApi(0, 'khong_co_dong', 'Chưa có dòng nào đủ cả Tờ và Thửa để áp dụng.')
  const { f } = o
  if (f.mau !== 'nnN' && ds.length === 1) {
    f.to = ds[0]!.to
    f.thua = ds[0]!.thua
    return { them: 1, trung: 0, doiMau: false, cau: `Đã điền tờ ${f.to}, thửa ${f.thua} vào đơn.` }
  }
  let doiMau = false
  if (f.mau !== 'nnN') {
    if (o.dangSua) throw new LoiApi(0, 'khoa_mau', CAU_KHOA_MAU_PHIEU)
    f.mau = 'nnN'
    doiMau = true
  }
  const co = new Set(f.bang.filter(r => r.to.trim() && r.thua.trim()).map(r => khoaThua(r.to, r.thua)))
  let them = 0
  let trung = 0
  let i = 0
  for (const d of ds) {
    const k = khoaThua(d.to, d.thua)
    if (co.has(k)) { trung++; continue }
    co.add(k)
    while (i < f.bang.length && dongCoChu(f.bang[i]!)) i++
    const r = i < f.bang.length ? f.bang[i]! : o.themDong()
    r.to = d.to
    r.thua = d.thua
    o.dienDiaChiDong(r)
    them++
    i++
  }
  const cau = [`Đã thêm ${them} thửa vào bảng các thửa`, trung ? `bỏ ${trung} thửa đã có trong bảng` : '',
    doiMau ? 'đơn chuyển sang Nông nghiệp nhiều thửa' : ''].filter(Boolean).join(' — ') + '.'
  return { them, trung, doiMau, cau }
}
