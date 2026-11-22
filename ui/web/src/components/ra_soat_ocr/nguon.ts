// Nguồn dữ liệu của trang Rà soát OCR (15/11/2026): cùng một trang, bảng nằm ở MÁY NÀY (máy chủ giao diện trên máy —
// ui/api/routers/ra_soat_ocr.py, kể cả chế độ kho Drive) hoặc ở MÁY CHỦ TRUNG TÂM (trung_tam/routers/ra_soat.py + ra_soat_anh.py,
// docs/may-chu-trung-tam.md mục 5d). Hai nguồn trả cùng một dạng cho trang; khác nhau ở chỗ:
// - máy chủ trung tâm khóa THEO DÒNG (mỗi dòng mang `id` + `phien_ban`): hai người cùng sửa một dòng thì người sau nhận 409
//   `du_lieu_doi`, trang đọc lại bảng và giữ các ô người đó đã gõ; hai người sửa hai dòng khác nhau không vướng nhau;
// - ảnh trang của máy chủ trung tâm cần header Authorization nên tải bằng fetch rồi dựng URL blob (`taiAnh`), không gắn thẳng vào thẻ ảnh;
// - mở thư mục hồ sơ chỉ có ở máy này; chia / gộp bảng có ở cả hai nơi, đi qua nguồn riêng (chia-gop-nguon.ts);
// - ghi sổ theo dõi nền (16/11/2026): máy chủ trung tâm hẹn một việc sau mỗi lần lưu Đã kiểm / Loại bỏ, câu trạng thái về cùng bảng và
//   lần lưu; việc đó đổi trạng thái (chờ → đang ghi → xong) thì `nghe` báo để trang hỏi lại câu (`soNen`);
// - máy chủ trung tâm báo ngay khi có người lưu / thêm / xóa dòng (`nghe` — luồng sự kiện): trang tự cập nhật, không phải bấm ↻.
import { api } from '../../api/client'
import { ngheSuKien, trungTam } from '../../api/trung-tam'
import type { TrangAnh, ViTriO } from '../chung/ImageViewer.vue'
import type { DongRs, NhapForm } from './ra-soat'

/** ten: tên có dấu theo thôn ("Rà soát An Đức", "Đơn ĐKĐĐ An Đức" — config.ten_phien), không có thì hiện mã. */
export interface Phien { ma: string; ten?: string; xong: boolean; bang: string[] }
export interface DsPhien { che_do: string; phien: Phien[]; cau: string; chi_ra_soat: boolean; huong_dan: string }
export interface DaLam { ten: string; canh_bao: string; ma: [string, number[]][]; to_thua: [string, string, string, number][] }
export interface Bang {
  phien: string; bang: string; phien_ban: string; che_do: string; dong: DongRs[]; cau_trong: string
  thong_ke: { tong: number; da: number; loai: number; chua: number }
  /** dia_chi: địa chỉ các thôn mới của xã (ô X); dia_chi_phien: địa chỉ thôn của phiên — mặc định ô X (21/11/2026; máy chủ cũ không gửi). */
  goi_y: { loai_dat: string[]; dia_chi: string[]; co_dinh: Record<string, string[]>; dia_chi_phien?: string }; so_nen: string | null; da_lam: DaLam | null
  ten_cot: Record<string, string>; bo_cuc: { thuong: [string[], (number | string)[]][]; don: [string[], (number | string)[]][] }
  /** Mã xã của địa bàn (19/11/2026) — trang tính C của dòng đơn khi gõ V / W; máy chủ bản cũ không gửi → C chỉ đổi khi Lưu. */
  ma_xa?: string
  /** Chỉ nguồn máy chủ trung tâm: id phiên OCR trên máy chủ và con trỏ sự kiện lúc đọc bảng (nghe từ sau con trỏ này). */
  phien_id?: number; su_kien_id?: number
  /** Chỉ nguồn máy chủ trung tâm: câu báo khi phiên đang có việc OCR Ép chạy lại (mọi lệnh ghi vào bảng bị từ chối tới khi xong). */
  canh_bao_phien?: string
}
export interface XungDot { khoa: string; cot: string; ly_do: string; hien_tai?: string; moi?: string }
export interface KetQuaLuu { khong_doi: boolean; thong_bao: string; xung_dot: XungDot[]; canh_bao: string[]; id_moi: string | null; so_nen: string | null }
export interface KetQuaXoa { thong_bao: string; canh_bao: string[] }
/** Trang ảnh của một dòng. `taiAnh` (chỉ nguồn máy chủ trung tâm): trang có `url` rỗng thì gọi `taiAnh(i)` lấy URL dùng được. */
export interface AnhDong { trang: TrangAnh[]; vi_tri: Record<string, ViTriO>; taiAnh?: (i: number) => Promise<string> }

