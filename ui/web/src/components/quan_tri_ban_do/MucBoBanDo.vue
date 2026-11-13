<script setup lang="ts">
// Mục Bộ bản đồ của trang Quản trị (13/11/2026, người dùng: "chuyển phần quản lý bản đồ vào /quan_tri luôn", chốt CHỈ QUẢN TRỊ VIÊN và
// "bảng bộ kiểu quản trị") — đến hôm đó là tab Quản lý bản đồ của trang Bản đồ (components/ban_do/QuanLyBanDo.vue). Của địa bàn ĐANG LÀM:
//   Các bộ bản đồ: UTable CHỈ ĐỌC, mỗi bộ một dòng (màu viền + tên + thư mục, xã cũ, số file .dgn, số tờ đã đọc, nhãn Bộ chính); cột thao
//     tác: File .dgn (mở khối file của bộ bên dưới), Sửa (hộp: tên, màu viền, xã cũ), Đặt bộ chính, Bỏ (hộp hỏi lại — chỉ chế độ máy; dời
//     .dgn sang _cu_, bỏ tờ đã đọc). Nút Thêm bộ mở hộp (tên điền sẵn xã cũ chưa có bộ); kho: ↻ Đọc lại kho, mở ban_do/ trên Drive.
//   Lần đọc bản đồ (của cả địa bàn): đang đọc — dải pha, tiến độ, ⏹ Dừng → Xác nhận dừng, log; xong — câu kết quả, lỗi kèm cách xử lý,
//     chi tiết tờ. Dừng đi qua /api/viec/dung chung (máy chủ rẽ sang móc dừng của việc Đọc bản đồ).
//   File .dgn của bộ đang mở: tải lên (chọn là lưu + đọc ngay), ô Số tờ, bảng file UTable có ô chọn + ba nút Đọc, tờ không rõ nguồn +
//     Xóa hẳn (chỉ chế độ máy).
//   Dữ liệu còn bố cục phẳng cũ (chưa chia bộ): chỉ cảnh báo + nút Chuyển vào bộ.
// Bảng bộ và danh sách tờ đọc từ GET /api/ban-do/tong-quan (dùng chung với trang Bản đồ); mọi lệnh quản lý qua /api/quan-tri-ban-do/…
// (router chỉ có ở bản đầy đủ). Mọi chốt ở máy chủ; nút khóa ở đây chỉ để dễ nhìn.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capNhatViec, useViec } from '../../api/viec'
import type { DongLog } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import type { BoTq, TongQuan } from '../ban_do/tong-quan'
import BangChiDoc from '../chung/BangChiDoc.vue'
import type { Cot } from '../chung/bang'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { KHONG_XA, nhanDocChon, soToTay, type DongFile } from './bo-ban-do'

const API = '/api/quan-tri-ban-do'
interface BangFile { ma: string; ten: string; file: DongFile[]; can_doc: string[]; khong_ro: { to: string; nguon: string }[]; thu_muc: string; link: string | null }
interface LoiDoc { ten: string; ly_do: string; goi_y: string }
interface TtDoc {
  tinh_trang: 'ranh' | 'ngam' | 'dang_doc' | 'xong'; bo?: string; ten_bo?: string; file?: string[] | null; da_chay?: string; log?: DongLog[]
  dai_pha?: string; cau?: string; ti_le?: number | null; muc?: 'success' | 'warning' | 'error'; loi?: LoiDoc[]; loi_them?: number; luu_kho?: string
  chi_tiet?: Record<string, unknown>[]; cung_dia_ban?: boolean; dia_ban?: string
}

const emit = defineEmits<{ doi: [] }>()

// ---- tổng quan (bộ, số tờ) + số file .dgn của từng bộ
const tq = ref<TongQuan | null>(null)
const soDgn = ref<Record<string, number>>({})
const loiNap = ref('')
async function nap() {
  try {
    const [t, s] = await Promise.all([api.get<TongQuan>('/api/ban-do/tong-quan'), api.get<{ so_dgn: Record<string, number> }>(`${API}/bo`)])
    tq.value = t
    soDgn.value = s.so_dgn
    loiNap.value = ''
  } catch (e) {
    if (e instanceof LoiApi && e.ma === 'ngu_canh_doi') return
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách bộ bản đồ.'
  }
}
void nap()
/** Bộ / tờ / file vừa đổi: đọc lại ở đây và báo trang (bảng Tờ bản đồ có cột bộ đã đọc tờ). */
function doi() {
  void nap()
  emit('doi')
}

