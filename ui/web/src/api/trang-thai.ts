// Trạng thái chung phía trình duyệt: khởi động (danh sách trang), ngữ cảnh địa bàn / thôn đang HIỂN THỊ. Một bản cho cả SPA (reactive
// của Vue, không cần Pinia).
import { reactive } from 'vue'

export interface Trang {
  ma: string
  tieu_de: string
  nhom: string
  bieu_tuong: string
  duong_dan: string
  mac_dinh: boolean
  can_dia_ban: boolean
}

/** Trang của một đường dẫn: trùng hẳn đường dẫn của trang, hoặc là đường con của nó — /quan_tri/tinh thuộc trang /quan_tri (mục của trang
 *  Quản trị là đường con từ 13/11/2026). Trang mặc định '/' chỉ nhận đúng '/'. */
export function trangCuaDuong(ds: Trang[], duong: string): Trang | undefined {
  return ds.find(t => t.duong_dan === duong) ?? ds.find(t => t.duong_dan !== '/' && duong.startsWith(`${t.duong_dan}/`))
}

/** Khung trang lúc khởi động: danh sách trang (web.ts khoiDongWeb, thêm Quản trị / Cài đặt theo tài khoản). */
export interface KhoiDong {
  trang: Trang[]
}

export interface NguCanh {
  dia_ban: string | null
  ten_tinh: string
  ten_xa: string
  tdp: string
  co_o_thon: boolean
  co_o_dia_ban: boolean
  tieu_de_tab: string
}

export const trangThai = reactive({
  khoiDong: null as KhoiDong | null,
  nguCanh: null as NguCanh | null,
  /** Tăng mỗi lần ngữ cảnh đổi (đổi địa bàn / thôn): trang theo dõi để nạp lại dữ liệu, bỏ việc đang chờ. */
  lanDoiNguCanh: 0,
})

const VIEC_KHAI = { thon: (t: string) => `khai danh sách ${t}`, to: (t: string) => `gán tờ bản đồ cho từng ${t}`,
  thon_cu: (t: string) => `khai thôn cũ cho từng ${t}`, ma_xa: () => 'khai mã xã', dia_ban: () => 'tạo địa bàn' } as const

/** Mệnh đề chỉ cách khai một mục cấu hình địa bàn, ghép vào câu thông báo: tài khoản có trang Quản trị → "… ở trang Quản trị"; không
 *  có → "nhờ quản trị viên …". `thon`: chữ thôn theo cấp địa bàn ('thôn' / 'TDP' — cap-don-vi chuThonNho, 27/11/2026). */
export function cauKhaiDiaBan(muc: keyof typeof VIEC_KHAI, thon = 'thôn'): string {
  if (trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri')) return `${VIEC_KHAI[muc](thon)} ở trang Quản trị`
  return `nhờ quản trị viên ${VIEC_KHAI[muc](thon)}`
}

export function datNguCanh(nc: NguCanh, doi = true) {
  const cu = trangThai.nguCanh
  trangThai.nguCanh = nc
  if (typeof document !== 'undefined') document.title = nc.tieu_de_tab
  if (doi && cu && (cu.dia_ban !== nc.dia_ban || cu.tdp !== nc.tdp)) trangThai.lanDoiNguCanh++
}
