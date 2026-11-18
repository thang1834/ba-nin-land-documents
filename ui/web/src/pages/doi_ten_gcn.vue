<script setup lang="ts">
// Trang Đổi tên theo mã GCN (thí điểm) — máy chủ: ui/api/routers/doi_ten_gcn.py. Đọc mã là việc nền ở máy chủ (có ⏹ Dừng, giữ phần đã
// đọc — Q7); trang hỏi tiến độ mỗi giây khi đang đọc. Bảng: thứ tự theo kế hoạch nền (không nhảy khi sửa); `sua` chỉ gồm dòng người dùng
// đã chạm và bị bỏ mỗi khi nền đổi (đọc xong, đọc lại, đổi tên, đổi thư mục — DT-03; đổi Nối -GCN chỉ bỏ dấu tick, giữ mã đã gõ). Tên
// file / thư mục là dữ liệu: {{ }}. Nút Đổi tên qua hộp Xác nhận; rời trang khi còn dòng đã sửa thì hỏi lại (12/11/2026). Dòng "Đã đúng
// tên" chưa bị chạm gập dưới hàng "N file đã đúng tên" (bấm để mở / thu; mở sẵn khi cả thư mục đã đúng tên — 12/11/2026).
// 13/11/2026: máy quét mọi trang; file có từ hai GCN thì mỗi GCN một dòng (`tach`, `trang`), `sua` theo khóa dòng `khoa` (file thường:
// khóa = tên file) — bấm nút là cắt riêng các trang GCN ra <Mã>.pdf, file gốc tách đủ thì vào _goc.
// 16/11/2026: Nơi làm = Máy chủ trung tâm → thư mục ở máy thợ (components/may_tho/DoiTenTrungTam.vue).
// 18/11/2026 (nhập nhanh — components/doi_ten/nho-sua.ts): ô Mã GCN Enter / ↓ sang ô mã dòng dưới, Shift + Enter / ↑ dòng trên; Ctrl / ⌘ +
// Enter mở hộp xác nhận Đổi tên; ô đã sửa nhớ trong sessionStorage theo thư mục + kế hoạch nền — F5 rồi mở lại thư mục thì về lại.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { defineShortcuts } from '@nuxt/ui/composables'
import { useHoiRoiTrang } from '../components/chung/hoi-roi-trang'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { usePhimTrang } from '../api/phim-trang'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import BangChiDoc from '../components/chung/BangChiDoc.vue'
import BangDuLieu from '../components/chung/bang/BangDuLieu.vue'
import type { Cot } from '../components/chung/bang'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import { cauConSua, cauXacNhanDoi, chiGiuMa, daSua, dongGap, ganSua, NHAN_GAP, nhanViecDoi, TT_MO_GAP, TT_THU_GAP, type SuaDong } from '../components/doi_ten/sua'
import { docNhoSua, ghiNhoSua, phimOMa } from '../components/doi_ten/nho-sua'
import DoiTenTrungTam from '../components/may_tho/DoiTenTrungTam.vue'
import KhungNoiLam from '../components/may_tho/KhungNoiLam.vue'

interface DongBang { ten: string; khoa: string; tach: boolean; trang: string; ma_may: string; anh: string; doi: boolean; ma: string
  tinh_trang: string; khoa_tt: string; ghi_chu: string; doi_duoc: boolean }
interface Viec { id: number; trang_thai: string; dang_chay: boolean; tien_do: { i: number; n: number; cau: string }; loi: string
  ket_qua: { vua_xong?: Record<string, unknown>[]; canh_bao?: string[]; loi_doc?: string; nhat_ky?: string } }