const KHO = computed(() => tq.value?.che_do === 'kho')
const dsBo = computed(() => tq.value?.bo?.ds ?? [])
const chinh = computed(() => tq.value?.bo?.chinh ?? null)
const tongTo = computed(() => dsBo.value.reduce((a, b) => a + b.so_to, 0))
const dangDoc = computed(() => !!tq.value?.dang_doc || tt.value?.tinh_trang === 'dang_doc' || tt.value?.tinh_trang === 'ngam')
const maBo = ref('')
const boDang = computed(() => dsBo.value.find(b => b.ma === maBo.value))
watch(dsBo, d => { if (!d.some(b => b.ma === maBo.value)) maBo.value = chinh.value ?? d[0]?.ma ?? '' }, { immediate: true })

const so = { class: { th: 'text-right', td: 'text-right tabular-nums' } }
const COT: TableColumn<BoTq>[] = [
  { id: 'bo', header: 'Bộ bản đồ' },
  { id: 'xa_cu', header: 'Thuộc xã cũ' },
  { id: 'so_dgn', header: 'File .dgn', meta: so },
  { accessorKey: 'so_to', header: 'Tờ đã đọc', meta: so },
  { id: 'thao_tac', header: '' },
]
const META = { class: { tr: (row: { original: BoTq }) => (row.original.ma === maBo.value ? 'gtdd-qt-dang-lam' : '') } }

