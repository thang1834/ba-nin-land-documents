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
import { CAO_KHUNG_420 } from '../../kich-thuoc'
import { SO_MUC_CHI_TIET } from '../../gioi-han'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { MAU_BO_PHU_MAC_DINH } from '../../mau-du-lieu'
import type { BoTq, TongQuan } from '../ban_do/tong-quan'
import type { Cot } from '../chung/bang'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import { cauTienDo, dangMo, moTa, type TienDoDua, type ViecTho } from '../may_tho/may-tho'
import ViecMayTho from '../may_tho/ViecMayTho.vue'
import { KHONG_XA, nhanDocChon, nhanLoiFile, nhanToFile, nhanTrangThaiFile, soToTay, type BangFile, type DongFile, nhanLoiFileDgn } from './bo-ban-do'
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
    loiNap.value = e instanceof LoiApi ? e.loi : chu('bbd.loi_nap')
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
// việc đọc bản đồ của địa bàn đang chờ / chạy ở máy thợ (bảng Việc đọc bản đồ báo sau mỗi lượt hỏi)
const viecDoc = ref<ViecTho[]>([])
const dangDoc = computed(() => viecDoc.value.some(dangMo))
// bộ đang mở ở hộp File .dgn ('' = hộp đóng); bộ vừa bỏ / không còn trong danh sách thì đóng hộp
const maBo = ref('')
const boDang = computed(() => dsBo.value.find(b => b.ma === maBo.value))
const moFile = computed({ get: () => !!boDang.value, set: m => { if (!m) maBo.value = '' } })
watch(dsBo, d => { if (!d.some(b => b.ma === maBo.value)) maBo.value = '' })

// bảng dùng chung (13/11/2026): STT, sắp xếp; bộ chính ghim đầu bảng
const COT_BO = computed<Cot<BoTq>[]>(() => [
  { khoa: 'bo', nhan: chu('bbd.cot_bo'), giaTri: b => b.ten },
  { khoa: 'xa_cu', nhan: chu('bbd.cot_xa_cu') },
  { khoa: 'so_dgn', nhan: chu('bbd.file_dgn'), so: true, giaTri: b => soDgn.value[b.ma] },
  { khoa: 'so_to', nhan: chu('bbd.cot_to_da_doc'), so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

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
const COT_FILE = computed<Cot<DongFile>[]>(() => [
  { khoa: 'ten', nhan: chu('bbd.cot_file') },
  { khoa: 'trang_thai', nhan: chu('bbd.cot_trang_thai'), loc: 'chon', giaTri: f => nhanTrangThaiFile(f.trang_thai) },
  { khoa: 'to', nhan: chu('bbd.cot_to'), giaTri: f => nhanToFile(f.to) },
  { khoa: 'thua', nhan: chu('bbd.cot_thua'), so: true },
  { khoa: 'doc_luc', nhan: chu('bbd.cot_doc_luc') },
  { khoa: 'dung_luong', nhan: chu('bbd.cot_dung_luong'), khongSap: true, lop: 'text-right tabular-nums' },
  { khoa: 'sua_luc', nhan: chu('bbd.cot_sua_luc') },
])

// bảng Việc đọc bản đồ (đọc lại ngay khi trang vừa xếp việc — lanNap) và việc vừa xong thì đọc lại mục
const lanNap = ref(0)
function sauViec() {
  thongBao(chu('bbd.doc_xong'), 'success')
  doi()
}
function sauXep(viec?: ViecTho) {
  lanNap.value++
  if (viec) thongBao(chu('bbd.da_xep', { viec: moTa(viec) }), 'success')
}

// ---- hộp Thêm bộ / Sửa bộ (tên, màu viền, xã cũ)
const hop = ref<{ ma: string | null; ten: string; mau: string; xa_cu: string } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: m => { if (!m) hop.value = null } })
const loiHop = ref('')
const boSua = computed(() => dsBo.value.find(b => b.ma === hop.value?.ma))
const lcXa = computed(() => [{ value: KHONG_XA, label: chu('bbd.khong_xa') }, ...(tq.value?.xa_cu ?? []).map(x => ({ value: x, label: x }))])
function moThem() {
  loiHop.value = ''
  hop.value = { ma: null, ten: tq.value?.goi_y_bo?.ten ?? '', mau: tq.value?.goi_y_bo?.mau ?? MAU_BO_PHU_MAC_DINH, xa_cu: KHONG_XA }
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
      thongBao(chu('bbd.da_them', { ten: h.ten.trim() }), 'success')
    } else {
      // xã cũ chỉ gửi khi đổi: bộ chưa ghi xã cũ đang nhận theo tên, lưu tên / màu không được ghi cứng xã cũ đó vào bo_ban_do.json
      await ng.suaBo({ ma: h.ma, ten: h.ten, mau: h.mau, ...(xaGui.value !== (boSua.value?.xa_cu ?? '') ? { xa_cu: xaGui.value } : {}) })
      thongBao(chu('bbd.da_luu', { ten: h.ten.trim() }), 'success')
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
  thongBao(chu('bbd.da_dat_chinh', { ten: b.ten }), 'success')
  doi()
})