interface KeHoach {
  thu_muc: string; so_pdf: number; trong?: string; viec: Viec | null; an_cot: boolean; canh_bao_thu_muc: string; da_doc: number; co_llm: boolean; ly_do_llm: string
  co_rapidocr: boolean; cau_may: string; goi_y: number; toi_da: number; can_doc: number; chua_hoi: number; nut_doc: string; bang: DongBang[]
  file_gop: { ten: string; cau: string }[]
  dem: Record<string, number>; tom_tat: string; chu_thich: { ten: string; ghi_chu: string }[]; se_doi: number; so_tach: number
  xem_truoc: { ten: string; ten_moi: string; nguon: string }[]
  nhat_ky_doc: { tom_tat: string; dong: Record<string, unknown>[] }
  nhat_ky_doi_ten: { dong: Record<string, unknown>[]; so_lan: number; loi: string; tien_to: string; tien_to_doc: string }
}

const cong = ref<LoiApi | null>(null)
const o = ref('')
const tm = ref('')
const loiTm = ref('')
const kh = ref<KeHoach | null>(null)
const gcn = ref(false)
const llm = ref(false)
const songSong = ref(1)
const songSongTay = ref(false)                                  // người dùng đã kéo thanh số luồng (chưa kéo → theo gợi ý của máy)
const sua = reactive<Record<string, SuaDong>>({})
const bao = ref<{ muc: 'success' | 'warning' | 'error'; cau: string }[]>([])
const moNhatKyDoc = ref(false)
const anhPhong = ref('')
const viec = ref<Viec | null>(null)

function boSua() { for (const k of Object.keys(sua)) delete sua[k] }

let lanKh = 0
async function napKeHoach() {
  const so = ++lanKh
  if (!tm.value) { kh.value = null; return }
  try {
    const d = await api.post<KeHoach>('/api/doi-ten/ke-hoach', { thu_muc: tm.value, gcn: gcn.value, llm: llm.value, sua })
    if (so !== lanKh) return                                    // lượt cũ về muộn (đã sửa ô khác / đổi thư mục)
    kh.value = d
    loiTm.value = ''
    cong.value = null
    songSong.value = songSongTay.value ? Math.max(1, Math.min(songSong.value, d.toi_da)) : Math.max(1, Math.min(d.goi_y, d.toi_da))
    viec.value = d.viec
    if (d.viec?.dang_chay) theoDoi()
  } catch (e) {
    if (so !== lanKh) return
    if (laCong(e)) cong.value = e
    else if (e instanceof LoiApi) { kh.value = null; loiTm.value = e.loi }
  }
}

async function moThuMuc(p: string) {
  boSua()
  moGapTay.value = null
  songSongTay.value = false
  bao.value = []
  try {
    tm.value = (await api.post<{ thu_muc: string }>('/api/doi-ten/mo', { thu_muc: p })).thu_muc
    o.value = tm.value
    await napKeHoach()
    moLaiSua()
  } catch (e) {
    tm.value = ''
    kh.value = null
    if (laCong(e)) cong.value = e
    else if (e instanceof LoiApi) loiTm.value = e.loi
  }
}

watch(() => trangThai.lanDoiNguCanh, async () => {
  try {
    const g = (await api.get<{ thu_muc: string }>('/api/doi-ten/gan-nhat')).thu_muc
    if (!o.value && g) { o.value = g; await moThuMuc(g) }
    cong.value = null
  } catch (e) { if (laCong(e)) cong.value = e }
}, { immediate: true })

function goXong() {
  const p = o.value.trim().replace(/^"+|"+$/g, '').trim()
  if (!p) { tm.value = ''; kh.value = null; loiTm.value = ''; return }
  if (p !== tm.value) void moThuMuc(p)
}
const chonThuMuc = useHanhDong(async () => {
  const d = await api.post<{ thu_muc: string; khong_mo: boolean }>('/api/doi-ten/chon-thu-muc', { hien: o.value })
  if (d.khong_mo) bao.value = [{ muc: 'warning', cau: 'Không mở được hộp chọn thư mục — dán đường dẫn vào ô Thư mục chứa PDF.' }]
  else if (d.thu_muc) { o.value = d.thu_muc; await moThuMuc(d.thu_muc) }
})
const moExplorer = useHanhDong(() => api.post('/api/doi-ten/mo-thu-muc', { thu_muc: tm.value }))
// đổi kiểu tên: dấu tick vừa bấm bị bỏ (dòng vừa thành Cần kiểm không mang tick cũ — DT-03, DT-41), mã đã gõ thì giữ: mã không phụ
// thuộc kiểu tên (12/11/2026 — trước đó gạt công tắc là mất mọi mã vừa gõ)
watch(gcn, () => { chiGiuMa(sua); void napKeHoach() })
watch(llm, () => { void napKeHoach() })