// ---- bảng file của bộ đang mở
const bang = ref<BangFile | null>(null)
const loiBang = ref('')
const chonFile = ref<string[]>([])
async function napBang() {
  if (!maBo.value) { bang.value = null; return }
  try {
    const b = await api.get<BangFile>(`${API}/bo/file`, { ma: maBo.value })
    bang.value = b
    loiBang.value = ''
    chonFile.value = chonFile.value.filter(t => b.file.some(f => f.ten === t))
  } catch (e) {
    bang.value = null
    loiBang.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(maBo, () => { chonFile.value = []; soTo.value = ''; loiDoc.value = ''; tinDoc.value = ''; void napBang() })
watch(tq, () => { void napBang() })
function batChon(ten: string, bat: boolean) {
  chonFile.value = bat ? [...new Set([...chonFile.value, ten])] : chonFile.value.filter(t => t !== ten)
}
const COT_FILE: TableColumn<DongFile>[] = [
  { id: 'chon', header: '' },
  { accessorKey: 'ten', header: 'File' },
  { accessorKey: 'trang_thai', header: 'Trạng thái' },
  { accessorKey: 'to', header: 'Tờ' },
  { id: 'thua', header: 'Thửa', meta: so },
  { accessorKey: 'doc_luc', header: 'Đọc lúc' },
  { accessorKey: 'dung_luong', header: 'Dung lượng', meta: so },
  { accessorKey: 'sua_luc', header: 'File sửa lúc' },
  { id: 'loi', header: 'Lỗi' },
]

// ---- trạng thái lần đọc (3 giây / lần khi đang đọc; việc vừa xong → đọc lại cả mục và báo trang)
const tt = ref<TtDoc | null>(null)
const logDayDu = ref(false)
let hen: ReturnType<typeof setTimeout> | null = null
let daRoi = false                                                // rời trang Quản trị giữa lúc đang đọc: không hỏi tiếp
async function napDoc() {
  if (hen) clearTimeout(hen)
  if (daRoi) return
  try {
    const d = await api.get<TtDoc>(`${API}/doc`, logDayDu.value ? { day_du: 1 } : undefined)
    if (daRoi) return
    tt.value = d
  } catch { /* lần sau */ }
  if (!daRoi && (tt.value?.tinh_trang === 'dang_doc' || tt.value?.tinh_trang === 'ngam')) hen = setTimeout(napDoc, 3000)
}
watch(logDayDu, () => { void napDoc() })
useViec(() => { void napDoc(); doi() })
void napDoc()
onBeforeUnmount(() => { daRoi = true; if (hen) clearTimeout(hen) })
watch(() => tq.value?.dang_doc, d => { if (d) void napDoc() })

const canhBaoDung = computed(() => (KHO.value ? 'Dừng đọc; các tờ đã đọc xong vẫn được đẩy lên kho, tờ đang đọc dở phải đọc lại.'
  : 'Dừng hẳn lần đọc (kể cả MicroStation ngầm); các tờ đã đọc xong vẫn giữ, tờ đang đọc dở phải đọc lại.'))
async function dung() {
  await api.post('/api/viec/dung')
  await capNhatViec()
  await napDoc()
}
const dongDangDoc = computed(() => {
  const t = tt.value
  if (!t || t.tinh_trang !== 'dang_doc') return ''
  const f = t.file
  return `**Đang đọc bộ "${t.ten_bo}"**: ` + (f && f.length ? `${f.length} file — ${f.slice(0, 8).join(', ')}${f.length > 8 ? ' …' : ''}` : 'mọi file của bộ')
})
const COT_CHI_TIET: Cot[] = [{ khoa: 'to', nhan: 'Tờ', so: true }, { khoa: 'file', nhan: 'File' }, { khoa: 'thua', nhan: 'Thửa', so: true },
  { khoa: 'co_so', nhan: 'Có số thửa', so: true }, { khoa: 'to_ghi', nhan: 'Tờ ghi', so: true }, { khoa: 'canh_bao', nhan: 'Cảnh báo', so: true },
  { khoa: 'loi', nhan: 'Lỗi' }]

// ---- hộp Thêm bộ / Sửa bộ (tên, màu viền, xã cũ)
const hop = ref<{ ma: string | null; ten: string; mau: string; xa_cu: string } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: m => { if (!m) hop.value = null } })
const loiHop = ref('')
const boSua = computed(() => dsBo.value.find(b => b.ma === hop.value?.ma))
const lcXa = computed(() => [{ value: KHONG_XA, label: 'Không thuộc xã cũ nào' }, ...(tq.value?.xa_cu ?? []).map(x => ({ value: x, label: x }))])
function moThem() {
  loiHop.value = ''
  hop.value = { ma: null, ten: tq.value?.goi_y_bo?.ten ?? '', mau: tq.value?.goi_y_bo?.mau ?? '#e53935', xa_cu: KHONG_XA }
}
function moSua(b: BoTq) {
  loiHop.value = ''
  hop.value = { ma: b.ma, ten: b.ten, mau: b.mau, xa_cu: b.xa_cu || KHONG_XA }
}
const xaGui = computed(() => (hop.value?.xa_cu === KHONG_XA ? '' : hop.value?.xa_cu ?? ''))
const khoaLuu = computed(() => {
  const h = hop.value
  if (!h || dangDoc.value || !h.ten.trim()) return true
  const b = boSua.value
  return !!b && h.ten === b.ten && h.mau.toLowerCase() === b.mau.toLowerCase() && xaGui.value === (b.xa_cu ?? '')
})
const luuBo = useHanhDong(async () => {
  const h = hop.value
  if (!h) return
  loiHop.value = ''
  try {
    if (h.ma === null) {
      const kq = await api.post<{ ma: string }>(`${API}/bo`, { ten: h.ten, mau: h.mau })
      maBo.value = kq.ma
      thongBao(`Đã thêm bộ "${h.ten.trim()}".`, 'success')
    } else {
      // xã cũ chỉ gửi khi đổi: bộ chưa ghi xã cũ đang nhận theo tên, lưu tên / màu không được ghi cứng xã cũ đó vào bo_ban_do.json
      await api.put(`${API}/bo`, { ma: h.ma, ten: h.ten, mau: h.mau, ...(xaGui.value !== (boSua.value?.xa_cu ?? '') ? { xa_cu: xaGui.value } : {}) })
      thongBao(`Đã lưu bộ "${h.ten.trim()}".`, 'success')
    }
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') { loiHop.value = e.loi; return }
    throw e
  }
  hop.value = null
  doi()
}, { imLang: true })

const datChinh = useHanhDong(async (b: BoTq) => {
  await api.put(`${API}/bo-chinh`, { ma: b.ma })
  thongBao(`Đã đặt "${b.ten}" làm bộ chính.`, 'success')
  doi()
})

// ---- bỏ bộ (hỏi lại trước khi làm; chế độ kho: quản trị xóa trên Drive)
const canBo = ref<BoTq | null>(null)
const moBo = computed({ get: () => !!canBo.value, set: m => { if (!m) canBo.value = null } })
const lyDoKhongBo = (b: BoTq) => (KHO.value ? 'Xóa bộ trên kho: làm trên Drive.'
  : b.ma === chinh.value && dsBo.value.length > 1 ? 'Bộ chính không bỏ được khi còn bộ khác: đặt bộ khác làm bộ chính trước.' : '')
