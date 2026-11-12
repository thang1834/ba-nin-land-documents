<script setup lang="ts">
// Tab "Quản lý bản đồ" (06-ban-do.md mục 3.2; D [QL]): hàng bộ (chọn bộ, ＋ Thêm bộ, ⚙ Sửa bộ; kho: ↻ Đọc lại kho, mở trên Drive), tải
// .dgn (chọn là lưu + đọc ngay), ô Số tờ, khối lần đọc (đang đọc: dải pha, tiến độ, ⏹ Dừng → Xác nhận dừng, Log; xong: kết quả, lỗi kèm
// cách xử lý, chi tiết tờ), bảng file .dgn chọn nhiều dòng + ba nút Đọc, tờ không rõ nguồn + Xóa hẳn (chỉ chế độ máy). Bỏ bộ và Đọc lại
// tất cả qua hộp xác nhận (ConfirmPopover — 12/11/2026). Mọi chốt ở máy chủ;
// nút khóa ở đây chỉ để dễ nhìn. Dừng đi qua /api/viec/dung chung (máy chủ rẽ sang móc dừng của việc Đọc bản đồ).
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { capNhatViec, useViec } from '../../api/viec'
import type { DongLog } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import BangChiDoc from '../chung/BangChiDoc.vue'
import type { Cot } from '../chung/bang'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'

export interface BoTq { ma: string; ten: string; mau: string; so_to: number; xa_cu?: string }
// cách xem tờ 2 cấp: một tờ sau sáp nhập + các bộ xã cũ có bản vẽ tờ đó (nguồn đầu là lớp chính)
export interface ToHaiCap { to: string; nhan: string; doi_thua: boolean; nguon: { bo: string; ten: string; to_cu: string; xa_cu: string }[] }
export interface TongQuan {
  dia_ban: string; che_do: 'may' | 'kho'; doc_duoc: boolean; ly_do_khong_doc: string; dang_doc: 'runner' | 'ngam' | null
  phang: { so_dgn: number; so_to: number; ten_bo: string; thu_muc: string } | null; loi_kho: string; so_viec_xong: number
  bo?: { chinh: string | null; ds: BoTq[] }; to?: { to: string; nhan: string; co_o_bo: string[] }[]; tdp?: string; co_buoc_1?: boolean
  goi_y_bo?: { ten: string; mau: string }; thu_muc_dgn_chinh?: string
  xa_cu?: string[]; hai_cap?: { to: ToHaiCap[] } | null
}
interface DongFile { ten: string; trang_thai: string; to: string; so_to: number; thua: number | null; doc_luc: string; dung_luong: string; sua_luc: string; loi: string }
interface BangFile { ma: string; ten: string; file: DongFile[]; can_doc: string[]; khong_ro: { to: string; nguon: string }[]; thu_muc: string; link: string | null }
interface LoiDoc { ten: string; ly_do: string; goi_y: string }
interface TtDoc {
  tinh_trang: 'ranh' | 'ngam' | 'dang_doc' | 'xong'; bo?: string; ten_bo?: string; file?: string[] | null; da_chay?: string; log?: DongLog[]
  dai_pha?: string; cau?: string; ti_le?: number | null; muc?: 'success' | 'warning' | 'error'; loi?: LoiDoc[]; loi_them?: number; luu_kho?: string
  chi_tiet?: Record<string, unknown>[]; cung_dia_ban?: boolean; dia_ban?: string
}

const props = defineProps<{ tq: TongQuan }>()
const emit = defineEmits<{ doi: [] }>()

const KHO = computed(() => props.tq.che_do === 'kho')
const dsBo = computed(() => props.tq.bo?.ds ?? [])
const chinh = computed(() => props.tq.bo?.chinh ?? null)
const tongTo = computed(() => dsBo.value.reduce((a, b) => a + b.so_to, 0))
const dangDoc = computed(() => !!props.tq.dang_doc || tt.value?.tinh_trang === 'dang_doc' || tt.value?.tinh_trang === 'ngam')
const maBo = ref('')
const tenBo = (ma: string) => dsBo.value.find(b => b.ma === ma)?.ten ?? ma
const lcBo = computed(() => dsBo.value.map(b => ({ value: b.ma, label: `${b.ten} · ${b.so_to} tờ` + (b.ma === chinh.value ? ' · bộ chính' : '') })))
watch(dsBo, d => { if (!d.some(b => b.ma === maBo.value)) maBo.value = chinh.value ?? d[0]?.ma ?? '' }, { immediate: true })

