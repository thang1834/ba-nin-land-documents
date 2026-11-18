<script setup lang="ts">
// Mục Bộ bản đồ của trang Quản trị (13/11/2026, người dùng: "chuyển phần quản lý bản đồ vào /quan_tri luôn", chốt CHỈ QUẢN TRỊ VIÊN và
// "bảng bộ kiểu quản trị") — đến hôm đó là tab Quản lý bản đồ của trang Bản đồ (components/ban_do/QuanLyBanDo.vue). Của địa bàn ĐANG LÀM:
//   Các bộ bản đồ: UTable CHỈ ĐỌC, mỗi bộ một dòng (màu viền + tên, xã cũ, số file .dgn, số tờ đã đọc, nhãn Bộ chính; dòng bộ và tiêu đề khối
//     file không hiện đường dẫn thư mục — người dùng bỏ 13/11/2026); cột thao
//     tác: File .dgn (mở khối file của bộ bên dưới), Sửa (hộp: tên, màu viền, xã cũ), Đặt bộ chính, Bỏ (hộp hỏi lại — chỉ chế độ máy; dời
//     .dgn sang _cu_, bỏ tờ đã đọc). Nút Thêm bộ mở hộp (tên điền sẵn xã cũ chưa có bộ); kho: ↻ Đọc lại kho, mở ban_do/ trên Drive.
//   Lần đọc bản đồ (của cả địa bàn): đang đọc — dải pha, tiến độ, ⏹ Dừng → Xác nhận dừng, log; xong — câu kết quả, lỗi kèm cách xử lý,
//     chi tiết tờ. Dừng đi qua /api/viec/dung chung (máy chủ rẽ sang móc dừng của việc Đọc bản đồ).
//   File .dgn của bộ đang mở: tải lên (chọn là lưu + đọc ngay), ô Số tờ, bảng file UTable có ô chọn + ba nút Đọc, tờ không rõ nguồn +
//     Xóa hẳn (chỉ chế độ máy).
//   Dữ liệu còn bố cục phẳng cũ (chưa chia bộ): chỉ cảnh báo + nút Chuyển vào bộ.
// Bảng bộ và danh sách tờ đọc từ GET /api/ban-do/tong-quan (dùng chung với trang Bản đồ); mọi lệnh quản lý qua /api/quan-tri-ban-do/…
// (router chỉ có ở bản đầy đủ). Mọi chốt ở máy chủ; nút khóa ở đây chỉ để dễ nhìn.
// Nơi làm = Máy chủ trung tâm (bản web / app Windows — 18/11/2026, thay màn BoBanDoTrungTam.vue chỉ có Đưa .dgn lên + Đọc ở máy thợ):
// CÙNG màn hình, nguồn là máy chủ trung tâm (nguon.ts, prop diaBanId — khe #trung-tam của KhungNoiLam): đủ Thêm / Sửa / Đặt bộ chính /
// Bỏ bộ (cất mềm), ô Số tờ, ba nút Đọc, Xóa tờ không rõ nguồn; tải .dgn lên = đưa lên máy chủ rồi xếp đọc ở máy thợ; khối Lần đọc thay
// bằng bảng Việc đọc bản đồ (ViecMayTho: trạng thái, Hủy, Nhật ký — Chỉ cảnh báo & lỗi / đầy đủ, ⬇ Tải log). Không có bố cục phẳng cũ.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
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
import { cauTienDo, dangMo, moTa, type TienDoDua, type ViecTho } from '../may_tho/may-tho'
import ViecMayTho from '../may_tho/ViecMayTho.vue'
import { KHONG_XA, nhanDocChon, soToTay, type BangFile, type DongFile } from './bo-ban-do'
import { nguonBoBanDo, type KieuDoc } from './nguon'

const API = '/api/quan-tri-ban-do'
interface LoiDoc { ten: string; ly_do: string; goi_y: string }
interface TtDoc {
  tinh_trang: 'ranh' | 'ngam' | 'dang_doc' | 'xong'; bo?: string; ten_bo?: string; file?: string[] | null; da_chay?: string; log?: DongLog[]
  dai_pha?: string; cau?: string; ti_le?: number | null; muc?: 'success' | 'warning' | 'error'; loi?: LoiDoc[]; loi_them?: number; luu_kho?: string
  chi_tiet?: Record<string, unknown>[]; cung_dia_ban?: boolean; dia_ban?: string
}