const boBo = useHanhDong(async () => {
  const b = canBo.value
  if (!b) return
  const kq = await api.del<{ chinh: string | null }>(`${API}/bo`, { ma: b.ma })
  canBo.value = null
  if (maBo.value === b.ma) maBo.value = kq.chinh ?? ''
  thongBao(`Đã bỏ bộ "${b.ten}" — file .dgn dời sang _cu_.`, 'success', 10)
  doi()
})
const docLaiKho = useHanhDong(async () => { await api.post(`${API}/doc-lai-kho`); doi(); await napBang() })

// ---- tải lên + đọc
const soTo = ref('')
const tepChon = ref<File[] | null>(null)
const loiDoc = ref('')
const tinDoc = ref('')
const taiLen = useHanhDong(async (ds: File[]) => {
  loiDoc.value = ''
  tinDoc.value = ''
  const f = new FormData()
  f.append('ma', maBo.value)
  f.append('so_to', soTo.value)
  for (const x of ds) f.append('tep', x, x.name)
  try {
    const kq = await api.taiLen<{ da_chay_doc: boolean; tin: string; loi: string; dung_so_to: boolean }>(`${API}/tai-len`, f)
    loiDoc.value = kq.loi
    tinDoc.value = kq.tin
    if (kq.dung_so_to) soTo.value = ''
    if (kq.da_chay_doc) await capNhatViec()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiDoc.value = e.loi
  } finally {
    tepChon.value = null
    await nap()
    await napDoc()
  }
}, { imLang: true })
watch(tepChon, ds => { if (ds?.length) void taiLen.chay([...ds]) })
const nhanTai = computed(() => `Tải file .dgn ${KHO.value ? 'lên kho ' : ''}vào bộ "${boDang.value?.ten ?? ''}"`)
const goiYTai = computed(() => (tq.value?.doc_duoc ? `Chọn là đọc ngay${KHO.value ? ' trên máy này' : ''}; cùng tên thì thay file cũ và đọc lại.`
  : 'Máy này chỉ lưu file, không đọc; cùng tên thì thay file cũ.'))
const GOI_Y_SO_TO = 'Bỏ trống = số đầu tiên trong tên file (dc85-4.dgn → 85). Chỉ dùng khi tải lên đúng 1 file, hoặc chọn đúng 1 dòng ở bảng file rồi '
  + 'bấm "Đọc lại 1 file đã chọn thành tờ N" (tờ thật khác số trong tên file); file đã đọc ra nhiều tờ (file tổng) không nhận số tờ. Ô tự xóa sau '
  + 'lần đọc đã dùng nó.'

const toTay = computed(() => soToTay(soTo.value, chonFile.value, bang.value?.file ?? []))
const doc = useHanhDong(async (kieu: 'can_doc' | 'chon' | 'tat_ca') => {
  loiDoc.value = ''
  tinDoc.value = ''
  try {
    const kq = await api.post<{ dung_so_to: boolean }>(`${API}/doc`, { ma: maBo.value, kieu, ten: kieu === 'chon' ? chonFile.value : [],
      so_to: kieu === 'chon' ? soTo.value : '' })
    if (kq.dung_so_to) soTo.value = ''                // số tờ đã dùng: xóa ô, không áp nhầm lần đọc sau (lỗi thì giữ)
    await capNhatViec()
    await napDoc()
    await napBang()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiDoc.value = e.loi
  }
}, { imLang: true })

// ---- tờ không rõ nguồn
const lyDoKhongRo = computed(() => (KHO.value ? 'file .dgn đã đổi tên / không còn trên kho, hoặc tờ đưa lên kho khi chưa ghi nguồn — đọc lại file .dgn của tờ để cập nhật'
  : 'file .dgn đã bị xóa/đổi tên'))
const loiXoa = ref('')
async function xoaKhongRo() {
  loiXoa.value = ''
  try {
    const kq = await api.del<{ da_xoa: string[] }>(`${API}/to-khong-ro-nguon`, { ma: maBo.value, da_thay: bang.value?.khong_ro.length ?? 0 })
    thongBao(`Đã xóa ${kq.da_xoa.length} tờ không rõ nguồn`, 'success')
    doi()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiXoa.value = e.loi
  } finally {
    await napBang()
  }
}

