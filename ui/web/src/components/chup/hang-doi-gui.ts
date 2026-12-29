// Hàng đợi gửi ảnh bền của mục Hồ sơ trang Điện thoại (MucHoSo.vue — 28/11/2026, docs/ke-hoach-cai-thien.md CN-7): iPhone chụp hồ sơ
// trên trình duyệt, mạng di động chập chờn — trước đây ảnh chỉ được gửi lại một lần trong bộ nhớ, rớt mạng lâu / tải lại trang là mất.
// - Ảnh chụp xong (đã cắt trên máy) ghi vào IndexedDB của trình duyệt TRƯỚC khi gửi, kèm Gmail người đăng nhập, địa bàn, hồ sơ, loại,
//   `op`, `thay`, lúc chụp. Gửi tuần tự theo thứ tự chụp (máy chủ đánh số trang theo lúc nhận); 2xx mới xóa. Gửi lại dùng đúng `op` cũ:
//   máy chủ khóa hồ sơ rồi tìm trang cùng op trước khi làm gì (trung_tam/tiep_nhan.py nhan_trang) → không thêm trang trùng.
// - Lỗi tạm (mất mạng 0, 408, 429, 502 / 503 / 504) → giữ, nơi gọi hẹn gửi lại (CHO_GUI_MS, theo Retry-After). 401 → dừng, giữ (người
//   đó quét mã mới thì gửi tiếp). Lỗi khác (hồ sơ đã hủy, ảnh hỏng, không có quyền…) → ảnh đó dừng với câu lỗi, các ảnh sau của CÙNG hồ
//   sơ chờ sau nó (giữ thứ tự trang) tới khi người dùng Thử lại / Bỏ; hồ sơ khác vẫn gửi. Câu lỗi lưu kèm mã/trạng
//   thái/câu gốc (cauLoiCho) để đổi ngôn ngữ sau đó vẫn hiện đúng bản dịch (#1046 đợt 139).
// - Quyền riêng tư (ảnh GCN / CCCD là dữ liệu cá nhân): chỉ đọc / gửi ảnh của người đang đăng nhập; ảnh của người khác bị xóa ngay khi
//   có người khác đăng nhập (api/web.ts datPhienWeb) hay khi mở mục Hồ sơ; Đăng xuất xóa hết (TaiKhoanWeb.vue); quá HAN_CHO_MS thì bỏ.
//   Không ghi tên tệp gốc, không ghi log.
// - IndexedDB không dùng được (chế độ riêng tư, hết chỗ) → lùi về bộ nhớ của trang (`ben` false: ảnh chưa gửi mất khi đóng trang).
import { LoiApi } from '../../api/client'
import { cauLoiMayChu, chu } from '../../ngon-ngu'

/** Ảnh chờ quá chừng này (tính từ lúc chụp) thì bỏ, không gửi nữa. */
export const HAN_CHO_MS = 24 * 3600 * 1000
/** Chờ trước lần gửi lại thứ 1, 2, 3… sau lỗi tạm (lần sau nữa giữ số cuối). */
export const CHO_GUI_MS = [2000, 5000, 15_000, 30_000, 60_000]
/** Trần cho số giây máy chủ bảo đợi (Retry-After). */
export const TRAN_DOI_GUI_MS = 5 * 60_000
export const TEN_DB = 'banin_chup_cho'
const BANG = 'anh'