// ------------------------------------------------------------------ đọc mã (việc nền ở máy chủ)
let hen: ReturnType<typeof setTimeout> | undefined
let daRoi = false                                                // rời trang giữa lúc một lời gọi đang bay: không hẹn tiếp, không ghi ref (11/11/2026)
function theoDoi() {
  clearTimeout(hen)
  if (daRoi) return
  hen = setTimeout(async () => {
    try {
      const v = (await api.post<{ viec: Viec | null }>('/api/doi-ten/viec', { thu_muc: tm.value })).viec
      if (daRoi) return
      viec.value = v
      if (v?.dang_chay) { theoDoi(); return }
      if (v) xongDoc(v)
    } catch { theoDoi() }
  }, 1000)
}
onBeforeUnmount(() => { daRoi = true; clearTimeout(hen) })
function xongDoc(v: Viec) {
  bao.value = [...(v.ket_qua.nhat_ky ? [{ muc: 'success' as const, cau: 'Đã ghi nhật ký lượt đọc vào thư mục.' }] : []),
    ...(v.ket_qua.canh_bao ?? []).map(c => ({ muc: 'warning' as const, cau: c })),
    ...(v.trang_thai === 'loi' ? [{ muc: 'error' as const, cau: v.ket_qua.loi_doc || v.loi }] : [])]
  moNhatKyDoc.value = v.trang_thai !== 'loi'                       // mở sẵn bảng kết quả đọc từng file một lần
  boSua()
  void napKeHoach()
}
const docMa = useHanhDong(async () => {
  bao.value = []
  viec.value = await api.post<Viec>('/api/doi-ten/doc', { thu_muc: tm.value, llm: llm.value, song_song: songSong.value })
  theoDoi()
})
const dungDoc = useHanhDong(() => api.post('/api/doi-ten/dung', { thu_muc: tm.value }))
const docLai = useHanhDong(async () => {
  await api.post('/api/doi-ten/doc-lai', { thu_muc: tm.value })
  boSua()
  await napKeHoach()
})
const dangDoc = computed(() => !!viec.value?.dang_chay)

