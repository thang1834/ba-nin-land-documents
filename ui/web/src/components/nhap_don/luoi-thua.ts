// Lưới nhiều thửa của trang Nhập đơn (mẫu nnN — pages/nhap_don.vue; tách ra 29/11/2026, UX-5): cột theo thứ tự đã nhớ, kéo tiêu đề đổi
// chỗ, bấm tiêu đề sắp; gõ như Excel (ô vuông kéo chép ô / cả dòng, Ctrl + D, Enter / ↓ ↑, ← → ở mép ô, dán khối từ Excel); bôi đen khối
// ô để điền / xóa / chép cả khối; menu chuột phải ô STT (Chèn / Xóa dòng); nút ＋ Thêm dòng kèm số dòng. Logic thuần ở bo-cuc.ts; ở đây
// là trạng thái + sự kiện của lưới, template vẫn ở trang. Mô tả đầy đủ: docs/giao-dien.md mục 3c.
import { computed, nextTick, onBeforeUnmount, ref, type Ref, watch } from 'vue'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import {
  chepVung, COT_THUA, cotKe, type CotDien, danKhoi, dienDong, docCotThua, doiCho, dongTaiY, ghiCotThua, ghiVung, huongRoiO, type KhoaCotThua,
  laKhoiDan, laNhieuO, moRongVung, tachDan, TRUONG_COT, type ViTriO, type VungO,
} from './bo-cuc'
import { COT_SAP, type CotSap, SO_DONG_THEM_MAX, soDongThem, type taoDon } from './don'
import { chu, type KhoaChu } from '../../ngon-ngu'
import { nhanGoiYTo, nhanLoaiDat } from './nhan-mac-dinh'

type Don = ReturnType<typeof taoDon>

const KEO_COT: KhoaChu = 'nd.keo_cot'
export const NUT_COT_MAC_DINH: KhoaChu = 'nd.cot_ve_ban_dau'
// Hướng dẫn (8) của mẫu đơn PL01: "đến ngày …/…/…", "Lâu dài" hoặc "-/-" — gõ ngày thì đơn in "đến ngày …"
export const GOI_Y_THOI_HAN: KhoaChu = 'nd.goi_y_thoi_han'
const CAU_PHAN_LOAI: KhoaChu = 'nd.cau_phan_loai'
const CAU_CHUA_BUOC1: KhoaChu = 'nd.cau_chua_buoc1'
export const GOI_Y_SAP: KhoaChu = 'nd.goi_y_sap'
export const NAM_O: KhoaChu = 'nd.nam_o'
export const NAM_DONG: KhoaChu = 'nd.nam_dong'
export const GOI_Y_VUNG: KhoaChu = 'nd.goi_y_vung'
// menu chuột phải ở ô STT của một dòng (12/11/2026 — như Excel; thay nút × cuối dòng: bấm trúng là mất cả dòng, không hỏi)
export const MUC_CHEN_DONG: KhoaChu = 'nd.muc_chen_dong'
export const MUC_XOA_DONG: KhoaChu = 'nd.muc_xoa_dong'
export const GOI_Y_STT: KhoaChu = 'nd.goi_y_stt'
// nút ＋ Thêm dòng + ô số dòng cạnh nút (mặc định 1): thêm ngần ấy dòng một lần; số ngoài 1–SO_DONG_THEM_MAX được kẹp lại và hiện lại
export const NHAN_SO_THEM: KhoaChu = 'nd.nhan_so_them'
/** Ctrl / ⌘ + V khối ô: lưới tối đa ngần này dòng. */
export const SO_DONG_DAN_MAX = 1000

