// Nguồn của Chia phiên / Gộp bảng trả về (16/11/2026): bảng ở MÁY NÀY (ui/api/routers/ra_soat_ocr_chia_gop.py — chế độ máy) hay ở MÁY CHỦ
// TRUNG TÂM (trung_tam/routers/ra_soat_chia_gop.py — docs/may-chu-trung-tam.md mục 5d). Hai nguồn trả cùng một dạng nên hộp Chia phiên
// và màn hình Gộp dùng chung. Khác nhau khi làm trên máy chủ trung tâm:
// - file ZIP của từng phần không nằm trong thư mục nào: bấm Tải ZIP, máy chủ cấp một VÉ TẢI (12 giờ) rồi trình duyệt mở liên kết của
//   vé — file tải thẳng xuống đĩa dạng luồng, phần nhiều GB không nằm trong bộ nhớ trang, đứt mạng thì trình duyệt tải tiếp từ chỗ đứt
//   (24/11/2026 — nguồn máy: Mở thư mục trong Explorer);
// - bảng trả về gửi lên TỪNG file một (thân yêu cầu là file .xlsx), các file sau gửi kèm `token` của lần nạp;
// - lúc ghi máy chủ kiểm từng ô với giá trị đang có: ô người khác vừa sửa trong lúc gộp thì giữ của họ, trả về ở `canh_bao`;
// - các bảng đã nạp nằm trong CSDL của máy chủ: máy chủ khởi động lại giữa chừng thì lệnh ghi báo `chua_so_sanh` — màn hình Gộp so
//   lại bằng đúng lần nạp cũ, giữ các lựa chọn, rồi người dùng bấm ghi lần nữa.
import { api, LoiApi } from '../../api/client'
import { taiLenLo, type KetQuaLo, type TepChon } from '../../api/tai-len'
import { layPhien, trungTam } from '../../api/trung-tam'
import { coHien } from './bao-cao-tt'
import type { Chon, KetQuaNap, KetQuaSo, LanChia, NguoiChia, TongQuan } from './chia-gop'

export interface KetQuaChia { lan_chia: LanChia; cau: string; canh_bao: string[] }
export interface KetQuaGhi { thong_bao: string; canh_bao: string[] }
export type TienDo = (da: number, tong: number) => void

export interface NguonChiaGop {
  /** true: bảng ở máy chủ trung tâm (nút Tải ZIP thay Mở thư mục, chữ trên hộp theo máy chủ). */
  trenTrungTam: boolean
  tongQuan(phien: string, bang: string): Promise<TongQuan>
  chia(tq: TongQuan, giao: { ten: string; ma: string[] }[]): Promise<KetQuaChia>
  /** Chỉ nguồn máy: mở thư mục lần chia trong Explorer. */
  moThuMuc?(phien: string, id: string): Promise<{ cau: string }>
  /** Chỉ nguồn máy chủ trung tâm: liên kết tải file ZIP của một phần (vé dùng nhiều lần trong 12 giờ) + tên file + số byte. */
  taiZip?(lan: LanChia, phan: NguoiChia): Promise<{ url: string; ten: string; co?: number }>
  /** Gửi các bảng trả về → kết quả nạp (phần tử cuối của `ketQua` là lần nạp đủ mọi bảng). */
  nap(phien: string, bang: string, ds: TepChon[], tienDo?: TienDo): Promise<KetQuaLo<KetQuaNap>>
  soSanh(token: string, goc: Record<string, string>): Promise<KetQuaSo>
  ghi(token: string, chon: Chon): Promise<KetQuaGhi>
}

// ------------------------------------------------------------------------------------------------ máy này
export const nguonChiaGopMay: NguonChiaGop = {
  trenTrungTam: false,
  tongQuan: (phien, bang) => api.get<TongQuan>('/api/ra-soat/chia-gop', { phien, bang: bang || undefined }),
  chia: (tq, giao) => api.post<KetQuaChia>('/api/ra-soat/chia-gop/chia', { phien: tq.phien, bang: tq.bang, giao }),
  moThuMuc: (phien, id) => api.post<{ cau: string }>('/api/ra-soat/chia-gop/mo-thu-muc', { phien, id }),
  nap: (phien, bang, ds, tienDo) =>
    taiLenLo<KetQuaNap>(`/api/ra-soat/chia-gop/nap?phien=${encodeURIComponent(phien)}&bang=${encodeURIComponent(bang)}`, ds, tienDo),
  soSanh: (token, goc) => api.post<KetQuaSo>('/api/ra-soat/chia-gop/so-sanh', { token, goc }),
  ghi: (token, chon) => api.post<KetQuaGhi>('/api/ra-soat/chia-gop/ghi', { token, chon }),
}