// ------------------------------------------------------------------ bảng + đổi tên
let henKh: ReturnType<typeof setTimeout> | undefined
function suaDong(ten: string, thay: SuaDong) {
  ganSua(sua, ten, thay)
  clearTimeout(henKh)
  henKh = setTimeout(() => { void napKeHoach() }, 250)
}
function maHien(r: DongBang) { return sua[r.khoa]?.ma ?? r.ma_may }
function tenDong(r: DongBang) { return r.tach ? `${r.ten} trang ${r.trang}` : r.ten }
// nhãn nút / hộp xác nhận: đổi tên file, tách GCN ra file riêng, hoặc cả hai
const viecDoi = computed(() => nhanViecDoi(kh.value?.se_doi ?? 0, kh.value?.so_tach ?? 0))
// 12/11/2026: gập các dòng "Đã đúng tên" (không còn gì phải làm — thư mục lớn có hàng trăm dòng như vậy); từ 13/11/2026 (bảng dùng
// chung) nút "N file đã đúng tên" đứng trên bảng, thu thì các dòng đó không vào bảng. Mặc định thu; mở sẵn khi kế hoạch NỀN (kh.dem — không tính ô đang sửa, nên không tự thu / mở giữa lúc gõ) toàn Đã đúng tên.
// Người dùng đã bấm hàng tóm tắt thì theo họ tới khi đổi thư mục.
const dsGap = computed(() => new Set(dongGap(kh.value?.bang ?? [], sua)))
const moGapTay = ref<boolean | null>(null)
const moGap = computed(() => moGapTay.value ?? (!!kh.value && kh.value.dem.da_dung === kh.value.bang.length))
// bảng dùng chung (13/11/2026): cột chọn dòng thay ô tick Đổi; ẩn các dòng gập khi chưa mở
const GOI_Y_DOI = 'Tick dòng sẽ đổi tên; dòng Cần kiểm: so ảnh với mã trước'
const COT_BANG: Cot[] = [
  { khoa: 'ten', nhan: 'Tên hiện tại', goiY: 'File có từ hai GCN: mỗi GCN một dòng' },
  { khoa: 'anh', nhan: 'Ảnh mã', khongSap: true, goiY: 'Bấm để phóng to' },
  { khoa: 'ma_may', nhan: 'Mã GCN', goiY: 'Gõ mã đúng để sửa; sửa là đồng ý đổi tên' },
  { khoa: 'tinh_trang', nhan: 'Tình trạng', loc: 'chon' },
  { khoa: 'ghi_chu', nhan: 'Ghi chú' },
]
const dongBang = computed(() => ((moGap.value ? kh.value?.bang : kh.value?.bang.filter(r => !dsGap.value.has(r.khoa))) ?? []) as unknown as Record<string, unknown>[])
const dongDoi = computed(() => (kh.value?.bang ?? []).filter(r => r.doi).map(r => r.khoa))
function doiChon(moi: string[]) {
  const bat = new Set(moi)
  for (const r of kh.value?.bang ?? []) if (r.doi_duoc && r.doi !== bat.has(r.khoa)) suaDong(r.khoa, { doi: bat.has(r.khoa) })
}
const moDoi = ref(false)
const doiTen = useHanhDong(async () => {
  moDoi.value = false
  const d = await api.post<{ thanh_cong: string; canh_bao: string; loi: string[] }>('/api/doi-ten/doi',
    { thu_muc: tm.value, gcn: gcn.value, sua })
  bao.value = [...(d.thanh_cong ? [{ muc: 'success' as const, cau: d.thanh_cong }] : []),
    ...(d.canh_bao ? [{ muc: 'warning' as const, cau: d.canh_bao }] : []), ...d.loi.map(c => ({ muc: 'error' as const, cau: c }))]
  boSua()                                                       // bảng mới: bỏ các ô đã sửa của lần trước
  await napKeHoach()
})

const COT_TRUC_TIEP: Cot[] = [
  { khoa: 'ten', nhan: 'Tên file' }, { khoa: 'ma', nhan: 'Mã máy đọc' }, { khoa: 'ket_qua', nhan: 'Kết quả' }, { khoa: 'phieu', nhan: 'Phiếu', so: true },
  { khoa: 'diem', nhan: 'Điểm', so: true }, { khoa: 'trang', nhan: 'Trang' }, { khoa: 'llm', nhan: 'Model OCR đọc' }, { khoa: 'giay', nhan: 'Giây', so: true },
]
const COT_DOC: Cot[] = [...COT_TRUC_TIEP, { khoa: 'luc', nhan: 'Đọc lúc' }]
const cotXemTruoc = computed<Cot[]>(() => [{ khoa: 'ten', nhan: 'Tên hiện tại' }, { khoa: 'ten_moi', nhan: 'Tên mới' },
  ...(kh.value?.an_cot ? [] : [{ khoa: 'nguon', nhan: 'Nguồn mã' }])])
