// Tự lưu tab Quy chủ của thẻ thửa (TheThua.vue): nạp giá trị lúc mở thẻ (GET /api/ban-do/thua), lưu ô đổi (PUT /api/ban-do/quy-chu) —
// hoặc hai tuyến cùng dạng của máy chủ trung tâm (…/ban-do/thua, …/ban-do/quy-chu — trang Bản đồ truyền `dich` của nguồn đang xem).
// Hai chốt chống ghi nhầm (soát PR #143):
// - Mọi phản hồi đến SAU khi người dùng đã sang thửa khác bị bỏ (chỉ còn báo bản đồ tô lại thửa cũ): không thì thẻ đề "thửa 5" mà giữ
//   mã 81_2 của lần lưu trước, gõ tên cho thửa 5 sẽ ghi vào 81_2.
// - Ô sửa trong lúc một lần lưu đang chờ không bị bỏ: lưu xong chỉ nạp lại ô đã gửi (ô người dùng gõ tiếp giữ nguyên) rồi lưu lần nữa.
import { ref } from 'vue'
import { api, LoiApi } from '../../../api/client'
import { thongBao } from '../../../api/thong-bao'
import type { ThuocTinh } from './ban-do-leaflet'

export interface GhiNen { cho: number; dang: string; loi: string; xong_luc: string }
export interface O { chu: string; ghi_chu: string }
export interface The {
  ma: string; to: string; so_thua: unknown; trang_thai: string; tdp: string; che_do: 'may' | 'kho' | 'trung_tam'; chu_b1: string; sheet: string
  ly_do: '' | 'tdp_khac'; sua_luc: string; phien: string; o: O
  /** Thửa không có trong danh sách phân loại Bước 1: vẫn quy chủ được, tên chỉ để nhận diện (không vào danh sách — 18/11/2026). */
  ngoai_ds?: boolean
  ban_ghi: Record<string, string> | null; ghi_nen: GhiNen | null
  /** Máy chủ trung tâm: người sửa lần cuối trên máy chủ (giá trị đang hiện là của lần sửa đó). */
  sua_boi?: string
}
export interface KetQuaLuu {
  da_luu: string[]; cau: string; the: The; thua: ThuocTinh | null; xung_dot: { cot: string; ly_do: string; hien_tai?: string }[]
}
/** Hai lời gọi của tab Quy chủ — máy này (mặc định) hoặc máy chủ trung tâm (components/ban_do/nguon.ts). */
export interface DichQuyChu {
  the(tham: Record<string, string>): Promise<The>
  luu(than: Record<string, unknown>): Promise<KetQuaLuu>
}
const DICH_MAY: DichQuyChu = {
  the: tham => api.get<The>('/api/ban-do/thua', tham),
  luu: than => api.put<KetQuaLuu>('/api/ban-do/quy-chu', than),
}

const O_KHOA = ['chu', 'ghi_chu'] as const

/** khoa(): định danh thửa đang mở trên thẻ ('' = không có); daLuu(mã, thuộc tính): vá thửa trên bản đồ; dich(): nơi đọc / lưu. */
export function useTuLuuQuyChu(khoa: () => string, daLuu: (ma: string, p: ThuocTinh) => void, dich: () => DichQuyChu = () => DICH_MAY) {
  const the = ref<The | null>(null)
  const loiThe = ref('')
  const o = ref<O>({ chu: '', ghi_chu: '' })
  const canhBao = ref<string[]>([])
  const loiLuu = ref('')
  const dangLuu = ref(false)
  let luuLai = false
  let cachThe = ''                        // cách xem lúc mở thẻ ('hai_cap': số tờ là tờ 2 cấp) — gửi kèm khi nạp và khi lưu thẻ đó

  async function nap(soTo: string, ma: string, cach = '') {
    const k = khoa()
    cachThe = cach
    the.value = null
    loiThe.value = ''
    canhBao.value = []
    loiLuu.value = ''
    try {
      const t = await dich().the({ so_to: soTo, ma, ...(cach ? { cach } : {}) })
      if (khoa() !== k) return
      the.value = t
      o.value = { ...t.o }
    } catch (e) {
      if (khoa() === k) loiThe.value = e instanceof LoiApi ? e.loi : ''
    }
  }

  /** Ô đã gửi → giá trị mới của máy chủ; ô người dùng sửa tiếp trong lúc chờ (khác giá trị đã gửi) → giữ. */
  function napO(gui: O, moi: O) {
    const cu = o.value
    o.value = { chu: cu.chu === gui.chu ? moi.chu : cu.chu, ghi_chu: cu.ghi_chu === gui.ghi_chu ? moi.ghi_chu : cu.ghi_chu }
  }

  async function luu() {
    const t = the.value
    if (!t) return
    if (dangLuu.value) { luuLai = true; return }
    const gui: O = { ...o.value }
    if (O_KHOA.every(c => gui[c].trim() === t.o[c])) return
    const k = khoa()
    dangLuu.value = true
    loiLuu.value = ''
    try {
      const kq = await dich().luu({ so_to: t.to, ma: t.ma, gia_tri: gui, goc: t.o, ban_ghi_goc: t.ban_ghi,
        ...(cachThe ? { cach: cachThe } : {}) })
      if (kq.thua) daLuu(t.ma, kq.thua)                     // bản đồ tô lại thửa vừa lưu, kể cả khi thẻ đã sang thửa khác
      if (khoa() !== k) return
      the.value = kq.the
      napO(gui, kq.the.o)
      canhBao.value = kq.xung_dot.map(x => `Không lưu "${x.cot}": ${x.ly_do}` + (x.hien_tai !== undefined ? ` — trên kho giờ là "${x.hien_tai}"` : '')
        + '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.')
      if (kq.cau) thongBao(kq.cau, kq.xung_dot.length ? 'error' : 'success')
    } catch (e) {
      if (khoa() !== k) return
      if (e instanceof LoiApi && e.ma === 'du_lieu_doi' && e.than.the) {       // tab / máy khác vừa sửa cùng ô: nạp giá trị mới
        the.value = e.than.the as The
        napO(gui, the.value.o)
        canhBao.value = [e.loi]
      } else if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') {
        loiLuu.value = e.loi
      }
    } finally {
      dangLuu.value = false
      // lần rời ô bị hoãn trong lúc chờ: lưu tiếp cho thửa ĐANG MỞ (luu() đọc the.value hiện tại) — kể cả khi đã sang thửa khác và gõ
      // ở thửa mới trong lúc lần lưu của thửa cũ chưa về (không thì ô thửa mới treo tới lần rời ô sau, không báo)
      if (luuLai) { luuLai = false; void luu() }
    }
  }

  return { the, loiThe, o, canhBao, loiLuu, dangLuu, nap, luu }
}
