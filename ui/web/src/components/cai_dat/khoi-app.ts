// Trạng thái của khối App Bá Nin ở trang Cài đặt (KhoiApp.vue): tài khoản máy chủ trung tâm, thư mục Bá Nin, bản app, bản mới. Trước app
// 0.5.0 các thứ này ở cửa sổ vỏ của app; 16/11/2026 người dùng: "ở ngoài chỉ đăng nhập thôi vào giao diện chính …" → vỏ chỉ còn màn
// đăng nhập, phần còn lại ở đây. Việc trang không làm được (đăng xuất, đăng nhập lại, chọn thư mục, cập nhật) xin vỏ làm (`veVo`).
import { reactive } from 'vue'
import { coBanMoi, kiemBanMoi, thongTinApp, trongApp, veVo, type BanMoi, type ThongTinApp, type ViecVo } from '../../api/app-ba-nin'
import { LoiApi } from '../../api/client'
import { xoaNgoaiTuyen } from '../../api/ngoai-tuyen'
import { layPhien, trungTam } from '../../api/trung-tam'

export interface Toi { nguoi: { email: string; ho_ten: string; vai: 'admin' | 'nhan_vien' }; quyen: { dia_ban: string; ten_xa: string; vai: 'sua' | 'xem' }[] }

export const TEN_VAI = { admin: 'Quản trị viên', nhan_vien: 'Nhân viên' } as const
export const TEN_QUYEN = { sua: 'sửa', xem: 'chỉ xem' } as const
/** Dòng trạng thái thư mục Bá Nin theo gói mã (vo_app goi_ma.rs `kiem_goi_ma`). */
export const DONG_GOI = {
  chua_chon: 'chưa chọn thư mục',
  ma_nguon: 'thư mục mã nguồn',
  chua_dang_nhap: 'đăng nhập để kiểm bản mới',
  chua_phat_hanh: 'chưa có bản phát hành',
  moi_nhat: 'mới nhất',
  co_ban_moi: 'có bản mới',
} as const

export function useKhoiApp() {
  const tt = reactive({
    coApp: trongApp(),
    app: null as ThongTinApp | null,
    toi: null as Toi | null,
    /** Phiên máy chủ trung tâm đã hết (hay chưa có) — hiện nút Đăng nhập lại. */
    hetPhien: false,
    banMoi: null as BanMoi | null,
    dangKiem: false,
    /** Vừa tự bấm Kiểm tra bản mới và không có gì mới → "đang dùng bản mới nhất". */
    daKiem: false,
    loi: '',
  })
  const cau = (e: unknown) => (e instanceof Error ? e.message : 'Có lỗi — thử lại.')       // LoiApi: message là câu của máy chủ

  async function napToi() {
    tt.hetPhien = false
    if (!(await layPhien())) {
      tt.toi = null
      tt.hetPhien = true
      return
    }
    try {
      tt.toi = await trungTam.get<Toi>('/api/v1/toi')
    } catch (e) {
      tt.toi = null
      if (e instanceof LoiApi && e.status === 401) tt.hetPhien = true
      else tt.loi = cau(e)
    }
  }

  /** `tuBam`: người dùng bấm Kiểm tra bản mới — báo cả lỗi lẫn "đang dùng bản mới nhất"; lúc mở trang thì lặng lẽ. */
  async function kiem(tuBam = false) {
    tt.dangKiem = true
    tt.daKiem = false
    if (tuBam) tt.loi = ''
    try {
      tt.banMoi = await kiemBanMoi()
      tt.daKiem = tuBam && !coBanMoi(tt.banMoi)
    } catch (e) {
      if (tuBam) tt.loi = cau(e)
    } finally {
      tt.dangKiem = false
    }
  }

  async function nap() {
    if (!tt.coApp) return
    try {
      tt.app = await thongTinApp()
    } catch (e) {
      tt.loi = cau(e)
      return
    }
    await Promise.all([napToi(), kiem()])
  }

  /** Xin trang của app làm việc này — cửa sổ chuyển sang trang của app ngay sau đó, xong tự chuyển lại giao diện. */
  async function xin(viec: ViecVo) {
    tt.loi = ''
    try {
      if (viec === 'dang_xuat') await xoaNgoaiTuyen()     // bản đồ đã lưu trên máy (ngoai-tuyen.ts) là của phiên này
      await veVo(viec)
    } catch (e) {
      tt.loi = cau(e)
    }
  }

  return { tt, nap, kiem, xin }
}
