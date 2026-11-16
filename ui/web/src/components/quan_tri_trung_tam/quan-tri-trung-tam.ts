// Trạng thái + thao tác của ba mục quản trị MÁY CHỦ TRUNG TÂM ở trang Quản trị (MucNguoiDung / MucThietBi / MucNhatKy): người dùng +
// quyền địa bàn, thiết bị, nhật ký (docs/may-chu-trung-tam.md mục 5b). Trước app 0.5.0 là thẻ Quản trị của cửa sổ vỏ (vo_app QuanTri.vue,
// gọi máy chủ qua lệnh Rust `quan_tri`); 16/11/2026 người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị chứ
// không để ở màn chờ này nha" → chuyển vào đây, gọi thẳng máy chủ bằng client trung-tam.ts (tự gắn phiên app trao, Idempotency-Key cho
// lệnh ghi; lỗi là LoiApi mang câu `loi` của máy chủ — hiện nguyên văn). Máy chủ tự kiểm vai quản trị ở mọi tuyến (nhân viên nhận 403).
// Tách khỏi component để test không cần dựng Nuxt UI (tests/quan-tri-trung-tam.test.ts). Mỗi mục tạo một bộ trạng thái riêng.
import { reactive, ref } from 'vue'
import { LoiApi } from '../../api/client'
import { trungTam } from '../../api/trung-tam'

export type VaiNguoi = 'admin' | 'nhan_vien'
export type VaiDiaBan = 'sua' | 'xem'
export interface NguoiDung {
  id: number; email: string; ho_ten: string; vai: VaiNguoi; khoa: boolean; phien_ban: number
  quyen: { dia_ban: string; vai: VaiDiaBan }[]
}
export interface DiaBan { id: number; ma: string; ten_tinh: string; ten_xa: string }
export interface ThietBi {
  id: number; nguoi_dung_id: number; ten: string; loai: string; ban_app: number | null
  tao_luc: string; dung_cuoi_luc: string; thu_hoi_luc: string | null
}
export interface DongNhatKy {
  id: number; luc: string; nguoi_dung_id: number | null; thiet_bi_id: number | null; dia_ban_id: number | null
  hanh_dong: string; doi_tuong: string; doi_tuong_id: string | null
}

export const TRANG_NHAT_KY = 50
export const TEN_VAI: Record<VaiNguoi, string> = { admin: 'Quản trị viên', nhan_vien: 'Nhân viên' }
export const TEN_QUYEN: Record<VaiDiaBan, string> = { sua: 'sửa', xem: 'chỉ xem' }
export const KHONG_TU_KHOA = 'Không tự khóa hay tự bỏ quyền quản trị của chính mình.'
const TEN_HANH_DONG: Record<string, string> = {
  dang_nhap: 'Đăng nhập', dang_xuat: 'Đăng xuất', them: 'Thêm', sua: 'Sửa', xoa: 'Xóa', cap_quyen: 'Cấp quyền',
  bo_quyen: 'Bỏ quyền', thu_hoi: 'Thu hồi', day_len: 'Đẩy dữ liệu', cap_nhat: 'Cập nhật',
}
const TEN_DOI_TUONG: Record<string, string> = {
  nguoi_dung: 'người dùng', thiet_bi: 'thiết bị', quyen_dia_ban: 'quyền địa bàn', dia_ban: 'địa bàn', thon: 'thôn',
  ra_soat_dong: 'dòng rà soát', viec: 'việc', ban_giao: 'sổ bàn giao', theo_doi: 'sổ theo dõi', ban_do: 'bản đồ',
}

/** "0.2.0" ← 200, "1.2.3" ← 10203 (mã số bản app gửi máy chủ — docs/app-windows.md). */
export function tenBan(ma: number | null): string {
  if (!ma) return '—'
  return `${Math.floor(ma / 10000)}.${Math.floor(ma / 100) % 100}.${ma % 100}`
}

