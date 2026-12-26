// Ảnh trang của dòng đang xem ở trang Rà soát OCR (pages/ra_soat_ocr.vue; tách ra 01/12/2026, UX-5 — docs/giao-dien.md mục 4).
// Dòng của ảnh = dòng đang mở; chế độ Bảng bấm ô của dòng NGOÀI bộ lọc (dòng đó không thành dòng đang mở) → ảnh + vị trí ô theo dòng
// đó (`idNgoaiLoc`, 22/11/2026 — trước đó khung đỏ nằm ở ô của dòng đang mở). Máy chủ trung tâm: ảnh tải bằng fetch (cần đăng nhập),
// lần lượt từ trang đầu, trang nào xong hiện trang đó. Ảnh hồ sơ KẾ trong danh sách được tải trước (D.131). Ảnh lỗi: form vẫn dùng (Q13).
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import type { TrangAnh, ViTriO } from '../chung/ImageViewer.vue'
import type { Bang, NguonRaSoat } from './nguon'
import type { DongRs } from './ra-soat'
import { chu } from '../../ngon-ngu'

export interface AnhTrang { trang: TrangAnh[]; vi_tri: Record<string, ViTriO>; loi: string }

export function useAnhRaSoat(o: {
  nguon: Pick<NguonRaSoat, 'trangAnh'>; bang: () => Bang | null; dong: () => DongRs | null
  /** {mã hồ sơ: chỉ số các dòng trong `view`} theo thứ tự danh sách đang lọc (ra-soat.theoHoSo). */
  hoSo: () => Map<string, number[]>; view: () => DongRs[]
}) {
  const anh = ref<AnhTrang>({ trang: [], vi_tri: {}, loi: '' })
  const idNgoaiLoc = ref('')
  const dongAnh = computed(() =>
    (idNgoaiLoc.value && o.bang()?.dong.find(r => r._id === idNgoaiLoc.value && r._ma_ho_so === o.dong()?._ma_ho_so)) || o.dong())
  watch(() => o.dong()?._id, () => { idNgoaiLoc.value = '' })

  let lanAnh = 0
  async function napAnh() {
    const d = dongAnh.value, b = o.bang()
    if (!d || !b) { anh.value = { trang: [], vi_tri: {}, loi: '' }; return }
    const lan = ++lanAnh
    try {
      const r = await o.nguon.trangAnh(b, d)
      if (lan !== lanAnh) return
      anh.value = { trang: r.trang, vi_tri: r.vi_tri, loi: '' }
      for (let i = 0; r.taiAnh && i < r.trang.length; i++) {
        if (r.trang[i]!.url || r.trang[i]!.loi) continue
        const url = await r.taiAnh(i).catch(() => '')
        if (lan !== lanAnh) return
        const t = anh.value.trang[i]
        if (t && url) t.url = url
        else if (t) t.loi = chu('anh.khong_tai_duoc', { nhan: t.label })
      }
    } catch (e) {
      if (lan === lanAnh) anh.value = { trang: [], vi_tri: {}, loi: e instanceof LoiApi ? e.loi : chu('rs.anh_khong_doc') }
    }
    void taiTruoc()
  }
  // khóa nạp ảnh là CHUỖI (id dòng, phiên bản bảng, phiên bản của chính dòng đó): dòng khác đổi (sự kiện, lưu) không nạp lại ảnh dòng đang mở
  watch(() => `${dongAnh.value?._id}|${o.bang()?.phien_ban}|${dongAnh.value?.phien_ban ?? ''}`, napAnh)

  const daTaiTruoc = new Set<string>()
  async function taiTruoc() {                            // lần "Lưu và sang dòng kế" có ảnh ngay
    const d = o.dong(), b = o.bang()
    if (!d || !b) return
    const hs = o.hoSo(), view = o.view()
    const ma = [...hs.keys()]
    const ke = ma[ma.indexOf(d._ma_ho_so) + 1]
    const i = ke !== undefined ? hs.get(ke)?.[0] : undefined
    if (i === undefined) return
    const id = view[i]!._id, khoa = `${b.phien}|${b.bang}|${b.phien_ban}|${id}`
    if (daTaiTruoc.has(khoa)) return
    daTaiTruoc.add(khoa)
    try {
      const r = await o.nguon.trangAnh(b, view[i]!)
      for (let j = 0; j < r.trang.length; j++) {
        const t = r.trang[j]!
        if (t.url) { const im = new Image(); im.src = t.url } else if (r.taiAnh && !t.loi) await r.taiAnh(j)
      }
    } catch { /* tải trước hỏng: lượt xem thật sẽ báo */ }
  }
  return { anh, idNgoaiLoc, dongAnh }
}
