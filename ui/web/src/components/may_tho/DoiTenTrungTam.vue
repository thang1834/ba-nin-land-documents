<script setup lang="ts">
// Trang Đổi tên theo mã GCN (máy chủ trung tâm): thư mục PDF quét nằm ở MÁY THỢ (khai lúc bật máy thợ), app ở máy khác chọn máy
// thợ + thư mục, xếp việc Đọc mã; đọc xong thì bảng kế hoạch (mã máy đọc, ảnh cắt dòng mã) hiện ở đây — sửa mã / tick dòng rồi xếp việc
// Đổi tên (máy thợ lập lại kế hoạch với các ô đã sửa rồi đổi). Ô đã sửa (`sua`, components/doi_ten/sua.ts) bỏ mỗi khi kế hoạch đổi.
// 17/11/2026 — cho bằng trang trên máy (pages/doi_ten_gcn.vue): bảng do MÁY CHỦ tính lại theo ô sửa bằng lõi scripts/doi_ten_gcn.py
// (POST /viec/{id}/doi-ten/ke-hoach — bắt trùng tên mới, mã gõ sai dạng, file trùng mã chuyển vào _trung; trình duyệt không tự tính tên
// mới); nút Đổi tên qua hộp Xác nhận (không hoàn tác được); rời trang khi còn dòng đã sửa thì hỏi lại; Số luồng đọc song song, Đọc lại từ
// đầu; đổi xong thì hiện câu kết quả + lỗi từng file và bảng tự nạp lại (máy thợ trả kế hoạch sau khi đổi); Kết quả đọc từng file, Nhật
// ký đổi tên. Lượt ba 17/11/2026: dòng cần xem lên trên + gập dòng Đã đúng tên (thứ tự `thu_tu` máy thợ trả — lõi thu_tu_bang), tóm tắt
// nhật ký đọc mã, dòng cấu hình máy thợ, câu cảnh báo sau lượt đọc (lõi canh_bao_doc), khung tiến độ đọc mã + ⏹ Dừng (= hủy việc; phần đã
// đọc giữ ở bộ nhớ đọc mã của máy thợ).
// 18/11/2026 (nhập nhanh — như trang trên máy, components/doi_ten/nho-sua.ts): ô Mã GCN Enter / ↓ sang ô mã dòng dưới, Shift + Enter / ↑
// dòng trên; Ctrl / ⌘ + Enter mở hộp xác nhận Đổi tên; ô đã sửa nhớ trong sessionStorage theo thư mục + việc mang kế hoạch (id việc).
// 18/11/2026 (OCR qua 9router chỉ quản trị viên, trên máy của họ): công tắc "Đối chiếu bằng model OCR" chỉ hiện cho quản trị viên khi máy
// thợ chọn là của chính họ; quản trị viên chọn được "Thư mục ở: Thư mục trên máy này" — gõ đường dẫn đầy đủ hoặc bấm Chọn thư mục (lệnh
// chon_thu_muc của app, app chưa có thì chỉ ô gõ), việc nhắm máy thợ của họ trên máy đang mở app (MayThoDich hiện máy thợ + 9router). Người
// khác chọn thư mục máy thợ đã khai như cũ.
// 19/11/2026 (người dùng: trang Đổi tên trong app "không giống bản local") — bố cục theo trang trên máy (pages/doi_ten_gcn.vue): bỏ khung
// tiêu đề "Đổi tên ở máy thợ" và ô "Thư mục ở"; đầu trang cùng câu giới thiệu; quản trị viên mặc định ô **Thư mục chứa PDF** (đường dẫn
// trên máy đang mở app — trước là ô "Thư mục trên máy này") + nút **Chọn thư mục** cùng hàng, dưới là dòng máy thợ nhận việc + 9router và
// nút nhỏ "Thư mục máy thợ đã khai" (chuyển sang ba ô Máy thợ / Thư mục / Thư mục con; ở đó nút "Thư mục trên máy này" để quay lại).
// Người không phải quản trị viên chỉ có ba ô đó. Lựa chọn + đường dẫn lần trước nhớ trong localStorage (như trang trên máy điền sẵn thư
// mục dùng lần trước). Thứ tự khối như trang trên máy: thông báo → công tắc → dòng máy thợ → số luồng → Đọc mã (đang đọc: khung tiến độ
// thay nút) → bảng → khối Đổi tên → nhật ký; bảng "Việc ở máy thợ" (không có ở trang trên máy) xuống cuối trang.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { CAO_BANG_360, CAO_BANG_400, CAO_BANG_DOI_TEN } from '../../kich-thuoc'
import { defineShortcuts } from '@nuxt/ui/composables'
import { LoiApi } from '../../api/client'
import { baoLoiChuaBat } from '../../api/loi-chua-bat'
import { useHanhDong } from '../../api/hanh-dong'
import { usePhimTrang } from '../../api/phim-trang'
import { PHIM_DOI_TEN, PHIM_DOI_TEN_O_MA } from '../../api/bang-phim'
import { thongBao } from '../../api/thong-bao'
import { chu } from '../../ngon-ngu'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangChiDoc from '../chung/BangChiDoc.vue'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { useHoiRoiTrang } from '../chung/hoi-roi-trang'
import HopThongBao from '../chung/HopThongBao.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import OTruong from '../chung/OTruong.vue'
import { cauConSua, cauConSuaDoiDiaBan, cauXacNhanDoi, chiGiuMa, daSua, dongGap, ganSua, nhanViecDoi, type SuaDong } from '../doi_ten/sua'
import { nhanCanhBaoDoiTen, nhanCauMayDoiTen, nhanGhiChuDoiTen, nhanKetQuaDocDoiTen, nhanKetQuaDoiTen, nhanLoiDoiTen, nhanLoiSauViecDoiTen, nhanNguonMaDoiTen, nhanODocDoiTen, nhanTenDongDoiTen, nhanThanhCongDoiTen, nhanTinhTrangDoiTen, nhanTomTatDocDoiTen, nhanTomTatKeHoachDoiTen } from '../doi_ten/nhan-doi-ten'
import { docNhoSua, ghiNhoSua, phimOMa } from '../doi_ten/nho-sua'
import { chonThuMuc } from '../../api/app-ba-nin'
import MayThoDich from './MayThoDich.vue'
import { useMayThoCuaToi } from './may-tho-cua-toi'
import { anhViec, cauMayDoc, cauTrangThai, dangMo, dsMayDoiTen, dsViec, huyViec, keHoachDoiTen, moTa, motViec, soLuongDoc, viecCoKeHoach, xepDocMa, xepDoiTen, type ChonDoiTen, type DongDoiTen,
  type KeHoachDoiTen, type MayThoDoiTen, type ViecTho } from './may-tho'
