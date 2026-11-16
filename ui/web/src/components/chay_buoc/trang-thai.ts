// Trạng thái phía trình duyệt của hai trang Chạy bước (03 mục 4.1): lựa chọn giữ trong suốt phiên làm việc của tab — rời trang rồi quay
// lại vẫn còn (03 câu hỏi 2, đề xuất "giữ"), riêng Ép chạy lại luôn về tắt khi rời trang / đổi bước / đổi ngữ cảnh. Mỗi luồng một bản.
import { reactive } from 'vue'

export type Luong = 'excel' | 'ocr'

export const MOI = '＋ Phiên mới…'
export const KHAC = 'Khác…'
export const NONE = '— không —'

/** Tham số gửi máy chủ (api/chay_buoc.ThamSo): TÊN file / phiên / bảng — máy chủ quy ra đường dẫn và kiểm lại. */
export interface ThamSo {
  moi: string | null
  cu: string | null
  da_xu_ly: string | null
  da_xu_ly_sheet: string
  phien_buoc1: string | null
  che_do1: 'moi' | 'theo_thon' | 'theo_thon_cu'
  loc_chu1: 'tat_ca' | 'co_chu' | 'can_quy_chu'
  che_do4: 'moi' | 'ddk' | 'tao_lai'
  workers: number | null
  sap_xep: boolean
  engine: 'llm' | 'tesseract'
  ghi_de: boolean
  ke_ca_da_lam: boolean
  ocr_lai: string[]                                            // Bước 4 OCR mới: hồ sơ chọn OCR lại (14/11/2026) — bỏ sau mỗi lần ▶ Chạy
  phien_tao_lai: string | null
  phien5: string | null
  ra_soat: string | null
  thon5: string[] | null
  kem_ddk5: boolean                                            // Bước 5 cả xã: gom kèm phiên đơn ĐKĐĐ của các thôn chọn (14/11/2026)
  tach_chua_dat: boolean
  xuat_ho_so: 'khong' | 'theo-ho-so' | 'chung'
  pham_vi5: 'chua-ban-giao' | 'tat-ca' | 'sua-sau-ban-giao'   // Bước 5: sổ bàn giao (14/11/2026)
  thong_bao5: boolean                                          // Bước 5: kèm Thông báo kết quả đăng ký đất đai (đơn ĐKĐĐ, 16/11/2026)
  tb_so5: number | null                                        // số thông báo bắt đầu (null = tiếp sau số đã cấp)
  tb_ngay5: string                                             // ngày ký thông báo yyyy-mm-dd ('' = hôm nay)
}

export interface TrangThaiLuong {
  buoc: number
  chonPhien: string           // Excel: MOI hoặc mã phiên đã có
  maMoi: string               // Excel: mã phiên mới đang gõ ('' = chưa gõ → lấy gợi ý phien_<hôm nay>)
  chonSau: string | null      // Excel: vừa chạy với Phiên mới → khi phiên xuất hiện thì ô chuyển sang (03 D.38)
  tdpChon: string             // Bước 1: ô Tổ dân phố của phiên (một TDP hoặc KHAC)
  tdpGo: string               // Bước 1: Tên tổ dân phố gõ tay
  tdpCuaTep: string | null    // file TDP mới mà ô TDP đang theo (đổi file → ô tạo lại, gợi ý mới — 03 D.37)
  dvPhien5: string | null     // OCR: thôn / đơn vị lúc chọn ô phiên Bước 5 — đổi thôn (kể cả lúc ở bước / trang khác) → ô về phiên thôn mới
  ts: ThamSo
}

function moi(luong: Luong): TrangThaiLuong {
  return {
    buoc: luong === 'excel' ? 0 : 4, chonPhien: MOI, maMoi: '', chonSau: null, tdpChon: KHAC, tdpGo: '', tdpCuaTep: null, dvPhien5: null,
    ts: { moi: null, cu: null, da_xu_ly: null, da_xu_ly_sheet: 'BIEU 01', phien_buoc1: null, che_do1: 'moi', loc_chu1: 'tat_ca', che_do4: 'moi', workers: null, sap_xep: true,
      engine: 'llm', ghi_de: false, ke_ca_da_lam: false, ocr_lai: [], phien_tao_lai: null, phien5: null, ra_soat: null, thon5: null,
      kem_ddk5: false, tach_chua_dat: false,
      xuat_ho_so: 'khong', pham_vi5: 'chua-ban-giao', thong_bao5: false, tb_so5: null, tb_ngay5: '' },
  }
}

const ban: Record<Luong, TrangThaiLuong> = { excel: reactive(moi('excel')), ocr: reactive(moi('ocr')) }

export function trangThaiLuong(luong: Luong): TrangThaiLuong {
  return ban[luong]
}

/** Khóa so tên TDP / đơn vị như config.chuan_tdp: NFC, gộp khoảng trắng, không phân biệt hoa / thường. */
export function chuanTdp(s: string | null | undefined): string {
  return (s ?? '').normalize('NFC').replace(/\s+/g, ' ').trim().toLocaleLowerCase('vi')
}
