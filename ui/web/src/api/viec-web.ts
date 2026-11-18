// Việc đang chạy của BẢN WEB (app Bá Nin / banin.id.vn/lam-viec — 18/11/2026): cùng các tín hiệu bản trên máy có từ api/viec.ts — vòng
// quay ở dải thu gọn của thanh bên, dòng "Đang chạy: … / Việc gần nhất: …", tiêu đề thẻ "⏳ 45% · …", thông báo nổi khi việc xong / lỗi /
// bị hủy, nhắc "Đọc bản đồ xong", dải "Đang chạy" ở trang Quản trị. Bản trên máy hỏi /api/viec/trang-thai của 8501 (một việc một lúc trên
// máy đó); bản web không có máy chủ đó nên hỏi HÀNG VIỆC của máy chủ trung tâm cho ĐỊA BÀN ĐANG CHỌN (GET /api/v1/dia-ban/{id}/viec, bản
// gọn) — như các trang Chạy bước OCR / Chạy bước Excel / Đổi tên / Quản trị › Bộ bản đồ đang hỏi bảng việc của địa bàn.
//   - "Việc đang chạy" = việc đang làm mới nhất, không có thì việc đang chờ mới nhất; không còn việc mở thì việc vừa kết thúc gần nhất.
//     Việc nền máy chủ tự xếp (cap_nhat_so — dựng lại sổ sau khi sửa bảng) bỏ qua.
//   - Thông báo khi kết thúc chỉ cho việc CHÍNH NGƯỜI NÀY xếp (nguoi_tao_id = id của GET /api/v1/toi): người khác cùng địa bàn xếp việc thì
//     vẫn thấy vòng quay / dòng trạng thái, không bị báo việc của người ta. Chỉ báo việc kết thúc trong lúc tab đang theo dõi (lần hỏi
//     trước còn mở, lần này đã đóng) — mở trang khi việc đã xong từ trước thì không báo.
//   - Đọc bản đồ (doc_ban_do) không qua thông báo chung mà qua `viecWeb.banDo` → NhacDocBanDo.vue (khối nhắc + thông báo, như bản trên máy).
// Không đụng `viec.tt` của api/viec.ts: nhiều thành phần dùng viec.tt.dang_chay để KHÓA nút (máy chủ 8501 khóa sửa khi đang chạy việc) —
// việc ở máy chủ trung tâm / máy thợ không khóa gì trên web.
import { onScopeDispose, reactive, watch } from 'vue'
import { cauTrangThai, dangMo, moTa, type ViecTho } from '../components/may_tho/may-tho'
import { laWeb } from './la-web'
import { trangThai } from './trang-thai'
import { trungTam } from './trung-tam'
import type { TrangThaiViec } from './viec'
import { web } from './web'

export type ViecWeb = ViecTho & { nguoi_tao_id?: number | null }
export interface NhacBanDo { id: number; cau: string; muc: 'success' | 'warning' }

/** Mã trang (Trang.ma) của từng loại việc — vòng quay ở thanh bên và nút "Mở trang" của thông báo dẫn về đó. */
export const TRANG_CUA_LOAI: Record<string, string> = {
  buoc_1: 'luong_excel', buoc_2: 'luong_excel', ocr: 'luong_ocr', bao_cao: 'ra_soat_ocr', doi_ten_doc: 'doi_ten_gcn', doi_ten_doi: 'doi_ten_gcn',
  doc_ban_do: 'quan_tri',
}
const DUONG_RIENG: Record<string, string> = { doc_ban_do: '/quan_tri/bo_ban_do' }
const NHAN_RIENG: Record<string, string> = { bao_cao: 'Bước 5 — Báo cáo Excel' }
/** Việc nền máy chủ tự xếp, người dùng không bấm — không hiện, không báo. */
export const BO_QUA = new Set(['cap_nhat_so'])
export const LOAI_BAN_DO = 'doc_ban_do'
const KET_QUA = { xong: 'xong', loi: 'loi', huy: 'dung' } as const
export const GIOI_HAN = 30
export const NHIP_CO_VIEC = 3000
export const NHIP_RANH = 6000
export const NHIP_AN = 15000

export const viecWeb = reactive({ tt: null as TrangThaiViec | null, banDo: null as NhacBanDo | null })

export const nhanViec = (v: ViecWeb) => NHAN_RIENG[v.loai] ?? moTa(v)

/** Một việc của máy chủ trung tâm → khuôn trạng thái của bản trên máy (TrangThaiViec) để thanh bên / bao-viec.ts dùng chung. `da_chay`
 *  mang câu trạng thái của bảng việc ("Đang làm 45% — …", "Chờ máy thợ nhận", "Xong trong 3 phút…"). */
export function ttTuViec(v: ViecWeb): TrangThaiViec {
  const mo = dangMo(v)
  const pt = v.trang_thai === 'dang_lam' && v.tien_do ? Math.round(v.tien_do) : null
  return {
    dang_chay: mo, nhan: nhanViec(v), ma_viec: `tt:${v.id}`, da_chay: cauTrangThai(v),
    ket_qua: mo ? null : KET_QUA[v.trang_thai as keyof typeof KET_QUA] ?? null,
    so_viec_xong: 0, bat_dau_luc: v.bat_dau_luc ?? '', ket_thuc_luc: v.xong_luc ?? '', loai: v.loai, du_lieu: v.tham_so ?? {}, tong_dong: 0,
    dau_vet: '', tien_do: pt === null ? undefined : { i: pt, n: 100, thong_diep: v.thong_bao ?? '', eta_giay: null, pha_kho: null, pha: '' },
    trang: TRANG_CUA_LOAI[v.loai] ?? '', duong_dan: DUONG_RIENG[v.loai],
  }
}