export type LoaiTrang = 'GCN' | 'GT'
export interface MucCho {
  id: number                 // thứ tự gửi — tăng dần cả qua lần mở lại trang
  nguoi: string              // Gmail người đăng nhập lúc chụp
  diaBan: number
  hoSo: number
  nhan: string               // mã hồ sơ lúc chụp (để hiện)
  loai: LoaiTrang
  op: string
  thay: number | null
  anh: Blob
  tao: number                // lúc chụp (ms)
  loi?: string               // lỗi không tự gửi lại: dừng, chờ Thử lại / Bỏ (câu lúc lỗi xảy ra)
  // Mã/trạng thái/câu gốc của lỗi đó (#1046 đợt 139): hiện lại theo ngôn ngữ đang chọn bằng cauLoiCho, đổi ngôn ngữ
  // sau khi lỗi đã lưu (kể cả qua tải lại trang) vẫn đúng bản dịch. Bản ghi cũ không có ba trường này → hiện `loi`.
  // loiMa '' = lỗi phía trình duyệt (không phải LoiApi) → câu chup.khong_gui_duoc_anh theo ngôn ngữ.
  loiMa?: string
  loiStatus?: number
  loiGoc?: string
}
/** Câu lỗi dừng của một ảnh chờ theo ngôn ngữ đang chọn ('' = không có lỗi). */
export function cauLoiCho(m: Pick<MucCho, 'loi' | 'loiMa' | 'loiStatus' | 'loiGoc'>): string {
  if (!m.loi) return ''
  if (m.loiMa === undefined) return m.loi
  return m.loiMa ? cauLoiMayChu(m.loiMa, m.loiStatus ?? 0, m.loiGoc ?? m.loi) : chu('chup.khong_gui_duoc_anh')
}
export type MucChoMoi = Omit<MucCho, 'id' | 'loi' | 'loiMa' | 'loiStatus' | 'loiGoc'>

export interface KhoCho {
  /** Ảnh mới thêm có sống qua lần tải lại trang không. */
  readonly ben: boolean
  them(m: MucCho): Promise<void>
  /** Mọi ảnh chờ, theo id tăng dần. */
  tatCa(): Promise<MucCho[]>
  xoa(id: number): Promise<void>
  /** Đặt / bỏ (undefined) lỗi dừng của một ảnh; `chiTiet` = mã/trạng thái/câu gốc để hiện lại theo ngôn ngữ (cauLoiCho). */
  datLoi(id: number, loi: string | undefined, chiTiet?: { ma: string; status: number; goc: string }): Promise<void>
}

// ------------------------------------------------------------------------------------------------ kho trong bộ nhớ
export function khoBoNho(): KhoCho {
  const ds = new Map<number, MucCho>()
  return {
    ben: false,
    async them(m) { ds.set(m.id, { ...m }) },
    async tatCa() { return [...ds.values()].sort((a, b) => a.id - b.id) },
    async xoa(id) { ds.delete(id) },
    async datLoi(id, loi, chiTiet) {
      const m = ds.get(id)
      if (m) ds.set(id, { ...m, loi, loiMa: chiTiet?.ma, loiStatus: chiTiet?.status, loiGoc: chiTiet?.goc })
    },
  }
}

// ------------------------------------------------------------------------------------------------ kho IndexedDB
interface BanGhi extends Omit<MucCho, 'anh'> { buf: ArrayBuffer; kieu: string }

function moDb(idb: IDBFactory): Promise<IDBDatabase> {
  return new Promise((ok, hong) => {
    const r = idb.open(TEN_DB, 1)
    r.onupgradeneeded = () => {
      if (!r.result.objectStoreNames.contains(BANG)) r.result.createObjectStore(BANG, { keyPath: 'id' })
    }
    r.onsuccess = () => ok(r.result)
    r.onerror = () => hong(r.error)
    r.onblocked = () => hong(new Error('blocked'))
  })
}

