// Trạng thái chung phía trình duyệt: khởi động (danh sách trang), ngữ cảnh địa bàn / thôn đang HIỂN THỊ. Một bản cho cả SPA (reactive
// của Vue, không cần Pinia).
import { reactive } from 'vue'
import { chu, type KhoaChu } from '../ngon-ngu'

export interface Trang {
  ma: string
  tieu_de: string
  nhom: string
  /** Khóa i18n của tiêu đề / nhóm (#1046); tieu_de/nhom giữ tiếng Việt làm giá trị dự phòng + khóa nhóm. */
  khoa_tieu_de?: KhoaChu
  khoa_nhom?: KhoaChu
  bieu_tuong: string
  duong_dan: string
  mac_dinh: boolean
  can_dia_ban: boolean
}

/** Tên trang / nhóm theo ngôn ngữ đang chọn (không có khóa thì chữ gốc). Gọi trong computed/template để đổi ngôn ngữ vẽ lại. */
export const tenTrang = (t: Trang): string => (t.khoa_tieu_de ? chu(t.khoa_tieu_de) : t.tieu_de)
export const tenNhomTrang = (t: Trang): string => (t.khoa_nhom ? chu(t.khoa_nhom) : t.nhom)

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

const VIEC_KHAI = { thon: (t: string) => chu('chung.khai_thon', { thon: t }), to: (t: string) => chu('chung.khai_to', { thon: t }),
  thon_cu: (t: string) => chu('chung.khai_thon_cu', { thon: t }), ma_xa: () => chu('chung.khai_ma_xa'),
  dia_ban: () => chu('chung.khai_dia_ban') } as const

/** Mệnh đề chỉ cách khai một mục cấu hình địa bàn, ghép vào câu thông báo: tài khoản có trang Quản trị → "… ở trang Quản trị"; không
 *  có → "nhờ quản trị viên …". `thon`: chữ thôn theo cấp địa bàn ('thôn' / 'TDP' — cap-don-vi chuThonNho, 27/11/2026). */
export function cauKhaiDiaBan(muc: keyof typeof VIEC_KHAI, thon = chu('qtth.chu_thon_tdp')): string {
  if (trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri')) return chu('chung.khai_o_quan_tri', { viec: VIEC_KHAI[muc](thon) })
  return chu('chung.khai_nho_quan_tri', { viec: VIEC_KHAI[muc](thon) })
}

export function datNguCanh(nc: NguCanh, doi = true) {
  const cu = trangThai.nguCanh
  trangThai.nguCanh = nc
  if (typeof document !== 'undefined') document.title = nc.tieu_de_tab
  if (doi && cu && (cu.dia_ban !== nc.dia_ban || cu.tdp !== nc.tdp)) trangThai.lanDoiNguCanh++
}
