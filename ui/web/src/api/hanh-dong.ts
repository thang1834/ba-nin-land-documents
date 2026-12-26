// Một nút / một thao tác: khóa trong lúc chờ (chống bấm đúp), giữ lỗi để hiện, thông báo nổi khi bị từ chối vì bận (423).
import { ref } from 'vue'
import { LoiApi } from './client'
import { baoLoi } from './thong-bao'
import { chu } from '../ngon-ngu'

export function useHanhDong<A extends unknown[], T>(ham: (...a: A) => Promise<T>, tuyChon: { imLang?: boolean } = {}) {
  const dang = ref(false)
  const loi = ref<LoiApi | null>(null)
  async function chay(...a: A): Promise<T | undefined> {
    if (dang.value) return undefined
    dang.value = true
    loi.value = null
    try {
      return await ham(...a)
    } catch (e) {
      const l = e instanceof LoiApi ? e : new LoiApi(0, 'loi_trinh_duyet', chu('chung.loi_trinh_duyet_tai_lai'))
      loi.value = l
      // 409 ngu_canh_doi đã có dải vàng; 'dang_gui' là bấm đúp — không báo thêm
      if (!tuyChon.imLang && l.ma !== 'ngu_canh_doi' && l.ma !== 'dang_gui') baoLoi(l)
      return undefined
    } finally {
      dang.value = false
    }
  }
  return { chay, dang, loi }
}