/** Một dòng của bảng vừa được ai đó (kể cả chính mình) thêm / sửa / xóa trên máy chủ trung tâm. `dong`: bản mới của dòng (thêm, sửa). */
export interface SuKienDong { loai: string; phien_id: number; bang: string; id: number; dong?: DongRs }

/** Áp một sự kiện vào các dòng đang hiện → 'thay' (đã thay dòng tại chỗ bằng bản mới hơn), 'doc_lai' (thêm / xóa / dòng chưa có:
 *  phải đọc lại bảng), hoặc null (không có gì mới — sự kiện của chính lần lưu mình vừa đọc lại, hay đến trễ). */
export function apSuKienDong(rows: DongRs[], sk: SuKienDong): 'thay' | 'doc_lai' | null {
  const i = rows.findIndex(r => Number(r.id) === sk.id)
  if (sk.loai === 'xoa') return i >= 0 ? 'doc_lai' : null
  if (sk.loai === 'them') return i >= 0 ? null : 'doc_lai'
  if (sk.loai !== 'sua') return null
  if (i < 0 || !sk.dong) return 'doc_lai'
  if (Number(sk.dong.phien_ban) <= Number(rows[i]!.phien_ban)) return null
  rows[i] = sk.dong
  return 'thay'
}

/** Giữ sự kiện của các dòng CHÍNH MÌNH đang ghi tới khi cả việc ghi xong (gồm lần đọc lại bảng), rồi mới đưa cho `xuLy` — lúc đó sự
 *  kiện của mình không còn gì mới so với bảng nên bị bỏ qua, không bị báo là "người khác sửa". Việc ghi lồng nhau (Lưu cả hồ sơ: mỗi
 *  dòng một lệnh trong một lô) giữ tới khi lớp ngoài cùng xong — 21/11/2026: trước chỉ giữ trong lúc gửi từng dòng, sự kiện của dòng
 *  #1 về trễ lúc đang gửi #2 bị coi là người khác sửa dòng đang mở. Sự kiện dòng khác qua thẳng. */
export function taoGiuSuKien(xuLy: (sk: SuKienDong) => void) {
  const dangGhi = new Set<number>()
  const cho: SuKienDong[] = []
  let lop = 0
  return {
    nhan(sk: SuKienDong) {
      if (dangGhi.has(sk.id)) cho.push(sk)
      else xuLy(sk)
    },
    async trong<T>(ids: number[], viec: () => Promise<T>): Promise<T> {
      for (const id of ids) dangGhi.add(id)
      lop++
      try {
        return await viec()
      } finally {
        if (--lop === 0) {
          dangGhi.clear()
          for (const sk of cho.splice(0)) xuLy(sk)
        }
      }
    },
    /** Tắt nghe: bỏ các sự kiện đang giữ. */
    bo() { cho.length = 0 },
  }
}

