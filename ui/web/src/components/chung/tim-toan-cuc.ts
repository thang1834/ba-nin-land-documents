// Tìm toàn cục trong bảng lệnh Ctrl K (28/11/2026 — docs/ke-hoach-cai-thien.md CN-2; máy chủ: GET /api/v1/dia-ban/{id}/tim?q=,
// trung_tam/tim.py). Gõ từ TIM_TOI_THIEU ký tự: ngoài trang / lệnh, bảng lệnh hiện thêm các nhóm hồ sơ của địa bàn đang làm — Tiếp nhận,
// Nhập đơn, Rà soát OCR, Sổ theo dõi (mã nhóm = mã trang). Giãn gõ GIAN_GO_MS, lượt mới hủy lượt cũ (AbortSignal), không tự thử lại; chưa
// chọn địa bàn thì không gọi máy chủ. Chọn một kết quả → đúng trang kèm tham số mở thẳng mục đó (queryMo — trang đọc lúc mở và khi
// tham số đổi).
import { reactive } from 'vue'
import type { LocationQueryRaw } from 'vue-router'
import { LoiApi } from '../../api/client'
import { tenTrang, type Trang } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import { chu, type KhoaChu } from '../../ngon-ngu'

export const TIM_TOI_THIEU = 2
export const GIAN_GO_MS = 250

export interface MucTimTt {
  nhan: string; phu: string
  id?: number; ngay?: string                          // Tiếp nhận (id, ngày nhận), Nhập đơn (id)
  phien?: string; bang?: string; dong?: string        // Rà soát OCR: mã phiên, bảng, ID dòng
  tab?: string; ma_to_thua?: string                   // Sổ theo dõi
}
export interface NhomTimTt { ma: string; ds: MucTimTt[]; con_nua: boolean }
export interface KetQuaTim { kieu: 'ma' | 'to_thua' | 'ten'; nhom: NhomTimTt[] }
export type GoiTim = (diaBanId: number, q: string, huy: AbortSignal) => Promise<KetQuaTim>

/** Chuỗi gõ như máy chủ nhận: gộp khoảng trắng. */
export const gonChu = (q: string) => q.split(/\s+/).filter(Boolean).join(' ')

/** Tham số địa chỉ để trang mở thẳng kết quả — Tiếp nhận ?ngay&mo, Nhập đơn ?mo, Rà soát ?phien&bang&dong, Sổ theo dõi ?sheet&tim. */
export function queryMo(ma: string, m: MucTimTt): LocationQueryRaw | null {
  if (ma === 'tiep_nhan' && m.id != null && m.ngay) return { ngay: m.ngay, mo: String(m.id) }
  if (ma === 'nhap_don' && m.id != null) return { mo: String(m.id) }
  if (ma === 'ra_soat_ocr' && m.phien && m.dong) return { phien: m.phien, bang: m.bang ?? '', dong: m.dong }
  if (ma === 'so_theo_doi' && m.tab && m.ma_to_thua) return { sheet: m.tab, tim: m.ma_to_thua }
  return null
}

/** Nhãn phụ máy chủ dựng (phu, các phần nối ' · ' — trung_tam/tim.py, kiem_trung.py) theo ngôn ngữ (#1046 đợt 99):
 *  chỉ phần cuối là nhãn cố định (trạng thái Tiếp nhận/Nhập đơn/Rà soát, tên sheet Sổ theo dõi, 'dòng N' của Đã làm)
 *  mới dịch; mã/ngày/tên thôn/tên phiên/tên chủ giữ nguyên, phần cuối lạ giữ nguyên văn. */
const KHOA_PHU_TIM: Record<string, KhoaChu> = {
  'Đang chụp': 'tn.ls_tt_dang_chup', 'Chờ chuyển': 'tn.ls_tt_cho_chuyen', 'Trùng mã': 'tn.ls_tt_trung',
  'Lỗi chuyển': 'tn.ls_tt_loi_chuyen', 'Đã chuyển': 'tn.ls_tt_da_chuyen',
  'Đã lưu': 'vo.tim_tt_da_luu', 'Đã chuyển OCR': 'vo.tim_tt_da_chuyen_ocr',
  'Chưa kiểm': 'rsfd.tt_chua', 'Đã kiểm': 'rsfd.tt_da', 'Loại bỏ': 'rsfd.tt_loai',
  'Thửa phân loại': 'vo.tim_sheet_phan_loai', 'Hồ sơ OCR': 'vo.tim_sheet_ho_so_ocr',
}
export function nhanPhuTim(phu: string): string {
  if (!phu) return phu
  const phan = phu.split(' · ')
  const cuoi = phan[phan.length - 1]!
  const m = cuoi.match(/^dòng (\d+)$/)
  if (m) phan[phan.length - 1] = chu('vo.tim_dong', { dong: m[1]! })
  else if (KHOA_PHU_TIM[cuoi]) phan[phan.length - 1] = chu(KHOA_PHU_TIM[cuoi])
  return phan.join(' · ')
}

