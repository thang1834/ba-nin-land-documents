// Nhật ký một việc trên máy chủ trung tâm cho LogView (hộp Nhật ký của bảng việc — ViecMayTho.vue; khung đang chạy Bước 1 —
// ViecDangChay.vue): đọc GET /viec/{id}/nhat-ky-truc-tiep, việc còn chờ / đang chạy thì hỏi phần mới mỗi NHIP_HOI_MS (chỉ dòng số > dòng
// cuối đang xem — noiNhatKy), đổi sang nhật ký cuối khi việc xong. Đổi việc (id khác / null) thì bỏ phần cũ, đọc lại từ đầu.
import { onBeforeUnmount, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { chu } from '../../ngon-ngu'
import { dangMo, nhanThongBaoViec, nhatKyViec, NHIP_HOI_MS, noiNhatKy, sauNhatKy, type DongNhatKy, type ViecTho } from './may-tho'

export function useNhatKyViec(lay: () => ViecTho | null) {
  const nk = ref<{ nguon: string; dong: DongNhatKy[] }>({ nguon: '', dong: [] })
  const trangThai = ref('')
  const loi = ref('')
  let hen: ReturnType<typeof setTimeout> | null = null
  let luot = 0

  async function nap() {
    const v = lay()
    if (!v) return
    const l = ++luot
    if (hen) clearTimeout(hen)
    let mo = dangMo(v)
    try {
      const r = await nhatKyViec(v.id, sauNhatKy(nk.value))
      if (l !== luot) return
      nk.value = noiNhatKy(nk.value, r)
      trangThai.value = r.trang_thai === 'dang_lam' ? `${chu('vmt.dang_lam')}${r.tien_do ? ` ${r.tien_do}%` : ''}${r.thong_bao ? ` — ${nhanThongBaoViec(r.thong_bao)}` : ''}` : ''
      loi.value = ''
      mo = r.trang_thai === 'cho' || r.trang_thai === 'dang_lam'
    } catch (e) {
      if (l !== luot) return
      loi.value = e instanceof LoiApi ? e.loi : chu('vmt.loi_doc_nhat_ky')
    }
    if (l === luot && mo && lay()) hen = setTimeout(() => { void nap() }, NHIP_HOI_MS)
  }
  watch(() => lay()?.id, () => {
    luot++
    if (hen) clearTimeout(hen)
    nk.value = { nguon: '', dong: [] }
    trangThai.value = loi.value = ''
    if (lay()) void nap()
  }, { immediate: true })
  onBeforeUnmount(() => {
    luot++
    if (hen) clearTimeout(hen)
  })
  return { nk, trangThai, loi }
}
