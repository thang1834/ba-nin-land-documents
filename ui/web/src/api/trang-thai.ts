// Trạng thái chung phía trình duyệt (thay st.session_state của vỏ): khởi động, ngữ cảnh địa bàn / thôn đang HIỂN THỊ, câu cảnh báo
// "đổi ở tab khác", cờ "đã có bản giao diện mới". Một bản cho cả SPA (reactive của Vue, không cần Pinia).
import { reactive } from 'vue'

export interface Trang {
  ma: string
  tieu_de: string
  nhom: string
  bieu_tuong: string
  duong_dan: string
  mac_dinh: boolean
  can_dia_ban: boolean
  can_kho: boolean
}

/** Trang của một đường dẫn: trùng hẳn đường dẫn của trang, hoặc là đường con của nó — /quan_tri/tinh thuộc trang /quan_tri (mục của trang
 *  Quản trị là đường con từ 13/11/2026). Trang mặc định '/' chỉ nhận đúng '/'. */
export function trangCuaDuong(ds: Trang[], duong: string): Trang | undefined {
  return ds.find(t => t.duong_dan === duong) ?? ds.find(t => t.duong_dan !== '/' && duong.startsWith(`${t.duong_dan}/`))
}

export interface KhoiDong {
  ma_ban: string
  phien_ban: string
  ban_phat_hanh: boolean
  chi_ra_soat: boolean
  chi_doi_ten: boolean
  /** Bản không chạy OCR (dong_goi --khong-ocr): không trang Đổi tên theo mã GCN, không Bước 4. */
  khong_ocr: boolean
  che_do_kho: 'local' | 'drive'
  trang: Trang[]
  thu_muc_data: string
  /** Dấu lần nạp lại code của máy chủ ('' = chưa nạp lại) — api/nap-lai.ts. */
  nap_lai: string
  /** Mã vừa sửa có lỗi: máy chủ vẫn chạy bản trước (lỗi in ở cửa sổ lệnh / khay.log). */
  nap_lai_loi: boolean
  /** Đã sửa file chỉ có tác dụng sau khi khởi động lại chay_giao_dien.bat (core/nap_lai.BO_QUA). */
  can_khoi_dong_lai: boolean
}

export interface NguCanh {
  dia_ban: string | null
  ten_tinh: string
  ten_xa: string
  tdp: string
  co_o_thon: boolean
  co_o_dia_ban: boolean
  tieu_de_tab: string
  dang_chay: boolean
}

export const trangThai = reactive({
  khoiDong: null as KhoiDong | null,
  nguCanh: null as NguCanh | null,
  /** Câu 409 ngu_canh_doi của máy chủ — dải vàng đầu vùng trang, hiện tới khi người dùng đóng hoặc chuyển trang. */
  canhBaoDoi: '',
  /** Tăng mỗi lần ngữ cảnh đổi (tab này đổi hoặc phát hiện tab khác đổi): trang theo dõi để nạp lại dữ liệu, bỏ việc đang chờ. */
  lanDoiNguCanh: 0,
  /** Máy chủ đã lên bản giao diện khác bản tab này đang chạy (header X-GTDD-Ma-Ban). */
  banMoi: false,
})

const VIEC_KHAI = { thon: 'khai danh sách thôn', to: 'gán tờ bản đồ cho từng thôn', thon_cu: 'khai thôn cũ cho từng thôn', ma_xa: 'khai mã xã',
  dia_ban: 'tạo địa bàn' } as const

/** Mệnh đề chỉ cách khai một mục cấu hình địa bàn, ghép vào câu thông báo (cùng câu với config.cau_khai_dia_ban của máy chủ): bản có
 *  trang Quản trị → "… ở trang Quản trị"; bản đóng gói không có trang đó → "nhờ quản trị viên … rồi gửi lại bản cài". */
export function cauKhaiDiaBan(muc: keyof typeof VIEC_KHAI): string {
  if (trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri')) return `${VIEC_KHAI[muc]} ở trang Quản trị`
  return muc === 'dia_ban' ? 'nhờ quản trị viên gửi bản cài có kèm địa bàn' : `nhờ quản trị viên ${VIEC_KHAI[muc]} rồi gửi lại bản cài`
}

export function datNguCanh(nc: NguCanh, doi = true) {
  const cu = trangThai.nguCanh
  trangThai.nguCanh = nc
  if (typeof document !== 'undefined') document.title = nc.tieu_de_tab
  if (doi && cu && (cu.dia_ban !== nc.dia_ban || cu.tdp !== nc.tdp)) trangThai.lanDoiNguCanh++
}