import ViecMayTho from './ViecMayTho.vue'
import { TRE_NAP_MS } from '../../thoi-gian'

const props = defineProps<{ diaBanId: number }>()

const may = ref<MayThoDoiTen[]>([])
const dangTai = ref(true)
const loi = ref('')
const chonMay = ref<number | null>(null)
const chonGoc = ref('')
const chonCon = ref('')
const llm = ref(false)
const gcn = ref(false)
const songSong = ref(2)
const songSongTay = ref(false)                                  // người dùng đã kéo thanh số luồng (chưa kéo → theo gợi ý của máy thợ)
const lanNap = ref(0)
const dsDoiTen = ref<ViecTho[]>([])
const viecKh = ref<ViecTho | null>(null)                        // việc đọc mã / đổi tên gần nhất của thư mục có mang kế hoạch
const kh = ref<KeHoachDoiTen | null>(null)                      // bảng máy chủ tính lại theo `sua` + `gcn`
const loiKh = ref('')
const dangTinh = ref(false)                                     // ô vừa sửa chưa được máy chủ tính lại: chưa cho bấm Đổi tên
const bao = ref<{ muc: 'success' | 'warning' | 'error'; cau: string }[]>([])
const sua = reactive<Record<string, SuaDong>>({})
const moGapTay = ref<boolean | null>(null)                     // người dùng đã bấm nút "N file đã đúng tên" (null: theo mặc định)

const CA_THU_MUC = '(Cả thư mục)'
// ---- thư mục bất kỳ trên máy của quản trị viên (máy thợ của họ trên máy đang mở app)
const { tt: ttMay, tenMay, quanTri, coHopChon } = useMayThoCuaToi()
// nơi thư mục + đường dẫn lần trước: nhớ ở trình duyệt này (localStorage — mất / bị chặn thì thôi)
const KHOA_NHO = 'gtdd_doi_ten_trung_tam'
function docNho(): { noi?: 'khai' | 'may_nay'; duong_dan?: string } {
  try { return JSON.parse(localStorage.getItem(KHOA_NHO) ?? '{}') ?? {} } catch { return {} }
}
function ghiNho() {
  try { localStorage.setItem(KHOA_NHO, JSON.stringify({ noi: noiChon.value ?? undefined, duong_dan: duongDan.value })) } catch { /* trình duyệt chặn lưu */ }
}
const nhoCu = docNho()
const noiChon = ref<'khai' | 'may_nay' | null>(nhoCu.noi ?? null)  // quản trị viên đã bấm chuyển (null: mặc định Thư mục chứa PDF)
/** Quản trị viên: Thư mục chứa PDF (máy này) hoặc thư mục máy thợ đã khai; người khác: chỉ thư mục đã khai; null khi chưa biết quyền. */
const noi = computed(() => (quanTri.value ? noiChon.value ?? 'may_nay' : quanTri.value === false ? 'khai' : null))
function doiNoi(n: 'khai' | 'may_nay') { noiChon.value = n; ghiNho() }
const oDuongDan = ref(nhoCu.duong_dan ?? '')                    // ô đang gõ
const duongDan = ref(oDuongDan.value)                           // đường dẫn đã dùng (Enter / rời ô / Chọn thư mục)
function apDuongDan() {
  duongDan.value = oDuongDan.value.trim().replace(/^"(.*)"$/, '$1').trim()
  ghiNho()
}
const chonHop = useHanhDong(async () => {
  const d = await chonThuMuc()
  if (d) {
    oDuongDan.value = d
    apDuongDan()
  }
})
const mayNay = computed(() => noi.value === 'may_nay')
/** Máy thợ của thư mục đang chọn (id): máy thợ đích của quản trị viên, hay máy thợ chọn ở ô Máy thợ. */
const mayDangChon = computed(() => (mayNay.value ? ttMay.value?.dich?.id ?? null : chonMay.value))
// công tắc Đối chiếu bằng model OCR (gọi 9router): chỉ quản trị viên, chỉ trên máy thợ của chính họ
const llmHien = computed(() => !!quanTri.value && (mayNay.value || (ttMay.value?.may ?? []).some(m => m.id === chonMay.value)))
watch(llmHien, h => { if (!h) llm.value = false })
const mayHien = computed(() => may.value.find(m => m.id === chonMay.value) ?? null)
const gocHien = computed(() => mayHien.value?.thu_muc.find(t => t.goc === chonGoc.value) ?? null)
const luaChonMay = computed(() => may.value.map(m => ({ label: m.ten, value: m.id })))
const luaChonGoc = computed(() => (mayHien.value?.thu_muc ?? []).map(t => ({ label: `${t.goc} (${t.so_pdf} PDF)`, value: t.goc })))
const luaChonCon = computed(() => [{ label: `${chu('dtt.ca_thu_muc')} — ${gocHien.value?.so_pdf ?? 0} PDF`, value: CA_THU_MUC },
  ...(gocHien.value?.con ?? []).map(c => ({ label: `${c.ten} (${c.so_pdf} PDF)`, value: c.ten }))])