const props = defineProps<{ diaBanId?: number }>()
const emit = defineEmits<{ doi: [] }>()
const ng = nguonBoBanDo(props.diaBanId)
const TT = ng.trungTam                                           // máy chủ trung tâm: đọc ở máy thợ

// ---- tổng quan (bộ, số tờ) + số file .dgn của từng bộ
const tq = ref<TongQuan | null>(null)
const soDgn = ref<Record<string, number>>({})
const loiNap = ref('')
async function nap() {
  try {
    const [t, s] = await Promise.all([ng.tongQuan(), ng.soDgn()])
    tq.value = t
    soDgn.value = s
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
// máy chủ trung tâm: việc đọc bản đồ của địa bàn đang chờ / chạy ở máy thợ (bảng Việc đọc bản đồ báo sau mỗi lượt hỏi)
const viecDoc = ref<ViecTho[]>([])
const dangDoc = computed(() => (TT ? viecDoc.value.some(dangMo)
  : !!tq.value?.dang_doc || tt.value?.tinh_trang === 'dang_doc' || tt.value?.tinh_trang === 'ngam'))
const maBo = ref('')
const boDang = computed(() => dsBo.value.find(b => b.ma === maBo.value))
watch(dsBo, d => { if (!d.some(b => b.ma === maBo.value)) maBo.value = chinh.value ?? d[0]?.ma ?? '' }, { immediate: true })

// bảng dùng chung (13/11/2026): STT, sắp xếp; bộ chính ghim đầu bảng, bộ đang mở tô nền
const COT_BO: Cot<BoTq>[] = [
  { khoa: 'bo', nhan: 'Bộ bản đồ', giaTri: b => b.ten },
  { khoa: 'xa_cu', nhan: 'Thuộc xã cũ' },
  { khoa: 'so_dgn', nhan: 'File .dgn', so: true, giaTri: b => soDgn.value[b.ma] },
  { khoa: 'so_to', nhan: 'Tờ đã đọc', so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

// ---- bảng file của bộ đang mở
const bang = ref<BangFile | null>(null)
const loiBang = ref('')
const chonFile = ref<string[]>([])
async function napBang() {
  if (!maBo.value) { bang.value = null; return }
  try {
    const b = await ng.bangFile(maBo.value)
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
// bảng dùng chung (13/11/2026): STT, cột chọn dòng (chonFile), sắp xếp, tìm, lọc Trạng thái, phân trang; lỗi của file hiện ở dòng mở
// rộng (mũi tên đầu dòng — chỉ dòng có lỗi)
const COT_FILE: Cot<DongFile>[] = [
  { khoa: 'ten', nhan: 'File' },
  { khoa: 'trang_thai', nhan: 'Trạng thái', loc: 'chon' },
  { khoa: 'to', nhan: 'Tờ' },
  { khoa: 'thua', nhan: 'Thửa', so: true },
  { khoa: 'doc_luc', nhan: 'Đọc lúc' },
  { khoa: 'dung_luong', nhan: 'Dung lượng', khongSap: true, lop: 'text-right tabular-nums' },
  { khoa: 'sua_luc', nhan: 'File sửa lúc' },
]

// ---- trạng thái lần đọc (3 giây / lần khi đang đọc; việc vừa xong → đọc lại cả mục và báo trang)
const tt = ref<TtDoc | null>(null)
const logDayDu = ref(false)
let hen: ReturnType<typeof setTimeout> | null = null
let daRoi = false                                                // rời trang Quản trị giữa lúc đang đọc: không hỏi tiếp
async function napDoc() {
  if (hen) clearTimeout(hen)
  if (daRoi || TT) return                                        // máy chủ trung tâm: bảng Việc đọc bản đồ tự hỏi
  try {
    const d = await api.get<TtDoc>(`${API}/doc`, logDayDu.value ? { day_du: 1 } : undefined)
    if (daRoi) return
    tt.value = d
  } catch { /* lần sau */ }
  if (!daRoi && (tt.value?.tinh_trang === 'dang_doc' || tt.value?.tinh_trang === 'ngam')) hen = setTimeout(napDoc, 3000)
}
watch(logDayDu, () => { void napDoc() })
if (!TT) useViec(() => { void napDoc(); doi() })
void napDoc()
// máy chủ trung tâm: bảng Việc đọc bản đồ (đọc lại ngay khi trang vừa xếp việc — lanNap) và việc vừa xong thì đọc lại mục
const lanNap = ref(0)
function sauViec() {
  thongBao('Máy thợ đã đọc xong bản đồ', 'success')
  doi()
}
async function sauXep(viec?: ViecTho) {
  if (TT) {
    lanNap.value++
    if (viec) thongBao(`Đã xếp ${moTa(viec)} cho máy thợ`, 'success')
  } else {
    await capNhatViec()
    await napDoc()
  }
}
onBeforeUnmount(() => { daRoi = true; if (hen) clearTimeout(hen) })
watch(() => tq.value?.dang_doc, d => { if (d) void napDoc() })

const canhBaoDung = computed(() => (KHO.value ? 'Tờ đã đọc xong vẫn lên kho, tờ đang đọc dở phải đọc lại.'
  : 'Tờ đã đọc xong vẫn giữ, tờ đang đọc dở phải đọc lại.'))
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
  { khoa: 'co_so', nhan: 'Có số thửa', so: true }, { khoa: 'to_ghi', nhan: 'Tờ ghi', so: true, goiY: 'Tổng số thửa ghi dưới khung tờ' },
  // Thửa = Tờ ghi − Thiếu số + Số mới + Không số + Trùng (xuat_ban_do.lech_so_ghi)
  { khoa: 'thieu', nhan: 'Thiếu số', so: true, goiY: 'Số trong 1…Tờ ghi không có thửa nào' },
  { khoa: 'so_moi', nhan: 'Số mới', so: true, goiY: 'Số thửa ngoài 1…Tờ ghi' },
  { khoa: 'khong_so', nhan: 'Không số', so: true, goiY: 'Thửa không có nhãn số thửa' },
  { khoa: 'trung', nhan: 'Trùng số', so: true, goiY: 'Một số thửa nằm ở nhiều thửa' },
  { khoa: 'canh_bao', nhan: 'Cảnh báo', so: true },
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
      const kq = await ng.taoBo(h.ten, h.mau)
      maBo.value = kq.ma
      thongBao(`Đã thêm bộ "${h.ten.trim()}".`, 'success')
    } else {
      // xã cũ chỉ gửi khi đổi: bộ chưa ghi xã cũ đang nhận theo tên, lưu tên / màu không được ghi cứng xã cũ đó vào bo_ban_do.json
      await ng.suaBo({ ma: h.ma, ten: h.ten, mau: h.mau, ...(xaGui.value !== (boSua.value?.xa_cu ?? '') ? { xa_cu: xaGui.value } : {}) })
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
  await ng.datChinh(b.ma)
  thongBao(`Đã đặt "${b.ten}" làm bộ chính.`, 'success')
  doi()
})

// ---- bỏ bộ (hỏi lại trước khi làm; chế độ kho: quản trị xóa trên Drive)
const canBo = ref<BoTq | null>(null)
const moBo = computed({ get: () => !!canBo.value, set: m => { if (!m) canBo.value = null } })
const lyDoKhongBo = (b: BoTq) => (KHO.value ? 'Xóa bộ trên kho: làm trên Drive.'
  : b.ma === chinh.value && dsBo.value.length > 1 ? 'Đặt bộ khác làm bộ chính trước.' : '')
const boBo = useHanhDong(async () => {
  const b = canBo.value
  if (!b) return
  const kq = await ng.boBo(b.ma)
  canBo.value = null
  if (maBo.value === b.ma) maBo.value = kq.chinh ?? ''
  thongBao(`Đã bỏ bộ "${b.ten}".`, 'success', 10)
  doi()
})
const docLaiKho = useHanhDong(async () => { await api.post(`${API}/doc-lai-kho`); doi(); await napBang() })

// ---- tải lên + đọc
const soTo = ref('')
const tepChon = ref<File[] | null>(null)
const loiDoc = ref('')
const tinDoc = ref('')
const tien = ref<TienDoDua | null>(null)                        // máy chủ trung tâm: tiến độ đưa .dgn lên (băm, tải phần máy chủ chưa có)
const taiLen = useHanhDong(async (ds: File[]) => {
  loiDoc.value = ''
  tinDoc.value = ''
  try {
    const kq = await ng.taiLen(maBo.value, soTo.value, ds, t => { tien.value = t })
    loiDoc.value = kq.loi
    tinDoc.value = kq.tin
    if (kq.dung_so_to) soTo.value = ''
    if (kq.da_chay_doc) await sauXep()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiDoc.value = e.loi
  } finally {
    tepChon.value = null
    tien.value = null
    await nap()
    await napDoc()
  }
}, { imLang: true })
watch(tepChon, ds => { if (ds?.length) void taiLen.chay([...ds]) })
const nhanTai = computed(() => `Tải file .dgn ${KHO.value ? 'lên kho ' : TT ? 'lên máy chủ ' : ''}vào bộ "${boDang.value?.ten ?? ''}"`)
const goiYTai = computed(() => (TT ? 'Chọn là đưa lên rồi đọc ở máy thợ; file cùng tên bị thay.'
  : tq.value?.doc_duoc ? 'Chọn là đọc ngay; file cùng tên bị thay.' : 'Chỉ lưu file, không đọc; file cùng tên bị thay.'))
const cauDangTai = computed(() => (TT ? cauTienDo(tien.value) || 'Đang đưa file .dgn lên máy chủ…'
  : KHO.value ? 'Đang tải file .dgn lên kho…' : 'Đang lưu file .dgn…'))
const GOI_Y_SO_TO = 'Bỏ trống = lấy số trong tên file. Chỉ áp khi tải lên hoặc đọc lại đúng 1 file.'

const toTay = computed(() => soToTay(soTo.value, chonFile.value, bang.value?.file ?? []))
const doc = useHanhDong(async (kieu: KieuDoc) => {
  loiDoc.value = ''
  tinDoc.value = ''
  try {
    const kq = await ng.doc(maBo.value, kieu, kieu === 'chon' ? chonFile.value : [], kieu === 'chon' ? soTo.value : '')
    if (kq.dung_so_to) soTo.value = ''                // số tờ đã dùng: xóa ô, không áp nhầm lần đọc sau (lỗi thì giữ)
    await sauXep(kq.viec)
    await napBang()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiDoc.value = e.loi
  }
}, { imLang: true })

// ---- tờ không rõ nguồn
const lyDoKhongRo = computed(() => (KHO.value ? 'file .dgn đã đổi tên / không còn trên kho'
  : TT ? 'file .dgn đã đổi tên / không có trên máy chủ' : 'file .dgn đã bị xóa / đổi tên'))
const loiXoa = ref('')
async function xoaKhongRo() {
  loiXoa.value = ''
  try {
    const kq = await ng.xoaKhongRo(maBo.value, bang.value?.khong_ro.length ?? 0)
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
        <HopThongBao muc="warning" :cau="`Bản đồ chưa chia bộ (${tq.phang.so_dgn} file .dgn, ${tq.phang.so_to} tờ). Bấm để chuyển toàn bộ vào bộ &quot;${tq.phang.ten_bo}&quot;.`" />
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
              <UTooltip text="Đọc lại kho">
                <UButton label="Đọc lại kho" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" size="sm" :loading="docLaiKho.dang.value" @click="docLaiKho.chay()" />
              </UTooltip>
              <UButton v-if="bang?.link" label="Mở trên Drive" :to="bang.link" target="_blank" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" size="sm" />
            </template>
            <UButton label="Thêm bộ" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangDoc" @click="moThem" />
          </div>
          <BangDuLieu v-if="dsBo.length" :cot="COT_BO" :dong="dsBo" khoa-dong="ma" :nhan-dong="b => b.ten" :ghim="b => b.ma === chinh"
                      :lop-dong="b => (b.ma === maBo ? 'gtdd-qt-dang-lam' : '')">
            <template #o-bo="{ dong }">
              <div class="flex items-center gap-2">
                <span class="gtdd-bbd-mau" :style="{ background: dong.mau }" :title="`Màu viền: ${dong.mau}`" />
                <span class="font-medium">{{ dong.ten }}</span>
                <UBadge v-if="dong.ma === chinh" label="Bộ chính" color="neutral" variant="subtle" size="sm"
                        title="Bộ tô màu và quy chủ trên trang Bản đồ" />
              </div>
            </template>
            <template #o-xa_cu="{ dong }">
              <span v-if="dong.xa_cu">{{ dong.xa_cu }}</span>
              <span v-else class="text-[var(--gtdd-chu-phu)]">—</span>
            </template>
            <template #o-so_dgn="{ dong }">{{ soDgn[dong.ma] ?? '' }}</template>
            <template #o-thao_tac="{ dong }">
              <div class="flex items-center justify-end gap-1 whitespace-nowrap">
                <UButton label="File .dgn" :icon="bieuTuong('folder_open')" color="neutral" :variant="dong.ma === maBo ? 'soft' : 'outline'" size="xs"
                         :aria-label="`Mở file .dgn của bộ ${dong.ten}`" @click="maBo = dong.ma" />
                <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangDoc"
                         :aria-label="`Sửa bộ ${dong.ten}`" @click="moSua(dong)" />
                <UButton v-if="dong.ma !== chinh" label="Đặt bộ chính" color="neutral" variant="outline" size="xs" :disabled="dangDoc"
                         :loading="datChinh.dang.value" :aria-label="`Đặt bộ ${dong.ten} làm bộ chính`" @click="datChinh.chay(dong)" />
                <UTooltip :text="lyDoKhongBo(dong)" :disabled="!lyDoKhongBo(dong)">
                  <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="outline" size="xs" :disabled="dangDoc || !!lyDoKhongBo(dong)"
                           :aria-label="`Bỏ bộ ${dong.ten}`" @click="canBo = dong" />
                </UTooltip>
              </div>
            </template>
          </BangDuLieu>
          <UEmpty v-else :icon="bieuTuong('map')" title="Chưa có bộ bản đồ nào"
                  description="Bấm Thêm bộ rồi tải file .dgn vào bộ." variant="naked" />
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
                       cau="Đang có lần đọc bản đồ ngầm — chờ xong mới đọc, bỏ bộ hay tải .dgn được." />
          <template v-else-if="tt.tinh_trang === 'xong'">
            <HopThongBao :muc="tt.muc" :cau="(tt.cung_dia_ban ? '' : `Địa bàn ${tt.dia_ban}: `) + (tt.cau ?? '')" />
            <ul v-if="tt.loi?.length" class="list-disc pl-6 text-sm">
              <li v-for="(l, i) in tt.loi" :key="i"><b>{{ l.ten }}</b>: {{ l.ly_do }}<template v-if="l.goi_y"> — <i>cách xử lý:</i> {{ l.goi_y }}</template></li>
            </ul>
            <p v-if="tt.loi_them" class="text-sm text-[var(--gtdd-chu-phu)]">… và {{ tt.loi_them }} lỗi nữa (xem log).</p>
            <HopThongBao v-if="tt.luu_kho" muc="warning" :cau="`Lưu lên kho: ${tt.luu_kho} — xem log.`" />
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
        <!-- máy chủ trung tâm: đọc là việc ở máy thợ — trạng thái, Hủy, Nhật ký (Chỉ cảnh báo & lỗi / đầy đủ, ⬇ Tải log) -->
        <section v-if="TT && diaBanId != null" class="gtdd-qt-the">
          <ViecMayTho :dia-ban-id="diaBanId" :loai="['doc_ban_do']" :lan-nap="lanNap" tieu-de="Việc đọc bản đồ"
                      trong="Chưa có việc đọc bản đồ nào — chọn file .dgn ở dưới rồi bấm Đọc; máy thợ đang chạy sẽ nhận."
                      @xong="sauViec" @ds="d => { viecDoc = d }" />
        </section>

        <!-- file .dgn của bộ đang mở -->
        <section v-if="boDang" class="gtdd-qt-the">
          <h2 class="font-semibold">File .dgn của bộ "{{ boDang.ten }}"</h2>
          <!-- tải lên + số tờ: căn đầu vì ô tải cao hơn ô nhập -->
          <div class="grid grid-cols-4 items-start gap-3">
            <UFileUpload v-model="tepChon" multiple accept=".dgn" :preview="false" :label="nhanTai" :description="goiYTai" :icon="bieuTuong('tai_len')"
                         :disabled="dangDoc || taiLen.dang.value" class="col-span-3" :ui="{ base: 'min-h-24' }" />
            <UFormField label="Số tờ (tùy chọn)">
              <template #hint><UTooltip :text="GOI_Y_SO_TO"><UIcon :name="bieuTuong('help')" class="size-4 cursor-help" /></UTooltip></template>
              <UInput v-model="soTo" :disabled="dangDoc" class="w-full" />
            </UFormField>
          </div>
          <p v-if="taiLen.dang.value" class="text-sm">{{ cauDangTai }}</p>
          <HopThongBao v-if="!tq.doc_duoc" muc="info" :cau="`${tq.ly_do_khong_doc}. Tải .dgn lên chỉ lưu file, đọc ở máy Windows.`" />
          <HopThongBao v-if="loiDoc" muc="error" :cau="loiDoc" />
          <HopThongBao v-if="tinDoc" muc="info" :cau="tinDoc" />

          <HopThongBao v-if="loiBang" muc="error" :cau="loiBang" />
          <template v-else-if="bang">
            <template v-if="bang.file.length">
              <BangDuLieu v-model:chon="chonFile" :cot="COT_FILE" :dong="bang.file" khoa-dong="ten" :nhan-dong="f => f.ten" :cao="420"
                          :mo-rong-duoc="f => !!f.loi">
                <template #o-trang_thai="{ dong }">
                  {{ dong.trang_thai }}<UBadge v-if="dong.loi" label="có lỗi" color="error" variant="subtle" size="sm" class="ml-2" />
                </template>
                <template #mo-rong="{ dong }"><p class="px-3 py-1 text-sm whitespace-normal text-[var(--ui-error)]">{{ dong.loi }}</p></template>
              </BangDuLieu>
              <div class="flex flex-wrap items-center gap-2">
                <UTooltip text="File chưa đọc, đã sửa hoặc lỗi">
                  <UButton :label="`Đọc ${bang.can_doc.length} file cần đọc`" color="primary" :icon="bieuTuong('chay')" :loading="doc.dang.value"
                           :disabled="dangDoc || !bang.can_doc.length || !tq.doc_duoc" @click="doc.chay('can_doc')" />
                </UTooltip>
                <UTooltip text="Chọn đúng 1 file thì áp cả ô Số tờ">
                  <UButton :label="nhanDocChon(chonFile.length, toTay)" color="neutral" variant="outline" :disabled="dangDoc || !chonFile.length || !tq.doc_duoc" @click="doc.chay('chon')" />
                </UTooltip>
                <!-- đứng cạnh nút chính nên dễ bấm nhầm — đọc đè mọi tờ chỉ chạy sau bước xác nhận -->
                <ConfirmPopover nhan-nut="Đọc lại tất cả" :xac-nhan="`Xác nhận đọc lại ${bang.file.length} file`" :khoa="dangDoc || !tq.doc_duoc"
                                canh-bao="Đọc lại mọi file của bộ, ghi đè tờ đã có." :hanh-dong="() => doc.chay('tat_ca')" />
              </div>
            </template>
            <UEmpty v-else :icon="bieuTuong('inbox')" :title="`Bộ &quot;${bang.ten}&quot; chưa có file .dgn nào${KHO ? ' trên kho' : TT ? ' trên máy chủ' : ''}`"
                    description="Tải lên ở trên." variant="naked" size="sm" />

            <!-- tờ không rõ nguồn -->
            <template v-if="bang.khong_ro.length">
              <p class="text-sm"><b>{{ bang.khong_ro.length }} tờ không rõ nguồn</b> ({{ lyDoKhongRo }}):
                {{ bang.khong_ro.slice(0, 20).map(t => `${t.to} (${t.nguon})`).join(', ') }}{{ bang.khong_ro.length > 20 ? ' …' : '' }}</p>
              <div v-if="!KHO">
                <ConfirmPopover :nhan-nut="`Xóa ${bang.khong_ro.length} tờ không rõ nguồn`" xac-nhan="Xóa hẳn" :khoa="dangDoc"
                                mo-ta="Xóa dữ liệu của các tờ này. Không hoàn tác được." :hanh-dong="xoaKhongRo" />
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
          <UFormField :label="hop.ma === null ? 'Tên bộ (ví dụ Vũ Xá)' : 'Tên hiển thị của bộ'">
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
                      help="Số tờ của bộ được quy đổi sang tờ sau sáp nhập.">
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
        <p v-if="canBo && TT" class="text-sm">
          Bỏ bộ <strong>{{ canBo.ten }}</strong>: bộ không còn hiện; file .dgn của bộ được cất sang thư mục cũ trên máy chủ và
          {{ canBo.so_to }} tờ đã đọc được giữ lại (không xóa gì).
        </p>
        <p v-else-if="canBo" class="text-sm">
          Bỏ bộ <strong>{{ canBo.ten }}</strong>: file .dgn của bộ được cất sang thư mục cũ (không xóa) và {{ canBo.so_to }} tờ đã đọc
          bị bỏ (đọc lại được từ .dgn).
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