// ---- bỏ bộ (hỏi lại trước khi làm)
const canBo = ref<BoTq | null>(null)
const moBo = computed({ get: () => !!canBo.value, set: m => { if (!m) canBo.value = null } })
const lyDoKhongBo = (b: BoTq) => (b.ma === chinh.value && dsBo.value.length > 1 ? chu('bbd.ly_do_khong_bo') : '')
const boBo = useHanhDong(async () => {
  const b = canBo.value
  if (!b) return
  await ng.boBo(b.ma)
  canBo.value = null
  if (maBo.value === b.ma) maBo.value = ''
  thongBao(chu('bbd.da_bo', { ten: b.ten }), 'success', 10)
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
const nhanTai = computed(() => chu('bbd.nhan_tai', { ten: boDang.value?.ten ?? '' }))
const goiYTai = computed(() => chu('bbd.goi_y_tai'))
const cauDangTai = computed(() => cauTienDo(tien.value) || chu('bbd.dang_tai'))
const GOI_Y_SO_TO = computed(() => chu('bbd.goi_y_so_to'))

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
const LY_DO_KHONG_RO = computed(() => chu('bbd.ly_do_khong_ro'))
const loiXoa = ref('')
async function xoaKhongRo() {
  loiXoa.value = ''
  try {
    const kq = await ng.xoaKhongRo(maBo.value, bang.value?.khong_ro.length ?? 0)
    thongBao(chu('bbd.da_xoa_khong_ro', { n: kq.da_xoa.length }), 'success')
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
      <section class="gtdd-qt-the" :aria-label="chu('bbd.aria_cac_bo')">
        <BangDuLieu :cot="COT_BO" :dong="dsBo" khoa-dong="ma" :nhan-dong="b => b.ten" :ghim="b => b.ma === chinh">
          <template #o-bo="{ dong }">
            <div class="flex items-center gap-2">
              <UTooltip :text="chu('bbd.mau_vien', { mau: dong.mau })"><span class="gtdd-bbd-mau" :style="{ background: dong.mau }" /></UTooltip>
              <span class="font-medium">{{ dong.ten }}</span>
              <UTooltip v-if="dong.ma === chinh" :text="chu('bbd.bo_chinh_goi_y')">
                <UBadge :label="chu('bbd.bo_chinh')" color="neutral" variant="subtle" size="sm" />
              </UTooltip>
            </div>
          </template>
          <template #o-xa_cu="{ dong }">
            <span v-if="dong.xa_cu">{{ dong.xa_cu }}</span>
            <span v-else class="text-[var(--gtdd-chu-phu)]">—</span>
          </template>
          <template #o-so_dgn="{ dong }">{{ soDgn[dong.ma] ?? '' }}</template>
          <template #o-thao_tac="{ dong }">
            <div class="flex items-center justify-end gap-1 whitespace-nowrap">
              <UButton :label="chu('bbd.file_dgn')" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" size="xs"
                       :aria-label="chu('bbd.aria_mo_file', { ten: dong.ten })" @click="maBo = dong.ma" />
              <UButton :label="chu('bbd.sua')" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangDoc"
                       :aria-label="chu('bbd.aria_sua', { ten: dong.ten })" @click="moSua(dong)" />
              <UButton v-if="dong.ma !== chinh" :label="chu('bbd.dat_bo_chinh')" color="neutral" variant="outline" size="xs" :disabled="dangDoc"
                       :loading="datChinh.dang.value" :aria-label="chu('bbd.aria_dat_chinh', { ten: dong.ten })" @click="datChinh.chay(dong)" />
              <UTooltip :text="lyDoKhongBo(dong)" :disabled="!lyDoKhongBo(dong)">
                <UButton :label="chu('bbd.bo')" :icon="bieuTuong('delete')" color="neutral" variant="outline" size="xs" :disabled="dangDoc || !!lyDoKhongBo(dong)"
                         :aria-label="chu('bbd.aria_bo', { ten: dong.ten })" @click="canBo = dong" />
              </UTooltip>
            </div>
          </template>
          <template #cong-cu>
            <UBadge v-if="dangDoc" :label="chu('bbd.dang_doc')" color="warning" variant="subtle" size="sm" />
            <UTooltip :text="chu('bbd.them_bo')">
              <UButton :icon="bieuTuong('add')" color="primary" size="sm" :aria-label="chu('bbd.them_bo')" :disabled="dangDoc" @click="moThem" />
            </UTooltip>
          </template>
          <template #trong>
            <UEmpty :icon="bieuTuong('map')" :title="chu('bbd.trong_tieu_de')" :description="chu('bbd.trong_mo_ta')" variant="naked"
                    size="sm" />
          </template>
        </BangDuLieu>
      </section>

      <!-- đọc là việc ở máy thợ — trạng thái, Hủy, Nhật ký (Chỉ cảnh báo & lỗi / đầy đủ, ⬇ Tải log) -->
      <section class="gtdd-qt-the">
        <ViecMayTho :dia-ban-id="diaBanId" :loai="['doc_ban_do']" :lan-nap="lanNap" :tieu-de="chu('vmt.doc_ban_do_tieu_de')"
                    :trong="chu('vmt.doc_ban_do_trong')"
                    @xong="sauViec" @ds="d => { viecDoc = d }" />
      </section>
    </template>

    <!-- hộp File .dgn của bộ (27/11/2026 — trước là khối dưới trang): tải lên, bảng file / tờ, ba nút Đọc, tờ không rõ nguồn -->
    <UModal v-model:open="moFile" :title="chu('bbd.hop_file_tieu_de', { ten: boDang?.ten ?? '' })" :ui="{ content: 'max-w-6xl w-[var(--gtdd-hop-thoai-rong)]' }">
      <template #body>
        <div v-if="boDang && tq" class="flex flex-col gap-4">
          <HopThongBao v-if="dangDoc" muc="info" :cau="chu('bbd.dang_doc_cau')" />
          <!-- tải lên + số tờ: căn đầu vì ô tải cao hơn ô nhập -->
          <div class="grid grid-cols-4 items-start gap-3">
            <UFileUpload v-model="tepChon" multiple accept=".dgn" :preview="false" :label="nhanTai" :description="goiYTai" :icon="bieuTuong('tai_len')"
                         :disabled="dangDoc || taiLen.dang.value" class="col-span-3" :ui="{ base: 'min-h-24' }" />
            <UFormField :label="chu('bbd.so_to_tuy_chon')">
              <template #hint><UTooltip :text="GOI_Y_SO_TO"><UIcon :name="bieuTuong('help')" class="size-4 cursor-help" /></UTooltip></template>
              <UInput v-model="soTo" :disabled="dangDoc" class="w-full" />
            </UFormField>
          </div>
          <p v-if="taiLen.dang.value" class="text-sm">{{ cauDangTai }}</p>
          <HopThongBao v-if="!tq.doc_duoc" muc="info" :cau="chu('bbd.khong_doc_duoc_sau', { ly_do: tq.ly_do_khong_doc })" />
          <HopThongBao v-if="loiDoc" muc="error" :cau="loiDoc" />
          <HopThongBao v-if="tinDoc" muc="info" :cau="tinDoc" />

          <HopThongBao v-if="loiBang" muc="error" :cau="loiBang" />
          <template v-else-if="bang">
            <template v-if="bang.file.length">
              <BangDuLieu v-model:chon="chonFile" :cot="COT_FILE" :dong="bang.file" khoa-dong="ten" :nhan-dong="f => f.ten" :cao="CAO_KHUNG_420"
                          :mo-rong-duoc="f => !!f.loi">
                <template #o-trang_thai="{ dong }">
                  {{ nhanTrangThaiFile(dong.trang_thai) }}<UBadge v-if="dong.loi" :label="chu('bbd.co_loi')" color="error" variant="subtle" size="sm" class="ml-2" />
                </template>
                <template #mo-rong="{ dong }"><p class="px-3 py-1 text-sm whitespace-normal text-[var(--ui-error)]">{{ nhanLoiFile(nhanLoiFileDDgn(dong.loi)) }}</p></template>
              </BangDuLieu>
              <div class="flex flex-wrap items-center gap-2">
                <UTooltip :text="chu('bbd.doc_can_doc_goi_y')">
                  <UButton :label="chu('bbd.doc_can_doc', { n: bang.can_doc.length })" color="primary" :icon="bieuTuong('chay')" :loading="doc.dang.value"
                           :disabled="dangDoc || !bang.can_doc.length || !tq.doc_duoc" @click="doc.chay('can_doc')" />
                </UTooltip>
                <UTooltip :text="chu('bbd.doc_chon_goi_y')">
                  <UButton :label="nhanDocChon(chonFile.length, toTay)" color="neutral" variant="outline" :disabled="dangDoc || !chonFile.length || !tq.doc_duoc" @click="doc.chay('chon')" />
                </UTooltip>
                <!-- đứng cạnh nút chính nên dễ bấm nhầm — đọc đè mọi tờ chỉ chạy sau bước xác nhận -->
                <ConfirmPopover :nhan-nut="chu('bbd.doc_lai_tat_ca')" :xac-nhan="chu('bbd.xac_nhan_doc_lai', { n: bang.file.length })" :khoa="dangDoc || !tq.doc_duoc"
                                :canh-bao="chu('bbd.canh_bao_doc_lai')" :hanh-dong="() => doc.chay('tat_ca')" />
              </div>
            </template>
            <UEmpty v-else :icon="bieuTuong('inbox')" :title="chu('bbd.trong_file_tieu_de', { ten: bang.ten })"
                    :description="chu('bbd.trong_file_mo_ta')" variant="naked" size="sm" />

            <!-- tờ không rõ nguồn -->
            <template v-if="bang.khong_ro.length">
              <p class="text-sm"><b>{{ chu('bbd.khong_ro', { n: bang.khong_ro.length }) }}</b> ({{ LY_DO_KHONG_RO }}):
                {{ bang.khong_ro.slice(0, SO_MUC_CHI_TIET).map(t => `${t.to} (${t.nguon})`).join(', ') }}{{ bang.khong_ro.length > SO_MUC_CHI_TIET ? ' …' : '' }}</p>
              <div>
                <ConfirmPopover :nhan-nut="chu('bbd.xoa_khong_ro', { n: bang.khong_ro.length })" :xac-nhan="chu('bbd.xoa_han')" :khoa="dangDoc"
                                :mo-ta="chu('bbd.xoa_khong_ro_mo_ta')" :hanh-dong="xoaKhongRo" />
              </div>
              <HopThongBao v-if="loiXoa" muc="warning" :cau="loiXoa" />
            </template>
          </template>
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moHop" :title="hop?.ma == null ? chu('bbd.them_bo_tieu_de') : chu('bbd.sua_bo_tieu_de', { ten: boSua?.ten ?? '' })" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="hop" class="flex flex-col gap-3">
          <UFormField :label="hop.ma === null ? chu('bbd.ten_bo_vi_du') : chu('bbd.ten_hien_thi')">
            <UInput v-model="hop.ten" class="w-full" />
          </UFormField>
          <UFormField :label="chu('bbd.mau_vien_so_sanh')">
            <UPopover>
              <UButton color="neutral" variant="outline" :label="hop.mau">
                <template #leading><span class="gtdd-bbd-mau" :style="{ background: hop.mau }" /></template>
              </UButton>
              <template #content><UColorPicker v-model="hop.mau" class="p-2" /></template>
            </UPopover>
          </UFormField>
          <UFormField v-if="hop.ma !== null && lcXa.length > 1" :label="chu('bbd.cot_xa_cu')">
            <USelect v-model="hop.xa_cu" :items="lcXa" class="w-full" />
          </UFormField>
          <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="hop?.ma == null ? chu('bbd.tao_bo') : chu('bbd.luu')" color="primary" class="flex-1 justify-center" :disabled="khoaLuu" :loading="luuBo.dang.value" @click="luuBo.chay()" />
          <UButton :label="chu('bbd.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="hop = null" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moBo" :title="chu('bbd.bo_bo_tieu_de')" :ui="{ content: 'max-w-md' }">
      <template #body>
        <p v-if="canBo" class="text-sm">
          {{ chu('bbd.bo_bo_truoc') }}<strong>{{ canBo.ten }}</strong>{{ chu('bbd.bo_bo_sau', { n: canBo.so_to }) }}
        </p>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="chu('bbd.bo_bo_nut')" color="primary" class="flex-1 justify-center" :disabled="dangDoc" :loading="boBo.dang.value" @click="boBo.chay()" />
          <UButton :label="chu('bbd.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="canBo = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>

<style scoped>
.gtdd-bbd-mau { display: inline-block; width: var(--gtdd-khoang-14); height: var(--gtdd-khoang-14); flex: var(--gtdd-khong-gian); border-radius: var(--gtdd-bo-goc-4); border: var(--gtdd-khoang-1) solid var(--gtdd-vien); }
</style>