const chon = computed<ChonDoiTen | null>(() => {
  if (mayNay.value) {
    const dich = ttMay.value?.dich
    return dich && duongDan.value ? { may_tho: dich.id, goc: '', thu_muc: '', duong_dan: duongDan.value } : null
  }
  return noi.value === 'khai' && chonMay.value != null && chonGoc.value
    ? { may_tho: chonMay.value, goc: chonGoc.value, thu_muc: chonCon.value === CA_THU_MUC ? '' : chonCon.value } : null
})
const soPdf = computed(() => (chonCon.value === CA_THU_MUC ? gocHien.value?.so_pdf
  : gocHien.value?.con.find(c => c.ten === chonCon.value)?.so_pdf) ?? 0)
const tenThuMuc = computed(() => chon.value?.duong_dan || [chon.value?.goc, chon.value?.thu_muc].filter(Boolean).join('/'))
const tenMayTho = computed(() => (mayNay.value ? ttMay.value?.dich?.ten : mayHien.value?.ten) ?? '')

async function napMay() {
  dangTai.value = true
  try {
    may.value = await dsMayDoiTen()
    if (!may.value.some(m => m.id === chonMay.value)) chonMay.value = may.value[0]?.id ?? null
    loi.value = ''
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : chu('dtt.loi_ds_may')
  } finally {
    dangTai.value = false
  }
}
void napMay()
watch(mayHien, m => { if (!m?.thu_muc.some(t => t.goc === chonGoc.value)) chonGoc.value = m?.thu_muc[0]?.goc ?? '' })
watch(gocHien, () => { if (!gocHien.value?.con.some(c => c.ten === chonCon.value)) chonCon.value = CA_THU_MUC }, { immediate: true })

// ---------------------------------------------------------------- kế hoạch = việc gần nhất của thư mục có kế hoạch, máy chủ tính lại theo ô sửa
function boSua() { for (const k of Object.keys(sua)) delete sua[k] }
let lanKh = 0
async function napKeHoach() {
  const so = ++lanKh
  const v = viecKh.value
  if (!v) {
    kh.value = null
    loiKh.value = ''
    dangTinh.value = false
    return
  }
  dangTinh.value = true
  try {
    const d = await keHoachDoiTen(v.id, gcn.value, { ...sua })
    if (so !== lanKh) return                                    // lượt cũ về muộn (đã sửa ô khác / đổi thư mục)
    kh.value = d
    loiKh.value = ''
  } catch (e) {
    if (so !== lanKh) return
    kh.value = null
    loiKh.value = e instanceof LoiApi ? e.loi : chu('dtt.loi_ke_hoach')
  } finally {
    if (so === lanKh) dangTinh.value = false
  }
}
async function napViec() {
  const c = chon.value
  if (!c) {
    dsDoiTen.value = []
    viecKh.value = null
    await napKeHoach()
    return
  }
  const ds = await dsViec(props.diaBanId, ['doi_ten_doc', 'doi_ten_doi'])
  if (JSON.stringify(chon.value) !== JSON.stringify(c)) return
  dsDoiTen.value = ds
  const gon = viecCoKeHoach(ds, c)                              // danh sách gọn: chưa mang kế hoạch / nhật ký → đọc đủ việc đó
  const v = gon ? await viecDu(gon.id) : null
  if (JSON.stringify(chon.value) !== JSON.stringify(c)) return
  if (v?.id !== viecKh.value?.id) boSua()                       // kế hoạch nền đổi: bỏ các ô đã sửa của kế hoạch trước
  viecKh.value = v
  noiHien = noiNho(c)
  await napKeHoach()
  moLaiSua(c)
}
// ---- ô đã sửa nhớ theo thư mục + việc mang kế hoạch (18/11/2026 — nho-sua.ts): F5 rồi mở lại đúng thư mục, việc chưa đổi → về lại.
// noiHien: thư mục của kế hoạch đang hiện (đổi thư mục: các ô bị bỏ — boSua — ghi vào đúng thư mục cũ, không vào thư mục vừa chọn)
const noiNho = (c: ChonDoiTen) => `may_tho:${props.diaBanId}:${JSON.stringify(c)}`
let noiHien = ''
watch(() => JSON.stringify(sua), () => { if (viecKh.value) ghiNhoSua(noiHien, String(viecKh.value.id), sua) })
function moLaiSua(c: ChonDoiTen) {
  const v = viecKh.value, k = kh.value
  if (!v || !k || daSua(sua) || JSON.stringify(chon.value) !== JSON.stringify(c)) return
  const nho = docNhoSua(noiNho(c), String(v.id), k.bang.map(d => d.khoa))
  if (!nho) return
  Object.assign(sua, nho)
  void napKeHoach()
  thongBao(chu('dtt.mo_lai_sua', { n: daSua(sua) }), 'info')
}
// việc đã xong không đổi nữa: nhớ bản đủ theo id, khỏi đọc lại mỗi lần nạp
const daDoc = new Map<number, ViecTho>()
async function viecDu(id: number): Promise<ViecTho> {
  const co = daDoc.get(id)
  if (co) return co
  const v = await motViec(id)
  if (v.trang_thai === 'xong') daDoc.set(id, v)
  return v
}
watch(chon, () => { bao.value = []; boSua(); moGapTay.value = null; void napViec().catch(baoLoiChuaBat) }, { immediate: true })
// đổi kiểu tên: bỏ dấu tick vừa bấm (tính theo kiểu tên cũ), giữ mã đã gõ — như trang trên máy
watch(gcn, () => { chiGiuMa(sua); void napKeHoach() })