const cotNhatKy = computed<Cot[]>(() => [{ khoa: 'thoi_diem', nhan: 'Thời điểm' }, { khoa: 'may', nhan: 'Máy' }, { khoa: 'ten_cu', nhan: 'Tên cũ' },
  { khoa: 'trang', nhan: 'Trang' }, { khoa: 'ten_moi', nhan: 'Tên mới' }, { khoa: 'ma', nhan: 'Mã GCN' },
  ...(kh.value?.an_cot ? [] : [{ khoa: 'nguon', nhan: 'Nguồn mã' }, { khoa: 'may_doc', nhan: 'Máy đọc' }]),
  { khoa: 'ket_qua', nhan: 'Kết quả' }, { khoa: 'file', nhan: 'File nhật ký' }])
const daChamDong = computed(() => daSua(sua))
// ---- nhập nhanh (18/11/2026). Kế hoạch nền: số file, số file đã đọc, số lần đổi tên — đổi là các ô đã nhớ không còn đúng (DT-03)
const nenKh = (k: KeHoach) => `${k.so_pdf}|${k.da_doc}|${k.nhat_ky_doi_ten.so_lan}`
watch(() => JSON.stringify(sua), () => { if (kh.value) ghiNhoSua(tm.value, nenKh(kh.value), sua) })
/** Mở thư mục xong: còn ô đã sửa nhớ từ lần trước (F5 / đóng nhầm trang) cho đúng thư mục + kế hoạch nền → đưa lại vào bảng. */
function moLaiSua() {
  const k = kh.value
  if (!k || daSua(sua)) return
  const nho = docNhoSua(tm.value, nenKh(k), k.bang.map(r => r.khoa))
  if (!nho) return
  Object.assign(sua, nho)
  void napKeHoach()
  thongBao(`Đã mở lại ${daSua(sua)} dòng đã sửa chưa đổi tên của thư mục này.`, 'info')
}
const coDoi = computed(() => !!kh.value?.se_doi && !dangDoc.value)
defineShortcuts({ meta_enter: { usingInput: true, handler: () => { if (coDoi.value && !document.querySelector('[role="dialog"]')) moDoi.value = true } } })
usePhimTrang(() => [
  ...(coDoi.value ? [{ nhan: viecDoi.value, kbds: ['meta', 'enter'], chay: () => { moDoi.value = true }, icon: bieuTuong('drive_file_rename_outline') }] : []),
  { nhan: 'Ô mã dòng dưới (hoặc ↓)', kbds: ['enter'], nhom: 'Ô Mã GCN' },
  { nhan: 'Ô mã dòng trên (hoặc ↑)', kbds: ['shift', 'enter'], nhom: 'Ô Mã GCN' },
])
// Rời trang / tải lại khi bảng còn dòng đã sửa chưa đổi tên: hỏi lại như Rà soát OCR, Sổ theo dõi (12/11/2026 — ô sửa không nhớ qua lần rời trang)
function canhBaoRoi(e: BeforeUnloadEvent) {
  if (daChamDong.value) e.preventDefault()
}
useHoiRoiTrang(() => cauConSua(sua))
onMounted(() => window.addEventListener('beforeunload', canhBaoRoi))
onBeforeUnmount(() => window.removeEventListener('beforeunload', canhBaoRoi))
</script>

