// Hàng việc của một địa bàn trên máy chủ trung tâm, MỘT bản cho cả trang (22/11/2026 — trước đó thanh bên, bảng Việc, trang Quản trị mỗi
// nơi tự hỏi GET /api/v1/dia-ban/{id}/viec mỗi 3–6 giây: 25.954 lượt một ngày với vài người dùng):
//   - Đọc danh sách một lần lúc có nơi cần, sau đó ÁP SỰ KIỆN `viec` của luồng sự kiện chung (trung-tam.ts ngheSuKien): máy chủ phát một
//     sự kiện mang cả việc ở mọi chuyển trạng thái và mỗi lần tiến độ / câu tiến độ đổi (trung_tam/viec.py _phat), nên % về sau khoảng
//     1 giây mà không phải hỏi lại gì.
//   - Luồng đang nối: chỉ đọc lại cả danh sách làm lưới đỡ (DO_* — máy thợ ngừng giữa chừng không có sự kiện nào, `qua_han` tính theo giờ
//     máy chủ lúc đọc); thẻ ẩn thì thôi đọc, hiện lại thì đọc ngay; luồng vừa nối (lại) thì đọc một lần bù khoảng trống.
//   - Luồng chưa nối / đứt: hỏi theo nhịp cũ (NHIP_*).
//   - Nhiều nơi cùng cần một địa bàn dùng chung lượt đọc đang bay và kết quả.
import { dangMo, dsViec, type ViecTho } from '../components/may_tho/may-tho'
import { ngheSuKien, type SuKien } from './trung-tam'

export type ViecWeb = ViecTho & { nguoi_tao_id?: number | null; lan_nhan?: number }
/** Việc nền máy chủ tự xếp, người dùng không bấm (ghi sổ nền, đọc mã bìa Tiếp nhận) — không hiện, không báo, không tính là "có việc
 *  đang chạy". */
export const BO_QUA = new Set(['cap_nhat_so', 'doc_bia', 'do_gt', 'sheet_bcn', 'xoa_anh', 'anh_trang', 'anh_ra_soat', 'doc_phieu', 'anh_don'])
/** Nhịp hỏi khi KHÔNG có luồng sự kiện. */
export const NHIP_CO_VIEC = 3000
export const NHIP_RANH = 6000
export const NHIP_AN = 15_000
/** Lưới đỡ khi luồng sự kiện đang nối. */
export const DO_CO_VIEC = 30_000
export const DO_RANH = 120_000
/** Danh sách đọc trong khoảng này thì nơi mới cần (luồng đang nối) / thẻ vừa hiện lại dùng luôn. */
export const GAN_DAY_MS = 2000

export interface NguoiXem {
  /** Số việc mới nhất cần có. */
  gioiHan: number
  /** Danh sách (mới nhất trước) vừa đọc / vừa đổi theo sự kiện. */
  nhan: (ds: ViecWeb[]) => void
  loi?: (e: unknown) => void
}
interface Kho {
  id: number
  ds: ViecWeb[] | null
  gioiHan: number                                        // số việc của lần đọc ra `ds`
  lucDoc: number
  loi: boolean                                           // lần đọc gần nhất hỏng: hỏi lại theo nhịp cũ
  hoi: { p: Promise<void>; gioiHan: number } | null      // lượt đọc đang bay
  tiep: Promise<void> | null                             // lượt đọc xếp ngay sau lượt đang bay
  cho: ViecWeb[]                                         // sự kiện về trong lúc đọc: áp lại lên kết quả (có thể đọc trước sự kiện)
  hen: ReturnType<typeof setTimeout> | null
  nguoi: Set<NguoiXem>
}

const cacKho = new Map<number, Kho>()
let dungNghe: (() => void) | null = null
let noi = false
const an = () => document.hidden

/** Áp một việc từ sự kiện vào danh sách (trả bản mới; không đổi gì thì trả chính `ds`). Luồng mở lại có thể phát lại sự kiện cũ: việc đã
 *  đóng không mở lại, lần nhận cũ không đè lần mới, việc lạ chỉ thêm khi mới hơn mọi việc đang có. */
export function gopViec(ds: ViecWeb[], v: ViecWeb, gioiHan: number): ViecWeb[] {
  const cu = ds.find(x => x.id === v.id)
  if (!cu) return v.id > (ds[0]?.id ?? 0) ? [v, ...ds].slice(0, gioiHan) : ds
  if ((!dangMo(cu) && dangMo(v)) || (v.lan_nhan ?? 0) < (cu.lan_nhan ?? 0)) return ds
  return ds.map(x => (x === cu ? v : x))
}

