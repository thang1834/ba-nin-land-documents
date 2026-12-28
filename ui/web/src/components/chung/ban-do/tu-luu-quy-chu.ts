// Tự lưu tab Quy chủ của thẻ thửa (TheThua.vue): nạp giá trị lúc mở thẻ (…/ban-do/thua), lưu ô đổi (…/ban-do/quy-chu) trên máy chủ
// trung tâm — trang Bản đồ truyền `dich` của nguồn đang xem (components/ban_do/nguon.ts).
// Hai chốt chống ghi nhầm (soát PR #143):
// - Mọi phản hồi đến SAU khi người dùng đã sang thửa khác bị bỏ (chỉ còn báo bản đồ tô lại thửa cũ): không thì thẻ đề "thửa 5" mà giữ
//   mã 81_2 của lần lưu trước, gõ tên cho thửa 5 sẽ ghi vào 81_2.
// - Ô sửa trong lúc một lần lưu đang chờ không bị bỏ: lưu xong chỉ nạp lại ô đã gửi (ô người dùng gõ tiếp giữ nguyên) rồi lưu lần nữa.
import { ref } from 'vue'
import { LoiApi } from '../../../api/client'
import { thongBao } from '../../../api/thong-bao'
import { chu, type KhoaChu } from '../../../ngon-ngu'
import type { ThuocTinh } from './ban-do-leaflet'
import { nhanCauTheThua, nhanCauXungDotTheThua } from '../nhan-the-thua'