// ---- bảng file của bộ đang chọn
const bang = ref<BangFile | null>(null)
const loiBang = ref('')
const chonFile = ref<string[]>([])
async function napBang() {
  if (!maBo.value) { bang.value = null; return }
  try {
    const b = await api.get<BangFile>('/api/ban-do/bo/file', { ma: maBo.value })
    bang.value = b
    loiBang.value = ''
    chonFile.value = chonFile.value.filter(t => b.file.some(f => f.ten === t))
  } catch (e) {
    bang.value = null
    loiBang.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(maBo, () => { chonFile.value = []; void napBang() }, { immediate: true })
watch(() => props.tq, () => { void napBang() })
function batChon(ten: string, bat: boolean) {
  chonFile.value = bat ? [...new Set([...chonFile.value, ten])] : chonFile.value.filter(t => t !== ten)
}

// ---- trạng thái lần đọc (3 giây / lần khi đang đọc; việc vừa xong → làm mới cả tab và trang)
const tt = ref<TtDoc | null>(null)
const logDayDu = ref(false)
let hen: ReturnType<typeof setTimeout> | null = null
let daRoi = false                                                // rời trang Bản đồ giữa lúc đang đọc: không poll tiếp (11/11/2026)
async function napDoc() {
  if (hen) clearTimeout(hen)
  if (daRoi) return
  try {
    const d = await api.get<TtDoc>('/api/ban-do/doc', logDayDu.value ? { day_du: 1 } : undefined)
    if (daRoi) return
    tt.value = d
  } catch { /* lần sau */ }
  if (!daRoi && (tt.value?.tinh_trang === 'dang_doc' || tt.value?.tinh_trang === 'ngam')) hen = setTimeout(napDoc, 3000)
}
watch(logDayDu, () => { void napDoc() })
useViec(() => { void napDoc(); emit('doi') })
void napDoc()
onBeforeUnmount(() => { daRoi = true; if (hen) clearTimeout(hen) })
watch(() => props.tq.dang_doc, d => { if (d) void napDoc() })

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

// ---- bộ: thêm / sửa / bộ chính / bỏ
const moThem = ref(false)
const tenMoi = ref('')
const mauMoi = ref('#e53935')
const loiThem = ref('')
watch(moThem, mo => { if (mo) { tenMoi.value = props.tq.goi_y_bo?.ten ?? ''; mauMoi.value = props.tq.goi_y_bo?.mau ?? '#e53935'; loiThem.value = '' } })
const taoBo = useHanhDong(async () => {
  loiThem.value = ''
  try {
    const kq = await api.post<{ ma: string }>('/api/ban-do/bo', { ten: tenMoi.value, mau: mauMoi.value })
    maBo.value = kq.ma
    moThem.value = false
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiThem.value = e.loi
    else throw e
  }
}, { imLang: true })

const KHONG_XA = '__khong__'
const moSua = ref(false)
const tenSua = ref('')
const mauSua = ref('')
const xaSua = ref(KHONG_XA)
const lcXa = computed(() => [{ value: KHONG_XA, label: 'Không thuộc xã cũ nào' }, ...(props.tq.xa_cu ?? []).map(x => ({ value: x, label: x }))])
const xaDoi = computed(() => (xaSua.value === KHONG_XA ? '' : xaSua.value) !== (boDang.value?.xa_cu ?? ''))
const boChinhChon = ref('')
const loiSua = ref('')
const boDang = computed(() => dsBo.value.find(b => b.ma === maBo.value))
watch([moSua, boDang], () => {
  if (!boDang.value) return
  tenSua.value = boDang.value.ten; mauSua.value = boDang.value.mau; boChinhChon.value = chinh.value ?? ''; loiSua.value = ''
  xaSua.value = boDang.value.xa_cu || KHONG_XA
})
async function goiSua(ham: () => Promise<unknown>) {
  loiSua.value = ''
  try {
    await ham()
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiSua.value = e.loi
  }
}
const luuTen = useHanhDong(() => goiSua(() => api.put('/api/ban-do/bo', { ma: maBo.value, ten: tenSua.value, mau: mauSua.value,
  ...(xaDoi.value ? { xa_cu: xaSua.value === KHONG_XA ? '' : xaSua.value } : {}) })))
const datChinh = useHanhDong(() => goiSua(() => api.put('/api/ban-do/bo-chinh', { ma: boChinhChon.value })))
const boBo = useHanhDong(() => goiSua(async () => {
  const kq = await api.del<{ chinh: string | null }>('/api/ban-do/bo', { ma: maBo.value })
  maBo.value = kq.chinh ?? ''
  moSua.value = false
}))
const cauBoBo = computed(() => `Bỏ bộ: dời **toàn bộ** file .dgn của bộ sang \`dau_vao/ban_do/_cu_<giờ>/\` (không xóa — chép về `
  + `\`dau_vao/ban_do/<bộ>/\` là dùng lại) và bỏ ${boDang.value?.so_to ?? 0} tờ đã đọc (đọc lại được từ .dgn).`)
// 12/11/2026: câu trong hộp xác nhận Bỏ bộ (chữ trần — ConfirmPopover không vẽ Markdown; ý lấy từ cauBoBo ngay phía trên nút)
const canhBaoBoBo = computed(() => `Dời toàn bộ file .dgn của bộ "${boDang.value?.ten ?? ''}" sang _cu_ và bỏ ${boDang.value?.so_to ?? 0} tờ đã đọc.`)
const lcBoChinh = computed(() => dsBo.value.map(b => ({ value: b.ma, label: b.ten })))
const docLaiKho = useHanhDong(async () => { await api.post('/api/ban-do/doc-lai-kho'); emit('doi'); await napBang() })

// ---- tải lên + đọc
const soTo = ref('')
const oTep = ref<HTMLInputElement | null>(null)
const loiDoc = ref('')
const tinDoc = ref('')
const taiLen = useHanhDong(async (ds: FileList) => {
  loiDoc.value = ''
  tinDoc.value = ''
  const f = new FormData()
  f.append('ma', maBo.value)
  f.append('so_to', soTo.value)
  for (const x of Array.from(ds)) f.append('tep', x, x.name)
  try {
    const kq = await api.taiLen<{ da_chay_doc: boolean; tin: string; loi: string; dung_so_to: boolean }>('/api/ban-do/tai-len', f)
    loiDoc.value = kq.loi
    tinDoc.value = kq.tin
    if (kq.dung_so_to) soTo.value = ''
    if (kq.da_chay_doc) await capNhatViec()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiDoc.value = e.loi
  } finally {
    if (oTep.value) oTep.value.value = ''
    await napBang()
    await napDoc()
  }
}, { imLang: true })
function chonTep(ev: Event) {
  const ds = (ev.target as HTMLInputElement).files
  if (ds && ds.length) void taiLen.chay(ds)
}
const nhanTai = computed(() => `Tải file .dgn ${KHO.value ? 'lên kho ' : ''}vào bộ "${tenBo(maBo.value)}"`)
const goiYTai = computed(() => (props.tq.doc_duoc ? `Chọn là đọc ngay${KHO.value ? ' trên máy này' : ''}; cùng tên thì thay file cũ và đọc lại.`
  : 'Máy này chỉ lưu file, không đọc; cùng tên thì thay file cũ.'))
const GOI_Y_SO_TO = 'Bỏ trống = số đầu tiên trong tên file (dc85-4.dgn → 85). Chỉ dùng khi tải lên đúng 1 file, hoặc chọn đúng 1 dòng ở bảng file rồi '
  + 'bấm "Đọc lại 1 file đã chọn thành tờ N" (tờ thật khác số trong tên file); file đã đọc ra nhiều tờ (file tổng) không nhận số tờ. Ô tự xóa sau '
  + 'lần đọc đã dùng nó.'

const soToTay = computed(() => {
  const s = soTo.value.trim()
  if (!s || chonFile.value.length !== 1) return ''
  const f = bang.value?.file.find(x => x.ten === chonFile.value[0])
  return f && f.so_to <= 1 ? s : ''
})
const nhanDocChon = computed(() => (soToTay.value ? `Đọc lại 1 file đã chọn thành tờ ${soToTay.value}` : `Đọc lại ${chonFile.value.length} file đã chọn`))
const doc = useHanhDong(async (kieu: 'can_doc' | 'chon' | 'tat_ca') => {
  loiDoc.value = ''
  tinDoc.value = ''
  try {
    const kq = await api.post<{ dung_so_to: boolean }>('/api/ban-do/doc', { ma: maBo.value, kieu, ten: kieu === 'chon' ? chonFile.value : [],
      so_to: kieu === 'chon' ? soTo.value : '' })
    if (kq.dung_so_to) soTo.value = ''                // số tờ đã dùng: xóa ô, không áp nhầm lần đọc sau (D.27, D.39: lỗi thì giữ)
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
    const kq = await api.del<{ da_xoa: string[] }>('/api/ban-do/to-khong-ro-nguon', { ma: maBo.value, da_thay: bang.value?.khong_ro.length ?? 0 })
    thongBao(`Đã xóa ${kq.da_xoa.length} tờ không rõ nguồn`, 'success')
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiXoa.value = e.loi
  } finally {
    await napBang()
  }
}
watch(() => trangThai.lanDoiNguCanh, () => { loiDoc.value = ''; tinDoc.value = ''; soTo.value = ''; chonFile.value = [] })
</script>

<template>
  <div class="flex flex-col gap-3">
    <p class="text-sm text-[var(--gtdd-chu-phu)]">File bản đồ (.dgn) {{ KHO ? 'trên kho' : 'của địa bàn' }} — {{ dsBo.length }} bộ, {{ tongTo }} tờ đã đọc{{ dangDoc ? ' · ĐANG ĐỌC' : '' }}</p>

    <!-- hàng bộ -->
    <div class="flex flex-wrap items-center gap-2">
      <USelect v-if="dsBo.length" v-model="maBo" :items="lcBo" class="min-w-64 flex-1" aria-label="Bộ đang thao tác" />
      <HopThongBao v-else class="flex-1" muc="info" cau="Chưa có bộ bản đồ nào. Bấm ＋ để thêm bộ (ví dụ &quot;Trước quy hoạch&quot; / &quot;Sau quy hoạch&quot;) rồi tải .dgn vào." />
      <UPopover v-model:open="moThem">
        <UButton :icon="bieuTuong('add')" color="neutral" variant="outline" :disabled="dangDoc" title="Thêm bộ" aria-label="Thêm bộ" />
        <template #content>
          <div class="flex w-72 flex-col gap-3 p-3">
            <UFormField label="Tên bộ (ví dụ Sau quy hoạch)" help="Tên thư mục tự đặt theo tên, bỏ dấu: &quot;Sau quy hoạch&quot; → sau_quy_hoach">
              <UInput v-model="tenMoi" class="w-full" />
            </UFormField>
            <UFormField label="Màu viền khi là bộ phụ"><input v-model="mauMoi" type="color" class="h-8 w-16" /></UFormField>
            <UAlert v-if="loiThem" color="error" variant="subtle" :description="loiThem" />
            <UButton label="Tạo bộ" color="primary" :loading="taoBo.dang.value" @click="taoBo.chay()" />
          </div>
        </template>
      </UPopover>
      <UPopover v-if="boDang" v-model:open="moSua">
        <UButton :icon="bieuTuong('settings')" color="neutral" variant="outline" :disabled="dangDoc" aria-label="Sửa bộ"
                 :title="`Sửa bộ &quot;${boDang.ten}&quot;: tên, màu viền, xã cũ, bộ chính, bỏ bộ`" />
        <template #content>
          <!-- 12/11/2026: địa bàn nhiều bộ thì khung cao hơn màn hình thấp (1366 × 768), nút Bỏ bộ ở cuối nằm ngoài màn hình — khung cuộn
               trong phần chiều cao còn trống -->
          <div class="flex max-h-[var(--reka-popover-content-available-height)] w-96 flex-col gap-3 overflow-y-auto p-3">
            <div class="flex items-end gap-2">
              <UFormField label="Tên hiển thị của bộ" class="flex-1"><UInput v-model="tenSua" class="w-full" /></UFormField>
              <UFormField label="Màu viền"><input v-model="mauSua" type="color" class="h-8 w-14" /></UFormField>
            </div>
            <UFormField v-if="lcXa.length > 1" label="Thuộc xã cũ" help="Bộ thuộc xã cũ thì vào cách xem &quot;Tờ 2 cấp&quot;: số tờ của bộ quy đổi sang số tờ sau sáp nhập.">
              <USelect v-model="xaSua" :items="lcXa" class="w-full" />
            </UFormField>
            <div><UButton label="Lưu" color="neutral" variant="outline" :loading="luuTen.dang.value"
                          :disabled="tenSua === boDang.ten && mauSua === boDang.mau && !xaDoi" @click="luuTen.chay()" /></div>
            <USeparator />
            <URadioGroup v-model="boChinhChon" legend="Chọn bộ chính" :items="lcBoChinh" />
            <div v-if="boChinhChon && boChinhChon !== chinh">
              <UButton label="Đặt làm bộ chính" color="primary" :loading="datChinh.dang.value" @click="datChinh.chay()" />
            </div>
            <USeparator />
            <p v-if="KHO" class="text-sm text-[var(--gtdd-chu-phu)]">Xóa bộ trên kho: nhờ quản trị (Drive).</p>
            <p v-else-if="maBo === chinh && dsBo.length > 1" class="text-sm text-[var(--gtdd-chu-phu)]">Bộ chính không bỏ được khi còn bộ khác: đổi bộ chính trước.</p>
            <template v-else>
              <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="cauBoBo" /></p>
              <!-- 12/11/2026: bấm nút chỉ mở hộp xác nhận — trước đó dời .dgn và bỏ mọi tờ đã đọc ngay lần bấm đầu -->
              <div><ConfirmPopover nhan-nut="Bỏ bộ, dời .dgn sang _cu_" xac-nhan="Xác nhận bỏ bộ" :canh-bao="canhBaoBoBo" :hanh-dong="boBo.chay" /></div>
            </template>
            <UAlert v-if="loiSua" color="error" variant="subtle" :description="loiSua" />
          </div>
        </template>
      </UPopover>
      <template v-if="KHO">
        <UTooltip text="↻ Đọc lại kho — đọc lại bộ, tờ và file .dgn trên kho (tự đọc lại sau 1 phút)">
          <UButton :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" :loading="docLaiKho.dang.value" aria-label="↻ Đọc lại kho" @click="docLaiKho.chay()" />
        </UTooltip>
        <UTooltip v-if="bang?.link" text="Mở ban_do/ trên Drive">
          <UButton :to="bang.link" target="_blank" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" aria-label="Mở ban_do/ trên Drive" />
        </UTooltip>
      </template>
    </div>

    <template v-if="maBo">
      <!-- tải lên + số tờ: căn đầu (items-start) vì ô tải có dòng help bên dưới — căn đáy sẽ làm hai ô nhập lệch nhau -->
      <div class="grid grid-cols-4 items-start gap-3">
        <UFormField :label="nhanTai" :help="goiYTai" class="col-span-3">
          <input ref="oTep" type="file" accept=".dgn" multiple :disabled="dangDoc || taiLen.dang.value" class="gtdd-tep" @change="chonTep" />
        </UFormField>
        <UFormField label="Số tờ (tùy chọn)">
          <template #hint><UTooltip :text="GOI_Y_SO_TO"><span class="gtdd-hoi">?</span></UTooltip></template>
          <UInput v-model="soTo" :disabled="dangDoc" class="w-full" />
        </UFormField>
      </div>
      <p v-if="taiLen.dang.value" class="text-sm">{{ KHO ? 'Đang tải file .dgn lên kho…' : 'Đang lưu file .dgn…' }}</p>
      <HopThongBao v-if="!tq.doc_duoc" muc="info" :cau="`${tq.ly_do_khong_doc}. Tờ đã đọc vẫn xem và cập nhật được; tải .dgn lên thì chỉ lưu file, đọc ở máy Windows.`" />
      <HopThongBao v-if="loiDoc" muc="error" :cau="loiDoc" />
      <HopThongBao v-if="tinDoc" muc="info" :cau="tinDoc" />

      <!-- lần đọc -->
      <template v-if="tt?.tinh_trang === 'dang_doc'">
        <p class="text-sm"><MarkdownNhe :cau="dongDangDoc" /></p>
        <div><ConfirmPopover nhan-nut="⏹ Dừng" xac-nhan="Xác nhận dừng" :canh-bao="canhBaoDung" :hanh-dong="dung" /></div>
        <p class="text-sm text-[var(--gtdd-chu-phu)]">{{ tt.dai_pha }}</p>
        <div v-if="tt.ti_le !== null && tt.ti_le !== undefined" class="flex flex-col gap-1">
          <span class="text-sm">{{ tt.cau }} ({{ tt.da_chay }})</span>
          <UProgress :model-value="Math.round(tt.ti_le * 100)" />
        </div>
        <HopThongBao v-else muc="info" :cau="`⏳ ${tt.cau} (${tt.da_chay})`" />
      </template>
      <HopThongBao v-else-if="tt?.tinh_trang === 'ngam'" muc="warning"
                   cau="Đang có lần đọc bản đồ ngầm (mở bằng xuat_ban_do_ngam.bat) — nút Đọc / Bỏ / tải .dgn khóa tới khi xong. Tiến độ hiện ở cửa sổ đen của lần đọc đó; cần dừng thì báo quản trị." />
      <template v-else-if="tt?.tinh_trang === 'xong'">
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
      <UCollapsible v-if="tt && (tt.tinh_trang === 'dang_doc' || tt.tinh_trang === 'xong')">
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

      <!-- bảng file -->
      <HopThongBao v-if="loiBang" muc="error" :cau="loiBang" />
      <template v-else-if="bang">
        <template v-if="bang.file.length">
          <div class="gtdd-bang-file">
            <table>
              <thead><tr><th /><th>File</th><th>Trạng thái</th><th>Tờ</th><th class="so">Thửa</th><th>Đọc lúc</th><th>Dung lượng</th><th>File sửa lúc</th><th>Lỗi</th></tr></thead>
              <tbody>
                <tr v-for="f in bang.file" :key="f.ten" :class="{ chon: chonFile.includes(f.ten) }">
                  <td><UCheckbox :model-value="chonFile.includes(f.ten)" :aria-label="`Chọn ${f.ten}`" @update:model-value="batChon(f.ten, !!$event)" /></td>
                  <td>{{ f.ten }}</td><td>{{ f.trang_thai }}</td><td>{{ f.to }}</td><td class="so">{{ f.thua ?? '' }}</td><td>{{ f.doc_luc }}</td>
                  <td>{{ f.dung_luong }}</td><td>{{ f.sua_luc }}</td><td class="loi">{{ f.loi }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <UTooltip text="Chưa đọc, cần đọc lại (file mới hơn lần đọc) hoặc lỗi">
              <UButton :label="`Đọc ${bang.can_doc.length} file cần đọc`" color="primary" :icon="bieuTuong('chay')" :loading="doc.dang.value"
                       :disabled="dangDoc || !bang.can_doc.length || !tq.doc_duoc" @click="doc.chay('can_doc')" />
            </UTooltip>
            <UTooltip text="Chọn đúng 1 file: dùng cả ô &quot;Số tờ (tùy chọn)&quot; ở trên nếu đã gõ (trừ file tổng nhiều tờ)">
              <UButton :label="nhanDocChon" color="neutral" variant="outline" :disabled="dangDoc || !chonFile.length || !tq.doc_duoc" @click="doc.chay('chon')" />
            </UTooltip>
            <!-- 12/11/2026: đứng cạnh nút chính nên dễ bấm nhầm — đọc đè mọi tờ chỉ chạy sau bước xác nhận (câu tooltip cũ vào hộp) -->
            <ConfirmPopover nhan-nut="Đọc lại tất cả" :xac-nhan="`Xác nhận đọc lại ${bang.file.length} file`" :khoa="dangDoc || !tq.doc_duoc"
                            canh-bao="Đọc lại mọi file của bộ qua MicroStation, ghi đè tờ đã có." :hanh-dong="() => doc.chay('tat_ca')" />
          </div>
        </template>
        <HopThongBao v-else muc="info" :cau="KHO ? `Bộ &quot;${bang.ten}&quot; chưa có file .dgn nào trên kho. Tải lên ở trên.`
          : `Bộ &quot;${bang.ten}&quot; chưa có file .dgn nào. Tải lên ở trên hoặc chép vào ${bang.thu_muc}.`" />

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
    </template>
  </div>
</template>

<style scoped>
/* cao 32 px như UInput cỡ md (20 + 5·2 + viền 1·2) để ô tải và ô Số tờ cùng hàng thẳng nhau */
.gtdd-tep { display: block; width: 100%; font-size: 14px; line-height: 20px; padding: 5px 6px; border: 1px dashed var(--gtdd-vien); border-radius: 12px; }
.gtdd-hoi { display: inline-flex; width: 16px; height: 16px; border-radius: 50%; border: 1px solid #b4b4b4; color: #8f8f8f; font-size: 11px;
  align-items: center; justify-content: center; cursor: help; }
.gtdd-bang-file { max-height: 420px; overflow: auto; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.gtdd-bang-file table { border-collapse: collapse; width: 100%; font-size: 13px; }
.gtdd-bang-file th { position: sticky; top: 0; z-index: 1; background: var(--gtdd-nen-phu); text-align: left; font-weight: 500; padding: 6px 8px;
  border-bottom: 1px solid var(--gtdd-vien); white-space: nowrap; }
.gtdd-bang-file td { padding: 4px 8px; border-bottom: 1px solid #f0f0f0; white-space: nowrap; }
.gtdd-bang-file td.loi { white-space: normal; min-width: 200px; }
.gtdd-bang-file .so { text-align: right; font-variant-numeric: tabular-nums; }
.gtdd-bang-file tr.chon { background: #f4f4f4; }
</style>
