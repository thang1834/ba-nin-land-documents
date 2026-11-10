// Logic form trang Nhập đơn đăng ký (tách khỏi nhap_don.vue để test không cần Nuxt UI): trạng thái form, nạp mặc định theo địa bàn
// (đánh số lượt — đổi địa bàn A → B → C nhanh, mặc định của B về muộn không đè C), xem trước trễ 250 ms (bỏ kết quả lượt cũ), chuẩn bị
// in (ND-02: chỉ in khi bản xem trước của ĐÚNG trạng thái form lúc bấm về thành công — lời gọi cùng thân đang bay thì chờ chính nó,
// không gửi lại để khỏi bị ApiClient bỏ vì "đang gửi"; lỗi / ngữ cảnh đổi → không in), Đơn mới (ND-21), đổi địa bàn (Q9, ND-04).
import { computed, reactive, ref, watch } from 'vue'
import { laCong, LoiApi } from '../../api/client'

export type MaMau = 'dat_o' | 'nn1' | 'nnN'
export interface MacDinh {
  dia_ban: string; mau: { ma: MaMau; nhan: string }[]; kinh_gui: string; dia_danh: string; hom_nay: string; dia_chi_thon: string[]
  khac: string; loai_dat: Record<MaMau, [string, string][]>; loai_dat_mac_dinh: Record<MaMau, string>; thoi_han: string[]
  nguon_goc: string[]; giay_to_mac_dinh: string[]
}
export interface DongThua { thua: string; to: string; dia_chi: string; dien_tich: string; loai_dat: string; thoi_han: string; nguon_goc: string }
export interface Goi {
  get: <T>(url: string) => Promise<T>
  post: <T>(url: string, than?: unknown) => Promise<T>
}

export const KHAC = 'Khác — gõ tay…'
export const CHI_NAM: string = 'Chỉ năm'
export const NGAY_THANG_NAM: string = 'Ngày tháng năm'
export const CAU_DOI_DIA_BAN = 'Địa bàn vừa đổi: Kính gửi, Địa danh, địa chỉ theo thôn và mã loại đất đã đặt lại theo địa bàn mới — kiểm lại '
  + 'trước khi in.'
const TRE_MS = 250

export const dongTrong = (): DongThua => ({ thua: '', to: '', dia_chi: '', dien_tich: '', loai_dat: '', thoi_han: '', nguon_goc: '' })

export function macDinhLoai(d: MacDinh): Record<MaMau, string[]> {
  return { dat_o: d.loai_dat_mac_dinh.dat_o ? [d.loai_dat_mac_dinh.dat_o] : [], nn1: d.loai_dat_mac_dinh.nn1 ? [d.loai_dat_mac_dinh.nn1] : [],
    nnN: [] }
}

// Ký tự XML / JSON không nhận khi dán từ nơi khác: surrogate lẻ (máy chủ từ chối cả yêu cầu), U+FFFE / U+FFFF → dấu cách trước khi gửi
const KY_TU_LA = /[\uFFFE\uFFFF]|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g
export function lamSach<T>(v: T): T {
  if (typeof v === 'string') return v.replace(KY_TU_LA, ' ') as T
  if (Array.isArray(v)) return v.map(x => lamSach(x)) as T
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, lamSach(x)])) as T
  return v
}