/** `bangThua`: ref của bảng lưới (template ref đặt ở trang). */
export function useLuoiThua(d: Pick<Don, 'f' | 'md' | 'phanLoai' | 'themDong' | 'chenDong' | 'xoaDong' | 'dienDiaChiDong' | 'sapBang'>,
  bangThua: Ref<HTMLTableElement | null>) {
  const { f, md, phanLoai, themDong, chenDong, xoaDong, dienDiaChiDong, sapBang } = d

  // ---- cột theo thứ tự đã nhớ, kéo tiêu đề để đổi chỗ (bo-cuc.ts); độ rộng theo % để lưới co theo khung
  const goiYLoai = computed(() => chu('nd.ma_loai_dat') + (md.value?.loai_dat.nnN ?? []).map(([m, t]) => `${m} (${nhanLoaiDat(m, t)})`).join(', '))
  const cotThua = computed(() => {
    const dn: Record<KhoaCotThua, { nhan: string; goi_y: string; rong: string }> = {
      thua: { nhan: chu('nd.cot_thua'), goi_y: chu('nd.cot_thua_goi_y'), rong: 'var(--gtdd-khoang-9-phan-tram)' },
      to: { nhan: chu('nd.cot_to'), goi_y: `${chu('nd.cot_to_goi_y')}\n${nhanGoiYTo(md.value?.goi_y_to ?? '')}`, rong: 'var(--gtdd-khoang-7-5-phan-tram)' },
      // 27/11/2026 (người dùng: bỏ chữ xám dưới lưới): ý nghĩa cột PL và câu địa bàn chưa có Bước 1 chỉ còn ở tooltip tiêu đề cột này
      pl: { nhan: chu('nd.cot_pl'), goi_y: phanLoai.co_buoc1 ? chu(CAU_PHAN_LOAI) : `${chu(CAU_PHAN_LOAI)}\n${phanLoai.loi || chu(CAU_CHUA_BUOC1)}`, rong: '26px' },
      dia_chi: { nhan: chu('nd.cot_dia_chi'), goi_y: chu('nd.cot_dia_chi_goi_y'), rong: 'var(--gtdd-khoang-17-phan-tram)' },
      dien_tich: { nhan: chu('nd.cot_dien_tich'), goi_y: chu('nd.cot_dien_tich_goi_y'), rong: 'var(--gtdd-khoang-11-5-phan-tram)' },
      loai_dat: { nhan: chu('nd.cot_muc_dich'), goi_y: goiYLoai.value, rong: 'var(--gtdd-khoang-13-phan-tram)' },
      thoi_han: { nhan: chu('nd.cot_thoi_han'), goi_y: chu(GOI_Y_THOI_HAN), rong: 'var(--gtdd-khoang-13-phan-tram)' },
      nguon_goc: { nhan: chu('nd.cot_nguon_goc'), goi_y: chu('nd.cot_nguon_goc_goi_y'), rong: '' },                    // phần còn lại
    }
    return thuTuCot.value.map(k => ({ khoa: k, ...dn[k], goi_y: dn[k].goi_y + chu(KEO_COT) }))
  })
  const thuTuCot = ref<KhoaCotThua[]>(docCotThua())
  const keoCot = ref<KhoaCotThua | null>(null)
  const thaCot = ref<{ khoa: KhoaCotThua; sau: boolean } | null>(null)
  function batDauKeoCot(k: KhoaCotThua, e: DragEvent) {
    keoCot.value = k
    if (e.dataTransfer) {
      e.dataTransfer.effectAllowed = 'move'
      e.dataTransfer.setData('text/plain', k)             // Firefox chỉ bắt đầu kéo khi có dữ liệu
    }
  }
  function keoQuaCot(k: KhoaCotThua, e: DragEvent) {
    if (!keoCot.value) return
    e.preventDefault()                                    // cho thả
    const o = (e.currentTarget as HTMLElement).getBoundingClientRect()
    thaCot.value = keoCot.value === k ? null : { khoa: k, sau: e.clientX > o.left + o.width / 2 }
  }
  function thaVaoCot() {
    const tu = keoCot.value
    const den = thaCot.value
    thoiKeoCot()
    if (!tu || !den) return
    thuTuCot.value = doiCho(thuTuCot.value, tu, den.khoa, den.sau)
    ghiCotThua(thuTuCot.value)
  }
  // Bấm tiêu đề cột Thửa / Tờ / Địa chỉ / DT / Mục đích: sắp lưới theo cột đó, bấm lại giảm dần (27/11/2026); kéo tiêu đề vẫn là đổi chỗ cột
  const sapCot = ref<{ khoa: CotSap; giam: boolean } | null>(null)
  const laCotSap = (k: KhoaCotThua): k is CotSap => (COT_SAP as readonly string[]).includes(k)
  function sapTheo(k: KhoaCotThua) {
    if (!laCotSap(k)) return
    vung.value = null
    const giam = sapCot.value?.khoa === k && !sapCot.value.giam
    sapCot.value = { khoa: k, giam }
    oDang.value = null
    sapBang(k, giam)
  }
  function thoiKeoCot() {
    keoCot.value = null
    thaCot.value = null
  }
  function cotVeMacDinh() {
    thuTuCot.value = [...COT_THUA]
    ghiCotThua(thuTuCot.value)
  }

  // ---- như Excel: chép ô / cả dòng bằng ô vuông ở góc (kéo), Ctrl + D, Enter / ↓ ↑ sang dòng kế (bo-cuc.ts: dienDong)
  const oDang = ref<{ dong: number; cot: KhoaCotThua } | null>(null)             // ô đang gõ: nơi hiện ô vuông để kéo
  const dien = ref<{ tu: number; den: number; cot: CotDien } | null>(null)      // đang kéo: dòng nguồn → dòng dưới con trỏ
  const dongLuoi = () => [...(bangThua.value?.tBodies[0]?.rows ?? [])]
  function roiLuoi(e: FocusEvent) {
    if (!dien.value && !bangThua.value?.contains(e.relatedTarget as Node | null)) oDang.value = null
  }
  /** Ô (dòng i, cột) có nằm trong vùng sắp được chép không — tô nền khi đang kéo. */
  function seDien(i: number, cot: CotDien): boolean {
    const dd = dien.value
    if (!dd || i === dd.tu || i < Math.min(dd.tu, dd.den) || i > Math.max(dd.tu, dd.den)) return false
    return dd.cot === '*' ? cot !== 'pl' : dd.cot === cot
  }
  function chepDong(tu: number, den: number, cot: CotDien) {
    const nhan = dienDong(f.bang, tu, den, cot)
    if (cot === '*' || cot === 'thua' || cot === 'to') for (const i of nhan) dienDiaChiDong(f.bang[i]!)      // như khi tự gõ Thửa / Tờ
  }
  function batDauDien(i: number, cot: CotDien, e: PointerEvent) {
    if (e.button !== 0) return                            // 12/11/2026: chuột phải vào ô vuông của cột STT là mở menu chèn / xóa dòng, không kéo chép
    const nam = e.currentTarget as HTMLElement
    nam.setPointerCapture?.(e.pointerId)                  // kéo ra ngoài ô vuông vẫn nhận pointermove
    dien.value = { tu: i, den: i, cot }
    const di = (ev: PointerEvent) => {
      if (dien.value) dien.value = { ...dien.value, den: dongTaiY(dongLuoi().map(r => r.getBoundingClientRect().bottom), ev.clientY) }
    }
    const xong = (ev: PointerEvent) => {
      nam.removeEventListener('pointermove', di)
      nam.removeEventListener('pointerup', xong)
      nam.removeEventListener('pointercancel', xong)
      const dd = dien.value
      dien.value = null
      if (dd && ev.type === 'pointerup') chepDong(dd.tu, dd.den, dd.cot)
    }
    nam.addEventListener('pointermove', di)
    nam.addEventListener('pointerup', xong)
    nam.addEventListener('pointercancel', xong)
  }
  function phimO(e: KeyboardEvent, i: number, cot: KhoaCotThua) {
    if (e.isComposing) return                             // đang gõ dấu tiếng Việt: Enter là chốt chữ
    if (phimVung(e, i, cot)) return
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'd') {
      e.preventDefault()                                  // trình duyệt: Ctrl / ⌘ + D = đánh dấu trang
      if (i > 0) chepDong(i - 1, i, cot)
      return
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return
    const o = e.target as HTMLInputElement
    if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.shiftKey && o.tagName === 'INPUT') {
      // ← →: sang ô bên cạnh (cả ô chọn) khi con trỏ chữ đã ở mép ô hoặc cả ô đang bôi đen — còn lại là phím của con trỏ chữ
      const ngang = huongRoiO(e.key, o.selectionStart, o.selectionEnd, o.value.length)
      const ke = ngang ? cotKe(thuTuCot.value, cot, ngang) : null
      if (!ke) return
      e.preventDefault()
      vung.value = null
      vaoO(i, ke)
      return
    }
    if (o.getAttribute('role') === 'combobox') return     // ô chọn tự dùng ↑ ↓ Enter
    const huong = e.key === 'ArrowDown' || (e.key === 'Enter' && !e.shiftKey) ? 1 : e.key === 'ArrowUp' || (e.key === 'Enter' && e.shiftKey) ? -1 : 0
    const j = i + huong
    if (!huong || j < 0) return
    e.preventDefault()
    vung.value = null                                     // sang ô khác: thôi khối (giá trị gõ đã vào cả khối)
    if (j >= f.bang.length) {
      if (e.key !== 'Enter') return
      themDong()                                          // Enter ở dòng cuối: thêm dòng rồi xuống
    }
    vaoO(j, cot)
  }
  /** Ctrl / ⌘ + V một khối ô chép từ Excel (nhiều ô — có Tab / xuống dòng): trải từ ô này sang phải theo thứ tự cột đang bày (bỏ PL) và
   *  xuống dưới, thiếu dòng thì thêm (14/11/2026, học từ CamScan_v2). Một ô thì để ô nhập tự dán như thường. */
  function danO(e: ClipboardEvent, i: number, cot: KhoaCotThua) {
    const khoi = tachDan(e.clipboardData?.getData('text/plain') ?? '')
    if (!laKhoiDan(khoi)) {
      if (laNhieuO(vung.value)) {                         // một ô dán vào khối đang bôi đen: mọi ô của khối nhận giá trị đó
        e.preventDefault()
        ghiKhoi(khoi[0]?.[0] ?? '')
      }
      return
    }
    e.preventDefault()
    const can = Math.min(i + khoi.length, SO_DONG_DAN_MAX)
    while (f.bang.length < can) themDong(Math.min(SO_DONG_THEM_MAX, can - f.bang.length))
    const ghi = danKhoi(f.bang, i, cot, khoi.slice(0, can - i), thuTuCot.value)
    for (const j of ghi) dienDiaChiDong(f.bang[j]!)                                // như khi tự gõ Thửa / Tờ
    if (i + khoi.length > can) thongBao(chu('nd.chi_dan', { so: can - i, max: SO_DONG_DAN_MAX }), 'warning')
  }

  // ---- bôi đen khối ô để sửa nhiều dòng (27/11/2026, người dùng: "cho phép bôi đen để edit nhiều dòng" — bo-cuc.ts: VungO, ghiVung,
  // chepVung, moRongVung): kéo chuột từ ô này sang ô khác, Shift + bấm hay Shift + mũi tên mở rộng từ ô đang gõ (ô neo). Gõ / chọn giá trị
  // ở ô neo thì mọi ô của khối nhận ngay giá trị đó (dòng có Thửa / Tờ tự điền địa chỉ như khi gõ tay); Delete / Backspace xóa cả khối; dán
  // một ô → cả khối; Ctrl + C chép khối dạng bảng (dán sang Excel được). Bấm ô khác, mũi tên / Enter không Shift, Esc, bấm ra ngoài lưới →
  // thôi khối. Sắp / chèn / xóa dòng, nạp đơn khác → thôi khối.
  const vung = ref<VungO | null>(null)
  function ghiKhoi(gt: string) {
    const v = vung.value
    if (!laNhieuO(v)) return
    const ghi = ghiVung(f.bang, v, thuTuCot.value, gt)
    for (const j of ghi) dienDiaChiDong(f.bang[j]!)                                // như khi tự gõ Thửa / Tờ
  }
  // giá trị ô neo đổi trong lúc có khối (gõ, chọn ở ô chọn) → cả khối nhận; khối mới / đổi khối thì chưa ghi gì
  const giaTriNeo = computed(() => {
    const v = vung.value
    if (!laNhieuO(v)) return null
    const t = TRUONG_COT[v.dau.cot][0]
    const r = f.bang[v.dau.dong]
    return t && r ? { khoa: `${v.dau.dong}|${v.dau.cot}|${v.cuoi.dong}|${v.cuoi.cot}`, gt: r[t] } : null
  })
  watch(giaTriNeo, (moi, cu) => {
    if (moi && cu && moi.khoa === cu.khoa && moi.gt !== cu.gt) ghiKhoi(moi.gt)
  })
  watch(() => f.bang, () => { vung.value = null })                                // nạp đơn khác, sắp lại
  /** Ô của lưới dưới điểm (x, y) — kéo chuột chọn khối. */
  function oTaiDiem(x: number, y: number): ViTriO | null {
    const td = document.elementFromPoint(x, y)?.closest<HTMLTableCellElement>('td[data-cot]')
    if (!td || !bangThua.value?.contains(td)) return null
    return { dong: (td.parentElement as HTMLTableRowElement).sectionRowIndex, cot: td.dataset.cot as KhoaCotThua }
  }
  function vaoNeo() {
    const v = vung.value
    if (v) vaoO(v.dau.dong, v.dau.cot)
  }
  function batDauVung(i: number, cot: KhoaCotThua, e: PointerEvent) {
    if (e.button !== 0 || (e.target as Element | null)?.closest('.nd-nam')) return   // ô vuông kéo chép: việc riêng (danh sách xổ vẽ ở cuối trang)
    const neo = vung.value?.dau ?? oDang.value
    // bấm lại vào ô neo khi đang có khối (mở danh sách của ô chọn, sửa chữ): giữ khối — giá trị chọn / gõ vào cả khối
    if (!e.shiftKey && laNhieuO(vung.value) && vung.value.dau.dong === i && vung.value.dau.cot === cot) return
    if (e.shiftKey && neo) {
      e.preventDefault()                                  // giữ tiêu điểm ở ô neo
      vung.value = { dau: neo, cuoi: { dong: i, cot } }
      if (!laNhieuO(vung.value)) vung.value = null
      vaoNeo()
      return
    }
    vung.value = null
    if (e.pointerType === 'touch') return                 // cảm ứng: kéo là cuộn
    const dau = { dong: i, cot }
    const di = (ev: PointerEvent) => {
      const o = oTaiDiem(ev.clientX, ev.clientY)
      if (!o || (!vung.value && o.dong === dau.dong && o.cot === dau.cot)) return
      vung.value = { dau, cuoi: o }
      window.getSelection()?.removeAllRanges()
    }
    const xong = () => {
      document.removeEventListener('pointermove', di)
      document.removeEventListener('pointerup', xong)
      document.removeEventListener('pointercancel', xong)
      if (laNhieuO(vung.value)) vaoNeo()
      else vung.value = null
    }
    document.addEventListener('pointermove', di)
    document.addEventListener('pointerup', xong)
    document.addEventListener('pointercancel', xong)
  }
  /** Phím khi đang ở ô (dòng i, cột): Shift + mũi tên mở rộng khối; có khối thì Delete / Backspace xóa cả khối, Esc thôi khối. true khi đã xử lý. */
  function phimVung(e: KeyboardEvent, i: number, cot: KhoaCotThua): boolean {
    if (e.ctrlKey || e.metaKey || e.altKey) return false
    const doc = e.key === 'ArrowUp' ? -1 : e.key === 'ArrowDown' ? 1 : 0
    const ngang = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0
    if (e.shiftKey && (doc || ngang)) {
      const o = e.target as HTMLInputElement
      // Shift + ← → trong ô đang có chữ, chưa có khối: bôi đen chữ trong ô như thường (trừ khi cả ô đã bôi đen)
      if (ngang && !laNhieuO(vung.value) && o.tagName === 'INPUT' && o.value && !(o.selectionStart === 0 && o.selectionEnd === o.value.length)) {
        return false
      }
      e.preventDefault()
      vung.value = moRongVung(vung.value, { dong: i, cot }, thuTuCot.value, f.bang.length, doc as -1 | 0 | 1, ngang as -1 | 0 | 1)
      if (!laNhieuO(vung.value)) vung.value = null
      return true
    }
    if (!laNhieuO(vung.value)) return false
    if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault()
      ghiKhoi('')
      return true
    }
    if (e.key === 'Escape') {
      vung.value = null
      return true
    }
    return false
  }
  /** Ctrl / ⌘ + C khi có khối: chép cả khối dạng bảng thay cho chữ trong ô. */
  function chepKhoi(e: ClipboardEvent) {
    const v = vung.value
    if (!laNhieuO(v) || !e.clipboardData) return
    e.preventDefault()
    e.clipboardData.setData('text/plain', chepVung(f.bang, v, thuTuCot.value))
  }
  function ngoaiLuoi(e: PointerEvent) {
    if (!bangThua.value?.contains(e.target as Node | null)) vung.value = null
  }
  watch(() => laNhieuO(vung.value), co => {
    if (co) document.addEventListener('pointerdown', ngoaiLuoi, true)
    else document.removeEventListener('pointerdown', ngoaiLuoi, true)
  })
  onBeforeUnmount(() => document.removeEventListener('pointerdown', ngoaiLuoi, true))
  /** Đưa tiêu điểm vào ô (dòng, cột) của lưới và bôi đen cả ô — như Excel: gõ là thay, ← → kế tiếp đi tiếp sang ô bên cạnh. */
  function vaoO(dong: number, cot: KhoaCotThua) {
    void nextTick(() => {
      const o = dongLuoi()[dong]?.querySelector<HTMLInputElement>(`td[data-cot="${cot}"] input`)
      o?.focus()
      o?.select()
    })
  }

  const mucDong = (i: number) => [
    { label: chu(MUC_CHEN_DONG), icon: bieuTuong('add'), onSelect: () => { vung.value = null; chenDong(i) } },
    { label: chu(MUC_XOA_DONG), icon: bieuTuong('delete'), color: 'error' as const, onSelect: () => { vung.value = null; xoaDong(i) } },
  ]
  const soThem = ref('1')
  function themNDong() {
    const n = soDongThem(soThem.value)
    soThem.value = String(n)
    themDong(n)
  }

  return {
    cotThua, thuTuCot, keoCot, thaCot, batDauKeoCot, keoQuaCot, thaVaoCot, thoiKeoCot, sapCot, laCotSap, sapTheo, cotVeMacDinh,
    oDang, dien, roiLuoi, seDien, batDauDien, phimO, danO, vung, batDauVung, chepKhoi, mucDong, soThem, themNDong,
  }
}