// ---- bố cục phẳng cũ → bộ
const chuyen = useHanhDong(async () => {
  const kq = await api.post<{ cau: string }>(`${API}/chuyen-bo-phang`)
  thongBao(kq.cau, 'success')
  doi()
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <template v-if="tq">
      <UAlert v-if="tq.loi_kho" color="error" variant="subtle" :description="`Không đọc được bản đồ trên kho: ${tq.loi_kho}`" />

      <!-- bố cục phẳng cũ: chỉ cảnh báo + nút chuyển -->
      <template v-if="tq.phang">
        <HopThongBao muc="warning" :cau="`Dữ liệu bản đồ đang nằm phẳng (${tq.phang.so_dgn} file .dgn, ${tq.phang.so_to} tờ). Bản đồ chia theo **bộ** (mỗi xã cũ một bộ) để chồng lớp so sánh. Bấm để chuyển toàn bộ vào bộ &quot;${tq.phang.ten_bo}&quot; (${tq.phang.thu_muc}) — đổi chỗ file, không chép, vài giây.`" />
        <div><UButton :label="`Chuyển vào bộ &quot;${tq.phang.ten_bo}&quot;`" color="primary" :loading="chuyen.dang.value" @click="chuyen.chay()" /></div>
      </template>

      <template v-else>
        <!-- các bộ -->
        <section class="gtdd-qt-the">
          <div class="flex flex-wrap items-center gap-2">
            <h2 class="min-w-0 flex-1 font-semibold">
              Các bộ bản đồ
              <span class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— {{ dsBo.length }} bộ, {{ tongTo }} tờ đã đọc{{ KHO ? ' · trên kho' : '' }}{{ dangDoc ? ' · ĐANG ĐỌC' : '' }}</span>
            </h2>
            <template v-if="KHO">
              <UTooltip text="Đọc lại bộ, tờ và file .dgn trên kho (tự đọc lại sau 1 phút)">
                <UButton label="Đọc lại kho" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" size="sm" :loading="docLaiKho.dang.value" @click="docLaiKho.chay()" />
              </UTooltip>
              <UButton v-if="bang?.link" label="Mở trên Drive" :to="bang.link" target="_blank" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" size="sm" />
            </template>
            <UButton label="Thêm bộ" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangDoc" @click="moThem" />
          </div>
          <UTable v-if="dsBo.length" :data="dsBo" :columns="COT" :meta="META" :get-row-id="(b: BoTq) => b.ma" class="gtdd-qt-bang"
                  :ui="{ th: 'py-2 px-3 text-xs font-medium whitespace-nowrap', td: 'py-2 px-3 text-sm align-middle' }">
            <template #bo-cell="{ row }">
              <div class="flex items-center gap-2">
                <span class="gtdd-bbd-mau" :style="{ background: row.original.mau }" :title="`Màu viền khi là bộ so sánh: ${row.original.mau}`" />
                <span class="font-medium">{{ row.original.ten }}</span>
                <UBadge v-if="row.original.ma === chinh" label="Bộ chính" color="neutral" variant="subtle" size="sm"
                        title="Bộ chính: tô màu theo Bước 1 và nhận quy chủ ở cách xem Theo bộ của trang Bản đồ" />
              </div>
              <div class="text-xs text-[var(--gtdd-chu-phu)]"><code>ban_do/{{ row.original.ma }}/</code></div>
            </template>
            <template #xa_cu-cell="{ row }">
              <span v-if="row.original.xa_cu">{{ row.original.xa_cu }}</span>
              <span v-else class="text-[var(--gtdd-chu-phu)]">—</span>
            </template>
            <template #so_dgn-cell="{ row }">{{ soDgn[row.original.ma] ?? '' }}</template>
            <template #thao_tac-cell="{ row }">
              <div class="flex items-center justify-end gap-1 whitespace-nowrap">
                <UButton label="File .dgn" :icon="bieuTuong('folder_open')" color="neutral" :variant="row.original.ma === maBo ? 'soft' : 'outline'" size="xs"
                         :aria-label="`Mở file .dgn của bộ ${row.original.ten}`" @click="maBo = row.original.ma" />
                <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangDoc"
                         :aria-label="`Sửa bộ ${row.original.ten}`" @click="moSua(row.original)" />
                <UButton v-if="row.original.ma !== chinh" label="Đặt bộ chính" color="neutral" variant="outline" size="xs" :disabled="dangDoc"
                         :loading="datChinh.dang.value" :aria-label="`Đặt bộ ${row.original.ten} làm bộ chính`" @click="datChinh.chay(row.original)" />
                <UTooltip :text="lyDoKhongBo(row.original)" :disabled="!lyDoKhongBo(row.original)">
                  <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="outline" size="xs" :disabled="dangDoc || !!lyDoKhongBo(row.original)"
                           :aria-label="`Bỏ bộ ${row.original.ten}`" @click="canBo = row.original" />
                </UTooltip>
              </div>
            </template>
          </UTable>
          <UEmpty v-else :icon="bieuTuong('map')" title="Chưa có bộ bản đồ nào"
                  description="Mỗi xã cũ một bộ (ví dụ Cẩm Lý, Vũ Xá). Bấm Thêm bộ rồi tải file .dgn vào bộ." variant="naked" />
        </section>

        <!-- lần đọc bản đồ (của cả địa bàn) -->
        <section v-if="tt && tt.tinh_trang !== 'ranh'" class="gtdd-qt-the">
          <h2 class="font-semibold">Lần đọc bản đồ</h2>
          <template v-if="tt.tinh_trang === 'dang_doc'">
            <p class="text-sm"><MarkdownNhe :cau="dongDangDoc" /></p>
            <div><ConfirmPopover nhan-nut="⏹ Dừng" xac-nhan="Xác nhận dừng" :canh-bao="canhBaoDung" :hanh-dong="dung" /></div>
            <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.dai_pha }}</p>
            <div v-if="tt.ti_le !== null && tt.ti_le !== undefined" class="flex flex-col gap-1">
              <span class="text-sm">{{ tt.cau }} ({{ tt.da_chay }})</span>
              <UProgress :model-value="Math.round(tt.ti_le * 100)" />
            </div>
            <HopThongBao v-else muc="info" :cau="`⏳ ${tt.cau} (${tt.da_chay})`" />
          </template>
          <HopThongBao v-else-if="tt.tinh_trang === 'ngam'" muc="warning"
                       cau="Đang có lần đọc bản đồ ngầm (mở bằng xuat_ban_do_ngam.bat) — nút Đọc / Bỏ / tải .dgn khóa tới khi xong. Tiến độ hiện ở cửa sổ đen của lần đọc đó." />
          <template v-else-if="tt.tinh_trang === 'xong'">
            <HopThongBao :muc="tt.muc" :cau="(tt.cung_dia_ban ? '' : `Địa bàn ${tt.dia_ban}: `) + (tt.cau ?? '')" />
            <ul v-if="tt.loi?.length" class="list-disc pl-6 text-sm">
              <li v-for="(l, i) in tt.loi" :key="i"><b>{{ l.ten }}</b>: {{ l.ly_do }}<template v-if="l.goi_y"> — <i>cách xử lý:</i> {{ l.goi_y }}</template></li>
            </ul>
            <p v-if="tt.loi_them" class="text-sm text-[var(--gtdd-chu-phu)]">… và {{ tt.loi_them }} lỗi nữa (xem log).</p>
            <HopThongBao v-if="tt.luu_kho" muc="warning" :cau="`Lưu lên kho: ${tt.luu_kho} — xem log để biết file nào.`" />
            <UCollapsible v-if="tt.chi_tiet?.length">
              <UButton :label="`Chi tiết ${tt.chi_tiet.length} tờ`" color="neutral" variant="ghost" :trailing-icon="bieuTuong('mo_rong')" />
              <template #content><BangChiDoc :cot="COT_CHI_TIET" :dong="tt.chi_tiet" :cao="360" ten-csv="chi_tiet_doc_ban_do" /></template>
            </UCollapsible>
          </template>
          <UCollapsible v-if="tt.tinh_trang === 'dang_doc' || tt.tinh_trang === 'xong'">
            <UButton :label="tt.tinh_trang === 'dang_doc' ? 'Log' : 'Log lần đọc vừa rồi'" color="neutral" variant="ghost" :trailing-icon="bieuTuong('mo_rong')" />
            <template #content>
              <div class="flex flex-col gap-2 pt-1">
                <USwitch v-model="logDayDu" label="Log đầy đủ" size="sm" />
                <div class="gtdd-log" style="max-height: 360px"><template v-if="tt.log?.length"><div v-for="d in tt.log" :key="d.so" :class="d.lop">{{ d.chu || ' ' }}</div></template>
                  <div v-else class="dim">(chưa có log)</div></div>
                <div><UButton label="⬇ Tải file log" color="neutral" variant="ghost" size="sm" @click="api.taiFile('/api/viec/log/tai', 'doc_ban_do.txt')" /></div>
              </div>
            </template>
          </UCollapsible>
        </section>

        <!-- file .dgn của bộ đang mở -->
        <section v-if="boDang" class="gtdd-qt-the">
          <h2 class="font-semibold">
            File .dgn của bộ "{{ boDang.ten }}"
            <span v-if="bang?.thu_muc" class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— <code>{{ bang.thu_muc }}</code></span>
          </h2>
          <!-- tải lên + số tờ: căn đầu vì ô tải cao hơn ô nhập -->
          <div class="grid grid-cols-4 items-start gap-3">
            <UFileUpload v-model="tepChon" multiple accept=".dgn" :preview="false" :label="nhanTai" :description="goiYTai" :icon="bieuTuong('tai_len')"
                         :disabled="dangDoc || taiLen.dang.value" class="col-span-3" :ui="{ base: 'min-h-24' }" />
            <UFormField label="Số tờ (tùy chọn)">
              <template #hint><UTooltip :text="GOI_Y_SO_TO"><UIcon :name="bieuTuong('help')" class="size-4 cursor-help" /></UTooltip></template>
              <UInput v-model="soTo" :disabled="dangDoc" class="w-full" />
            </UFormField>
          </div>
          <p v-if="taiLen.dang.value" class="text-sm">{{ KHO ? 'Đang tải file .dgn lên kho…' : 'Đang lưu file .dgn…' }}</p>
          <HopThongBao v-if="!tq.doc_duoc" muc="info" :cau="`${tq.ly_do_khong_doc}. Tờ đã đọc vẫn xem và cập nhật được; tải .dgn lên thì chỉ lưu file, đọc ở máy Windows.`" />
          <HopThongBao v-if="loiDoc" muc="error" :cau="loiDoc" />
          <HopThongBao v-if="tinDoc" muc="info" :cau="tinDoc" />

          <HopThongBao v-if="loiBang" muc="error" :cau="loiBang" />
          <template v-else-if="bang">
            <template v-if="bang.file.length">
              <UTable :data="bang.file" :columns="COT_FILE" :get-row-id="(f: DongFile) => f.ten" sticky="header" class="gtdd-qt-bang" :style="{ maxHeight: '420px' }"
                      :ui="{ th: 'py-1.5 px-3 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]', td: 'py-1 px-3 text-sm whitespace-nowrap' }">
                <template #chon-cell="{ row }">
                  <UCheckbox :model-value="chonFile.includes(row.original.ten)" :aria-label="`Chọn ${row.original.ten}`"
                             @update:model-value="batChon(row.original.ten, !!$event)" />
                </template>
                <template #thua-cell="{ row }">{{ row.original.thua ?? '' }}</template>
                <template #loi-cell="{ row }"><span class="block min-w-48 whitespace-normal">{{ row.original.loi }}</span></template>
              </UTable>
              <div class="flex flex-wrap items-center gap-2">
                <UTooltip text="Chưa đọc, cần đọc lại (file mới hơn lần đọc) hoặc lỗi">
                  <UButton :label="`Đọc ${bang.can_doc.length} file cần đọc`" color="primary" :icon="bieuTuong('chay')" :loading="doc.dang.value"
                           :disabled="dangDoc || !bang.can_doc.length || !tq.doc_duoc" @click="doc.chay('can_doc')" />
                </UTooltip>
                <UTooltip text="Chọn đúng 1 file: dùng cả ô &quot;Số tờ (tùy chọn)&quot; ở trên nếu đã gõ (trừ file tổng nhiều tờ)">
                  <UButton :label="nhanDocChon(chonFile.length, toTay)" color="neutral" variant="outline" :disabled="dangDoc || !chonFile.length || !tq.doc_duoc" @click="doc.chay('chon')" />
                </UTooltip>
                <!-- đứng cạnh nút chính nên dễ bấm nhầm — đọc đè mọi tờ chỉ chạy sau bước xác nhận -->
                <ConfirmPopover nhan-nut="Đọc lại tất cả" :xac-nhan="`Xác nhận đọc lại ${bang.file.length} file`" :khoa="dangDoc || !tq.doc_duoc"
                                canh-bao="Đọc lại mọi file của bộ qua MicroStation, ghi đè tờ đã có." :hanh-dong="() => doc.chay('tat_ca')" />
              </div>
            </template>
            <UEmpty v-else :icon="bieuTuong('inbox')" :title="`Bộ &quot;${bang.ten}&quot; chưa có file .dgn nào${KHO ? ' trên kho' : ''}`"
                    :description="KHO ? 'Tải lên ở trên.' : `Tải lên ở trên hoặc chép vào ${bang.thu_muc}.`" variant="naked" size="sm" />

            <!-- tờ không rõ nguồn -->
            <template v-if="bang.khong_ro.length">
              <p class="text-sm"><b>{{ bang.khong_ro.length }} tờ không rõ nguồn</b> ({{ lyDoKhongRo }}, tờ vẫn hiện trên bản đồ):
                {{ bang.khong_ro.slice(0, 20).map(t => `${t.to} (${t.nguon})`).join(', ') }}{{ bang.khong_ro.length > 20 ? ' …' : '' }}</p>
              <div v-if="!KHO">
                <ConfirmPopover :nhan-nut="`Xóa ${bang.khong_ro.length} tờ không rõ nguồn`" xac-nhan="Xóa hẳn" :khoa="dangDoc"
                                mo-ta="Xóa JSON + dữ liệu thô của các tờ này. Không hoàn tác được." :hanh-dong="xoaKhongRo" />
              </div>
              <HopThongBao v-if="loiXoa" muc="warning" :cau="loiXoa" />
            </template>
          </template>
        </section>
      </template>
    </template>

    <UModal v-model:open="moHop" :title="hop?.ma == null ? 'Thêm bộ bản đồ' : `Sửa bộ &quot;${boSua?.ten ?? ''}&quot;`" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="hop" class="flex flex-col gap-3">
          <UFormField :label="hop.ma === null ? 'Tên bộ (ví dụ Vũ Xá)' : 'Tên hiển thị của bộ'"
                      :help="hop.ma === null ? 'Tên thư mục tự đặt theo tên, bỏ dấu: &quot;Vũ Xá&quot; → vu_xa' : 'Thư mục của bộ không đổi tên.'">
            <UInput v-model="hop.ten" class="w-full" />
          </UFormField>
          <UFormField label="Màu viền khi là bộ so sánh">
            <UPopover>
              <UButton color="neutral" variant="outline" :label="hop.mau">
                <template #leading><span class="gtdd-bbd-mau" :style="{ background: hop.mau }" /></template>
              </UButton>
              <template #content><UColorPicker v-model="hop.mau" class="p-2" /></template>
            </UPopover>
          </UFormField>
          <UFormField v-if="hop.ma !== null && lcXa.length > 1" label="Thuộc xã cũ"
                      help="Bộ thuộc xã cũ thì vào cách xem &quot;Tờ 2 cấp&quot; của trang Bản đồ: số tờ của bộ quy đổi sang số tờ sau sáp nhập.">
            <USelect v-model="hop.xa_cu" :items="lcXa" class="w-full" />
          </UFormField>
          <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="hop?.ma == null ? 'Tạo bộ' : 'Lưu'" color="primary" class="flex-1 justify-center" :disabled="khoaLuu" :loading="luuBo.dang.value" @click="luuBo.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="hop = null" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moBo" title="Bỏ bộ bản đồ" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p v-if="canBo" class="text-sm">
          Bỏ bộ <strong>{{ canBo.ten }}</strong>: <strong>toàn bộ</strong> file .dgn của bộ được dời sang
          <code>dau_vao/ban_do/_cu_&lt;giờ&gt;/</code> (không xóa — chép về <code>dau_vao/ban_do/{{ canBo.ma }}/</code> là dùng lại) và
          {{ canBo.so_to }} tờ đã đọc bị bỏ (đọc lại được từ .dgn).
        </p>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Bỏ bộ, dời .dgn sang _cu_" color="primary" class="flex-1 justify-center" :disabled="dangDoc" :loading="boBo.dang.value" @click="boBo.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="canBo = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
.gtdd-bbd-mau { display: inline-block; width: 14px; height: 14px; flex: none; border-radius: 4px; border: 1px solid var(--gtdd-vien); }
</style>