// số luồng đọc: theo gợi ý máy thợ báo ở lần đọc trước, tới khi người dùng kéo thanh
const soLuong = computed(() => soLuongDoc(dsDoiTen.value, mayDangChon.value))
const cauMay = computed(() => nhanCauMayDoiTen(cauMayDoc(dsDoiTen.value, mayDangChon.value)))
// việc đọc mã đang chờ / đang chạy của đúng thư mục đang chọn (bảng Việc phát danh sách mỗi lượt hỏi — @ds)
const viecDoc = computed(() => {
  const c = chon.value
  return c ? dsDoiTen.value.find(v => v.loai === 'doi_ten_doc' && dangMo(v) && v.tham_so.may_tho === c.may_tho && v.tham_so.goc === c.goc
    && (v.tham_so.thu_muc ?? '') === c.thu_muc && String(v.tham_so.duong_dan ?? '') === (c.duong_dan ?? '')) ?? null : null
})
watch(soLuong, s => { songSong.value = songSongTay.value ? Math.max(1, Math.min(songSong.value, s.toiDa)) : s.goiY }, { immediate: true })
watch(mayDangChon, () => { songSongTay.value = false })

let henKh: ReturnType<typeof setTimeout> | undefined
function suaDong(khoa: string, thay: SuaDong) {
  ganSua(sua, khoa, thay)
  dangTinh.value = true
  clearTimeout(henKh)
  henKh = setTimeout(() => { void napKeHoach() }, TRE_NAP_MS)
}
onBeforeUnmount(() => { lanKh++; clearTimeout(henKh) })
// thứ tự dòng: theo `thu_tu` máy thợ trả kèm kế hoạch (doi_ten_gcn.thu_tu_bang — dòng cần xem lên trên, theo kế hoạch NỀN nên không nhảy
// khi sửa); máy thợ bản cũ không trả thì giữ thứ tự tên file
const thuTu = computed(() => {
  const t = viecKh.value?.ket_qua?.thu_tu
  return Array.isArray(t) ? new Map(t.map((k, i) => [String(k), i])) : null
})
const bang = computed(() => {
  const b = kh.value?.bang ?? []
  const t = thuTu.value
  return t ? [...b].sort((x, y) => (t.get(x.khoa) ?? b.length) - (t.get(y.khoa) ?? b.length)) : b
})
// gập dòng "Đã đúng tên" chưa bị chạm dưới nút "N file đã đúng tên" (như trang trên máy); mặc định thu, mở sẵn khi kế hoạch NỀN toàn Đã
// đúng tên. Người dùng đã bấm nút thì theo họ tới khi đổi thư mục.
const dsGap = computed(() => new Set(dongGap(bang.value, sua)))
const moGap = computed(() => {
  const nen = (viecKh.value?.ket_qua?.ke_hoach as { tinh_trang?: string }[] | undefined) ?? []
  return moGapTay.value ?? (nen.length > 0 && nen.every(d => d.tinh_trang === 'da_dung'))
})
// chữ hiện tình trạng/ghi chú theo ngôn ngữ (#1046 đợt 76); bản gốc `bang` giữ nguyên để chọn/sửa/gửi máy chủ
const bangHien = computed(() => (moGap.value ? bang.value : bang.value.filter(d => !dsGap.value.has(d.khoa)))
  .map(d => ({ ...d, tinh_trang: nhanTinhTrangDoiTen(d.khoa_tt, d.tinh_trang), ghi_chu: nhanGhiChuDoiTen(d.ghi_chu) })))
const tomTatKh = computed(() => nhanTomTatKeHoachDoiTen(kh.value?.tom_tat ?? ''))
const chuThichHien = computed(() => (kh.value?.chu_thich ?? []).map(c => ({ ten: nhanTenDongDoiTen(c.ten), ghi_chu: nhanGhiChuDoiTen(c.ghi_chu) })))
const xemTruocHien = computed(() => (kh.value?.xem_truoc ?? []).map(x => ({ ...x, ten: nhanTenDongDoiTen(x.ten) })))
const maHien = (d: DongDoiTen) => sua[d.khoa]?.ma ?? d.ma_may
const tenDong = (d: DongDoiTen) => (d.tach ? `${d.ten} ${chu('dtt.trang', { n: d.trang })}` : d.ten)
const dongDoi = computed(() => bang.value.filter(d => d.doi).map(d => d.khoa))
function doiChon(moi: string[]) {
  const bat = new Set(moi)
  for (const d of bang.value) if (d.doi_duoc && d.doi !== bat.has(d.khoa)) suaDong(d.khoa, { doi: bat.has(d.khoa) })
}
const viecDoi = computed(() => nhanViecDoi(kh.value?.se_doi ?? 0, kh.value?.so_tach ?? 0))
const daChamDong = computed(() => daSua(sua))
// Ctrl / ⌘ + Enter: mở hộp xác nhận Đổi tên (như bấm nút — nút đang khóa thì thôi)
const coDoi = computed(() => !!viecKh.value && !!kh.value?.se_doi && !dangTinh.value && !viecDoc.value)
defineShortcuts({ [PHIM_DOI_TEN.doi.join('_')]: { usingInput: true, handler: () => { if (coDoi.value && !document.querySelector('[role="dialog"]')) moDoi.value = true } } })
usePhimTrang(() => [
  ...(coDoi.value ? [{ nhan: viecDoi.value, kbds: PHIM_DOI_TEN.doi, chay: () => { moDoi.value = true }, icon: bieuTuong('drive_file_rename_outline') }] : []),
  { nhan: chu('dtt.phim_ma_duoi'), kbds: PHIM_DOI_TEN_O_MA.xuong, nhom: chu('dtt.nhom_o_ma') },
  { nhan: chu('dtt.phim_ma_tren'), kbds: PHIM_DOI_TEN_O_MA.len, nhom: chu('dtt.nhom_o_ma') },
])

// ảnh cắt dòng mã: tải bằng fetch (cần header phiên) rồi dựng URL blob; bỏ khi đổi kế hoạch / rời trang
const anh = reactive<Record<string, string>>({})
function boAnh() {
  for (const k of Object.keys(anh)) {
    URL.revokeObjectURL(anh[k]!)
    delete anh[k]
  }
}
watch(viecKh, async (v, cu) => {
  if (v?.id === cu?.id) return
  boAnh()
  if (!v) return
  const can = [...new Set(((v.ket_qua?.ke_hoach as { anh?: string }[] | undefined) ?? []).map(d => d.anh ?? '').filter(Boolean))]
  const lam = async () => {
    for (let sha = can.shift(); sha; sha = can.shift()) {
      if (viecKh.value?.id !== v.id) return
      try {
        anh[sha] = URL.createObjectURL(await anhViec(v.id, sha))
      } catch { /* ảnh thiếu: ô trống */ }
    }
  }
  await Promise.all([lam(), lam(), lam(), lam()])
})
onBeforeUnmount(boAnh)
const anhPhong = ref('')

