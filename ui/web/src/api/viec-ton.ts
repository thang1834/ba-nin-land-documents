// Việc tồn + trạng thái máy thợ của ĐỊA BÀN ĐANG CHỌN cho thanh bên (28/11/2026 — GET /api/v1/dia-ban/{id}/viec-ton, trung_tam/viec_ton.py):
// chấm máy thợ ở mục Chạy bước OCR (xám = không máy thợ nào còn hỏi việc), huy hiệu số ở mục Tiếp nhận hồ sơ (hồ sơ chưa chuyển quá N
// ngày) và Rà soát OCR (báo cáo Bước 5 chờ bàn giao; số dòng Chưa kiểm chỉ ghi ở câu rê chuột — thường hàng nghìn, làm huy hiệu thì
// đứng "99+" mãi). Một bản cho cả trang (như viec-web.ts).
// Đọc lúc mở, khi đổi địa bàn, khi có sự kiện liên quan của địa bàn (gom lại, cách lượt đọc trước ít nhất CACH_TOI_THIEU_MS) và mỗi
// NHIP_MS; tab ẩn thì không gọi, hiện lại mà số đã cũ thì đọc ngay. Mất mạng / lỗi: giữ số cũ, lượt sau đọc lại (không báo).
import { onScopeDispose, reactive, watch } from 'vue'
import { BO_QUA } from './hang-viec'
import { trangThai } from './trang-thai'
import { ngheSuKien, trungTam, type SuKien } from './trung-tam'
import { web } from './web'

export interface ViecCuaToi { id: number; loai: string; trang_thai: string; tien_do: number }
export interface ViecTon {
  may_tho: { song: boolean; nghe_luc: string | null }
  /** `so_cua_toi`: số việc đang mở của chính người này, đếm đủ; `cua_toi` chỉ vài việc mới nhất (máy chủ cắt) — đếm thì dùng số. */
  /** `anh_cho`: việc ảnh / PDF / OCR cho máy thợ đang chờ (việc nền, không nằm trong `cho`; máy chủ cũ không gửi). */
  viec: { cho: number; dang_lam: number; so_cua_toi?: number; cua_toi: ViecCuaToi[]; anh_cho?: number }
  ton: { tiep_nhan: number; tiep_nhan_tong: number; so_ngay: number; chua_kiem: number; bao_cao: number }
}
/** Nhắc ở một mục của thanh bên: `so` = chữ của huy hiệu ('' = không có số), `cham` = chấm máy thợ, `cau` = câu đọc được (tooltip, aria). */
export interface NhacMuc { so: string; cham: '' | 'song' | 'tat'; cau: string }

export const NHIP_MS = 60_000
export const CHO_SU_KIEN_MS = 2000
export const CACH_TOI_THIEU_MS = 10_000
export const MAY_THO_TAT = 'Máy thợ đang tắt — việc OCR sẽ chờ'
/** Câu cho người không phải quản trị viên ở trang Chạy bước OCR (lệnh bật máy thợ chỉ quản trị viên thấy — MayThoDich.vue). */
export const MAY_THO_TAT_NHO = 'Máy thợ đang tắt — nhờ quản trị viên bật'
/** Sự kiện làm đổi một trong các số (việc: chỉ lúc đổi trạng thái — xem `lienQuan`). */
const DOI_TUONG = new Set(['viec', 'tn_ho_so', 'ra_soat_dong', 'ra_soat_bang', 'bao_cao', 'ban_giao'])

export const viecTon = reactive({ dl: null as ViecTon | null })

/** Số trong câu, có dấu chấm hàng nghìn ("1.240 dòng chưa kiểm"). */
const so = (n: number): string => n.toLocaleString('vi-VN')

/** Chữ của huy hiệu: 0 / chưa biết → '' (không hiện), quá 99 → '99+'. */
export const soHuyHieu = (n: number | null | undefined): string => (!n || n < 0 ? '' : n > 99 ? '99+' : String(n))

/** Câu trạng thái máy thợ: "Máy thợ đang tắt — việc OCR sẽ chờ" / "Máy thợ đang chạy · N việc chờ" ('' khi chưa đọc được). */
export function cauMayTho(vt: ViecTon | null): string {
  if (!vt) return ''
  if (!vt.may_tho.song) return MAY_THO_TAT + (vt.viec.anh_cho ? ` · ${vt.viec.anh_cho} việc ảnh chờ` : '')
  const toi = vt.viec.so_cua_toi ?? vt.viec.cua_toi.length
  const anh = vt.viec.anh_cho ? ` · ${vt.viec.anh_cho} việc ảnh chờ` : ''
  return `Máy thợ đang chạy${vt.viec.cho ? ` · ${vt.viec.cho} việc chờ` : ''}${anh}${toi ? ` · ${toi} việc của bạn` : ''}`
}

