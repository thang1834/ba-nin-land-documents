<script setup lang="ts">
// Mục Nhật ký của máy chủ trung tâm ở trang Quản trị (chỉ quản trị viên — máy chủ tự kiểm): 15 dòng mới nhất (giờ Việt Nam, Gmail + số máy,
// địa bàn, nguồn, việc đã làm), nút Xem cũ hơn tải tiếp theo cỡ trang đang chọn trước dòng cuối đang có. 23/11/2026 (người dùng: "Lên Plan thực hiện phần
// auditlog luôn"): hàng lọc theo người, địa bàn, loại, việc, nguồn, mã, ngày; bấm dòng mở khung chi tiết từng ô cũ → mới (lịch sử do CSDL
// ghi, trung_tam/nhat_ky_xem.py); nút Xuất Excel theo bộ lọc. Trước app 0.5.0 là phần Nhật ký của thẻ Quản trị trong cửa sổ vỏ; gọi thẳng
// máy chủ trung tâm (quan-tri-trung-tam.ts). 27/11/2026 (người dùng chốt làm cả bốn: lọc / tìm + phân trang, xem trước / sau rõ hơn, ghi
// thêm hành động, xuất theo bộ lọc): ô Tìm tìm cả tên / Gmail / tên máy / tên việc / giá trị trước sau, ô lọc Máy; máy chủ chia trang
// (tổng số dòng + UPagination nhảy trang, thay nút Xem cũ hơn); khung chi tiết là bảng Trường · Cũ · Mới, tô phần chữ đã đổi.
// Bảng chỉ đọc (BangDuLieu, không chia trang trong bảng — mỗi lần một trang của máy chủ, STT đánh tiếp qua các trang). 28/11/2026 bỏ nút
// Tải lại (người dùng: "bỏ cái nút tải lại đi vì đâu cần đâu"): dòng mới hiện khi đổi bộ lọc / trang, mở lại mục hoặc F5.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { CO_TRANG, cauSoDong } from '../chung/bang/bang-du-lieu'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { KHOA_NGUON } from '../lich_su/nhan-nguon'
import {
  choDoi, dongO, gio, hienTomTat, locTrong, moTaNhatKy, nhanDoiTuongNhatKy, nhanGiaTriONhatKy, nhanHanhDongNhatKy, nhanTenONhatKy, taoQuanTri, thamLoc, type ChiTietNhatKy, type ChoDoi, type DongNhatKy, type DongO,
  type OSua,
} from './quan-tri-trung-tam'

const { tt, napNhatKy, chiTietNhatKy, xuatNhatKy, emailCua } = taoQuanTri()
onMounted(() => napNhatKy())

