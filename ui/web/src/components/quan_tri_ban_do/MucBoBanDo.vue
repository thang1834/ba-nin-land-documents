<script setup lang="ts">
// Mục Bộ bản đồ của trang Quản trị (13/11/2026, người dùng: "chuyển phần quản lý bản đồ vào /quan_tri luôn", chốt CHỈ QUẢN TRỊ VIÊN và
// "bảng bộ kiểu quản trị") — đến hôm đó là tab Quản lý bản đồ của trang Bản đồ (components/ban_do/QuanLyBanDo.vue). Của địa bàn ĐANG LÀM:
//   Các bộ bản đồ: UTable CHỈ ĐỌC, mỗi bộ một dòng (màu viền + tên, xã cũ, số file .dgn, số tờ đã đọc, nhãn Bộ chính; dòng bộ và tiêu đề hộp
//     file không hiện đường dẫn thư mục — người dùng bỏ 13/11/2026); cột thao
//     tác: File .dgn (mở hộp file của bộ), Sửa (hộp: tên, màu viền, xã cũ), Đặt bộ chính, Bỏ (hộp hỏi lại; cất
//     .dgn sang thư mục cũ, giữ tờ đã đọc). Nút Thêm bộ mở hộp (tên điền sẵn xã cũ chưa có bộ).
//   Việc đọc bản đồ (bảng ViecMayTho: trạng thái, Hủy, Nhật ký — Chỉ cảnh báo & lỗi / đầy đủ, ⬇ Tải log): đọc là việc ở máy thợ.
//   Hộp File .dgn của bộ "<tên>" (UModal rộng — 27/11/2026, người dùng: "ấn vào button "File .dgn" thì mở modal hiển thị danh sách tờ bản
//     đồ ra. Cũng như việc upload thêm tờ bản đồ"; trước đó là khối dưới trang của bộ đang mở): tải lên (chọn là đưa lên máy chủ rồi xếp
//     đọc ở máy thợ), ô Số tờ, bảng file có ô chọn + ba nút Đọc, tờ không rõ nguồn + Xóa hẳn.
// Nguồn là máy chủ trung tâm (nguon.ts, prop diaBanId — KhungDiaBanTt; 18/11/2026): bộ / .dgn trên máy chủ (CSDL + cây tệp của địa bàn),
// Bỏ bộ = cất mềm. Mọi chốt ở máy chủ; nút khóa ở đây chỉ để dễ nhìn.
import { computed, ref, watch } from 'vue'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { BoTq, TongQuan } from '../ban_do/tong-quan'
import type { Cot } from '../chung/bang'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import { cauTienDo, dangMo, moTa, type TienDoDua, type ViecTho } from '../may_tho/may-tho'
import ViecMayTho from '../may_tho/ViecMayTho.vue'
import { KHONG_XA, nhanDocChon, soToTay, type BangFile, type DongFile } from './bo-ban-do'
import { nguonBoBanDo, type KieuDoc } from './nguon'

const props = defineProps<{ diaBanId: number }>()
const emit = defineEmits<{ doi: [] }>()
const ng = nguonBoBanDo(props.diaBanId)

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

const dsBo = computed(() => tq.value?.bo?.ds ?? [])
const chinh = computed(() => tq.value?.bo?.chinh ?? null)
const tongTo = computed(() => dsBo.value.reduce((a, b) => a + b.so_to, 0))
// việc đọc bản đồ của địa bàn đang chờ / chạy ở máy thợ (bảng Việc đọc bản đồ báo sau mỗi lượt hỏi)
const viecDoc = ref<ViecTho[]>([])
const dangDoc = computed(() => viecDoc.value.some(dangMo))
// bộ đang mở ở hộp File .dgn ('' = hộp đóng); bộ vừa bỏ / không còn trong danh sách thì đóng hộp
const maBo = ref('')
const boDang = computed(() => dsBo.value.find(b => b.ma === maBo.value))
const moFile = computed({ get: () => !!boDang.value, set: m => { if (!m) maBo.value = '' } })
watch(dsBo, d => { if (!d.some(b => b.ma === maBo.value)) maBo.value = '' })

// bảng dùng chung (13/11/2026): STT, sắp xếp; bộ chính ghim đầu bảng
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

// bảng Việc đọc bản đồ (đọc lại ngay khi trang vừa xếp việc — lanNap) và việc vừa xong thì đọc lại mục
const lanNap = ref(0)
function sauViec() {
  thongBao('Máy thợ đã đọc xong bản đồ', 'success')
  doi()
}
function sauXep(viec?: ViecTho) {
  lanNap.value++
  if (viec) thongBao(`Đã xếp ${moTa(viec)} cho máy thợ`, 'success')
}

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
      maBo.value = kq.ma                                // bộ mới: mở luôn hộp File .dgn để tải file vào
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

