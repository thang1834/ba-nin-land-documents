// Phần thuần của chế độ Bảng trang Rà soát OCR (pages/ra_soat_ocr.vue; tách ra 01/12/2026, UX-5 — hành vi ở docs/giao-dien.md mục 4):
// cột lưới theo bố cục bảng, ô khóa, ô khác bảng (tô vàng), dòng được xóa, nhớ Form ↔ Bảng / Dọc ↔ Ngang, câu lỗi giữa một lô.
// Lưới: LuoiHoSo.vue; logic nhóm thửa: bang-ho-so.ts.
import { ref, type Ref } from 'vue'
import { LoiApi } from '../../api/client'
import type { CotLuoi } from './LuoiHoSo.vue'
import { COT_THUA, type DongBang } from './bang-ho-so'
import type { Bang } from './nguon'
import { mucGoiYRs, nhanLyDoKhongXoaRs, nhanTenCotRs, TRANG_THAI, type DongRs, type NhapForm } from './ra-soat'
import { chu } from '../../ngon-ngu'

export const COT_TT = '_tt', COT_GC = '_gc'               // cột Trạng thái / Ghi chú người kiểm của lưới
// độ rộng cột (px) của lưới: ô ngắn hẹp, họ tên / địa chỉ / nguồn gốc rộng; còn lại 110
export const RONG: Record<string, number> = { C: 100, D: 130, E: 100, H: 180, I: 120, J: 100, K: 70, L: 220, M: 120, N: 110, O: 170, P: 120,
  Q: 220, R: 120, T: 60, U: 60, V: 60, W: 60, X: 230, Z: 70, AA: 80, AB: 230, AE: 70, AF: 80, AG: 230, AJ: 70, AK: 80, AL: 230, AY: 120, AZ: 110 }
const COT_LOAI_DAT = ['Z', 'AE', 'AJ']
const COT_SO = ['AA', 'AF', 'AK']

/** Cột của lưới: cột form của dòng thường (hồ sơ có dòng thường) hoặc của dòng đơn, rồi Trạng thái + Ghi chú người kiểm. */
export function cotLuoiRs(b: Bang, coDongThuong: boolean): CotLuoi[] {
  const cot = (coDongThuong ? b.bo_cuc.thuong : b.bo_cuc.don).flatMap(([c]) => c)
  const ds = (c: string) => {                             // danh sách của ô chọn như form (FormDong.danhSach): bỏ trùng, bỏ rỗng
    const x = COT_LOAI_DAT.includes(c) ? b.goi_y.loai_dat : c === 'X' ? b.goi_y.dia_chi : c === 'K' ? ['Nam', 'Nữ'] : b.goi_y.co_dinh[c]
    return x ? [...new Set(x.filter(Boolean))].map(mucGoiYRs) : null   // nhãn theo ngôn ngữ, giá trị giữ nguyên (#1046 đợt 141)
  }
  return [
    ...cot.map((c): CotLuoi => ({
      khoa: c, nhan: `${c} · ${nhanTenCotRs(b.ten_cot[c] ?? c)}`, rong: RONG[c] ?? 110, ngay: c === 'D', danNgay: c === 'J', so: COT_SO.includes(c),
      ghim: c === 'H', luaChon: ds(c),
      goiY: (COT_THUA as readonly string[]).includes(c) ? chu('rs.cot_thua_goi_y', { cot: c, ten: nhanTenCotRs(b.ten_cot[c] ?? c) }) : undefined,
    })),
    { khoa: COT_TT, nhan: chu('rs.trang_thai'), rong: 110, luaChon: TRANG_THAI.map(mucGoiYRs), goiY: chu('rs.luu_dat_da_kiem') },
    { khoa: COT_GC, nhan: chu('rs.ghi_chu_nguoi_kiem'), rong: 220 },
  ]
}