export interface NguonRaSoat {
  dsPhien(): Promise<DsPhien>
  bang(phien: string, bang: string): Promise<Bang>
  trangAnh(b: Bang, d: DongRs): Promise<AnhDong>
  luu(kieu: 'luu' | 'them', b: Bang, d: DongRs, f: NhapForm): Promise<KetQuaLuu>
  xoa(b: Bang, d: DongRs): Promise<KetQuaXoa>
  /** Bỏ bản đang nhớ của bảng ở máy chủ (↻ Đọc lại) — trang tự đọc lại sau đó. */
  docLai(phien: string, bang: string): Promise<void>
  /** Chỉ nguồn máy chủ trung tâm: nghe dòng rà soát đổi từ sau con trỏ `tu`; `ketNoi(false)` khi luồng đứt. Trả hàm dừng. */
  nghe?(tu: number, nhan: (sk: SuKienDong) => void, ketNoi: (co: boolean) => void, soNenDoi?: (phienId: number) => void): () => void
  /** Chỉ nguồn máy chủ trung tâm: câu ghi sổ theo dõi nền của bảng lúc này (null: phiên không ghi sổ nền / chưa có lần ghi nào). */
  soNen?(b: Bang): Promise<string | null>
  /** Rời trang / đổi nguồn: trả bộ nhớ đang giữ (URL blob của ảnh). */
  dong(): void
}

// ------------------------------------------------------------------------------------------------ máy này
export const nguonMay: NguonRaSoat = {
  dsPhien: () => api.get<DsPhien>('/api/ra-soat/phien'),
  bang: (phien, bang) => api.get<Bang>('/api/ra-soat/bang', { phien, bang: bang || undefined }),
  trangAnh: (b, d) => api.get<AnhDong>('/api/ra-soat/trang-anh', { phien: b.phien, bang: b.bang, id: d._id }),
  luu: (kieu, b, d, f) => api.post<KetQuaLuu>(kieu === 'them' ? '/api/ra-soat/them-dong-chep' : '/api/ra-soat/luu', {
    phien: b.phien, bang: b.bang, phien_ban: b.phien_ban, id: d._id, form: f.o, trang_thai: f.tt, ghi_chu: f.gc,
  }),
  xoa: (b, d) => api.post<KetQuaXoa>('/api/ra-soat/xoa-dong', { phien: b.phien, bang: b.bang, id: d._id }),
  docLai: async (phien, bang) => { await api.post('/api/ra-soat/doc-lai', { phien, bang }) },
  dong() { /* không giữ gì */ },
}

// ------------------------------------------------------------------------------------------------ máy chủ trung tâm
export const CHE_DO_TRUNG_TAM = 'trung_tam'
export const CAU_CHUA_CO_PHIEN = 'Địa bàn này chưa có phiên OCR nào — chờ quản trị viên đẩy dữ liệu lên.'
/** Số ảnh trang nhớ dạng URL blob (ảnh cũ nhất bị bỏ trước): đủ cho hồ sơ đang xem + hồ sơ kế tải trước, không phình bộ nhớ. */
export const SO_ANH_NHO = 120

interface PhienTt { id: number; ma: string; ten?: string; bang: { ten: string }[] }
interface BangTt extends Omit<Bang, 'phien' | 'phien_ban' | 'che_do' | 'cau_trong' | 'so_nen'> {
  phien: { id: number; ma: string }; su_kien_id: number; so_nen?: string | null
}
interface LuuTt { khong_doi?: boolean; thong_bao: string; dong_moi?: DongRs; so_nen?: string | null }
export const LOAI_VIEC_SO_NEN = 'cap_nhat_so'