/** Nhãn chính máy chủ dựng: Sổ theo dõi 'Tờ {tờ} thửa {thửa}' theo ngôn ngữ; nhóm/nhãn khác giữ nguyên. */
export function nhanNhanTim(maNhom: string, nhan: string): string {
  if (maNhom !== 'so_theo_doi') return nhan
  const m = nhan.match(/^Tờ (.+) thửa (.+)$/)
  return m ? chu('vo.tim_to_thua', { to: m[1]!, thua: m[2]! }) : nhan
}

export interface MucBangLenh { label: string; suffix?: string; icon?: string; to?: { path: string; query: LocationQueryRaw }; disabled?: boolean }
export interface NhomBangLenh { id: string; label: string; items: MucBangLenh[]; ignoreFilter: true }

/** Kết quả → nhóm của UCommandPalette (không lọc lại bằng fuse): chỉ nhóm có kết quả và có trang trong danh sách trang của bản này;
 *  nhóm còn nữa ghi thêm "còn nữa". Lỗi → một nhóm một dòng câu lỗi (không bấm được). */
export function nhomKetQua(kq: KetQuaTim | null, dsTrang: Trang[], loi = ''): NhomBangLenh[] {
  if (loi) return [{ id: '_tim_loi', label: chu('vo.tim_ho_so'), items: [{ label: loi, disabled: true }], ignoreFilter: true }]
  const out: NhomBangLenh[] = []
  for (const n of kq?.nhom ?? []) {
    const t = dsTrang.find(x => x.ma === n.ma)
    if (!t || !n.ds.length) continue
    const items = n.ds.flatMap((m): MucBangLenh[] => {
      const q = queryMo(n.ma, m)
      return q ? [{ label: nhanNhanTim(n.ma, m.nhan), suffix: nhanPhuTim(m.phu), icon: bieuTuong(t.bieu_tuong), to: { path: t.duong_dan, query: q } }] : []
    })
    if (items.length) out.push({ id: `_tim_${n.ma}`, label: n.con_nua ? chu('vo.tim_con_nua', { trang: tenTrang(t) }) : tenTrang(t), items, ignoreFilter: true })
  }
  return out
}

/** Bộ tìm của bảng lệnh: dat(địa bàn, chữ gõ) mỗi lần ô tìm đổi; dung() khi đóng bảng. tt.dang: đang chờ / đang gọi; tt.ketQua giữ
 *  kết quả của lượt xong gần nhất tới khi lượt mới về (đỡ nháy). */
export function taoBoTim(goi: GoiTim, cho = GIAN_GO_MS) {
  const tt = reactive({ dang: false, ketQua: null as KetQuaTim | null, loi: '', chu: '' })
  let hen: ReturnType<typeof setTimeout> | undefined
  let luot: AbortController | null = null
  function dung() {
    clearTimeout(hen)
    luot?.abort()
    luot = null
  }
  function dat(diaBanId: number | null | undefined, q: string) {
    dung()
    const chuGo = gonChu(q)
    if (diaBanId == null || chuGo.length < TIM_TOI_THIEU) {
      Object.assign(tt, { dang: false, ketQua: null, loi: '', chu: '' })
      return
    }
    tt.dang = true
    hen = setTimeout(() => {
      const l = luot = new AbortController()
      goi(diaBanId, chuGo, l.signal).then(kq => {
        if (l.signal.aborted) return
        Object.assign(tt, { ketQua: kq, loi: '', chu: chuGo, dang: false })
      }, (e: unknown) => {
        if (l.signal.aborted) return
        Object.assign(tt, { ketQua: null, loi: e instanceof LoiApi ? e.loi : chu('vo.tim_khong_duoc'), chu: chuGo, dang: false })
      })
    }, cho)
  }
  return { tt, dat, dung }
}