export interface GhiNen { cho: number; dang: string; loi: string; xong_luc: string }
export interface O { chu: string; ghi_chu: string }
/** Ba ô tab Tiến độ đơn (D1–D6, 14/12/2026): trạng thái đơn / In lại / ghi chú riêng của bản đồ. */
export interface ODon { trang_thai: string; in_lai: string; ghi_chu_don: string }
export const TRANG_THAI_DON = ['', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu'] as const
export const IN_LAI = ['', 'đã in', 'chưa in'] as const
/** Nhãn hiện của giá trị trạng thái đơn / In lại (#1046): giá trị gửi máy chủ giữ nguyên tiếng Việt, chỉ nhãn theo ngôn ngữ. */
export const KHOA_TRANG_THAI_DON: Record<string, KhoaChu> = {
  'đã thu đơn': 'tt.trang_thai_da_thu_don', 'đã thu hồi': 'tt.trang_thai_da_thu_hoi', 'đã scan gcn': 'tt.trang_thai_da_scan_gcn',
  'đã kiểm, chưa ký': 'tt.trang_thai_da_kiem_chua_ky', 'bán': 'tt.trang_thai_ban', 'đất đấu thầu': 'tt.trang_thai_dat_dau_thau',
}
export const KHOA_IN_LAI: Record<string, KhoaChu> = { 'đã in': 'tt.in_da_in', 'chưa in': 'tt.in_chua_in' }
/** Câu cảnh báo xung đột lưu ô (cot/ly_do/hien_tai của máy chủ giữ nguyên). */
const cauXungDot = (x: { cot: string; ly_do: string; hien_tai?: string }): string =>
  chu('tt.khong_luu', { cot: x.cot, ly_do: x.ly_do, hien: x.hien_tai !== undefined ? chu('tt.khong_luu_hien', { hien_tai: x.hien_tai }) : '' })
/** File sheet TDP (nút "Mở Google Sheets"); TDP chưa ánh xạ → ten_file/url null. */
export interface SheetDrive { tdp: string; ten_file: string | null; url: string | null; quyen: 'xem' | 'sua'; sua_duoc: boolean }
/** Diff/kết quả đẩy trạng thái đơn lên sheet Drive (D2): 'thu' xem diff, 'ghi' theo ma_ke_hoach. */
export interface KetQuaDongBo {
  tdp: string; ten_file?: string; se_ghi: number; giong_nhau: number; bo_qua: number; xung_dot: number
  ma_ke_hoach?: string; da_ghi?: number; cau?: string
  /** tu_dong hai chiều: thửa đã kéo từ sheet về CSDL + ô xung đột giữ giá trị web. */
  da_keo?: string[]; xung_dot_keo?: { ma: string; cot: string; tren_sheet: string; phia_csdl: string; ly_do: string }[]
  chi_tiet_ghi: { ma: string; cot: string; tren_sheet: string; phia_csdl: string; xung_dot?: string }[]
  chi_tiet_bo_qua: { ma: string; loai: string; ly_do: string }[]
}
export interface KetQuaHangLoat { da_chuyen: string[]; bo_qua: { ma: string; ly_do: string }[]; cau: string }
export interface The {
  ma: string; to: string; so_thua: unknown; trang_thai: string; tdp: string; che_do: 'may' | 'trung_tam'; chu_b1: string; sheet: string
  ly_do: '' | 'tdp_khac'; sua_luc: string; phien: string; o: O; don?: ODon
  /** Thửa không có trong danh sách phân loại Bước 1: vẫn quy chủ được, tên chỉ để nhận diện (không vào danh sách — 18/11/2026). */
  ngoai_ds?: boolean
  ghi_nen: GhiNen | null
  /** Máy chủ trung tâm: người sửa lần cuối trên máy chủ (giá trị đang hiện là của lần sửa đó). */
  sua_boi?: string
}
export interface KetQuaLuu {
  da_luu: string[]; cau: string; the: The; thua: ThuocTinh | null; xung_dot: { cot: string; ly_do: string; hien_tai?: string }[]
}
/** Lời gọi của tab Quy chủ + Tiến độ đơn trên máy chủ trung tâm (components/ban_do/nguon.ts). */
export interface DichQuyChu {
  the(tham: Record<string, string>): Promise<The>
  luu(than: Record<string, unknown>): Promise<KetQuaLuu>
  luuDon(than: Record<string, unknown>): Promise<KetQuaLuu>
  chuyenHangLoat(ma: string[], doi: { trang_thai?: string; in_lai?: string }): Promise<KetQuaHangLoat>
  sheetDrive(tdp: string): Promise<SheetDrive>
  dongBoSheet(tdp: string, cheDo: 'thu' | 'ghi' | 'tu_dong', maKeHoach?: string): Promise<KetQuaDongBo>
  timChu(q: string): Promise<{ tong: number; ds: { ma: string; to: string; thua: string; chu: string; trang_thai_don?: string; in_lai?: string }[] }>
}

const O_KHOA = ['chu', 'ghi_chu'] as const

/** khoa(): định danh thửa đang mở trên thẻ ('' = không có); daLuu(mã, thuộc tính): vá thửa trên bản đồ; dich(): nơi đọc / lưu. */
export function useTuLuuQuyChu(khoa: () => string, daLuu: (ma: string, p: ThuocTinh) => void, dich: () => DichQuyChu) {
  const the = ref<The | null>(null)
  const loiThe = ref('')
  const o = ref<O>({ chu: '', ghi_chu: '' })
  const oDon = ref<ODon>({ trang_thai: '', in_lai: '', ghi_chu_don: '' })
  const canhBao = ref<string[]>([])
  const loiLuu = ref('')
  const dangLuu = ref(false)
  let luuLai = false
  let cachThe = ''                        // cách xem lúc mở thẻ ('hai_cap': số tờ là tờ 2 cấp) — gửi kèm khi nạp và khi lưu thẻ đó

  async function nap(soTo: string, ma: string, cach = '') {
    const k = khoa()
    cachThe = cach
    the.value = null
    loiThe.value = ''
    canhBao.value = []
    loiLuu.value = ''
    try {
      const t = await dich().the({ so_to: soTo, ma, ...(cach ? { cach } : {}) })
      if (khoa() !== k) return
      the.value = t
      o.value = { ...t.o }
      oDon.value = { trang_thai: '', in_lai: '', ghi_chu_don: '', ...t.don }
    } catch (e) {
      if (khoa() === k) loiThe.value = e instanceof LoiApi ? e.loi : ''
    }
  }

  /** Ô đã gửi → giá trị mới của máy chủ; ô người dùng sửa tiếp trong lúc chờ (khác giá trị đã gửi) → giữ. */
  function napO(gui: O, moi: O) {
    const cu = o.value
    o.value = { chu: cu.chu === gui.chu ? moi.chu : cu.chu, ghi_chu: cu.ghi_chu === gui.ghi_chu ? moi.ghi_chu : cu.ghi_chu }
  }

  async function luu() {
    const t = the.value
    if (!t) return
    if (dangLuu.value) { luuLai = true; return }
    const gui: O = { ...o.value }
    if (O_KHOA.every(c => gui[c].trim() === t.o[c])) return
    const k = khoa()
    dangLuu.value = true
    loiLuu.value = ''
    try {
      const kq = await dich().luu({ so_to: t.to, ma: t.ma, gia_tri: gui, goc: t.o,
        ...(cachThe ? { cach: cachThe } : {}) })
      if (kq.thua) daLuu(t.ma, kq.thua)                     // bản đồ tô lại thửa vừa lưu, kể cả khi thẻ đã sang thửa khác
      if (khoa() !== k) return
      the.value = kq.the
      napO(gui, kq.the.o)
      canhBao.value = kq.xung_dot.map(cauXungDot)
      if (kq.cau) thongBao(nhanCauTheThua(kq.cau), kq.xung_dot.length ? 'error' : 'success')
    } catch (e) {
      if (khoa() !== k) return
      if (e instanceof LoiApi && e.ma === 'du_lieu_doi' && e.than.the) {       // tab / máy khác vừa sửa cùng ô: nạp giá trị mới
        the.value = e.than.the as The
        napO(gui, the.value.o)
        canhBao.value = [nhanCauXungDotTheThua(e.loi)]
      } else if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') {
        loiLuu.value = e.loi
      }
    } finally {
      dangLuu.value = false
      // lần rời ô bị hoãn trong lúc chờ: lưu tiếp cho thửa ĐANG MỞ (luu() đọc the.value hiện tại) — kể cả khi đã sang thửa khác và gõ
      // ở thửa mới trong lúc lần lưu của thửa cũ chưa về (không thì ô thửa mới treo tới lần rời ô sau, không báo)
      if (luuLai) { luuLai = false; void luu() }
    }
  }

const O_DON_KHOA = ['trang_thai', 'in_lai', 'ghi_chu_don'] as const
  /** Tự lưu tab Tiến độ đơn — cùng chốt chống ghi nhầm như luu(): phản hồi của thửa cũ bị bỏ, 409 nạp giá trị mới. */
  async function luuDon() {
    const t = the.value
    if (!t) return
    if (dangLuu.value) { luuLai = true; return }
    const gocDon: ODon = { trang_thai: '', in_lai: '', ghi_chu_don: '', ...t.don }
    const gui: ODon = { ...oDon.value }
    if (O_DON_KHOA.every(c => gui[c].trim() === gocDon[c])) return
    const k = khoa()
    dangLuu.value = true
    loiLuu.value = ''
    try {
      const kq = await dich().luuDon({ so_to: t.to, ma: t.ma, gia_tri: gui, goc: gocDon,
        ...(cachThe ? { cach: cachThe } : {}) })
      if (kq.thua) daLuu(t.ma, kq.thua)
      if (khoa() !== k) return
      the.value = kq.the
      const moi: ODon = { trang_thai: '', in_lai: '', ghi_chu_don: '', ...kq.the.don }
      oDon.value = { trang_thai: oDon.value.trang_thai === gui.trang_thai ? moi.trang_thai : oDon.value.trang_thai,
        in_lai: oDon.value.in_lai === gui.in_lai ? moi.in_lai : oDon.value.in_lai,
        ghi_chu_don: oDon.value.ghi_chu_don === gui.ghi_chu_don ? moi.ghi_chu_don : oDon.value.ghi_chu_don }
      canhBao.value = kq.xung_dot.map(cauXungDot)
      if (kq.cau) thongBao(nhanCauTheThua(kq.cau), kq.xung_dot.length ? 'error' : 'success')
    } catch (e) {
      if (khoa() !== k) return
      if (e instanceof LoiApi && e.ma === 'du_lieu_doi' && e.than.the) {
        the.value = e.than.the as The
        oDon.value = { trang_thai: '', in_lai: '', ghi_chu_don: '', ...the.value.don }
        canhBao.value = [nhanCauXungDotTheThua(e.loi)]
      } else if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') {
        loiLuu.value = e.loi
      }
    } finally {
      dangLuu.value = false
      if (luuLai) { luuLai = false; void luu() }
    }
  }

  return { the, loiThe, o, oDon, canhBao, loiLuu, dangLuu, nap, luu, luuDon }
}