/** Việc hiện ở thanh bên trong danh sách mới nhất trước: đang làm → đang chờ → việc gần nhất. */
export function chonViec(ds: ViecWeb[]): ViecWeb | null {
  const co = ds.filter(v => !BO_QUA.has(v.loai))
  return co.find(v => v.trang_thai === 'dang_lam') ?? co.find(dangMo) ?? co[0] ?? null
}

/** Việc lần hỏi trước còn mở (`truoc`: id → trạng thái), lần này đã đóng. */
export function vuaKetThuc(truoc: ReadonlyMap<number, string>, ds: ViecWeb[]): ViecWeb[] {
  return ds.filter(v => !BO_QUA.has(v.loai) && !dangMo(v) && (truoc.get(v.id) === 'cho' || truoc.get(v.id) === 'dang_lam'))
}

/** Khối nhắc Đọc bản đồ của một việc doc_ban_do vừa kết thúc; bị hủy → không nhắc. */
export function nhacBanDo(v: ViecWeb): NhacBanDo | null {
  if (v.trang_thai === 'huy') return null
  const ts = v.tham_so ?? {}
  const dgn = Array.isArray(ts.dgn) ? ts.dgn.length : 0
  const bo = `bộ ${String(ts.bo ?? '')}${dgn ? ` · ${dgn} file .dgn` : ''}`
  if (v.trang_thai === 'loi') return { id: v.id, cau: `${bo} — lỗi: ${v.loi ?? ''}`.trim(), muc: 'warning' }
  const may = v.ket_qua?.may ? ` · máy ${String(v.ket_qua.may)}` : ''
  return { id: v.id, cau: `${bo}${may}`, muc: v.ket_qua?.canh_bao ? 'warning' : 'success' }
}

const nghe = new Set<(tt: TrangThaiViec) => void>()
let soNguoi = 0
let hen: ReturnType<typeof setTimeout> | null = null
let dangHoi = false
let truoc: { id: number; tt: Map<number, string> } | null = null
let toi: Promise<number | null> | null = null

function idDiaBan(): number | null {
  return web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)?.id ?? null
}

function layToi(): Promise<number | null> {
  toi ??= trungTam.get<{ nguoi: { id: number } }>('/api/v1/toi').then(r => r.nguoi.id, () => { toi = null; return null })
  return toi
}

function nhip() {
  if (typeof document !== 'undefined' && document.hidden) return NHIP_AN
  return viecWeb.tt?.dang_chay ? NHIP_CO_VIEC : NHIP_RANH
}

/** Một lần hỏi bảng việc của địa bàn đang chọn. Không phải bản web / chưa chọn địa bàn → không có việc. Mất mạng / hết phiên → giữ
 *  trạng thái cũ, lần sau hỏi lại (dải mất kết nối của bản web do các trang tự báo). */
export async function hoiViecWeb() {
  if (dangHoi || !laWeb()) return
  dangHoi = true
  try {
    const id = idDiaBan()
    if (id === null) {
      viecWeb.tt = null
      truoc = null
      return
    }
    const ds = await trungTam.get<ViecWeb[]>(`/api/v1/dia-ban/${id}/viec`, { gioi_han: GIOI_HAN, gon: true })
    if (id !== idDiaBan()) return                        // đổi địa bàn giữa lúc hỏi: bỏ kết quả của địa bàn cũ
    const v = chonViec(ds)
    viecWeb.tt = v ? ttTuViec(v) : null
    const xong = truoc?.id === id ? vuaKetThuc(truoc.tt, ds) : []
    truoc = { id, tt: new Map(ds.map(x => [x.id, x.trang_thai])) }
    if (!xong.length) return
    const minh = await layToi()
    for (const x of xong) {
      if (minh !== null && x.nguoi_tao_id !== minh) continue
      if (x.loai === LOAI_BAN_DO) viecWeb.banDo = nhacBanDo(x) ?? viecWeb.banDo
      const tt = ttTuViec(x)
      for (const f of nghe) f(tt)
    }
  } catch { /* lần sau hỏi lại */ } finally {
    dangHoi = false
  }
}

function lich() {
  if (hen) clearTimeout(hen)
  if (soNguoi <= 0) return
  hen = setTimeout(async () => {
    await hoiViecWeb()
    lich()
  }, nhip())
}

/** Dùng trong setup() của bản web: bắt đầu theo dõi (một bộ hỏi cho mọi thành phần), đổi địa bàn thì hỏi ngay, dừng khi không còn ai
 *  dùng. `onXong`: việc của chính người này vừa kết thúc (khuôn TrangThaiViec — như useViec của bản trên máy). */
export function useViecWeb(onXong?: (tt: TrangThaiViec) => void) {
  soNguoi++
  if (onXong) nghe.add(onXong)
  if (soNguoi === 1) void hoiViecWeb().then(lich)
  const dungXem = watch(() => trangThai.nguCanh?.dia_ban, () => { void hoiViecWeb().then(lich) })
  onScopeDispose(() => {
    soNguoi--
    dungXem()
    if (onXong) nghe.delete(onXong)
    if (soNguoi <= 0 && hen) clearTimeout(hen)
  })
  return viecWeb
}

/** Chỉ cho test: về trạng thái ban đầu. */
export function _datLaiViecWeb() {
  viecWeb.tt = null
  viecWeb.banDo = null
  truoc = null
  toi = null
  dangHoi = false
}
