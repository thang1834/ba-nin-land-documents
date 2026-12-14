// Phiếu kê thửa của trang Nhập đơn (24/11/2026 — người dùng: phiếu in cho bà con tự ghi STT, Tờ, Thửa, Diện tích, Xứ đồng rồi đọc lại
// để đỡ gõ Tờ / Thửa của đơn nhiều thửa). Máy chủ trung tâm: /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua*
// (trung_tam/routers/nhap_don_phieu.py). Hộp: PhieuKeThua.vue.
// Đọc phiếu (02/12/2026): bản Python của máy chủ đọc ngay ({dong, …}); bản Rust (bật bằng công tắc khi đã cài máy thợ Rust) xếp việc
// `doc_phieu` cho máy thợ và trả 202 {viec} — trang chờ việc (sự kiện `viec` + hỏi GET /viec/{id}) rồi lấy kết quả ở `ket_qua` (choDocPhieu).
import { LoiApi } from '../../api/client'
import { ngheSuKien, type SuKien, trungTam } from '../../api/trung-tam'
import { dangMo, motViec, type ViecTho } from '../may_tho/may-tho'
import { CAU_DOC_DIA_BAN } from './don-tt'
import { type DongThua, dongCoChu, khoaThua, type MaMau } from './don'

export interface DongPhieu { trang: number; stt: number | null; to: string; thua: string; nghi: string[] }
export interface KetQuaDoc { dong: DongPhieu[]; nguon: 'llm' | 'rapidocr' | 'ca_hai'; canh_bao: string[]; so_trang: number }
export interface ThanPhieu { ho_ten: string; so_trang: number }

export const TIEU_DE_PHIEU = 'Phiếu kê thửa'
export const SO_TRANG_TOI_DA = 10
/** Một tờ in hai mặt (như `phieu_ke_thua.SO_TRANG_MAC_DINH` của máy chủ). */
export const SO_TRANG_MAC_DINH = 2
export const SO_DONG_TRANG_DAU = 15                 // = core/phieu_ke_thua.SO_DONG_TRANG_DAU
export const SO_DONG_TRANG_SAU = 18
export const soDong = (soTrang: number) => SO_DONG_TRANG_DAU + SO_DONG_TRANG_SAU * (Math.max(1, soTrang) - 1)

function duong(diaBan: number | null, duoi: string): string {
  if (diaBan == null) throw new LoiApi(0, 'chua_dia_ban', CAU_DOC_DIA_BAN)
  return `/api/v1/dia-ban/${diaBan}/nhap-don/phieu-ke-thua${duoi}`
}

/** HTML phiếu trắng để in (khung in như đơn). */
export function layPhieu(diaBan: number | null, than: ThanPhieu): Promise<{ html: string; ten_file: string }> {
  const d = duong(diaBan, '')
  return trungTam.post(d, than)
}

/** Tải phiếu Word / PDF. */
export function taiPhieu(diaBan: number | null, kieu: 'word' | 'pdf', than: ThanPhieu): Promise<void> {
  const d = duong(diaBan, `/${kieu}`)
  const ten = kieu === 'word' ? 'Phieu_ke_thua.docx' : 'Phieu_ke_thua.pdf'
  return trungTam.taiFilePost(d, than, ten)
}

/** Trả lời của POST …/phieu-ke-thua/doc: kết quả ngay (bản Python) hay việc `doc_phieu` máy thợ sẽ làm (bản Rust, 202). */
export type TraLoiDoc = KetQuaDoc | { viec: ViecTho }

/** Đọc các ảnh / PDF phiếu đã ghi → các dòng Tờ / Thửa, hoặc việc đọc trên máy thợ. Không có máy thợ đang chạy → LoiApi 409
 *  `chua_co_may_tho` (câu của máy chủ — nút báo nổi). */
export function docPhieu(diaBan: number | null, tep: File[]): Promise<TraLoiDoc> {
  const form = new FormData()
  for (const t of tep) form.append('tep', t, t.name)
  const d = duong(diaBan, '/doc')
  return trungTam.guiForm<TraLoiDoc>(d, form)
}

/** Nhịp hỏi lại việc đọc phiếu (lưới đỡ khi sự kiện `viec` không tới — luồng đứt). */
export const NHIP_HOI_PHIEU_MS = 5000
/** GET /viec/{id} hỏng (mạng / 5xx) liền chừng này lần thì thôi chờ, báo lỗi. */
export const LAN_HONG_TOI_DA = 3

/** Chờ việc đọc phiếu `id` thôi mở (xong / lỗi / hủy) → việc cuối; `capNhat` nhận việc mỗi lần đổi (đang chờ máy thợ → đang đọc).
 *  Sự kiện `viec` của việc này đánh thức ngay; không có thì hỏi lại mỗi NHIP_HOI_PHIEU_MS. `conTheoDoi()` false (đóng hộp, bấm Hủy) →
 *  null. */