// ---- bỏ bộ (hỏi lại trước khi làm)
const canBo = ref<BoTq | null>(null)
const moBo = computed({ get: () => !!canBo.value, set: m => { if (!m) canBo.value = null } })
const lyDoKhongBo = (b: BoTq) => (b.ma === chinh.value && dsBo.value.length > 1 ? 'Đặt bộ khác làm bộ chính trước.' : '')
const boBo = useHanhDong(async () => {
  const b = canBo.value
  if (!b) return
  await ng.boBo(b.ma)
  canBo.value = null
  if (maBo.value === b.ma) maBo.value = ''
  thongBao(`Đã bỏ bộ "${b.ten}".`, 'success', 10)
  doi()
})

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
    if (kq.da_chay_doc) sauXep()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiDoc.value = e.loi
  } finally {
    tepChon.value = null
    tien.value = null
    await nap()
  }
}, { imLang: true })
watch(tepChon, ds => { if (ds?.length) void taiLen.chay([...ds]) })
const nhanTai = computed(() => `Tải file .dgn lên máy chủ vào bộ "${boDang.value?.ten ?? ''}"`)
const goiYTai = 'Chọn là đưa lên rồi đọc ở máy thợ; file cùng tên bị thay.'
const cauDangTai = computed(() => cauTienDo(tien.value) || 'Đang đưa file .dgn lên máy chủ…')
const GOI_Y_SO_TO = 'Bỏ trống = lấy số trong tên file. Chỉ áp khi tải lên hoặc đọc lại đúng 1 file.'

const toTay = computed(() => soToTay(soTo.value, chonFile.value, bang.value?.file ?? []))
const doc = useHanhDong(async (kieu: KieuDoc) => {
  loiDoc.value = ''
  tinDoc.value = ''
  try {
    const kq = await ng.doc(maBo.value, kieu, kieu === 'chon' ? chonFile.value : [], kieu === 'chon' ? soTo.value : '')
    if (kq.dung_so_to) soTo.value = ''                // số tờ đã dùng: xóa ô, không áp nhầm lần đọc sau (lỗi thì giữ)
    sauXep(kq.viec)
    await napBang()
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi') loiDoc.value = e.loi
  }
}, { imLang: true })

// ---- tờ không rõ nguồn
const LY_DO_KHONG_RO = 'file .dgn đã đổi tên / không có trên máy chủ'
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

</script>

<template>
  <div class="flex flex-col gap-4">
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <template v-if="tq">
      <!-- các bộ -->
      <section class="gtdd-qt-the">
        <div class="flex flex-wrap items-center gap-2">
          <h2 class="min-w-0 flex-1 font-semibold">
            Các bộ bản đồ
            <span class="text-sm font-normal text-[var(--gtdd-chu-phu)]">— {{ dsBo.length }} bộ, {{ tongTo }} tờ đã đọc{{ dangDoc ? ' · ĐANG ĐỌC' : '' }}</span>
          </h2>
          <UButton label="Thêm bộ" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangDoc" @click="moThem" />
        </div>
        <BangDuLieu v-if="dsBo.length" :cot="COT_BO" :dong="dsBo" khoa-dong="ma" :nhan-dong="b => b.ten" :ghim="b => b.ma === chinh">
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
              <UButton label="File .dgn" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" size="xs"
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

      <!-- đọc là việc ở máy thợ — trạng thái, Hủy, Nhật ký (Chỉ cảnh báo & lỗi / đầy đủ, ⬇ Tải log) -->
      <section class="gtdd-qt-the">
        <ViecMayTho :dia-ban-id="diaBanId" :loai="['doc_ban_do']" :lan-nap="lanNap" tieu-de="Việc đọc bản đồ"
                    trong="Chưa có việc đọc bản đồ nào — bấm File .dgn của một bộ rồi bấm Đọc; máy thợ đang chạy sẽ nhận."
                    @xong="sauViec" @ds="d => { viecDoc = d }" />
      </section>
    </template>

    <!-- hộp File .dgn của bộ (27/11/2026 — trước là khối dưới trang): tải lên, bảng file / tờ, ba nút Đọc, tờ không rõ nguồn -->
    <UModal v-model:open="moFile" :title="`File .dgn của bộ &quot;${boDang?.ten ?? ''}&quot;`" :ui="{ content: 'max-w-6xl w-[96vw]' }">
      <template #body>
        <div v-if="boDang && tq" class="flex flex-col gap-4">
          <HopThongBao v-if="dangDoc" muc="info" cau="Máy thợ đang đọc bản đồ — các nút mở lại khi đọc xong." />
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
            <UEmpty v-else :icon="bieuTuong('inbox')" :title="`Bộ &quot;${bang.ten}&quot; chưa có file .dgn nào trên máy chủ`"
                    description="Tải lên ở trên." variant="naked" size="sm" />

            <!-- tờ không rõ nguồn -->
            <template v-if="bang.khong_ro.length">
              <p class="text-sm"><b>{{ bang.khong_ro.length }} tờ không rõ nguồn</b> ({{ LY_DO_KHONG_RO }}):
                {{ bang.khong_ro.slice(0, 20).map(t => `${t.to} (${t.nguon})`).join(', ') }}{{ bang.khong_ro.length > 20 ? ' …' : '' }}</p>
              <div>
                <ConfirmPopover :nhan-nut="`Xóa ${bang.khong_ro.length} tờ không rõ nguồn`" xac-nhan="Xóa hẳn" :khoa="dangDoc"
                                mo-ta="Xóa dữ liệu của các tờ này. Không hoàn tác được." :hanh-dong="xoaKhongRo" />
              </div>
              <HopThongBao v-if="loiXoa" muc="warning" :cau="loiXoa" />
            </template>
          </template>
        </div>
      </template>
    </UModal>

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
        <p v-if="canBo" class="text-sm">
          Bỏ bộ <strong>{{ canBo.ten }}</strong>: bộ không còn hiện; file .dgn của bộ được cất sang thư mục cũ trên máy chủ và
          {{ canBo.so_to }} tờ đã đọc được giữ lại (không xóa gì).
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