// ---------------------------------------------------------------- xếp việc
function daXep(r: { viec: ViecTho; daCo: boolean }) {
  thongBao(r.daCo ? chu('dtt.da_co_viec') : chu('dtt.da_xep', { viec: moTa(r.viec) }), r.daCo ? 'info' : 'success')
  lanNap.value++
}
const docMa = useHanhDong(async (docLai = false) => {
  moDocLai.value = false
  bao.value = []
  daXep(await xepDocMa(props.diaBanId, chon.value!, { llm: llm.value && llmHien.value, gcn: gcn.value, song_song: songSong.value,
    ...(docLai ? { doc_lai: true } : {}) }))
})
const moDocLai = ref(false)
// ⏹ Dừng = hủy việc đọc mã: máy thợ biết ở lần gia hạn kế (tối đa khoảng một phút) rồi dừng cả cây tiến trình; bộ nhớ đọc mã ghi sau
// từng file nên phần đã đọc được giữ, Đọc mã lần sau chỉ đọc phần còn lại (như ⏹ Dừng của trang trên máy)
const dungDoc = useHanhDong(async () => {
  const v = viecDoc.value
  if (!v) return
  await huyViec(v.id)
  thongBao(chu('dtt.da_dung'), 'info', 10)
  lanNap.value++
})
// Đổi tên file trên đĩa không có nút hoàn tác: bấm nút chỉ mở hộp, xếp việc khi bấm Xác nhận (như trang trên máy)
const moDoi = ref(false)
const doiTen = useHanhDong(async () => {
  moDoi.value = false
  bao.value = []
  daXep(await xepDoiTen(props.diaBanId, chon.value!, gcn.value, { ...sua }))
})
async function sauViec(gon: ViecTho) {
  let v = gon                                                   // bảng Việc phát bản gọn: việc đổi tên cần kết quả từng file → đọc đủ
  if (gon.loai === 'doi_ten_doi') v = await viecDu(gon.id).catch(() => gon)   // không đọc được bản đủ: báo theo bản gọn
  const k = v.ket_qua ?? {}
  if (v.loai === 'doi_ten_doi') {
    const kq = ((k.ket_qua as unknown[][] | undefined) ?? [])
    const cacLoi = Array.isArray(k.loi) ? k.loi.map(x => nhanLoiSauViecDoiTen(String(x))) : kq.filter(x => x[2]).map(x => chu('dtt.khong_doi_duoc', { ten: String(x[0]), ten_moi: String(x[1]), loi: nhanLoiDoiTen(String(x[2])) }))
    const xong = typeof k.thanh_cong === 'string' ? nhanThanhCongDoiTen(k.thanh_cong) : kq.some(x => !x[2]) ? chu('dtt.da_doi_ten', { n: kq.filter(x => !x[2]).length }) : ''
    bao.value = [...(xong ? [{ muc: 'success' as const, cau: xong }] : []),
      ...(k.canh_bao ? [{ muc: 'warning' as const, cau: `${nhanCanhBaoDoiTen(String(k.canh_bao))}.` }] : []), ...cacLoi.map(c => ({ muc: 'error' as const, cau: c })),
      // máy thợ bản cũ không trả kế hoạch sau khi đổi: bảng còn là lần đọc mã trước
      ...(Array.isArray(k.ke_hoach) ? [] : [{ muc: 'warning' as const, cau: chu('dtt.bang_chua_tinh') }])]
    boSua()                                                     // bảng mới: bỏ các ô đã sửa của lần trước
  } else {
    // canh_bao_doc: câu của lõi (doi_ten_gcn.canh_bao_doc — như trang trên máy); máy thợ bản cũ chỉ trả llm_hong
    const canhBao = Array.isArray(k.canh_bao_doc) ? k.canh_bao_doc.map(x => nhanCanhBaoDoiTen(String(x))) : Number(k.llm_hong)
      ? [chu('dtt.ocr_khong_tra_loi', { n: Number(k.llm_hong) })] : []
    bao.value = [...(k.nhat_ky ? [{ muc: 'success' as const, cau: chu('dtt.da_ghi_nhat_ky_doc') }] : []),
      ...canhBao.map(c => ({ muc: 'warning' as const, cau: c }))]
    moNhatKyDoc.value = true                                    // mở sẵn bảng kết quả đọc từng file một lần (như trang trên máy)
  }
  void napViec().catch(() => {})                                // nạp lại sau khi việc xong: lỗi thì giữ bảng cũ, chọn lại thư mục là nạp lại
}

// Rời trang / tải lại khi bảng còn dòng đã sửa chưa đổi tên: hỏi lại như trang trên máy (ô sửa không nhớ qua lần rời trang)
function canhBaoRoi(e: BeforeUnloadEvent) {
  if (daChamDong.value) e.preventDefault()
}
// đổi địa bàn ở ô Địa bàn làm việc: KhungDiaBanTt dựng lại trang này cho địa bàn mới — còn dòng đã sửa thì ô chọn địa bàn hỏi trước
useHoiRoiTrang(() => cauConSua(sua), { doiDiaBan: () => cauConSuaDoiDiaBan(sua) })
onMounted(() => window.addEventListener('beforeunload', canhBaoRoi))
onBeforeUnmount(() => window.removeEventListener('beforeunload', canhBaoRoi))