export async function choDocPhieu(id: number, tc: {
  conTheoDoi: () => boolean
  capNhat?: (v: ViecTho) => void
  ngu?: (ms: number) => Promise<void>
  nghe?: (nhan: (sk: SuKien) => void) => () => void
}): Promise<ViecTho | null> {
  const ngu = tc.ngu ?? ((ms: number) => new Promise<void>(r => setTimeout(r, ms)))
  // sự kiện tới bất cứ lúc nào (cả lúc đang hỏi GET): ghi cờ, đánh thức lượt chờ đang có — lượt hỏi kế tiếp không chờ hết nhịp
  const co = { suKien: false }
  let danhThuc: (() => void) | null = null
  const bo = (tc.nghe ?? (n => ngheSuKien(null, n)))(sk => {
    if (sk.doi_tuong !== 'viec' || sk.doi_tuong_id !== String(id)) return
    co.suKien = true
    danhThuc?.()
  })
  let hong = 0
  try {
    while (tc.conTheoDoi()) {
      co.suKien = false
      let v: ViecTho
      try {
        v = await motViec(id)
        hong = 0
      } catch (e) {
        // mạng chập chờn / máy chủ tạm lỗi: hỏi lại sau một nhịp (việc vẫn chạy trên máy thợ); lỗi khác hay hỏng liền LAN_HONG_TOI_DA lần → ném
        if (!(e instanceof LoiApi) || !(e.status === 0 || e.status >= 500) || ++hong >= LAN_HONG_TOI_DA) throw e
        await ngu(NHIP_HOI_PHIEU_MS)
        continue
      }
      if (!tc.conTheoDoi()) return null
      tc.capNhat?.(v)
      if (!dangMo(v)) return v
      if (co.suKien) continue
      await Promise.race([ngu(NHIP_HOI_PHIEU_MS), new Promise<void>(r => { danhThuc = r })])
      danhThuc = null
    }
    return null
  } finally {
    bo()
  }
}

/** Việc đọc phiếu đã thôi mở → kết quả như bản Python trả; việc lỗi → LoiApi mang câu của máy thợ (mã của lỗi tệp — anh_khong_hop_le,
 *  qua_nhieu_trang… — hay `doc_phieu_loi`); bị hủy → LoiApi `da_huy`. */
export function ketQuaViec(v: ViecTho): KetQuaDoc {
  if (v.trang_thai === 'xong' && v.ket_qua && Array.isArray(v.ket_qua.dong)) return v.ket_qua as unknown as KetQuaDoc
  if (v.trang_thai === 'huy') throw new LoiApi(0, 'da_huy', 'Đã hủy lượt đọc phiếu.')
  const ma = typeof v.ket_qua?.ma === 'string' ? v.ket_qua.ma : 'doc_phieu_loi'
  throw new LoiApi(422, ma, v.loi || 'Máy thợ không đọc được phiếu — thử lại, hoặc gõ tay Tờ / Thửa.')
}

/** Câu trạng thái của việc đọc phiếu đang mở. */
export const cauChoPhieu = (v: Pick<ViecTho, 'trang_thai'>) =>
  v.trang_thai === 'dang_lam' ? 'Máy thợ đang đọc phiếu…' : 'Đang chờ máy thợ nhận việc đọc phiếu…'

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
  return `Đơn đang có ${cu} — áp dụng ${ds.length} dòng sẽ chuyển sang Nông nghiệp nhiều thửa, thửa này không vào bảng thửa (chọn lại mẫu cũ vẫn còn).`
}

/** Áp các dòng đã soát vào form: một dòng và đơn đang là đơn một thửa → ô Tờ / Thửa của đơn; nhiều dòng → đơn chuyển sang Nông nghiệp
 *  nhiều thửa (đơn đã lưu đang sửa thì không đổi được mẫu → lỗi) và từng dòng vào dòng trống kế tiếp của bảng thửa (thiếu thì thêm dòng),
 *  bỏ dòng có tờ + thửa đã có trong bảng. Ô địa chỉ dòng điền như khi gõ tay (dienDiaChiDong); diện tích, mục đích do trang tự điền theo
 *  danh sách phân loại (tra thửa) như khi gõ tay. Dòng thiếu tờ hoặc thửa không áp. → câu báo kết quả. */
export function apDungPhieu(o: FormPhieu, dong: (Pick<DongPhieu, 'to' | 'thua'> & { dien_tich?: string })[]): { them: number; trung: number; doiMau: boolean; cau: string } {
  const ds = dong.map(d => ({ to: d.to.trim(), thua: d.thua.trim(), dien_tich: d.dien_tich?.trim() ?? '' })).filter(d => d.to && d.thua)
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
    if (d.dien_tich) r.dien_tich = d.dien_tich
    o.dienDiaChiDong(r)
    them++
    i++
  }
  const cau = [`Đã thêm ${them} thửa vào bảng các thửa`, trung ? `bỏ ${trung} thửa đã có trong bảng` : '',
    doiMau ? 'đơn chuyển sang Nông nghiệp nhiều thửa' : ''].filter(Boolean).join(' — ') + '.'
  return { them, trung, doiMau, cau }
}