/** Nhắc của mục `ma` (mã trang); null = không có gì để nhắc. */
export function nhacMuc(ma: string, vt: ViecTon | null): NhacMuc | null {
  if (!vt) return null
  const t = vt.ton
  if (ma === 'luong_ocr') return { so: '', cham: vt.may_tho.song ? 'song' : 'tat', cau: cauMayTho(vt) }
  if (ma === 'tiep_nhan') {
    return t.tiep_nhan > 0 ? { so: soHuyHieu(t.tiep_nhan), cham: '',
      cau: `${so(t.tiep_nhan)} hồ sơ chưa chuyển quá ${t.so_ngay} ngày (tổng ${so(t.tiep_nhan_tong)} chưa chuyển)` } : null
  }
  if (ma !== 'ra_soat_ocr' || (t.chua_kiem <= 0 && t.bao_cao <= 0)) return null
  // huy hiệu chỉ đếm báo cáo chờ bàn giao (số nhỏ, làm được ngay); dòng chưa kiểm thường hàng nghìn suốt lúc làm → chỉ ở câu
  const cau = [t.chua_kiem > 0 ? `${so(t.chua_kiem)} dòng chưa kiểm` : '', t.bao_cao > 0 ? `${so(t.bao_cao)} báo cáo chờ bàn giao` : ''].filter(Boolean).join(' · ')
  return { so: soHuyHieu(t.bao_cao), cham: '', cau }
}

// ------------------------------------------------------------------------------------------------ đọc
let soNguoi = 0
let lucDoc = 0
let luot = 0
let nhip: ReturnType<typeof setInterval> | null = null
let hen: ReturnType<typeof setTimeout> | null = null
let dungNghe: (() => void) | null = null

function idDiaBan(): number | null {
  return web.dsDiaBan.find(d => d.ma === trangThai.nguCanh?.dia_ban)?.id ?? null
}

/** Đọc ngay (tab ẩn / chưa chọn địa bàn thì thôi). Đổi địa bàn giữa lúc hỏi: bỏ kết quả của địa bàn cũ. */
export async function docViecTon() {
  const id = idDiaBan()
  const l = ++luot
  if (id === null) {
    viecTon.dl = null
    return
  }
  if (document.hidden) return
  lucDoc = Date.now()
  try {
    const dl = await trungTam.get<ViecTon>(`/api/v1/dia-ban/${id}/viec-ton`, undefined, { thuLai: false })   // lượt sau là lần thử lại
    if (l === luot) viecTon.dl = dl?.may_tho && dl.viec && dl.ton ? dl : null      // trả lời không đúng khuôn: coi như chưa có số
  } catch { /* mất mạng / hết phiên: giữ số cũ */ }
}

function lienQuan(sk: SuKien): boolean {
  if (sk.dia_ban_id !== idDiaBan() || !DOI_TUONG.has(sk.doi_tuong)) return false
  if (sk.doi_tuong !== 'viec') return true
  const v = sk.du_lieu as { loai?: string; trang_thai?: string; tien_do?: number }
  return !BO_QUA.has(v.loai ?? '') && !(v.trang_thai === 'dang_lam' && (v.tien_do ?? 0) > 0)      // tiến độ nhích: số không đổi
}
function khiSuKien(sk: SuKien) {
  if (hen || !lienQuan(sk)) return
  hen = setTimeout(() => { hen = null; void docViecTon() }, Math.max(CHO_SU_KIEN_MS, lucDoc + CACH_TOI_THIEU_MS - Date.now()))
}
function khiDoiHien() {
  if (!document.hidden && Date.now() - lucDoc >= NHIP_MS) void docViecTon()
}
function doiDiaBan() {
  viecTon.dl = null
  void docViecTon()
}

/** Dùng trong setup(): bắt đầu theo dõi (một bộ cho mọi thành phần), dừng khi không còn ai dùng. */
export function useViecTon() {
  if (!soNguoi++) {
    nhip = setInterval(() => { void docViecTon() }, NHIP_MS)
    document.addEventListener('visibilitychange', khiDoiHien)
    dungNghe = ngheSuKien(null, khiSuKien)
  }
  const dungXem = watch(idDiaBan, doiDiaBan, { immediate: true })
  onScopeDispose(() => {
    dungXem()
    if (--soNguoi > 0) return
    _datLaiViecTon()
  })
  return viecTon
}

/** Dừng mọi thứ, về trạng thái ban đầu (cũng dùng trong test). */
export function _datLaiViecTon() {
  if (nhip) clearInterval(nhip)
  if (hen) clearTimeout(hen)
  nhip = hen = null
  document.removeEventListener('visibilitychange', khiDoiHien)
  dungNghe?.()
  dungNghe = null
  soNguoi = 0
  lucDoc = 0
  luot++
  viecTon.dl = null
}
