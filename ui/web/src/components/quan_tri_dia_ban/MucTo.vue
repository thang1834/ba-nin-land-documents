<script setup lang="ts">
// Mục Tờ bản đồ của trang Quản trị (13/11/2026) — hai tab của địa bàn ĐANG LÀM:
//   Bảng tờ: bảng dùng chung (BangDuLieu) CHỈ ĐỌC, mỗi tờ bản đồ một dòng (tờ đã đọc ở mục Bộ bản đồ + tờ đã gán cho thôn — GET /to): thôn có tờ (tờ chung
//     thuộc nhiều thôn), bộ bản đồ đã đọc tờ, tờ ghi trên GCN cũ theo bảng quy đổi, cột thao tác Gán thôn mở hộp tích các thôn của tờ.
//     Nút Thêm tờ (tờ chưa đọc bản đồ) mở hộp gõ số tờ / dãy tờ + tích thôn. Hàng ô số + ô Lọc (chưa gán thôn, tờ chung, chưa đọc bản
//     đồ) + ô Tìm. Lưu trong hộp ghi NGAY (PUT /to gửi cả bảng đã áp lần gán — máy chủ ghi lại tờ của MỌI thôn vào thon.json; cùng dữ
//     liệu với cột Tờ bản đồ ở mục Thôn / TDP, đây là chiều ngược).
//   Quy đổi tờ: bảng đổi số tờ ghi trên GCN sang tờ bản đồ địa chính (TabQuyDoiTo).
// Lệnh ghi qua cổng ngữ cảnh (tab trình duyệt khác đổi địa bàn → 409); đang chạy việc → nút khóa (máy chủ cũng 423).
import { computed, onMounted, ref } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { chuThon, chuThonNho } from '../chung/cap-don-vi'
import Metric from '../chung/Metric.vue'
import TabQuyDoiTo from './TabQuyDoiTo.vue'
import { demTo, docDayTo, ganThon, LOC, locTo, thanGuiTo, type DongTo, type LocTo } from './to-ban-do'
import { cauLoiQuanTriDiaBan } from './quan-tri'

const props = defineProps<{ capXa?: string }>()
const emit = defineEmits<{ doi: [] }>()

const TABS = computed(() => [{ label: chu('qtto.tab_bang'), value: 'bang', slot: 'bang' as const },
  { label: chu('qtto.tab_quy_doi'), value: 'quy_doi', slot: 'quy_doi' as const }])
const tab = ref('bang')

const ds = ref<DongTo[]>([])
const thon = ref<string[]>([])
const loiNap = ref('')
const daNap = ref(false)
const loc = ref<LocTo>('tat_ca')
const tim = ref('')

function nhan(d: { dong: DongTo[]; thon: string[] }) {
  ds.value = d.dong
  thon.value = d.thon
}
async function nap() {
  loiNap.value = ''
  try {
    nhan(await qt.get<{ dong: DongTo[]; thon: string[] }>('/to'))
    daNap.value = true
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : chu('qtto.loi_nap')
  }
}
onMounted(nap)