// ------------------------------------------------------------------------------------------------ máy chủ trung tâm
/** Nguồn máy chủ trung tâm cho phiên OCR `phienId()` (id trên máy chủ của phiên đang mở ở trang Rà soát). */
export function taoNguonChiaGopTrungTam(phienId: () => number | null): NguonChiaGop {
  const goc = () => `/api/v1/phien-ocr/${phienId() ?? 0}/chia-gop`
  return {
    trenTrungTam: true,
    tongQuan: (_phien, bang) => trungTam.get<TongQuan>(goc(), { bang: bang || undefined }),
    chia: (tq, giao) => trungTam.post<KetQuaChia>(`${goc()}/chia`, { bang: tq.bang, giao }),
    async taiZip(lan, phan) {
      const ve = await trungTam.post<{ duong: string; ten: string; co?: number }>(`${goc()}/${encodeURIComponent(lan.id)}/ve-tai`, { phan: phan.ten })
      const p = await layPhien()
      if (!p) throw new LoiApi(401, 'chua_dang_nhap', 'Chưa đăng nhập — vào Cài đặt đăng nhập lại rồi bấm Tải ZIP lại.')
      return { url: p.may_chu + ve.duong, ten: ve.ten, co: ve.co }
    },
    async nap(_phien, bang, ds, tienDo) {
      const tong = ds.reduce((s, t) => s + t.file.size, 0)
      const boQua: KetQuaNap['bo_qua'] = []
      let cuoi: KetQuaNap | null = null
      let da = 0
      let daGui = 0
      for (const t of ds) {
        try {
          const r: KetQuaNap = await trungTam.guiTep<KetQuaNap>(`${goc()}/nap`, t.file, { bang: bang || undefined, ten: t.file.name, token: cuoi?.token })
          boQua.push(...r.bo_qua)
          cuoi = r
        } catch (e) {
          const loi = e instanceof LoiApi ? e : new LoiApi(0, 'loi_trinh_duyet', 'Lỗi trên trình duyệt — tải lại trang.')
          // file đầu không dùng được mà còn file khác: ghi lại lý do rồi thử file kế (máy chủ chỉ mở lần nạp khi có bảng dùng được)
          if (!cuoi && loi.status === 422 && t !== ds[ds.length - 1]) boQua.push({ ten: t.file.name, ly_do: loi.loi })
          else return { ketQua: cuoi ? [{ ...cuoi, bo_qua: boQua }] : [], quaLon: [], loi, daGui }
        }
        da += t.file.size
        daGui++
        tienDo?.(da, tong)
      }
      return { ketQua: cuoi ? [{ ...cuoi, bo_qua: boQua }] : [], quaLon: [], loi: null, daGui }
    },
    soSanh: (token, gocChon) => trungTam.post<KetQuaSo>(`${goc()}/so-sanh`, { token, goc: gocChon }),
    ghi: (token, chon) => trungTam.post<KetQuaGhi>(`${goc()}/ghi`, { token, chon }),
  }
}

/** Mã lỗi của lệnh ghi khi máy chủ không còn kết quả so (vừa khởi động lại): so lại rồi ghi. */
export const CHUA_SO_SANH = 'chua_so_sanh'

/** Gói từ ngần này byte trở lên: câu báo lúc bắt đầu tải nhắc để máy không ngủ và cách tải tiếp. */
export const GOI_LON = 200 * 1024 * 1024

/** Câu báo lúc bắt đầu tải một gói ZIP từ máy chủ (Hồ sơ của báo cáo, Tải ZIP của Chia phiên) + số giây hiện; gói lớn thì nhắc để máy
 *  không ngủ, đứt mạng thì tải tiếp ở danh sách tải của trình duyệt (liên kết dùng được 12 giờ), quá hạn thì bấm `nut` lại. */
export function cauDangTai(ten: string, co: number | undefined, nut: string): [string, number] {
  const cau = `Đang tải ${ten}${co ? ` (${coHien(co)})` : ''}`
  if (!co || co < GOI_LON) return [cau, 5]
  return [`${cau}. Gói lớn — để máy không ngủ tới khi tải xong. Mạng đứt thì trình duyệt thường tự tải tiếp; nếu không, mở danh sách `
    + `tải (Ctrl+J) bấm Tiếp tục. Liên kết dùng được 12 giờ, quá hạn thì bấm ${nut} lại.`, 20]
}

/** Cho trình duyệt tải thẳng một liên kết xuống đĩa (file ZIP của một phần): máy chủ trả kèm tên file và `attachment`, trang không rời đi. */
export function moLienKetTai(url: string, ten: string) {
  const a = document.createElement('a')
  a.href = url
  a.download = ten
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  a.remove()
}