const GOI_Y_DOI = computed(() => chu('dtt.goi_y_doi'))
const COT = computed<Cot<DongDoiTen>[]>(() => [
  { khoa: 'ten', nhan: chu('dtt.cot_ten'), goiY: chu('dtt.goi_y_ten') },
  { khoa: 'anh', nhan: chu('dtt.cot_anh'), khongSap: true, goiY: chu('dtt.goi_y_anh') },
  { khoa: 'ma_may', nhan: chu('dtt.cot_ma'), goiY: chu('dtt.goi_y_ma') },
  { khoa: 'ten_moi', nhan: chu('dtt.cot_ten_moi') },
  { khoa: 'tinh_trang', nhan: chu('dtt.cot_tinh_trang'), loc: 'chon' },
  { khoa: 'ghi_chu', nhan: chu('dtt.cot_ghi_chu'), lop: 'whitespace-normal' },
])
const COT_XEM_TRUOC = computed<Cot[]>(() => [{ khoa: 'ten', nhan: chu('dtt.cot_ten') }, { khoa: 'ten_moi', nhan: chu('dtt.cot_ten_moi') }])
// hai nhật ký máy thợ trả kèm kế hoạch (dòng theo tên cột của file Excel nhật ký trong thư mục)
const COT_DOC = computed<Cot[]>(() => [{ khoa: 'Tên file', nhan: chu('dtt.cot_ten_file') }, { khoa: 'Mã máy đọc', nhan: chu('dtt.cot_ma_may_doc') }, { khoa: 'Kết quả', nhan: chu('dtt.cot_ket_qua') },
  { khoa: 'Phiếu', nhan: chu('dtt.cot_phieu'), so: true }, { khoa: 'Điểm', nhan: chu('dtt.cot_diem'), so: true }, { khoa: 'Trang', nhan: chu('dtt.cot_trang') },
  { khoa: 'Model OCR đọc', nhan: chu('dtt.cot_model_doc') }, { khoa: 'Giây', nhan: chu('dtt.cot_giay'), so: true }, { khoa: 'Đọc lúc', nhan: chu('dtt.cot_doc_luc') }])
const COT_NHAT_KY = computed<Cot[]>(() => [{ khoa: 'Thời điểm', nhan: chu('dtt.cot_thoi_diem') }, { khoa: 'Máy', nhan: chu('dtt.cot_may') }, { khoa: 'Tên cũ', nhan: chu('dtt.cot_ten_cu') },
  { khoa: 'Trang', nhan: chu('dtt.cot_trang') }, { khoa: 'Tên mới', nhan: chu('dtt.cot_ten_moi') }, { khoa: 'Mã GCN', nhan: chu('dtt.cot_ma') }, { khoa: 'Kết quả', nhan: chu('dtt.cot_ket_qua') },
  { khoa: 'File nhật ký', nhan: chu('dtt.cot_file_nhat_ky') }])
const nhatKyDoc = computed(() => ((viecKh.value?.ket_qua?.nhat_ky_doc as Record<string, unknown>[] | undefined) ?? [])
  .map(d => ({ ...d, 'Mã máy đọc': nhanODocDoiTen(d['Mã máy đọc']), 'Trang': nhanODocDoiTen(d['Trang']),
    'Kết quả': typeof d['Kết quả'] === 'string' ? nhanKetQuaDocDoiTen(d['Kết quả']) : d['Kết quả'] })))
