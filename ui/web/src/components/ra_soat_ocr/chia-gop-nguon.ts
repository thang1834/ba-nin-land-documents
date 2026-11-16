// Nguồn của Chia phiên / Gộp bảng trả về (16/11/2026): bảng ở MÁY NÀY (ui/api/routers/ra_soat_ocr_chia_gop.py — chế độ máy) hay ở MÁY CHỦ
// TRUNG TÂM (trung_tam/routers/ra_soat_chia_gop.py — docs/may-chu-trung-tam.md mục 5d). Hai nguồn trả cùng một dạng nên hộp Chia phiên
// và màn hình Gộp dùng chung. Khác nhau khi làm trên máy chủ trung tâm:
// - file ZIP của từng phần không nằm trong thư mục nào: bấm Tải ZIP, máy chủ dựng lúc tải (nguồn máy: Mở thư mục trong Explorer);
// - bảng trả về gửi lên TỪNG file một (thân yêu cầu là file .xlsx), các file sau gửi kèm `token` của lần nạp;
// - lúc ghi máy chủ kiểm từng ô với giá trị đang có: ô người khác vừa sửa trong lúc gộp thì giữ của họ, trả về ở `canh_bao`.
import { api, LoiApi } from '../../api/client'
import { taiLenLo, type KetQuaLo, type TepChon } from '../../api/tai-len'
import { trungTam } from '../../api/trung-tam'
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
  /** Chỉ nguồn máy chủ trung tâm: nội dung file ZIP của một phần. */
  taiZip?(lan: LanChia, phan: NguoiChia): Promise<Blob>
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
    taiZip: (lan, phan) => trungTam.blob(`${goc()}/${encodeURIComponent(lan.id)}/zip?phan=${encodeURIComponent(phan.ten)}`),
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

/** Tải một Blob về máy dưới tên `ten` (file ZIP của một phần). */
export function luuTep(noiDung: Blob, ten: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(noiDung)
  a.download = ten
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000)
}