export function taoDon(goi: Goi) {
  const cong = ref<LoiApi | null>(null)
  const md = ref<MacDinh | null>(null)
  const baoDoi = ref('')
  const loiNap = ref('')                    // lần nạp mặc định lỗi (mất kết nối, 500): hiện cả khi chưa có md
  const f = reactive({
    mau: 'dat_o' as MaMau, kinh_gui: '', dia_danh: '', ngay: '', ho_ten: '', cccd: '', dia_chi: '', dia_chi_go: '', dien_thoai: '',
    email: '', thua: '', to: '', dien_tich: '', dia_chi_thua: '', dia_chi_thua_go: '',
    loai: { dat_o: [], nn1: [], nnN: [] } as Record<MaMau, string[]>, loaiGo: { dat_o: '', nn1: '', nnN: '' } as Record<MaMau, string>,
    thoi_diem: '', thoi_diem_ngay: '', thoi_diem_kieu: CHI_NAM, thoi_han: '', thoi_han_go: '', nguon_goc: '', nguon_goc_go: '',
    gt: ['CCCD', '', ''], bang: [dongTrong(), dongTrong()],
  })

  // ---- mặc định theo địa bàn
  let lanMd = 0
  async function napMacDinh(doiDiaBan: boolean) {
    const so = ++lanMd
    try {
      const d = await goi.get<MacDinh>('/api/nhap-don/mac-dinh')
      if (so !== lanMd) return
      cong.value = null
      loiNap.value = ''
      const cu = md.value
      md.value = d
      if (!cu) {
        Object.assign(f, { kinh_gui: d.kinh_gui, dia_danh: d.dia_danh, ngay: d.hom_nay })
        f.gt = [...d.giay_to_mac_dinh]
        f.loai = macDinhLoai(d)
      } else if (doiDiaBan && cu.dia_ban !== d.dia_ban) {
        const thonCu = new Set(cu.dia_chi_thon)                   // Q9: mọi thứ theo địa bàn đặt lại; ô đã gõ khác giữ nguyên
        Object.assign(f, { kinh_gui: d.kinh_gui, dia_danh: d.dia_danh })
        if (thonCu.has(f.dia_chi)) f.dia_chi = ''
        if (thonCu.has(f.dia_chi_thua)) f.dia_chi_thua = ''
        for (const r of f.bang) if (thonCu.has(r.dia_chi)) r.dia_chi = ''
        f.loai = macDinhLoai(d)
        baoDoi.value = CAU_DOI_DIA_BAN
      }
      for (const m of ['dat_o', 'nn1', 'nnN'] as MaMau[]) {               // mã không còn trong danh mục → về trống
        f.loai[m] = f.loai[m].filter(x => x === KHAC || d.loai_dat[m].some(([ma]) => ma === x))
      }
    } catch (e) {
      if (so !== lanMd) return
      if (laCong(e)) cong.value = e
      else loiNap.value = e instanceof LoiApi ? e.loi : 'Không nạp được trang — tải lại trang (F5).'
    }
  }

  // ---- dữ liệu gửi máy chủ
  const chon = (v: string, go: string) => v === KHAC ? go : v
  const loaiGhep = computed(() => [...f.loai[f.mau].filter(m => m !== KHAC), ...(f.loai[f.mau].includes(KHAC) ? [f.loaiGo[f.mau].trim()] : [])]
    .filter(Boolean).join('+'))
  const duLieu = computed(() => {
    const d: Record<string, unknown> = {
      kinh_gui: f.kinh_gui, dia_danh: f.dia_danh, ngay: f.ngay, ho_ten: f.ho_ten, cccd: f.cccd, dia_chi: chon(f.dia_chi, f.dia_chi_go),
      dien_thoai: f.dien_thoai, email: f.email, giay_to: [...f.gt],
    }
    if (f.mau === 'nnN') d.cac_thua = f.bang.map(r => ({ ...r }))
    else {
      Object.assign(d, { thua: f.thua, to: f.to, dien_tich: f.dien_tich, dia_chi_thua: chon(f.dia_chi_thua, f.dia_chi_thua_go),
        loai_dat: loaiGhep.value, thoi_diem: f.thoi_diem_kieu === CHI_NAM ? f.thoi_diem : '',
        thoi_diem_ngay: f.thoi_diem_kieu === NGAY_THANG_NAM ? f.thoi_diem_ngay : '', thoi_han: chon(f.thoi_han, f.thoi_han_go),
        nguon_goc: chon(f.nguon_goc, f.nguon_goc_go) })
    }
    return { mau: f.mau, du_lieu: lamSach(d) }
  })

  // ---- xem trước
  const html = ref('')
  const tenFile = ref('')
  const loiMau = ref('')
  const loiXem = ref('')
  let lan = 0
  let dangBay: { so: number; than: string; p: Promise<boolean> } | null = null
  let hen: ReturnType<typeof setTimeout> | undefined

  /** Lấy bản xem trước của trạng thái form hiện tại → true khi bản đó đã về và đang hiện. Lời gọi cùng thân đang bay → chờ chính nó. */
  function xemTruoc(): Promise<boolean> {
    if (!md.value) return Promise.resolve(false)
    const than = duLieu.value
    const khoa = JSON.stringify(than)
    if (dangBay && dangBay.than === khoa && dangBay.so === lan) return dangBay.p
    const so = ++lan
    const p = (async () => {
      try {
        const d = await goi.post<{ html: string; ten_file: string }>('/api/nhap-don/xem-truoc', than)
        if (so !== lan) return false
        html.value = d.html
        tenFile.value = d.ten_file
        loiMau.value = ''
        loiXem.value = ''
        return true
      } catch (e) {
        if (so !== lan) return false
        if (e instanceof LoiApi && e.ma === 'mau_loi') { loiMau.value = e.loi; html.value = '' }
        else if (!(e instanceof LoiApi && e.ma === 'ngu_canh_doi')) loiXem.value = e instanceof LoiApi ? e.loi : 'Không lấy được bản xem trước.'
        return false
      } finally {
        if (dangBay?.so === so) dangBay = null
      }
    })()
    dangBay = { so, than: khoa, p }
    return p
  }
  watch([duLieu, md], () => {
    clearTimeout(hen)
    hen = setTimeout(() => { void xemTruoc() }, TRE_MS)
  }, { deep: true })

  /** 🖨 In đơn: true khi đã có bản xem trước đúng trạng thái form lúc bấm (gọi hộp in sau đó); false → không in. */
  async function chuanBiIn(): Promise<boolean> {
    clearTimeout(hen)
    const ok = await xemTruoc()
    return ok && !loiMau.value && !!html.value
  }

  function donMoi() {
    const d = md.value
    Object.assign(f, { ho_ten: '', cccd: '', dien_thoai: '', email: '', thua: '', to: '', dien_tich: '', thoi_diem: '', thoi_diem_ngay: '',
      thoi_han: '', thoi_han_go: '', nguon_goc: '', nguon_goc_go: '' })
    f.gt = ['CCCD', '', '']
    f.loai = d ? macDinhLoai(d) : { dat_o: [], nn1: [], nnN: [] }
    f.loaiGo = { dat_o: '', nn1: '', nnN: '' }
    f.bang = [dongTrong(), dongTrong()]
  }

  return { cong, md, baoDoi, loiNap, f, loaiGhep, duLieu, html, tenFile, loiMau, loiXem, napMacDinh, xemTruoc, chuanBiIn, donMoi }
}