const tomTatDoc = computed(() => nhanTomTatDocDoiTen(String(viecKh.value?.ket_qua?.tom_tat_doc ?? '')))   // doi_ten_gcn.tom_tat_nhat_ky_doc ở máy thợ
const moNhatKyDoc = ref(false)
const nhatKyDoi = computed(() => {
  const n = (viecKh.value?.ket_qua?.nhat_ky_doi_ten ?? {}) as { dong?: Record<string, unknown>[]; so_dong?: number; so_lan?: number }
  const dong = (n.dong ?? []).map(d => ({ ...d,
    'Kết quả': typeof d['Kết quả'] === 'string' ? nhanKetQuaDoiTen(d['Kết quả']) : d['Kết quả'],
    ...(typeof d['Nguồn mã'] === 'string' ? { 'Nguồn mã': nhanNguonMaDoiTen(d['Nguồn mã']) } : {}) }))
  return { dong, soDong: n.so_dong ?? n.dong?.length ?? 0, soLan: n.so_lan ?? 0 }
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('dtt.gioi_thieu_truoc') }}<b>{{ chu('dtt.ma_pdf') }}</b>{{ chu('dtt.gioi_thieu_sau') }}</p>

    <!-- thư mục — quản trị viên: Thư mục chứa PDF trên máy đang mở app (việc chạy ở máy thợ của họ trên máy này), như trang trên máy -->
    <template v-if="mayNay">
      <div class="flex items-end gap-2">
        <UFormField :label="chu('dtt.thu_muc_chua_pdf')" class="flex-1">
          <UInput v-model="oDuongDan" :placeholder="chu('dtt.placeholder_duong_dan')" class="w-full" :aria-label="chu('dtt.thu_muc_chua_pdf')"
                  @keydown.enter="apDuongDan" @blur="apDuongDan" />
        </UFormField>
        <!-- hộp chọn thư mục của app (lệnh chon_thu_muc); ngoài app / app chưa có lệnh thì chỉ ô gõ -->
        <UButton v-if="coHopChon" :label="chu('dtt.chon_thu_muc')" :icon="bieuTuong('folder_open')" :color="oDuongDan ? 'neutral' : 'primary'"
                 :variant="oDuongDan ? 'outline' : 'solid'" :loading="chonHop.dang.value" @click="chonHop.chay()" />
      </div>
      <div class="flex flex-wrap items-start justify-between gap-2">
        <MayThoDich :tt="ttMay" :ten-may="tenMay" />
        <UTooltip :text="chu('dtt.goi_y_khai')">
          <UButton :label="chu('dtt.thu_muc_khai')" :icon="bieuTuong('swap_horiz')" color="neutral" variant="link" size="xs" @click="doiNoi('khai')" />
        </UTooltip>
      </div>
    </template>
    <!-- thư mục máy thợ đã khai (người không phải quản trị viên: chỉ cách này) -->
    <template v-else-if="noi === 'khai'">
      <div class="flex flex-wrap items-end gap-2">
        <template v-if="!loi && may.length">
          <OTruong :nhan="chu('dtt.may_tho')" class="w-56"><USelect :model-value="chonMay ?? undefined" :items="luaChonMay" class="w-full" @update:model-value="(v: number) => { chonMay = v }" /></OTruong>
          <OTruong :nhan="chu('dtt.thu_muc')" class="w-80 max-w-full"><USelect v-model="chonGoc" :items="luaChonGoc" class="w-full" /></OTruong>
          <OTruong :nhan="chu('dtt.thu_muc_con')" class="w-72 max-w-full"><USelect v-model="chonCon" :items="luaChonCon" class="w-full" /></OTruong>
        </template>
        <UAlert v-if="loi" class="flex-1" color="error" variant="subtle" :description="loi" />
        <UAlert v-else-if="!dangTai && !may.length" class="flex-1" color="warning" variant="subtle"
                :description="chu('dtt.chua_may_tho')" />
        <UTooltip :text="chu('dtt.goi_y_doc_lai_ds')">
          <UButton :label="chu('dtt.doc_lai')" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" :loading="dangTai" @click="napMay()" />
        </UTooltip>
      </div>
      <div v-if="quanTri">
        <UTooltip :text="chu('dtt.goi_y_may_nay')">
          <UButton :label="chu('dtt.thu_muc_may_nay')" :icon="bieuTuong('swap_horiz')" color="neutral" variant="link" size="xs" @click="doiNoi('may_nay')" />
        </UTooltip>
      </div>
    </template>

    <HopThongBao v-for="(b, i) in bao" :key="i" :muc="b.muc" :cau="''">{{ b.cau }}</HopThongBao>
    <HopThongBao v-if="loiKh" muc="warning" :cau="''">{{ loiKh }}</HopThongBao>

    <template v-if="chon">
      <!-- 1. đọc mã -->
      <div class="flex flex-wrap items-center gap-4">
        <span class="flex-1"><template v-if="!mayNay"><strong>{{ soPdf }}</strong> {{ chu('dtt.file_pdf') }}</template></span>
        <UTooltip :text="chu('dtt.goi_y_gcn')">
          <USwitch v-model="gcn" :label="chu('dtt.noi_gcn')" />
        </UTooltip>
        <UTooltip v-if="llmHien" :text="chu('dtt.goi_y_llm')">
          <USwitch v-model="llm" :label="chu('dtt.doi_chieu_ocr')" />
        </UTooltip>
      </div>
      <!-- dòng cấu hình máy thợ (CPU / RAM / GPU, gợi ý số luồng, số đo tốc độ) máy thợ báo ở lần đọc mã gần nhất — doi_ten_gcn.cau_may -->
      <p v-if="cauMay" class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="cauMay" /></p>
      <UFormField v-if="soLuong.toiDa > 1" class="max-w-md" :ui="{ container: 'mt-2' }">
        <template #label>
          <UTooltip :text="chu('dtt.goi_y_luong')"><span>{{ chu('dtt.so_luong') }} <strong>{{ songSong }}</strong></span></UTooltip>
        </template>
        <USlider v-model="songSong" :min="1" :max="soLuong.toiDa" :step="1" :disabled="!!viecDoc" @update:model-value="songSongTay = true" />
      </UFormField>
      <!-- đang đọc mã thư mục này: khung tiến độ thay nút Đọc mã (như trang trên máy) -->
      <div v-if="viecDoc" class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-4">
        <div class="flex items-center gap-3">
          <span class="flex-1 text-sm">{{ cauTrangThai(viecDoc) }}</span>
          <UTooltip :text="chu('dtt.tt_dung')">
            <UButton :label="chu('dtt.dung')" color="neutral" variant="outline" size="sm" :loading="dungDoc.dang.value" :disabled="viecDoc.trang_thai !== 'dang_lam'"
                     @click="dungDoc.chay()" />
          </UTooltip>
        </div>
        <UProgress :model-value="viecDoc.tien_do" color="neutral" size="sm" />
      </div>
      <div v-else class="flex flex-wrap items-center gap-2">
        <UTooltip :text="chu('dtt.goi_y_doc_ma')">
          <UButton :label="chu('dtt.doc_ma')" color="primary" :loading="docMa.dang.value" @click="docMa.chay()" />
        </UTooltip>
        <UPopover v-if="viecKh" v-model:open="moDocLai">
          <UTooltip :text="chu('dtt.goi_y_doc_lai')">
            <UButton :label="chu('dtt.doc_lai_dau')" color="neutral" variant="outline" />
          </UTooltip>
          <template #content>
            <div class="flex max-w-sm flex-col gap-3 p-4">
              <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('dtt.doc_lai_cau', { n: soPdf || chu('dtt.cac') }) }}</p>
              <UButton :label="soPdf ? chu('dtt.xac_nhan_doc_lai', { n: soPdf }) : chu('dtt.xac_nhan_doc_lai_chung')" color="primary" :loading="docMa.dang.value" @click="docMa.chay(true)" />
            </div>
          </template>
        </UPopover>
      </div>

      <template v-if="viecKh && kh">
        <!-- 2. bảng (máy chủ tính lại theo ô sửa) -->
        <div class="flex flex-col gap-2">
          <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu(viecKh.loai === 'doi_ten_doi' ? 'dtt.bang_lap_sau' : 'dtt.bang_lap_doc', { n: bang.length }) }}</p>
          <div v-if="dsGap.size">
            <UTooltip :text="chu(moGap ? 'dtt.thu_gon' : 'dtt.mo_ds')">
              <UButton :label="`${dsGap.size} ${chu('dtt.nhan_gap')}`" color="neutral" variant="ghost" size="sm" :aria-expanded="moGap"
                       :trailing-icon="bieuTuong(moGap ? 'keyboard_arrow_up' : 'keyboard_arrow_down')" @click="moGapTay = !moGap" />
            </UTooltip>
          </div>
          <BangDuLieu :cot="COT" :dong="bangHien" khoa-dong="khoa" :chon="dongDoi" :chon-duoc="d => d.doi_duoc" :cao="CAO_BANG_DOI_TEN" :nhan-dong="tenDong"
                      :nhan-chon="chu('dtt.nhan_doi')" :goi-y-chon="GOI_Y_DOI" :trong="chu('dtt.trong_bang')"
                      @update:chon="doiChon">
            <template #o-ten="{ dong }">{{ dong.ten }}<span v-if="dong.tach" class="text-[var(--gtdd-chu-phu)]"> · {{ chu('dtt.trang', { n: dong.trang }) }}</span></template>
            <template #o-anh="{ dong }">
              <UButton v-if="dong.anh && anh[dong.anh]" color="neutral" variant="ghost" size="xs" class="p-0" :aria-label="chu('dtt.aria_phong_anh', { ten: tenDong(dong) })"
                       @click="anhPhong = anh[dong.anh]!">
                <img :src="anh[dong.anh]" :alt="chu('dtt.alt_anh_ma')" class="h-8 max-w-48 object-contain">
              </UButton>
            </template>
            <template #o-ma_may="{ dong }">
              <UInput :model-value="maHien(dong)" size="sm" class="dt-o-ma w-36" :aria-label="chu('dtt.aria_ma', { ten: tenDong(dong) })" :disabled="dong.khoa_tt === 'da_tach'"
                      @update:model-value="(v: string) => suaDong(dong.khoa, { ma: String(v ?? '') })" @keydown="phimOMa" />
            </template>
          </BangDuLieu>
        </div>

        <!-- 3. đổi tên: tóm tắt + chú thích dòng không đổi được (trùng tên mới, mã gõ sai dạng) do máy chủ tính theo lõi -->
        <div v-if="bang.length" class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] bg-[var(--gtdd-thanh-ben)] p-4">
          <p><MarkdownNhe :cau="tomTatKh" /></p>
          <p v-for="c in chuThichHien" :key="c.ten" class="text-sm text-[var(--gtdd-chu-phu)]">{{ c.ten }}: {{ c.ghi_chu }}</p>
          <UCollapsible v-if="kh.se_doi">
            <UButton :label="chu('dtt.xem_truoc', { n: kh.se_doi })" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
            <template #content><BangChiDoc :cot="COT_XEM_TRUOC" :dong="xemTruocHien" :cao="CAO_BANG_360" /></template>
          </UCollapsible>
          <div class="flex items-center gap-3">
            <UTooltip :text="viecDoi" :kbds="PHIM_DOI_TEN.doi">
              <UButton :label="viecDoi" color="primary" :disabled="!kh.se_doi || dangTinh || !!viecDoc" :loading="doiTen.dang.value" @click="moDoi = true" />
            </UTooltip>
            <span v-if="daChamDong" class="text-xs text-[var(--gtdd-chu-phu)]">{{ chu('dtt.dong_da_sua', { n: daChamDong }) }}</span>
          </div>
        </div>

        <!-- 4. nhật ký đọc mã -->
        <p v-if="tomTatDoc"><MarkdownNhe :cau="tomTatDoc" /></p>
        <UCollapsible v-if="nhatKyDoc.length" v-model:open="moNhatKyDoc">
          <UButton :label="chu('dtt.ket_qua_doc', { n: nhatKyDoc.length })" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
          <template #content><BangChiDoc :cot="COT_DOC" :dong="nhatKyDoc" :cao="CAO_BANG_400" ten-csv="nhat_ky_doc_ma" /></template>
        </UCollapsible>
        <!-- 5. nhật ký đổi tên -->
        <UCollapsible v-if="nhatKyDoi.dong.length">
          <UButton :label="chu('dtt.nhat_ky_doi', { so_dong: nhatKyDoi.soDong, so_lan: nhatKyDoi.soLan })"
                   color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
          <template #content>
            <BangChiDoc :cot="COT_NHAT_KY" :dong="nhatKyDoi.dong" :cao="CAO_BANG_400" ten-csv="nhat_ky_doi_ten" />
            <p class="text-xs text-[var(--gtdd-chu-phu)]"><template v-if="nhatKyDoi.soDong > nhatKyDoi.dong.length">{{ chu('dtt.hien_moi_nhat', { n: nhatKyDoi.dong.length }) }}</template>{{ chu('dtt.cau_nhat_ky_file') }}</p>
          </template>
        </UCollapsible>
      </template>

      <!-- việc đọc mã / đổi tên đã xếp cho máy thợ (trang trên máy không có — việc chạy ngay ở máy đó) -->
      <ViecMayTho :dia-ban-id="diaBanId" :loai="['doi_ten_doc', 'doi_ten_doi']" :lan-nap="lanNap" @xong="sauViec"
                  @ds="(d: ViecTho[]) => { dsDoiTen = d }" />
    </template>

    <UModal v-model:open="moDoi" :title="viecDoi" :description="chu('dtt.hop_mo_ta', { thu_muc: tenThuMuc, may_tho: tenMayTho })" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p class="text-sm">{{ cauXacNhanDoi(viecDoi, kh?.so_tach ?? 0) }}</p>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="chu('dtt.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="moDoi = false" />
          <UButton :label="chu('dtt.xac_nhan_viec', { viec: viecDoi })" color="primary" class="flex-1 justify-center" :loading="doiTen.dang.value" @click="doiTen.chay()" />
        </div>
      </template>
    </UModal>
    <UModal :open="!!anhPhong" :title="chu('dtt.anh_ma')" @update:open="(v: boolean) => { if (!v) anhPhong = '' }">
      <template #body><img v-if="anhPhong" :src="anhPhong" :alt="chu('dtt.alt_phong')" class="mx-auto max-h-[var(--gtdd-anh-phong-cao-toi-da)]"></template>
    </UModal>
  </div>
</template>