/** Một giao dịch trên bảng ảnh → kết quả của yêu cầu sau khi giao dịch xong (đã ghi hẳn). */
function giaoDich<T>(db: IDBDatabase, che: IDBTransactionMode, f: (b: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return new Promise((ok, hong) => {
    const tx = db.transaction(BANG, che)
    const r = f(tx.objectStore(BANG))
    tx.oncomplete = () => ok(r.result)
    tx.onerror = () => hong(tx.error ?? r.error)
    tx.onabort = () => hong(tx.error ?? new Error('abort'))
  })
}

function khoIdb(db: IDBDatabase): KhoCho {
  const ra = ({ buf, kieu, ...m }: BanGhi): MucCho => ({ ...m, anh: new Blob([buf], { type: kieu }) })
  return {
    ben: true,
    async them({ anh, ...m }) {
      const buf = await anh.arrayBuffer()                   // đọc trước khi mở giao dịch (giao dịch tự đóng khi chờ việc ngoài)
      await giaoDich(db, 'readwrite', b => b.put({ ...m, buf, kieu: anh.type } satisfies BanGhi))
    },
    async tatCa() {
      const ds = await giaoDich(db, 'readonly', b => b.getAll() as IDBRequest<BanGhi[]>)
      return ds.map(ra).sort((a, b) => a.id - b.id)
    },
    async xoa(id) { await giaoDich(db, 'readwrite', b => b.delete(id)) },
    async datLoi(id, loi, chiTiet) {
      const cu = await giaoDich(db, 'readonly', b => b.get(id) as IDBRequest<BanGhi | undefined>)
      if (cu) await giaoDich(db, 'readwrite', b => b.put({ ...cu, loi, loiMa: chiTiet?.ma, loiStatus: chiTiet?.status, loiGoc: chiTiet?.goc }))
    },
  }
}

/** IndexedDB (đọc thử được) + bộ nhớ lùi: ghi IndexedDB hỏng thì ảnh đó và các ảnh sau vào bộ nhớ (`ben` thành false). */
function khoGhep(ben: KhoCho | null): KhoCho {
  const nho = khoBoNho()
  let hong = !ben
  return {
    get ben() { return !hong },
    async them(m) {
      if (!hong) {
        try {
          await ben!.them(m)
          return
        } catch { hong = true }
      }
      await nho.them(m)
    },
    async tatCa() {
      const a = ben ? await ben.tatCa().catch(() => [] as MucCho[]) : []
      return [...a, ...await nho.tatCa()].sort((x, y) => x.id - y.id)
    },
    async xoa(id) {
      await ben?.xoa(id).catch(() => {})
      await nho.xoa(id)
    },
    async datLoi(id, loi, chiTiet) {
      await ben?.datLoi(id, loi, chiTiet).catch(() => {})
      await nho.datLoi(id, loi, chiTiet)
    },
  }
}

/** Mở kho: IndexedDB nếu mở và đọc được, không thì bộ nhớ. */
export async function moKhoCho(idb: IDBFactory | undefined = typeof indexedDB === 'undefined' ? undefined : indexedDB): Promise<KhoCho> {
  let ben: KhoCho | null = null
  if (idb) {
    try {
      ben = khoIdb(await moDb(idb))
      await ben.tatCa()
    } catch { ben = null }
  }
  return khoGhep(ben)
}

let chung: Promise<KhoCho> | null = null
/** Kho dùng chung của trang (mở một lần). */
export const khoCho = (): Promise<KhoCho> => (chung ??= moKhoCho())
/** Chỉ cho test. */
export function _datKhoCho(k: KhoCho | null) {
  chung = k ? Promise.resolve(k) : null
}

// ------------------------------------------------------------------------------------------------ thêm, dọn
let cuoi = 0
/** Thêm một ảnh chờ → id (lớn hơn mọi id đã có). */
export async function themCho(kho: KhoCho, m: MucChoMoi, bay = Date.now()): Promise<number> {
  for (const x of await kho.tatCa()) cuoi = Math.max(cuoi, x.id)
  const id = cuoi = Math.max(cuoi + 1, bay * 1000)
  await kho.them({ ...m, id })
  return id
}

let quaHanChuaBao = 0
/** Bỏ ảnh của người khác `nguoi` và ảnh quá HAN_CHO_MS → số ảnh của `nguoi` vừa bỏ vì quá hạn (cộng dồn tới khi docQuaHan). */
export async function donCho(kho: KhoCho, nguoi: string, bay = Date.now()): Promise<number> {
  let n = 0
  for (const m of await kho.tatCa()) {
    if (m.nguoi !== nguoi) await kho.xoa(m.id)
    else if (bay - m.tao > HAN_CHO_MS) {
      await kho.xoa(m.id)
      n++
    }
  }
  quaHanChuaBao += n
  return n
}
/** Số ảnh quá hạn đã bỏ mà chưa báo người dùng (đọc xong về 0). */
export function docQuaHan(): number {
  const n = quaHanChuaBao
  quaHanChuaBao = 0
  return n
}

/** Có người đăng nhập (api/web.ts): bỏ ảnh chờ của người khác, ảnh quá hạn. */
export async function donKhiDangNhap(nguoi: string): Promise<void> {
  try { await donCho(await khoCho(), nguoi) } catch { /* kho hỏng: không có gì để dọn */ }
}
/** Đăng xuất: bỏ mọi ảnh chờ trên trình duyệt này. */
export async function xoaHetCho(): Promise<void> {
  try {
    const k = await khoCho()
    for (const m of await k.tatCa()) await k.xoa(m.id)
  } catch { /* kho hỏng: không có gì để xóa */ }
}

// ------------------------------------------------------------------------------------------------ gửi
export type KieuLoi = 'tam' | 'het_phien' | 'dung'
/** Lỗi gửi một ảnh: tạm (gửi lại sau), hết phiên (dừng cả hàng, giữ ảnh), dừng ảnh này (chờ người dùng). */
export function kieuLoi(e: unknown): KieuLoi {
  if (!(e instanceof LoiApi)) return 'dung'
  if (e.status === 401) return 'het_phien'
  return [0, 408, 429, 502, 503, 504].includes(e.status) ? 'tam' : 'dung'
}

/** Chờ bao lâu trước lần gửi lại sau `lan` lỗi tạm liền nhau (1 = lỗi đầu) — không ngắn hơn số giây máy chủ bảo đợi. */
export function choGuiLai(lan: number, doi: number | null = null): number {
  return Math.max(CHO_GUI_MS[Math.min(Math.max(lan, 1), CHO_GUI_MS.length) - 1]!, Math.min((doi ?? 0) * 1000, TRAN_DOI_GUI_MS))
}

export interface KetQuaGui { daGui: MucCho[]; tam: LoiApi | null; hetPhien: boolean; dung: { m: MucCho; loi: string }[] }

/** Một lượt gửi: lần lượt từng ảnh chờ của `nguoi` (bỏ qua hồ sơ đang có ảnh dừng) tới khi hết, gặp lỗi tạm hay hết phiên.
 *  Trước mỗi ảnh, ảnh của `nguoi` quá HAN_CHO_MS bị bỏ, không gửi (trang mở liền nhiều giờ không mạng thì lượt gửi lại theo hẹn giờ /
 *  sự kiện online cũng không gửi ảnh quá hạn — rà soát PR #808; số ảnh bỏ đọc bằng docQuaHan như donCho). `dangGui`: báo ảnh sắp gửi.
 *  `dongHo`: giờ hiện tại (ms) — cho test. */
export async function guiHangDoi(kho: KhoCho, nguoi: string, gui: (m: MucCho) => Promise<void>,
  dangGui?: (m: MucCho) => void, dongHo: () => number = Date.now): Promise<KetQuaGui> {
  const kq: KetQuaGui = { daGui: [], tam: null, hetPhien: false, dung: [] }
  const xong = new Set<number>()                          // xóa khỏi kho hỏng cũng không gửi lại trong lượt này
  for (;;) {
    const bay = dongHo()
    const tat = (await kho.tatCa()).filter(m => m.nguoi === nguoi)
    for (const m of tat.filter(x => bay - x.tao > HAN_CHO_MS)) {
      await kho.xoa(m.id)
      quaHanChuaBao++
    }
    const ds = tat.filter(x => bay - x.tao <= HAN_CHO_MS)
    const chan = new Set([...ds.filter(m => m.loi), ...kq.dung.map(d => d.m)].map(m => m.hoSo))
    const m = ds.find(x => !xong.has(x.id) && !chan.has(x.hoSo))
    if (!m) return kq
    dangGui?.(m)
    try {
      await gui(m)
    } catch (e) {
      const k = kieuLoi(e)
      if (k === 'tam') {
        kq.tam = e as LoiApi
        return kq
      }
      if (k === 'het_phien') {
        kq.hetPhien = true
        return kq
      }
      const loi = e instanceof LoiApi ? e.loi : chu('chup.khong_gui_duoc_anh')
      xong.add(m.id)
      await kho.datLoi(m.id, loi, e instanceof LoiApi ? { ma: e.ma, status: e.status, goc: e.loiGoc } : { ma: '', status: 0, goc: '' })
      kq.dung.push({ m, loi })
      continue
    }
    xong.add(m.id)
    await kho.xoa(m.id)
    kq.daGui.push(m)
  }
}
