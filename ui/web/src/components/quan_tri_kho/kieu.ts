// Kiểu dữ liệu của trang Quản trị kho (máy chủ: ui/api/routers/quan_tri_kho.py) và hàm bọc thao tác có xác nhận.
import { LoiApi } from '../../api/client'

export interface ThongBaoQT { muc: 'success' | 'warning' | 'error' | 'info' | 'caption'; cau: string }

export interface YeuCau { id: string; ma: string; ten: string; tu: string; may: string; luc: string; nguoi_gui: string | null; xac_thuc: boolean }

export interface TomTatQT {
  yeu_cau: YeuCau[]
  dia_ban: { dia_ban: string; ten_drive: string; drive: string }[]
  dia_ban_mac_dinh: string
  dung_luong: { chu: string; ty_le: number | null; muc: 'success' | 'warning' | 'error'; cau: string }
  ghi_lan_cuoi: string
  cho_chuyen: { so: number; theo_nguoi: Record<string, unknown>[]; tung_file: Record<string, unknown>[] }
  khoa: Record<string, unknown>[]
  so_khoa_con: number
  so_khoa_het: number
}

/** Thao tác ghi sau Xác nhận: lỗi thành thông báo đỏ ở đầu trang (như Streamlit sau st.rerun); 409 ngữ cảnh đã có dải vàng. */
export function boc(goi: () => Promise<{ thong_bao?: ThongBaoQT[] } | unknown>, bao: (tb: ThongBaoQT[]) => void) {
  return async () => {
    try {
      const r = await goi() as { thong_bao?: ThongBaoQT[] } | undefined
      bao(r?.thong_bao ?? [])
    } catch (e) {
      if (e instanceof LoiApi && e.ma === 'ngu_canh_doi') return
      bao([{ muc: 'error', cau: e instanceof LoiApi ? e.loi : 'Lỗi trên trình duyệt — tải lại trang (F5) rồi làm lại.' }])
    }
  }
}