const coViecChay = (k: Kho) => !!k.ds?.some(v => dangMo(v) && !BO_QUA.has(v.loai))
function nhip(k: Kho): number | null {
  if (noi && !k.loi) return an() ? null : coViecChay(k) ? DO_CO_VIEC : DO_RANH
  return an() ? NHIP_AN : coViecChay(k) ? NHIP_CO_VIEC : NHIP_RANH
}
function lich(k: Kho) {
  if (k.hen) clearTimeout(k.hen)
  k.hen = null
  const ms = k.nguoi.size ? nhip(k) : null
  if (ms !== null) k.hen = setTimeout(() => { void doc(k) }, ms)
}
function bao(k: Kho) {
  for (const n of [...k.nguoi]) if (n.gioiHan <= k.gioiHan) n.nhan(k.ds!)     // cần nhiều hơn bản đang có: lượt đọc của họ đang tới
}

/** Đọc danh sách; đang có lượt đọc đủ dài thì chờ chung lượt đó. `moi`: cần bản đọc SAU lúc gọi (vừa xếp / hủy việc, luồng vừa nối) —
 *  đọc thêm một lượt ngay sau lượt đang bay. */
function doc(k: Kho, moi = false): Promise<void> {
  if (!k.nguoi.size) return Promise.resolve()
  const can = Math.max(...[...k.nguoi].map(n => n.gioiHan))
  if (k.hoi) {
    if (!moi && k.hoi.gioiHan >= can) return k.hoi.p
    return k.tiep ??= k.hoi.p.then(() => { k.tiep = null; return doc(k) })
  }
  const p = (async () => {
    try {
      const ds: ViecWeb[] = await dsViec(k.id, null, can)
      k.ds = k.cho.reduce((d, v) => gopViec(d, v, can), ds)
      k.gioiHan = can
      k.lucDoc = Date.now()
      k.loi = false
      if (k.nguoi.size) batNghe()                        // luồng đã đóng hẳn vì hết phiên mà nay đọc được: nghe lại
      bao(k)
    } catch (e) {
      k.loi = true
      for (const n of [...k.nguoi]) n.loi?.(e)
    } finally {
      k.hoi = null
      k.cho = []
      lich(k)
    }
  })()
  k.hoi = { p, gioiHan: can }
  return p
}

function nhanSuKien(sk: SuKien) {
  if (sk.doi_tuong !== 'viec' || sk.dia_ban_id === null) return
  const k = cacKho.get(sk.dia_ban_id)
  const v = sk.du_lieu as unknown as ViecWeb
  if (!k || typeof v?.id !== 'number' || typeof v.trang_thai !== 'string') return
  if (k.hoi) k.cho.push(v)
  if (!k.ds) return
  const coViec = coViecChay(k)
  const ds = gopViec(k.ds, v, k.gioiHan)
  if (ds === k.ds) return
  k.ds = ds
  if (!k.hoi && coViecChay(k) !== coViec) lich(k)        // đổi giữa có / không có việc chạy: đổi nhịp lưới đỡ (không hẹn lại mỗi sự kiện)
  bao(k)
}

function batNghe() {
  if (dungNghe) return
  dungNghe = ngheSuKien(null, nhanSuKien, {
    ketNoi: co => {
      noi = co
      for (const k of cacKho.values()) {
        if (co) void doc(k, true)
        else lich(k)
      }
    },
    het: () => {
      dungNghe = null
      noi = false
      for (const k of cacKho.values()) lich(k)
    },
  })
}
function khiDoiHien() {
  for (const k of cacKho.values()) {
    if (!an() && Date.now() - k.lucDoc >= GAN_DAY_MS) void doc(k)
    else lich(k)
  }
}

/** Theo dõi hàng việc của một địa bàn: `nhan` được gọi với danh sách sau lần đọc đầu và mỗi lần đổi. `docLai`: đọc lại ngay (vừa xếp /
 *  hủy việc). Gọi `dung` khi thôi dùng. */
export function theoDoiHangViec(diaBanId: number, ng: NguoiXem): { docLai: () => Promise<void>; dung: () => void } {
  if (!cacKho.size) document.addEventListener('visibilitychange', khiDoiHien)
  let k = cacKho.get(diaBanId)
  if (!k) {
    k = { id: diaBanId, ds: null, gioiHan: 0, lucDoc: 0, loi: false, hoi: null, tiep: null, cho: [], hen: null, nguoi: new Set() }
    cacKho.set(diaBanId, k)
  }
  const kho = k
  kho.nguoi.add(ng)
  if (kho.ds && noi && !kho.loi && kho.gioiHan >= ng.gioiHan && Date.now() - kho.lucDoc < GAN_DAY_MS) {
    queueMicrotask(() => { if (kho.ds && kho.nguoi.has(ng)) ng.nhan(kho.ds) })
  } else void doc(kho)
  batNghe()
  return {
    docLai: () => doc(kho, true),
    dung: () => {
      if (!kho.nguoi.delete(ng) || kho.nguoi.size) return
      if (kho.hen) clearTimeout(kho.hen)
      cacKho.delete(diaBanId)
      if (cacKho.size) return
      document.removeEventListener('visibilitychange', khiDoiHien)
      dungNghe?.()
      dungNghe = null
      noi = false
    },
  }
}
