// Trạng thái khối Kho Drive phía trình duyệt (thay kho_ui.ve_thanh_ben — 01 mục 3.2): một bản cho cả SPA. Thăm dò /api/kho/trang-thai
// (không chạm Drive) 2 giây/lần khi đang chờ đăng nhập; số liệu /api/kho/tom-tat đọc khi mở trang, khi việc xong, sau mỗi thao tác,
// và 30 giây/lần (máy chủ nhớ kiểu nền 30 s nên không chặn). Kết quả đăng nhập gắn MÃ LƯỢT của tab đã bấm — tải lại trang là hết
// câu lỗi, tab khác không thấy (D.76). Đăng nhập xong / đăng xuất → tăng lanDoiNguCanh để cả giao diện nạp lại (D.127).
import { reactive } from 'vue'
import { api, LoiApi } from './client'
import { datNguCanh, trangThai, type NguCanh } from './trang-thai'

export interface KhoTrangThai { che_do: 'local' | 'drive'; da_dang_nhap: boolean; dang_cho_dang_nhap: boolean }
export interface DungLuongChu { chu: string; ty_le: number | null }
export interface KhoTomTat {
  email: string
  ca_nhan: DungLuongChu
  kho: DungLuongChu | null
  canh_bao: { muc: 'warning' | 'error'; cau: string }[]
  chu_thich: string[]
  khoa: { ten: string; het_han: string }[]
  chay_do: number
  cau_chay_do?: string
  drive_url: string
}

export const kho = reactive({
  tt: null as KhoTrangThai | null,
  tomTat: null as KhoTomTat | null,
  /** câu lỗi đọc số liệu ("Kho Drive: …") — khối hiện Đăng nhập lại */
  loi: '',
  /** mã lượt đăng nhập do CHÍNH tab này bấm */
  lan: '',
  ketQua: null as { loi: string; chi_tiet: string } | null,
})

let henCho: ReturnType<typeof setTimeout> | null = null

/** null = không phải chế độ kho; false = chưa dùng được kho (chưa đăng nhập / đang chờ / lỗi đọc) — thanh bên ẩn khối địa bàn. */
export function khoOk(): boolean | null {
  const t = kho.tt
  if (!t || t.che_do !== 'drive') return null
  if (!t.da_dang_nhap || t.dang_cho_dang_nhap || kho.loi) return false
  return true
}

export async function napTrangThaiKho() {
  kho.tt = await api.get<KhoTrangThai>('/api/kho/trang-thai')
  if (kho.tt.dang_cho_dang_nhap) choDangNhap()
  return kho.tt
}

export async function napTomTat() {
  if (!kho.tt || kho.tt.che_do !== 'drive' || !kho.tt.da_dang_nhap || kho.tt.dang_cho_dang_nhap) {
    kho.tomTat = null
    return
  }
  try {
    kho.tomTat = await api.get<KhoTomTat>('/api/kho/tom-tat')
    kho.loi = ''
  } catch (e) {
    kho.tomTat = null
    kho.loi = e instanceof LoiApi ? e.loi : 'Kho Drive: lỗi chương trình — tải lại trang (F5).'
  }
}

export async function napKho() {
  try {
    await napTrangThaiKho()
  } catch {
    return
  }
  await napTomTat()
}

async function hoiKetQua() {
  if (!kho.lan) return
  try {
    const kq = await api.get<{ xong: boolean; thanh_cong: boolean; loi: string; chi_tiet: string }>(`/api/kho/dang-nhap/${kho.lan}`)
    if (!kq.xong) return
    kho.ketQua = kq.thanh_cong ? null : { loi: kq.loi, chi_tiet: kq.chi_tiet }
    kho.lan = ''
  } catch {
    kho.lan = ''
  }
}

/** Đang chờ đăng nhập: hỏi 2 giây/lần tới khi tiến trình đăng nhập thoát rồi nạp lại cả giao diện. */
export function choDangNhap() {
  if (henCho) return
  const nhip = async () => {
    henCho = null
    try {
      const tt = await api.get<KhoTrangThai>('/api/kho/trang-thai')
      kho.tt = tt
      if (tt.dang_cho_dang_nhap) {
        henCho = setTimeout(nhip, 2000)
        return
      }
    } catch {
      henCho = setTimeout(nhip, 2000)
      return
    }
    await hoiKetQua()
    await napTomTat()
    await tuChonSauDangNhap()
    trangThai.lanDoiNguCanh++
  }
  henCho = setTimeout(nhip, 2000)
}

/** Đăng nhập lần đầu ở chế độ kho: lúc khởi động chưa liệt kê được địa bàn nên chưa tự chọn — chọn địa bàn đầu tiên bây giờ. */
async function tuChonSauDangNhap() {
  const nc = trangThai.nguCanh
  if (!nc || nc.dia_ban || !nc.co_o_dia_ban || !kho.tt?.da_dang_nhap) return
  try {
    datNguCanh(await api.post<NguCanh>('/api/ngu-canh/tu-chon'), false)
  } catch { /* chưa có địa bàn nào được chia sẻ: khối địa bàn tự báo */ }
}

export async function dangNhap() {
  kho.ketQua = null
  const r = await api.post<{ lan: string }>('/api/kho/dang-nhap')
  kho.lan = r.lan
  if (kho.tt) kho.tt.dang_cho_dang_nhap = true
  choDangNhap()
}

export async function huyDangNhap() {
  await api.post('/api/kho/dang-nhap/huy')
}

export async function dangXuat() {
  kho.tt = await api.post<KhoTrangThai>('/api/kho/dang-xuat')
  kho.tomTat = null
  kho.loi = ''
  trangThai.lanDoiNguCanh++
}