<template>
  <KhungNoiLam chi-ocr>
  <div class="flex flex-col gap-4">
    <p class="text-sm text-[var(--gtdd-chu-phu)]">Thí điểm. Đọc số phát hành trên bìa GCN của từng PDF rồi đổi tên file thành <b>&lt;Mã&gt;.pdf</b>; file có từ hai GCN thì tách mỗi GCN ra file riêng.</p>
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <template v-else>
      <div class="flex items-end gap-2">
        <label class="flex flex-1 flex-col gap-1 text-sm">Thư mục chứa PDF
          <UInput v-model="o" placeholder="Dán đường dẫn thư mục" class="w-full" @change="goXong" @keydown.enter="goXong" />
        </label>
        <UTooltip text="Không thấy hộp chọn thì xem thanh tác vụ">
          <UButton label="Chọn thư mục" :icon="bieuTuong('folder_open')" :color="o ? 'neutral' : 'primary'" :variant="o ? 'outline' : 'solid'"
                   :loading="chonThuMuc.dang.value" @click="chonThuMuc.chay()" />
        </UTooltip>
      </div>
      <HopThongBao v-for="(b, i) in bao" :key="i" :muc="b.muc" :cau="''">{{ b.cau }}</HopThongBao>
      <HopThongBao v-if="loiTm" muc="warning" :cau="''">{{ loiTm }}</HopThongBao>
      <HopThongBao v-if="kh?.canh_bao_thu_muc" muc="warning" :cau="kh.canh_bao_thu_muc" />
      <HopThongBao v-if="kh?.trong" muc="info" :cau="kh.trong" />

      <template v-if="kh && !kh.trong">
        <!-- 1. đọc mã -->
        <div class="flex flex-wrap items-center gap-4">
          <span class="flex-1"><strong>{{ kh.so_pdf }}</strong> file PDF · đã đọc <strong>{{ kh.da_doc }}</strong></span>
          <UTooltip text="Thêm đuôi -GCN, ví dụ CI540241-GCN.pdf">
            <USwitch v-model="gcn" label="Nối -GCN vào tên" />
          </UTooltip>
          <UTooltip :text="kh.co_llm ? 'Gửi riêng ảnh dòng mã (không có tên, CCCD) cho model OCR đọc lại để so' : `Chưa gọi được model OCR (${kh.ly_do_llm})`">
            <USwitch v-model="llm" label="Đối chiếu bằng model OCR" :disabled="!kh.co_llm" />
          </UTooltip>
          <UButton label="Mở thư mục" color="neutral" variant="outline" :loading="moExplorer.dang.value" @click="moExplorer.chay()" />
        </div>
        <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="kh.cau_may" /></p>
        <label v-if="kh.toi_da > 1" class="flex max-w-md flex-col gap-2 text-sm"
               title="Số file đọc cùng lúc">
          <span>Số luồng đọc song song: <strong>{{ songSong }}</strong></span>
          <USlider v-model="songSong" :min="1" :max="kh.toi_da" :step="1" :disabled="dangDoc" @update:model-value="songSongTay = true" />
        </label>

        <div v-if="dangDoc && viec" class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] p-4">
          <div class="flex items-center gap-3">
            <span class="flex-1 text-sm">{{ viec.tien_do.cau }}</span>
            <UButton label="⏹ Dừng" color="neutral" variant="outline" size="sm" :loading="dungDoc.dang.value" :disabled="viec.trang_thai !== 'dang_chay'"
                     title="Dừng đọc, giữ phần đã đọc" @click="dungDoc.chay()" />
          </div>
          <UProgress :model-value="viec.tien_do.n ? Math.round(1000 * viec.tien_do.i / viec.tien_do.n) / 10 : 0" color="neutral" size="sm" />
          <BangChiDoc v-if="viec.ket_qua.vua_xong?.length" :cot="COT_TRUC_TIEP" :dong="viec.ket_qua.vua_xong" />
        </div>
        <HopThongBao v-else-if="kh.can_doc && !kh.co_rapidocr && kh.dem.chua_doc" muc="error"
                     cau="Máy này chưa cài bộ đọc chữ — báo quản trị viên cài rồi mở lại trang." />
        <div v-else-if="!kh.can_doc">
          <UPopover>
            <UTooltip text="Đọc lại cả thư mục">
              <UButton label="Đọc lại từ đầu" color="neutral" variant="outline" />
            </UTooltip>
            <template #content>
              <div class="flex max-w-sm flex-col gap-3 p-4">
                <p class="text-sm text-[var(--gtdd-chu-phu)]">Bỏ kết quả đã đọc của {{ kh.so_pdf }} file rồi đọc lại; không đổi tên file nào.</p>
                <UButton :label="`Xác nhận đọc lại ${kh.so_pdf} file`" color="primary" :loading="docLai.dang.value" @click="docLai.chay()" />
              </div>
            </template>
          </UPopover>
        </div>
        <div v-else>
          <UTooltip text="Dừng giữa chừng thì lần sau đọc tiếp phần còn lại">
            <UButton :label="kh.nut_doc" color="primary" :loading="docMa.dang.value" @click="docMa.chay()" />
          </UTooltip>
        </div>

        <!-- 2. bảng -->
        <p v-for="g in kh.file_gop" :key="g.ten" class="text-sm">File gộp {{ g.ten }}: <MarkdownNhe :cau="g.cau" /></p>
        <!-- 13/11/2026: bảng dùng chung (STT, sắp xếp, tìm, lọc Tình trạng, phân trang); cột chọn dòng = ô tick Đổi cũ, ô ở tiêu đề tick /
             bỏ mọi dòng đổi được đang hiện. Các dòng "đã đúng tên" ẩn sau nút trên bảng (thay hàng gập giữa bảng cũ) -->
        <div v-if="kh.bang.length" class="flex flex-col gap-2">
          <div v-if="dsGap.size"><UButton :label="`${dsGap.size} ${NHAN_GAP}`" color="neutral" variant="ghost" size="sm" :aria-expanded="moGap"
                                          :trailing-icon="bieuTuong(moGap ? 'keyboard_arrow_up' : 'keyboard_arrow_down')" :title="moGap ? TT_THU_GAP : TT_MO_GAP"
                                          @click="moGapTay = !moGap" /></div>
          <BangDuLieu :cot="COT_BANG" :dong="dongBang" khoa-dong="khoa" :chon="dongDoi" :chon-duoc="(d) => !!d.doi_duoc" :cao="620"
                      :nhan-dong="(d) => tenDong(d as unknown as DongBang)" :goi-y-chon="GOI_Y_DOI" nhan-chon="Đổi" @update:chon="doiChon">
            <template #o-ten="{ dong }">{{ dong.ten }}<span v-if="dong.tach" class="text-[var(--gtdd-chu-phu)]"> · trang {{ dong.trang }}</span></template>
            <template #o-anh="{ dong }"><button v-if="dong.anh" type="button" class="dt-anh" @click="anhPhong = String(dong.anh)"><img :src="`/api/doi-ten/anh/${dong.anh}`" alt="Ảnh mã" loading="lazy"></button></template>
            <template #o-ma_may="{ dong }"><UInput :model-value="maHien(dong as unknown as DongBang)" size="sm" class="dt-o-ma" :aria-label="`Mã GCN ${tenDong(dong as unknown as DongBang)}`"
                                                  :disabled="dong.khoa_tt === 'da_tach'" @update:model-value="(v: string) => suaDong(String(dong.khoa), { ma: String(v ?? '') })"
                                                  @keydown="phimOMa" /></template>
            <template #o-ghi_chu="{ dong }"><span class="dt-ghi">{{ dong.ghi_chu }}</span></template>
          </BangDuLieu>
        </div>
        <UModal :open="!!anhPhong" title="Ảnh mã" @update:open="(v: boolean) => { if (!v) anhPhong = '' }">
          <template #body><img v-if="anhPhong" :src="`/api/doi-ten/anh/${anhPhong}`" alt="Ảnh mã phóng to" class="mx-auto max-h-[70vh]"></template>
        </UModal>

        <!-- 3. đổi tên -->
        <div v-if="kh.bang.length" class="flex flex-col gap-2 rounded-xl border border-[var(--gtdd-vien)] bg-[var(--gtdd-thanh-ben)] p-4">
          <p><MarkdownNhe :cau="kh.tom_tat" /></p>
          <p v-for="c in kh.chu_thich" :key="c.ten" class="text-sm text-[var(--gtdd-chu-phu)]">{{ c.ten }}: {{ c.ghi_chu }}</p>
          <UCollapsible v-if="kh.se_doi">
            <UButton :label="`Xem trước ${kh.se_doi} tên mới`" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
            <template #content><BangChiDoc :cot="cotXemTruoc" :dong="kh.xem_truoc" :cao="360" /></template>
          </UCollapsible>
          <div class="flex items-center gap-3">
            <!-- Đổi tên file trên đĩa không có nút hoàn tác: bấm nút chỉ mở hộp, đổi khi bấm Xác nhận (12/11/2026 — trước đó chạy ngay,
                 trong khi Đọc lại từ đầu, việc không đổi file nào, lại có bước xác nhận) -->
            <UPopover v-model:open="moDoi">
              <UTooltip :text="viecDoi" :kbds="['meta', 'enter']">
                <UButton :label="viecDoi" color="primary" :disabled="!kh.se_doi || dangDoc" :loading="doiTen.dang.value" />
              </UTooltip>
              <template #content>
                <div class="flex max-w-sm flex-col gap-3 p-4">
                  <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ cauXacNhanDoi(viecDoi, kh.so_tach) }}</p>
                  <UButton :label="`Xác nhận: ${viecDoi}`" color="primary" :loading="doiTen.dang.value" @click="doiTen.chay()" />
                </div>
              </template>
            </UPopover>
            <span v-if="daChamDong" class="text-xs text-[var(--gtdd-chu-phu)]">{{ daChamDong }} dòng đã sửa trên bảng</span>
          </div>
        </div>

        <!-- 4. nhật ký đọc mã -->
        <template v-if="kh.da_doc">
          <p><MarkdownNhe :cau="kh.nhat_ky_doc.tom_tat" /></p>
          <UCollapsible v-model:open="moNhatKyDoc">
            <UButton :label="`Kết quả đọc từng file (${kh.nhat_ky_doc.dong.length})`" color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
            <template #content><BangChiDoc :cot="COT_DOC" :dong="kh.nhat_ky_doc.dong" :cao="400" ten-csv="nhat_ky_doc_ma" /></template>
          </UCollapsible>
        </template>

        <!-- 5. nhật ký đổi tên -->
        <HopThongBao v-if="kh.nhat_ky_doi_ten.loi" muc="warning" :cau="''">{{ kh.nhat_ky_doi_ten.loi }}</HopThongBao>
        <UCollapsible v-if="kh.nhat_ky_doi_ten.dong.length">
          <UButton :label="`Nhật ký đổi tên (${kh.nhat_ky_doi_ten.dong.length} dòng, ${kh.nhat_ky_doi_ten.so_lan} lần đổi, mới nhất trước)`"
                   color="neutral" variant="ghost" trailing-icon="material-symbols-light:expand-more" />
          <template #content>
            <BangChiDoc :cot="cotNhatKy" :dong="kh.nhat_ky_doi_ten.dong" :cao="400" ten-csv="nhat_ky_doi_ten" />
            <p class="text-xs text-[var(--gtdd-chu-phu)]">Mỗi lần đổi tên / tách và mỗi lượt Đọc mã đều ghi một file nhật ký Excel trong thư mục này.</p>
          </template>
        </UCollapsible>
      </template>
    </template>
  </div>
    <template #trung-tam="{ diaBanId }">
      <DoiTenTrungTam :dia-ban-id="diaBanId" />
    </template>
  </KhungNoiLam>
</template>

<style scoped>
.dt-ghi { display: block; min-width: 180px; white-space: normal; color: var(--gtdd-chu-phu); font-size: 13px; }
.dt-anh img { height: 44px; max-width: 260px; object-fit: contain; border-radius: 4px; background: #f4f4f4; }
.dt-o-ma { width: 150px; }
.dt-o-ma :deep(input) { font-family: ui-monospace, Menlo, Consolas, monospace; }
</style>