const dem = computed(() => demTo(ds.value))
const dongHien = computed(() => {
  const hien = new Set(locTo(ds.value, loc.value, tim.value))
  return ds.value.filter(d => hien.has(d.to))
})
const tn = computed(() => chuThonNho(props.capXa))       // 'thôn' / 'TDP' theo cấp địa bàn đang làm (27/11/2026)
const luaChonLoc = computed(() => LOC.map(l => ({ label: `${chu(l.khoa, { thon: tn.value })} (${dem.value[l.ma]})`, value: l.ma })))
// bảng dùng chung (13/11/2026): STT, sắp xếp, phân trang (thay cuộn ảo); ô Lọc / Tìm của mục giữ nguyên nên tắt ô tìm của bảng
const COT = computed<Cot<DongTo>[]>(() => [
  { khoa: 'to', nhan: chu('qtto.cot_to') },
  { khoa: 'thon', nhan: chuThon(props.capXa), giaTri: d => d.thon.join(', '), lop: 'whitespace-normal' },
  { khoa: 'bo', nhan: chu('qtto.cot_bo'), giaTri: d => d.bo.join(', ') },
  { khoa: 'tu', nhan: chu('qtto.cot_tu'), giaTri: d => d.tu.join(' · '), lop: 'whitespace-normal' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

// ---- hộp Gán thôn (một tờ có sẵn) / Thêm tờ (tờ chưa có trong bảng: gõ số tờ, dãy tờ)
const hop = ref<{ to: string | null; chuoi: string; thon: string[] } | null>(null)
const mo = computed({ get: () => !!hop.value, set: m => { if (!m) hop.value = null } })
const loiHopApi = ref<LoiApi | null>(null)   // giữ lỗi gốc: câu hiện theo ngôn ngữ đang chọn (#1046 đợt 136)
const loiHop = computed(() => (loiHopApi.value ? cauLoiQuanTriDiaBan(loiHopApi.value) : ''))
function moGan(d: DongTo) {
  loiHopApi.value = null
  hop.value = { to: d.to, chuoi: '', thon: [...d.thon] }
}
function moThem() {
  loiHopApi.value = null
  hop.value = { to: null, chuoi: '', thon: [] }
}
const toCuaHop = computed(() => (!hop.value ? { to: [], loi: [] } : hop.value.to !== null ? { to: [hop.value.to], loi: [] } : docDayTo(hop.value.chuoi)))
const khoaLuu = computed(() => !hop.value || !toCuaHop.value.to.length || !!toCuaHop.value.loi.length
  || (hop.value.to === null && !hop.value.thon.length))
const luu = useHanhDong(async () => {
  const h = hop.value
  if (!h) return
  loiHopApi.value = null
  const thuTu = thon.value.filter(t => h.thon.includes(t))                    // giữ thứ tự của danh sách thôn
  const cacTo = toCuaHop.value.to
  try {
    nhan(await qt.put<{ dong: DongTo[]; thon: string[] }>('/to', thanGuiTo(ganThon(ds.value, cacTo, thuTu))))
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) {
      loiHopApi.value = e
      return
    }
    throw e
  }
  hop.value = null
  thongBao(h.to !== null ? chu('qtto.da_luu', { thon: tn.value, to: h.to }) : chu('qtto.da_them', { so: cacTo.length }), 'success')
  emit('doi')
})
/** Bảng quy đổi vừa lưu: cột Tờ trên GCN cũ đổi theo — đọc lại bảng tờ. */
function sauQuyDoi() {
  void nap()
  emit('doi')
}
</script>

<template>
  <UTabs v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full">
    <template #bang>
      <div class="flex flex-col gap-3 pt-3">
        <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
        <template v-if="daNap">
          <div class="flex flex-wrap gap-3">
            <Metric :nhan="chu('qtto.metric_to')" :gia-tri="dem.tat_ca" />
            <Metric :nhan="chu('qtto.metric_da_gan', { thon: tn })" :gia-tri="dem.da_gan" />
            <Metric :nhan="chu('qtto.loc_chua_gan', { thon: tn })" :gia-tri="dem.chua_gan" :goi-y="chu('qtto.metric_chua_gan_goi_y', { thon: tn })" />
            <Metric :nhan="chu('qtto.loc_chung', { thon: tn })" :gia-tri="dem.chung" :goi-y="chu('qtto.metric_chung_goi_y', { thon: tn })" />
            <Metric :nhan="chu('qtto.metric_chua_doc')" :gia-tri="dem.chua_doc" :goi-y="chu('qtto.metric_chua_doc_goi_y', { thon: tn })" />
          </div>
          <UAlert v-if="!thon.length" color="neutral" variant="subtle"
                  :description="chu('qtto.chua_co_thon', { thon: tn })" />
          <div class="flex flex-wrap items-end gap-2">
            <UFormField :label="chu('qtto.loc')"><USelect v-model="loc" :items="luaChonLoc" class="w-56" /></UFormField>
            <UFormField :label="chu('qtto.tim')" class="min-w-48 flex-1">
              <UInput v-model="tim" :icon="bieuTuong('search')" :placeholder="chu('qtto.tim_ph', { thon: tn })" class="w-full" />
            </UFormField>
          </div>
          <BangDuLieu :cot="COT" :dong="dongHien" khoa-dong="to" :nhan-dong="d => chu('qtto.nhan_dong', { to: d.to })" khong-tim nho-loc="quan_tri_to" cao="max(var(--gtdd-khoang-320), calc(var(--gtdd-khoang-100-vh) - var(--gtdd-khoang-430)))">
            <template #o-to="{ dong }"><span class="font-medium tabular-nums">{{ dong.to }}</span></template>
            <template #o-thon="{ dong }">
              <div v-if="dong.thon.length" class="flex flex-wrap gap-1">
                <UBadge v-for="t in dong.thon" :key="t" :label="t" color="neutral" variant="subtle" size="sm" />
              </div>
              <span v-else class="text-[var(--gtdd-chu-phu)]">{{ chu('qtto.chua_gan') }}</span>
            </template>
            <template #o-bo="{ dong }">
              <span v-if="dong.bo.length">{{ dong.bo.join(', ') }}</span>
              <UBadge v-else :label="chu('qtto.chua_doc')" color="neutral" variant="outline" size="sm" />
            </template>
            <template #o-tu="{ dong }"><span class="text-[var(--gtdd-chu-phu)]">{{ dong.tu.join(' · ') }}</span></template>
            <template #o-thao_tac="{ dong }">
              <div class="flex justify-end">
                <UButton :label="chu('qtto.gan', { thon: tn })" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="!thon.length"
                         :aria-label="chu('qtto.aria_gan', { thon: tn, to: dong.to })" @click="moGan(dong)" />
              </div>
            </template>
            <template #trong><UEmpty :icon="bieuTuong('inbox')" :title="chu('qtto.trong')" variant="naked" size="sm" /></template>
            <template #cong-cu>
              <UTooltip :text="chu('qtto.them_to')">
                <UButton :icon="bieuTuong('add')" color="primary" size="sm" :aria-label="chu('qtto.them_to')" :disabled="!thon.length" @click="moThem" />
              </UTooltip>
            </template>
          </BangDuLieu>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">
            {{ chu('qtto.dang_hien', { hien: dongHien.length, tong: dem.tat_ca }) }}
          </p>
        </template>

        <UModal v-model:open="mo" :title="hop?.to != null ? chu('qtto.aria_gan', { thon: tn, to: hop.to }) : chu('qtto.them_to')" :ui="{ content: 'max-w-md' }">
          <template #body>
            <div v-if="hop" class="flex flex-col gap-3">
              <UFormField v-if="hop.to === null" :label="chu('qtto.so_to')"
                          :error="toCuaHop.loi.length ? chu('qtto.loi_doc', { loi: toCuaHop.loi.join(', ') }) : undefined">
                <UInput v-model="hop.chuoi" placeholder="251, 260-262" class="w-full" />
              </UFormField>
              <UFormField :label="chu('qtto.thon_co_to', { thon: chuThon(capXa) })">
                <UCheckboxGroup v-model="hop.thon" :items="thon" class="gtdd-qt-o-tich" />
              </UFormField>
              <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
            </div>
          </template>
          <template #footer>
            <div class="flex w-full gap-2">
              <UButton :label="chu('qtto.luu')" color="primary" class="flex-1 justify-center" :disabled="khoaLuu" :loading="luu.dang.value" @click="luu.chay()" />
              <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="hop = null" />
            </div>
          </template>
        </UModal>
      </div>
    </template>
    <template #quy_doi><TabQuyDoiTo @doi="sauQuyDoi" /></template>
  </UTabs>
</template>

<style scoped>
.gtdd-qt-o-tich :deep(fieldset) { display: grid; grid-template-columns: var(--gtdd-luoi-2); gap: var(--gtdd-khoang-8) var(--gtdd-khoang-16); }
</style>