/** Ô khóa 'ID|cột': cột không thuộc form của loại dòng (dòng đơn ĐKĐĐ), C của dòng đơn (tự tính từ V / W hoặc T / U). */
export function oKhoaLuoi(dong: readonly DongRs[], cot: readonly CotLuoi[], cotForm: (d: DongRs) => string[]): Set<string> {
  const out = new Set<string>()
  for (const d of dong) {
    const co = new Set(cotForm(d))
    for (const c of cot) if (!c.khoa.startsWith('_') && (!co.has(c.khoa) || (c.khoa === 'C' && d.la_dong_don))) out.add(`${d._id}|${c.khoa}`)
  }
  return out
}

/** 'ID|cột' khác bảng (chưa Lưu) — lưới tô vàng; `goc[i]` là giá trị bảng của `ds[i]`. */
export function oDaSuaLuoi(ds: readonly DongBang[], goc: readonly NhapForm[]): Set<string> {
  const out = new Set<string>()
  ds.forEach(({ id, f }, i) => {
    const g = goc[i]!
    for (const [c, v] of Object.entries(f.o)) if (v !== (g.o[c] ?? '')) out.add(`${id}|${c}`)
    if (f.tt !== g.tt) out.add(`${id}|${COT_TT}`)
    if (f.gc !== g.gc) out.add(`${id}|${COT_GC}`)
  })
  return out
}

/** Dòng được xóa trong các dòng `ids` đã chọn của hồ sơ, kèm câu lý do của dòng không được xóa. Chọn hết các dòng máy đọc của hồ sơ thì
 *  dòng máy đọc cuối giữ lại (máy chủ cũng không cho xóa — ui/core/ra_soat.ly_do_khong_xoa). */
export function chonDongXoa(dongHoSo: readonly DongRs[], ids: readonly string[]): { duoc: DongRs[]; khong: string[] } {
  const ds = dongHoSo.filter(r => ids.includes(r._id))
  const khong = ds.filter(r => r.ly_do_khong_xoa).map(r => nhanLyDoKhongXoaRs(r.ly_do_khong_xoa))
  const duoc = ds.filter(r => !r.ly_do_khong_xoa)
  const may = (r: DongRs) => /#[1-9]\d*$/.test(r._id)
  const mayCon = dongHoSo.filter(r => may(r) && !duoc.includes(r))
  const mayChon = duoc.filter(may)
  if (mayChon.length && !mayCon.length) {
    const giu = mayChon[mayChon.length - 1]!
    duoc.splice(duoc.indexOf(giu), 1)
    khong.push(chu('rs.dong_may_cuoi', { id: giu._id, ma: giu._ma_ho_so }))
  }
  return { duoc, khong }
}

/** Lỗi giữa một lô (thêm / xóa / lưu nhiều dòng): câu của lô (`truoc`) đứng trước câu lỗi; lỗi không phải của máy chủ thành câu lỗi trình duyệt. */
export function loiGiuaLo(e: unknown, truoc: string): LoiApi {
  const l = e instanceof LoiApi ? e : new LoiApi(0, 'loi_trinh_duyet', chu('loi.loi_trinh_duyet'))
  return new LoiApi(l.status, l.ma, `${truoc}: ${l.loi}`, l.than)
}

/** Lựa chọn hai nấc nhớ trong localStorage `khoa`: nhớ là `khac` thì `khac`, còn lại `macDinh`; trình duyệt chặn lưu thì chỉ mất phần nhớ. */
export function useHaiNac<T extends string>(khoa: string, macDinh: T, khac: T): { nac: Ref<T>; doi: () => void } {
  let dau = macDinh
  try { if (localStorage.getItem(khoa) === khac) dau = khac } catch { /* trình duyệt chặn đọc: mặc định */ }
  const nac = ref(dau) as Ref<T>
  function doi() {
    nac.value = nac.value === khac ? macDinh : khac
    try { localStorage.setItem(khoa, nac.value) } catch { /* trình duyệt chặn lưu: chỉ mất phần nhớ */ }
  }
  return { nac, doi }
}

/** Ô chọn của lưới nhận chữ đang gõ khi rời ô: trước khi Lưu / Đồng bộ / đổi chế độ thì nhả ô đang gõ. */
export function nhaO() {
  (document.activeElement as HTMLElement | null)?.blur?.()
}
