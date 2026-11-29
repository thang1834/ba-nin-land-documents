// Ảnh trang của trang Tiếp nhận (TiepNhanTrungTam.vue; tách ra 29/11/2026, UX-5): thẻ ảnh không gửi được Authorization → tải bằng fetch
// rồi dựng URL blob (nhớ theo trang + góc xoay + góc nắn — trung-tam.ts khoaAnh; `chuaNan` = ảnh chưa nắn cho khung Chỉnh 4 góc).
// 19/11/2026: trang tải trước mọi trang của hồ sơ đang chọn (khung ảnh ImageViewer lật trang không chờ) và đo cỡ ảnh thật (đã xoay / nắn)
// cho khung. URL blob thu lại khi gỡ trang (`thuHet`).
import { ref } from 'vue'
import { apiTiepNhan } from './api-tiep-nhan'
import { type HoSoTt, khoaAnh, type TrangTt } from './trung-tam'

/** Cỡ thật của ảnh ở `url` ([rộng, cao]); không đọc được → null. */
export function doCo(url: string): Promise<[number, number] | null> {
  return new Promise(ok => {
    const im = new Image()
    im.onload = () => ok(im.naturalWidth ? [im.naturalWidth, im.naturalHeight] : null)
    im.onerror = () => ok(null)
    im.src = url
  })
}

/** `ct`: hồ sơ đang chọn; `baoLoi`: cách trang báo lỗi tải ảnh. */
export function useAnhTrang(ct: () => HoSoTt | null, baoLoi: (e: unknown) => void, doCoAnh = doCo) {
  const anh = ref<Record<string, string>>({})             // khoaAnh → URL blob
  const coAnh = ref<Record<string, [number, number]>>({})
  const dangTaiAnh = new Set<string>()
  async function taiAnh(t: TrangTt, chuaNan = false) {
    const h = ct()
    const khoa = khoaAnh(t, chuaNan)
    if (!h || anh.value[khoa] || dangTaiAnh.has(khoa)) return
    dangTaiAnh.add(khoa)
    try {
      const url = URL.createObjectURL(await apiTiepNhan.anh(h, t, chuaNan))
      const co = await doCoAnh(url)
      if (co) coAnh.value = { ...coAnh.value, [khoa]: co }
      anh.value = { ...anh.value, [khoa]: url }
    } catch (e) { baoLoi(e) } finally { dangTaiAnh.delete(khoa) }
  }
  function thuHet() {
    for (const u of Object.values(anh.value)) URL.revokeObjectURL(u)
  }
  return { anh, coAnh, taiAnh, thuHet }
}