/** Giờ Việt Nam, dạng 15/11/2026 22:45. */
export function gio(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hour12: false }).formatToParts(d)
  const lay = (t: string) => p.find(x => x.type === t)?.value ?? ''
  return `${lay('day')}/${lay('month')}/${lay('year')} ${lay('hour')}:${lay('minute')}`
}

export function moTaNhatKy(d: DongNhatKy): string {
  const hd = TEN_HANH_DONG[d.hanh_dong] ?? d.hanh_dong
  if (d.hanh_dong === 'dang_nhap' || d.hanh_dong === 'dang_xuat') return hd
  const dt = TEN_DOI_TUONG[d.doi_tuong] ?? d.doi_tuong
  return `${hd} ${dt}${d.doi_tuong_id ? ` ${d.doi_tuong_id}` : ''}`
}

/** Thao tác bấm hai lần (khóa người, thu hồi máy): lần đầu chỉ ghi khóa đang chờ (`cho`, nút đổi chữ thành "Bấm lần nữa để …"),
 *  lần hai cùng khóa mới làm. `huy()` khi đóng hộp / đổi dòng. */
export function taoHaiLan() {
  const cho = ref('')
  function bam(khoa: string, lam: () => unknown) {
    if (cho.value !== khoa) {
      cho.value = khoa
      return
    }
    cho.value = ''
    void lam()
  }
  return { cho, bam, huy: () => { cho.value = '' } }
}

/** Máy còn hiệu lực trước, dùng gần nhất trước. */
function xepThietBi(ds: ThietBi[]): ThietBi[] {
  return ds.sort((a, b) => Number(!!a.thu_hoi_luc) - Number(!!b.thu_hoi_luc) || b.dung_cuoi_luc.localeCompare(a.dung_cuoi_luc))
}

