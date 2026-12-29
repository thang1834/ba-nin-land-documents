// Lịch sử từng ô của trang Rà soát OCR (máy chủ trung tâm, 23/11/2026; tách khỏi pages/ra_soat_ocr.vue 01/12/2026, UX-5 —
// docs/giao-dien.md mục 4). Khung Lịch sử (lich_su/LichSu.vue): dòng đang mở lúc bấm nút / cả hồ sơ / dòng đã xóa của bảng, khôi phục
// được. Dấu "ô đã có người sửa" đọc một lần cho cả bảng, đọc lại sau mỗi lần bảng đọc lại và sau khi người khác lưu (gộp các lần dồn dập).
import { computed, onBeforeUnmount, ref } from 'vue'
import { LoiApi } from '../../api/client'
import {
  dauLuoi, dongDaXoa, khoiPhucDong, khoiPhucLuot, khoiPhucO, lichSuPhien, nhanThongBaoKhoiPhuc, oDaSua, type DauBang, type DongLs, type KhoiPhuc, type PhamVi,
} from '../lich_su/lich-su'
import { nhaO } from './luoi-ra-soat'
import type { Bang } from './nguon'
import type { DongRs } from './ra-soat'
import { chu } from '../../ngon-ngu'

export const GOM_DAU_MS = 600

export function useLichSuRaSoat(p: {
  bang: () => Bang | null; dong: () => DongRs | null
  /** Mọi dòng của hồ sơ đang xem (chế độ Bảng). */
  dongHoSo: () => DongRs[]
  /** Ghi khôi phục (giữ sự kiện của các dòng `ds` trong lúc ghi) rồi đọc lại bảng; trả câu của máy chủ. */
  ghi: (ds: DongRs[], viec: () => Promise<{ thong_bao: string }>) => Promise<string>
}) {
  const dauBang = ref<DauBang>({})
  let henDau = 0
  let lanDau = 0
  function henNapDau() {
    window.clearTimeout(henDau)
    henDau = window.setTimeout(() => void napDau(), GOM_DAU_MS)
  }
  async function napDau() {
    const b = p.bang()
    const lan = ++lanDau
    if (b?.phien_id === undefined) { dauBang.value = {}; return }
    try {
      const d = await oDaSua(b.phien_id, b.bang)
      if (lan === lanDau) dauBang.value = d
    } catch { /* chỉ mất dấu ô đã sửa: lần đọc sau */ }
  }
  const moLichSu = ref(false)
  /** Bảng khác (đổi phiên / bảng / địa bàn): dấu ô đã sửa và khung Lịch sử là của bảng cũ. */
  function boBangCu() {
    lanDau++
    dauBang.value = {}
    moLichSu.value = false
  }
  const dauDong = computed(() => { const d = p.dong(); return d ? dauBang.value[d._id] : undefined })
  const dauSuaLuoi = computed(() => dauLuoi(dauBang.value, p.dongHoSo().map(d => d._id)))
  const coLichSu = computed(() => p.bang()?.phien_id !== undefined)
  const lichSuCua = ref<{ phienId: number; bang: string; maDong: string; maHoSo: string } | null>(null)
  function xemLichSu(id?: string) {
    const b = p.bang(), d = (id !== undefined && p.dongHoSo().find(r => r._id === id)) || p.dong()
    if (b?.phien_id === undefined || !d) return
    nhaO()
    lichSuCua.value = { phienId: b.phien_id, bang: b.bang, maDong: d._id, maHoSo: d._ma_ho_so }
    moLichSu.value = true
  }
  const phamViLichSu = computed<PhamVi[]>(() => {
    const c = lichSuCua.value
    if (!c) return []
    const nap = (tham: Record<string, string>) => (truoc_id: number | null) => lichSuPhien(c.phienId, { bang: c.bang, ...tham, truoc_id })
    return [{ ma: 'dong', nhan: chu('rs.ls_dong_nay'), nap: nap({ ma_dong: c.maDong }) },
      { ma: 'ho_so', nhan: chu('rs.ls_ca_ho_so'), nap: nap({ ma_ho_so: c.maHoSo }), nhieuDong: true },
      { ma: 'da_xoa', nhan: chu('rs.ls_dong_da_xoa'), napXoa: () => dongDaXoa(c.phienId, c.bang) }]
  })
  const dongCuaLs = (d: Pick<DongLs, 'ban_ghi_id' | 'ma_dong'>) =>
    p.bang()?.dong.find(r => Number(r.id) === d.ban_ghi_id) ?? p.bang()?.dong.find(r => r._id === d.ma_dong)
  const khoiPhuc: KhoiPhuc = {
    conDong: d => !!dongCuaLs(d),
    async o(d, cot, dongY) {
      const r = dongCuaLs(d)
      if (!r) throw new LoiApi(404, 'khong_co', chu('rs.dong_khong_con_bang'))
      return nhanThongBaoKhoiPhuc(await p.ghi([r], () => khoiPhucO(Number(r.id), { phien_ban: Number(r.phien_ban), lich_su_id: d.lich_su_id, o: cot, dong_y: dongY })))
    },
    luot: async luot => nhanThongBaoKhoiPhuc(await p.ghi(p.bang()?.dong ?? [], () => khoiPhucLuot(lichSuCua.value!.phienId, luot))),
    dong: async id => nhanThongBaoKhoiPhuc(await p.ghi([], () => khoiPhucDong(lichSuCua.value!.phienId, id))),
  }
  onBeforeUnmount(() => window.clearTimeout(henDau))
  return { henNapDau, boBangCu, dauDong, dauSuaLuoi, coLichSu, moLichSu, lichSuCua, xemLichSu, phamViLichSu, khoiPhuc }
}