const nhan = computed(() => tt.nhan ?? { hanh_dong: {}, doi_tuong: {} })
const nguoiCua = (d: DongNhatKy) => d.email || emailCua(d.nguoi_dung_id) || chu('qtnk.lenh_may_chu')
const xaCua = (d: DongNhatKy) => (d.dia_ban_id == null ? '' : tt.diaBan.find(x => x.id === d.dia_ban_id)?.ten_xa ?? chu('qtnk.so', { id: d.dia_ban_id }))
const nguonCua = (d: DongNhatKy) => (d.nguon && KHOA_NGUON[d.nguon] ? chu(KHOA_NGUON[d.nguon]) : d.nguon ?? '')
const viecCua = (d: DongNhatKy) => moTaNhatKy(d, nhan.value)
const COT = computed<Cot<DongNhatKy>[]>(() => [
  { khoa: 'luc', nhan: chu('qtnk.luc') },
  { khoa: 'nguoi', nhan: chu('qtnk.nguoi'), giaTri: nguoiCua },
  { khoa: 'thiet_bi_id', nhan: chu('qtnk.may_so'), so: true },
  { khoa: 'dia_ban', nhan: chu('qtnd.dia_ban'), giaTri: xaCua },
  { khoa: 'nguon', nhan: chu('qtnk.nguon'), giaTri: nguonCua },
  { khoa: 'viec', nhan: chu('qtnk.viec'), giaTri: viecCua, lop: 'whitespace-normal' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

// ---- bộ lọc: ô chọn cần giá trị khác trống, TAT_CA = không lọc
const TAT_CA = '*'
type KhoaLoc = 'nguoi' | 'thietBi' | 'diaBan' | 'loai' | 'viec' | 'nguon'
const oChon = (k: KhoaLoc) => computed<string | number>({
  get: () => tt.loc[k] || TAT_CA,
  set: v => {
    const moi = v === TAT_CA ? (k === 'nguoi' || k === 'thietBi' || k === 'diaBan' ? null : '') : v
    // chọn người khác chủ của máy đang lọc: bỏ lọc máy cùng lúc (một lần tải)
    const boMay = k === 'nguoi' && moi != null && tt.loc.thietBi != null && tt.thietBi.find(t => t.id === tt.loc.thietBi)?.nguoi_dung_id !== moi
    Object.assign(tt.loc, { [k]: moi }, boMay ? { thietBi: null } : {})
  },
})
const chonNguoi = oChon('nguoi')
const chonMay = oChon('thietBi')
const chonDiaBan = oChon('diaBan')
const chonLoai = oChon('loai')
const chonViec = oChon('viec')
const chonNguon = oChon('nguon')
const muc = (tatCa: string, ds: { label: string; value: string | number }[]) => [{ label: tatCa, value: TAT_CA }, ...ds]
const mucTen = (m: Record<string, string>, doiNhan: (ma: string, ten: string) => string = (_ma, ten) => ten) =>
  Object.entries(m).map(([value, ten]) => { const label = doiNhan(value, ten); return { label: label[0]!.toUpperCase() + label.slice(1), value } })
    .sort((a, b) => a.label.localeCompare(b.label, 'vi'))
const CHON_NGUOI = computed(() => muc(chu('ls.moi_nguoi'), tt.nguoi.map(n => ({ label: n.email, value: n.id }))))
const CHON_MAY = computed(() => muc(chu('qtnk.moi_may'), tt.thietBi.filter(t => tt.loc.nguoi == null || t.nguoi_dung_id === tt.loc.nguoi)
  .map(t => ({ label: `${t.ten} · ${chu('qtnk.so', { id: t.id })}`, value: t.id }))))
const CHON_DIA_BAN = computed(() => muc(chu('qtnd.moi_dia_ban'), tt.diaBan.map(d => ({ label: d.ten_xa, value: d.id }))))
const CHON_LOAI = computed(() => muc(chu('qtnk.moi_loai'), mucTen(nhan.value.doi_tuong, nhanDoiTuongNhatKy)))
const CHON_VIEC = computed(() => muc(chu('qtnk.moi_viec'), mucTen(nhan.value.hanh_dong, nhanHanhDongNhatKy)))
const CHON_NGUON = computed(() => muc(chu('ls.moi_nguon'), Object.entries(KHOA_NGUON).map(([value, khoa]) => ({ label: chu(khoa), value }))))
const dangLoc = computed(() => Object.keys(thamLoc(tt.loc)).length > 0)

const CHO_GO_MS = 400
let hen: ReturnType<typeof setTimeout> | undefined
/** Đổi bộ lọc / cỡ trang: về trang 1. */
function napLai() {
  clearTimeout(hen)
  void napNhatKy(1)
}
function doiCoTrang(n: number) {
  tt.coTrangNhatKy = n
  napLai()
}
const LUA_CHON_CO_TRANG = computed<{ label: string; value: number }[]>(() => CO_TRANG.map(n => ({ label: chu('qtnk.dong_trang', { n }), value: n })))
const cauTrang = computed(() => cauSoDong(tt.trangNhatKy - 1, tt.coTrangNhatKy, tt.tongNhatKy, tt.tongNhatKy))
watch(() => ({ ...tt.loc }), (moi, cu) => {
  clearTimeout(hen)
  if (moi.tim !== cu.tim) hen = setTimeout(napLai, CHO_GO_MS)          // đang gõ
  else napLai()
})
onBeforeUnmount(() => clearTimeout(hen))

const xuat = useHanhDong(xuatNhatKy)

// ---- khung chi tiết
const dangXem = ref<DongNhatKy | null>(null)
const ct = ref<ChiTietNhatKy | null>(null)
const loiCt = ref('')
const mo = computed({ get: () => !!dangXem.value, set: m => { if (!m) dangXem.value = null } })
// không qua useHanhDong: dòng trước còn đang đọc mà đã mở dòng khác thì lần đọc sau vẫn phải chạy
async function xem(d: DongNhatKy) {
  dangXem.value = d
  ct.value = null
  loiCt.value = ''
  try {
    const kq = await chiTietNhatKy(d.id)
    if (dangXem.value?.id === d.id) ct.value = kq
  } catch (e) {
    if (dangXem.value?.id === d.id) loiCt.value = e instanceof LoiApi ? e.loi : chu('qtnk.loi_chi_tiet')
  }
}
// mỗi ô kèm chỗ đổi (choDoi) để tô: phần cũ bị bỏ gạch ngang nền đỏ nhạt, phần mới nền xanh nhạt
const kemDoi = <T extends OSua | DongO>(o: T): T & { doi: ChoDoi } => ({ ...o, doi: choDoi(o.cu, o.moi) })
const dongChiTiet = computed(() => (ct.value ? dongO(ct.value).map(kemDoi) : []))
const dongTomTat = computed(() => (ct.value ? ct.value.o.map(o => kemDoi({ ...o, ten: nhanTenONhatKy(o.cot, o.ten), cu: nhanGiaTriONhatKy(o.cot, o.cu), moi: nhanGiaTriONhatKy(o.cot, o.moi) })) : []))
const COT_O = computed<Cot<DongO & { doi: ChoDoi }>[]>(() => [
  { khoa: 'ma', nhan: chu('qtnk.dong') },
  { khoa: 'viec', nhan: chu('qtnk.viec') },
  { khoa: 'ten', nhan: chu('qtnk.truong'), lop: 'whitespace-normal min-w-40' },
  { khoa: 'cu', nhan: chu('qtnk.cu'), lop: 'whitespace-pre-wrap min-w-44' },
  { khoa: 'moi', nhan: chu('qtnk.moi'), lop: 'whitespace-pre-wrap min-w-44' },
])
const COT_TOM_TAT = computed<Cot<OSua & { doi: ChoDoi }>[]>(() => [
  { khoa: 'ten', nhan: chu('qtnk.truong'), lop: 'whitespace-normal min-w-40' },
  { khoa: 'cu', nhan: chu('qtnk.cu'), lop: 'whitespace-pre-wrap min-w-44' },
  { khoa: 'moi', nhan: chu('qtnk.moi'), lop: 'whitespace-pre-wrap min-w-44' },
])
const moTaDong = (d: DongNhatKy) =>
  [gio(d.luc), nguoiCua(d), d.thiet_bi_id != null && chu('qtnk.may_so_cau', { id: d.thiet_bi_id }), xaCua(d), nguonCua(d)].filter(Boolean).join(' · ')
</script>

<template>
  <section class="gtdd-qt-the" :aria-label="chu('qtnk.nhat_ky')">
    <div class="flex flex-wrap items-center gap-2">
      <UInput v-model="tt.loc.tim" :icon="bieuTuong('search')" :placeholder="chu('qtnk.tim_goi_y')" class="w-56 max-w-full" :aria-label="chu('qtnk.tim_aria')"
              @keydown.enter="napLai" />
      <USelect v-model="chonNguoi" :items="CHON_NGUOI" class="w-52 max-w-full" :aria-label="chu('ls.loc_nguoi')" />
      <USelect v-model="chonMay" :items="CHON_MAY" class="w-44 max-w-full" :aria-label="chu('qtnk.loc_may')" />
      <USelect v-model="chonDiaBan" :items="CHON_DIA_BAN" class="w-40 max-w-full" :aria-label="chu('qtnk.loc_dia_ban')" />
      <USelect v-model="chonLoai" :items="CHON_LOAI" class="w-44 max-w-full" :aria-label="chu('qtnk.loc_loai')" />
      <USelect v-model="chonViec" :items="CHON_VIEC" class="w-44 max-w-full" :aria-label="chu('qtnk.loc_viec')" />
      <USelect v-model="chonNguon" :items="CHON_NGUON" class="w-40 max-w-full" :aria-label="chu('ls.loc_nguon')" />
      <div class="flex items-center gap-2">
        <UInput v-model="tt.loc.tuNgay" type="date" :max="tt.loc.denNgay || undefined" class="w-36" :aria-label="chu('qtnk.tu_ngay')" />
        <span class="text-[var(--gtdd-chu-phu)]">–</span>
        <UInput v-model="tt.loc.denNgay" type="date" :min="tt.loc.tuNgay || undefined" class="w-36" :aria-label="chu('qtnk.den_ngay')" />
        <UTooltip v-if="dangLoc" :text="chu('qtnk.bo_loc')">
          <UButton :icon="bieuTuong('dong')" color="neutral" variant="ghost" size="sm" :aria-label="chu('qtnk.bo_loc')" @click="Object.assign(tt.loc, locTrong())" />
        </UTooltip>
      </div>
      <UButton :label="chu('qtnk.xuat_excel')" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="sm" class="ml-auto" :loading="xuat.dang.value"
               @click="xuat.chay()" />
    </div>
    <UAlert v-if="tt.loi" color="error" variant="subtle" :description="tt.loi" />

    <BangDuLieu v-if="tt.nhatKy.length || !tt.daNap" :cot="COT" :dong="tt.nhatKy" :khoa-dong="d => String(d.id)" :co-trang="0" khong-tim
                :stt-tu="(tt.trangNhatKy - 1) * tt.coTrangNhatKy" :nhan-dong="d => chu('qtnk.dong_so', { id: d.id })" :dang-tai="!tt.daNap" @bam="xem">
      <template #o-luc="{ dong }">{{ gio(dong.luc) }}</template>
      <template #o-nguoi="{ dong }">
        <span :class="{ 'text-[var(--gtdd-chu-phu)]': dong.nguoi_dung_id == null }">{{ nguoiCua(dong) }}</span>
      </template>
      <template #o-thiet_bi_id="{ dong }">{{ dong.thiet_bi_id ?? '' }}</template>
      <template #o-thao_tac="{ dong }">
        <UTooltip :text="chu('qtnk.xem_tung_o')">
          <UButton :icon="bieuTuong('visibility')" color="neutral" variant="ghost" size="xs" :aria-label="chu('qtnk.xem_tung_o_aria', { viec: viecCua(dong) })" @click="xem(dong)" />
        </UTooltip>
      </template>
    </BangDuLieu>
    <UEmpty v-else-if="!tt.loi" :icon="bieuTuong('schedule')" :title="dangLoc ? chu('qtnk.trong_loc') : chu('qtnk.trong')" variant="naked" />

    <div v-if="tt.tongNhatKy" class="flex flex-wrap items-center gap-2">
      <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cauTrang }}</span>
      <USelect :model-value="tt.coTrangNhatKy" :items="LUA_CHON_CO_TRANG" size="sm" class="w-40" :aria-label="chu('qtnk.co_trang_aria')"
               @update:model-value="(v: number) => doiCoTrang(v)" />
      <UPagination v-if="tt.tongNhatKy > tt.coTrangNhatKy" class="ml-auto" :page="tt.trangNhatKy" :total="tt.tongNhatKy"
                   :items-per-page="tt.coTrangNhatKy" :sibling-count="1" show-edges size="sm" color="neutral" variant="ghost" active-color="primary"
                   active-variant="solid" :disabled="tt.dang" :aria-label="chu('qtnk.phan_trang_aria')" @update:page="(p: number) => napNhatKy(p)" />
    </div>

    <USlideover v-model:open="mo" :title="dangXem ? viecCua(dangXem) : ''" :description="dangXem ? moTaDong(dangXem) : ''" :ui="{ content: 'sm:max-w-5xl' }">
      <template #body>
        <div v-if="dangXem" class="flex flex-col gap-4">
          <UAlert v-if="loiCt" color="error" variant="subtle" :description="loiCt" />
          <template v-else>
            <BangDuLieu v-if="!ct || dongChiTiet.length" :cot="COT_O" :dong="dongChiTiet" khoa-dong="khoa" :dang-tai="!ct">
              <template #o-cu="{ dong: o }">{{ o.doi.dau }}<span class="rounded-sm bg-error/10 text-error line-through">{{ o.doi.cu }}</span>{{ o.doi.cuoi }}</template>
              <template #o-moi="{ dong: o }">{{ o.doi.dau }}<span class="rounded-sm bg-success/10 text-success">{{ o.doi.moi }}</span>{{ o.doi.cuoi }}</template>
            </BangDuLieu>
            <UAlert v-if="ct?.con" color="warning" variant="subtle"
                    :description="chu('qtnk.con_dong', { so: ct.con })" />
            <BangDuLieu v-if="ct && hienTomTat(ct)" :cot="COT_TOM_TAT" :dong="dongTomTat" khoa-dong="cot">
              <template #o-cu="{ dong: o }">{{ o.doi.dau }}<span class="rounded-sm bg-error/10 text-error line-through">{{ o.doi.cu }}</span>{{ o.doi.cuoi }}</template>
              <template #o-moi="{ dong: o }">{{ o.doi.dau }}<span class="rounded-sm bg-success/10 text-success">{{ o.doi.moi }}</span>{{ o.doi.cuoi }}</template>
            </BangDuLieu>
            <UEmpty v-if="ct && !dongChiTiet.length && !hienTomTat(ct)" :icon="bieuTuong('schedule')" :title="chu('qtnk.khong_thay_doi_o')" variant="naked" />
          </template>
        </div>
      </template>
    </USlideover>
  </section>
</template>