export function taoQuanTri() {
  const tt = reactive({
    nguoi: [] as NguoiDung[],
    diaBan: [] as DiaBan[],
    thietBi: [] as ThietBi[],
    nhatKy: [] as DongNhatKy[],
    /** Gmail đang đăng nhập (GET /api/v1/toi) — chặn tự khóa / tự bỏ quyền quản trị. */
    emailToi: '',
    /** Còn trang nhật ký cũ hơn để tải. */
    conNhatKy: false,
    locNguoi: null as number | null,
    dang: false,
    /** Đã nạp xong lần đầu (để hiện khung trống thay vì nhấp nháy). */
    daNap: false,
    loi: '',
    /** Câu báo đã làm xong của thao tác vừa rồi (component báo bằng thông báo nổi). */
    xong: '',
  })

  const cau = (e: unknown) => (e instanceof LoiApi ? e.loi : 'Có lỗi không lường trước — thử lại.')

  /** Chạy một thao tác: bật cờ đang làm, gom lỗi thành câu; true khi xong không lỗi. */
  async function lam(f: () => Promise<unknown>, baoXong = ''): Promise<boolean> {
    tt.dang = true
    tt.loi = ''
    tt.xong = ''
    try {
      await f()
      tt.xong = baoXong
      return true
    } catch (e) {
      tt.loi = cau(e)
      return false
    } finally {
      tt.dang = false
      tt.daNap = true
    }
  }

  async function napNguoiVaDiaBan() {
    const [nguoi, diaBan] = await Promise.all([
      trungTam.get<NguoiDung[]>('/api/v1/quan-tri/nguoi-dung'), trungTam.get<DiaBan[]>('/api/v1/dia-ban')])
    tt.nguoi = nguoi
    tt.diaBan = diaBan
  }
  /** Mục Người dùng: người + địa bàn + Gmail của chính mình. */
  const nap = () => lam(async () => {
    const [toi] = await Promise.all([trungTam.get<{ nguoi: { email: string } }>('/api/v1/toi'), napNguoiVaDiaBan()])
    tt.emailToi = toi.nguoi.email.toLowerCase()
  })

  const emailCua = (id: number | null) => (id == null ? '' : tt.nguoi.find(n => n.id === id)?.email ?? `#${id}`)
  const tenXa = (ma: string) => tt.diaBan.find(d => d.ma === ma)?.ten_xa ?? ma
  const laToi = (n: NguoiDung) => !!tt.emailToi && n.email.toLowerCase() === tt.emailToi

  function themNguoi(email: string, hoTen: string, vai: VaiNguoi) {
    const e = email.trim().toLowerCase()
    if (!/^[^@\s]+@[^@\s]+$/.test(e)) {
      tt.loi = 'Gmail chưa đúng dạng (ten@gmail.com).'
      return Promise.resolve(false)
    }
    return lam(async () => {
      await trungTam.post('/api/v1/quan-tri/nguoi-dung', { email: e, ho_ten: hoTen.trim(), vai })
      await napNguoiVaDiaBan()
    }, `Đã thêm ${e}.`)
  }

  /** Đổi vai / khóa. Người khác vừa sửa (409) thì giữ câu của máy chủ rồi nạp lại bản mới. */
  async function suaNguoi(n: NguoiDung, thay: { ho_ten?: string; vai?: VaiNguoi; khoa?: boolean }) {
    if (laToi(n) && (thay.khoa === true || thay.vai === 'nhan_vien')) {
      tt.loi = KHONG_TU_KHOA
      return false
    }
    const ok = await lam(() => trungTam.patch(`/api/v1/quan-tri/nguoi-dung/${n.id}`, { phien_ban: n.phien_ban, ...thay }),
      thay.khoa === true ? `Đã khóa ${n.email}.` : thay.khoa === false ? `Đã mở khóa ${n.email}.` : `Đã lưu ${n.email}.`)
    const loi = tt.loi
    await napNguoiVaDiaBan().catch(() => {})
    tt.loi = loi
    return ok
  }

  /** vai 'bo' = bỏ quyền ở địa bàn đó. */
  async function datQuyen(n: NguoiDung, maDiaBan: string, vai: VaiDiaBan | 'bo') {
    const duong = `/api/v1/quan-tri/nguoi-dung/${n.id}/quyen/${maDiaBan}`
    return lam(async () => {
      await (vai === 'bo' ? trungTam.del(duong) : trungTam.put(duong, { vai }))
      await napNguoiVaDiaBan()
    }, vai === 'bo' ? `Đã bỏ quyền của ${n.email} ở ${tenXa(maDiaBan)}.` : `${n.email}: quyền ${TEN_QUYEN[vai]} ở ${tenXa(maDiaBan)}.`)
  }

  async function napThietBi() {
    return lam(async () => {
      if (!tt.nguoi.length) await napNguoiVaDiaBan()
      tt.thietBi = xepThietBi(await trungTam.get<ThietBi[]>('/api/v1/quan-tri/thiet-bi'))
    })
  }

  async function thuHoi(tb: ThietBi) {
    return lam(async () => {
      await trungTam.post(`/api/v1/quan-tri/thiet-bi/${tb.id}/thu-hoi`)
      tt.thietBi = xepThietBi(await trungTam.get<ThietBi[]>('/api/v1/quan-tri/thiet-bi'))
    }, `Đã thu hồi máy "${tb.ten}" — mọi phiên của máy đó hết hiệu lực ngay.`)
  }

  /** Trang nhật ký đầu (them = false) hoặc trang cũ hơn kế tiếp; lọc theo người ở tt.locNguoi. */
  async function napNhatKy(them = false) {
    return lam(async () => {
      if (!tt.nguoi.length) await napNguoiVaDiaBan()
      const ds = await trungTam.get<DongNhatKy[]>('/api/v1/nhat-ky', {
        gioi_han: TRANG_NHAT_KY,
        nguoi_dung_id: tt.locNguoi,
        truoc_id: them && tt.nhatKy.length ? tt.nhatKy[tt.nhatKy.length - 1]!.id : undefined,
      })
      tt.nhatKy = them ? [...tt.nhatKy, ...ds] : ds
      tt.conNhatKy = ds.length === TRANG_NHAT_KY
    })
  }

  return { tt, nap, themNguoi, suaNguoi, datQuyen, napThietBi, thuHoi, napNhatKy, emailCua, tenXa, laToi }
}