/** Nguồn máy chủ trung tâm cho địa bàn `diaBanId()` (id trên máy chủ; đổi địa bàn thì các lời gọi sau theo id mới). */
export function taoNguonTrungTam(diaBanId: () => number | null): NguonRaSoat {
  const idPhien = new Map<string, number>()                // mã phiên → id phiên OCR trên máy chủ (của lần đọc danh sách gần nhất)
  const anhNho = new Map<string, string>()                 // khóa ảnh → URL blob
  // trang (file#trang) + dấu nội dung `v=`, không mang ID dòng: mọi dòng của một hồ sơ dùng chung ảnh đã tải
  const khoaAnh = (t: TrangAnh) => `${t.k}|${t.url.split('&v=')[1]}`

  function nhoAnh(khoa: string, url: string) {
    anhNho.delete(khoa)
    anhNho.set(khoa, url)
    for (const [k, u] of anhNho) {
      if (anhNho.size <= SO_ANH_NHO) break
      anhNho.delete(k)
      URL.revokeObjectURL(u)
    }
  }
  const idCua = (d: DongRs) => Number(d.id)

  return {
    async dsPhien() {
      const id = diaBanId()
      const ds = id === null ? [] : await trungTam.get<PhienTt[]>(`/api/v1/dia-ban/${id}/phien-ocr`)
      idPhien.clear()
      for (const p of ds) idPhien.set(p.ma, p.id)
      return { che_do: CHE_DO_TRUNG_TAM, phien: ds.map(p => ({ ma: p.ma, ten: p.ten, xong: true, bang: p.bang.map(b => b.ten) })), cau: CAU_CHUA_CO_PHIEN,
        chi_ra_soat: false, huong_dan: '' }
    },
    async bang(phien, bang) {
      const r = await trungTam.get<BangTt>(`/api/v1/phien-ocr/${idPhien.get(phien) ?? 0}/ra-soat`, { bang: bang || undefined })
      // phien_ban của BẢNG không dùng ở nguồn này (khóa theo dòng — mỗi dòng có phien_ban riêng); trang chỉ dùng nó làm khóa nạp ảnh
      return { ...r, phien: r.phien.ma, phien_id: r.phien.id, phien_ban: CHE_DO_TRUNG_TAM, che_do: CHE_DO_TRUNG_TAM,
        cau_trong: r.dong.length ? '' : 'Bảng rà soát này chưa có dòng nào.', so_nen: r.so_nen ?? null }
    },
    async trangAnh(_b, d) {
      const r = await trungTam.get<{ trang: TrangAnh[]; vi_tri: Record<string, ViTriO> }>(`/api/v1/ra-soat-dong/${idCua(d)}/trang-anh`)
      return {
        trang: r.trang.map(t => ({ ...t, url: anhNho.get(khoaAnh(t)) ?? '' })), vi_tri: r.vi_tri,
        async taiAnh(i) {
          const t = r.trang[i]!
          let url = anhNho.get(khoaAnh(t))
          if (!url) url = URL.createObjectURL(await trungTam.blob(t.url))
          nhoAnh(khoaAnh(t), url)
          return url
        },
      }
    },
    async luu(kieu, _b, d, f) {
      const than = { phien_ban: d.phien_ban, form: f.o, trang_thai: f.tt, ghi_chu: f.gc }
      const r = kieu === 'them' ? await trungTam.post<LuuTt>(`/api/v1/ra-soat-dong/${idCua(d)}/chep`, than)
        : await trungTam.patch<LuuTt>(`/api/v1/ra-soat-dong/${idCua(d)}`, than)
      return { khong_doi: !!r.khong_doi, thong_bao: r.thong_bao, xung_dot: [], canh_bao: [], id_moi: r.dong_moi?._id ?? null, so_nen: r.so_nen ?? null }
    },
    async xoa(_b, d) {
      const r = await trungTam.del<{ thong_bao: string }>(`/api/v1/ra-soat-dong/${idCua(d)}`, { phien_ban: Number(d.phien_ban) })
      return { thong_bao: r.thong_bao, canh_bao: [] }
    },
    async docLai() { /* máy chủ trung tâm không nhớ bản nào của bảng: trang đọc lại là có bản mới nhất */ },
    async soNen(b) {
      if (b.phien_id === undefined) return null
      return (await trungTam.get<{ cau: string | null }>(`/api/v1/phien-ocr/${b.phien_id}/so-nen`, { bang: b.bang })).cau
    },
    nghe(tu, nhan, ketNoi, soNenDoi) {
      return ngheSuKien(tu, sk => {
        if (sk.doi_tuong === 'viec' && sk.du_lieu.loai === LOAI_VIEC_SO_NEN) soNenDoi?.(Number(sk.du_lieu.phien_ocr_id))
        if (sk.doi_tuong !== 'ra_soat_dong') return
        const d = sk.du_lieu as { phien_ocr_id: number; bang: string; id: number; dong?: DongRs }
        nhan({ loai: sk.loai, phien_id: d.phien_ocr_id, bang: d.bang, id: d.id, dong: d.dong })
      }, { ketNoi })
    },
    dong() {
      for (const u of anhNho.values()) URL.revokeObjectURL(u)
      anhNho.clear()
    },
  }
}
