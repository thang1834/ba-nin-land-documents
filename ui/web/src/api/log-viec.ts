// Log của việc đang chạy / vừa xong, lấy tăng dần theo số thứ tự dòng (/api/viec/log?sau=K) — dùng chung cho JobPanel và khối Log của
// trang Chạy bước. Không có hẹn giờ riêng: bộ hỏi trạng thái chung (viec.ts, 1 s khi chạy) đổi `dau_vet` khi có dòng mới / việc mới /
// việc xong → lấy phần mới. Giữ tối đa `soDong` dòng cuối.
import { ref, watch } from 'vue'
import { api } from './client'
import { useViec, type DongLog, type TrangThaiViec } from './viec'

export function useLogViec(soDong: () => number, thuoc: (tt: TrangThaiViec) => boolean = () => true) {
  const v = useViec()
  const dong = ref<DongLog[]>([])
  let maViec = ''
  let sau = 0
  let dangLay = false
  let layLai = false

  async function lay(): Promise<void> {
    const tt = v.tt
    if (!tt || !tt.ma_viec || !thuoc(tt)) return
    if (dangLay) {                                // một lần lấy một lúc (hai lần chồng nhau cùng `sau` nhân đôi dòng); lấy thêm sau
      layLai = true
      return
    }
    if (tt.ma_viec !== maViec) {
      maViec = tt.ma_viec
      sau = 0
      dong.value = []
    }
    dangLay = true
    try {
      const kq = await api.get<{ dong: DongLog[]; tong: number; ma_viec: string; mat: boolean }>('/api/viec/log', { sau })
      if (kq.ma_viec === maViec) {
        const moi = kq.dong.filter(d => d.so > sau)
        if (moi.length) {
          sau = moi[moi.length - 1]!.so
          dong.value = (kq.mat ? moi : [...dong.value, ...moi]).slice(-soDong())
        }
      }
    } catch {
      /* lỗi tạm thời: lần đổi dấu vết sau thử lại */
    } finally {
      dangLay = false
    }
    if (layLai) {
      layLai = false
      await lay()
    }
  }

  watch(() => v.tt?.dau_vet, () => { void lay() }, { immediate: true })
  return { dong, lay }
}
