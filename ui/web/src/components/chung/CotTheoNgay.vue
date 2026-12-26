<script setup lang="ts">
// Cột trái theo ngày dùng chung (20/11/2026, P3 kế hoạch UI/UX trang Tiếp nhận — trước đó DonDaLuu.vue, nhap_don/DonTrungTam.vue chép
// nguyên khung + CSS của nhau, trang Tiếp nhận có cột riêng kiểu khác): ô tìm + nút thu gọn (nhớ `khoaThu`), các ngày (ô chọn "ngày · số"
// — 20/11/2026, trước là danh sách cuộn riêng tối đa 30 % cột), danh sách (slot mặc định, cuộn riêng), dòng đáy (slot `day`), khe kéo đổi độ rộng ở mép phải (nhớ `khoaRong`,
// nhấp đúp về mặc định — nhap_don/da-luu.ts). Cột cao theo khung bên cạnh (flex stretch), nội dung đặt tuyệt đối nên danh sách dài cuộn
// bên trong, không đẩy cao cả trang. Cửa sổ hẹp hơn 860 px: cột nằm trên, cao 300 px, không có khe.
// Slot: `canh-tim` (cùng hàng ô tìm, trước nút thu gọn — ô Người làm của trang Tiếp nhận, 20/11/2026), `tren` (dưới ô tìm: nút…), `truoc-ds` (trên danh sách: nút lọc), mặc định (các hàng — lớp dl-hang / dl-mo / dl-ten …
// ở CSS dưới), `day`, `sau` (hộp thoại). CSS không scoped vì hàng nằm trong slot của trang dùng cột; mọi lớp có tiền tố `dl-`.
import { computed, ref } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { docRongCot, ghiRongCot, kepRongCot, KHOA_RONG_COT, RONG_COT_MAC_DINH } from '../nhap_don/da-luu'

export interface NgayCot { ngay: string; nhan: string; so: number }

const props = withDefaults(defineProps<{
  khoaThu: string; nutThu: string; nutMo: string; nhanTim: string; nhanTimDayDu: string; cauTim?: string
  /** null = chưa nạp: chỉ có ô tìm + slot `tren`. */
  cacNgay: NgayCot[] | null; ngayChon?: string; mucNgay?: string; mucNgayTitle?: string; donVi?: string
  /** Số trên ray khi cột thu gọn (null = không hiện). */
  soRay?: number | null; cauRay?: string
  khoaRong?: string; rongMacDinh?: number
}>(), { cauTim: undefined, ngayChon: '', mucNgay: undefined, mucNgayTitle: undefined, donVi: '', soRay: null, cauRay: undefined,
  khoaRong: KHOA_RONG_COT, rongMacDinh: RONG_COT_MAC_DINH })
const tim = defineModel<string>('tim', { default: '' })
const emit = defineEmits<{ chonNgay: [ngay: string] }>()

/** Mục của ô chọn ngày: "20.11.26 · 57" (số đơn / hồ sơ của ngày). */
const mucNgayChon = computed(() => (props.cacNgay ?? []).map(n => ({ label: `${n.nhan} · ${n.so}`, value: n.ngay })))
// Mặc định theo khóa i18n chung.* (#1046); trang truyền `mucNgay` riêng thì giữ nguyên nhãn đó.
const mucNgayHien = computed(() => props.mucNgay ?? chu('chung.theo_ngay'))
const goc = ref<HTMLElement | null>(null)
const thu = ref((() => { try { return localStorage.getItem(props.khoaThu) === '1' } catch { return false } })())
function datThu(v: boolean) {
  thu.value = v
  try { localStorage.setItem(props.khoaThu, v ? '1' : '0') } catch { /* trình duyệt chặn lưu */ }
  window.dispatchEvent(new Event('resize'))               // khung bên cạnh (form / xem trước / ảnh) tính lại bề rộng
}
const rong = ref(docRongCot(undefined, props.khoaRong, props.rongMacDinh))
function datRong(px: number) {
  rong.value = ghiRongCot(px, undefined, props.khoaRong, props.rongMacDinh)
  window.dispatchEvent(new Event('resize'))
}
function keo(e: PointerEvent) {
  const khe = e.currentTarget as HTMLElement
  const tu = rong.value - e.clientX
  const di = (ev: PointerEvent) => { rong.value = kepRongCot(tu + ev.clientX, props.rongMacDinh) }
  const tha = () => {
    khe.removeEventListener('pointermove', di)
    khe.removeEventListener('pointerup', tha)
    khe.removeEventListener('pointercancel', tha)
    datRong(rong.value)
  }
  e.preventDefault()
  khe.setPointerCapture?.(e.pointerId)
  khe.addEventListener('pointermove', di)
  khe.addEventListener('pointerup', tha)
  khe.addEventListener('pointercancel', tha)
}
defineExpose({ goc, thu, datThu })
</script>

<template>
  <div ref="goc" class="dl-cot" :class="{ thu }" :style="{ '--dl-rong': rong + 'px' }">
    <div v-if="thu" class="dl-ray">
      <UTooltip :text="nutMo">
        <UButton :icon="bieuTuong('mo_thanh_ben')" color="neutral" variant="ghost" size="sm" :aria-label="nutMo" @click="datThu(false)" />
      </UTooltip>
      <UTooltip v-if="soRay != null" :text="cauRay" :disabled="!cauRay" :content="{ side: 'right' }"><span class="dl-so">{{ soRay }}</span></UTooltip>
    </div>
    <div v-else class="dl-trong">
      <div class="flex items-center gap-1">
        <UTooltip :text="cauTim" :disabled="!cauTim" class="dl-tim min-w-0 flex-1">
          <UInput v-model="tim" :icon="bieuTuong('search')" :placeholder="nhanTim" :aria-label="nhanTimDayDu" />
        </UTooltip>
        <slot name="canh-tim" />
        <UTooltip :text="nutThu">
          <UButton :icon="bieuTuong('thu_thanh_ben')" color="neutral" variant="ghost" size="sm" :aria-label="nutThu" @click="datThu(true)" />
        </UTooltip>
      </div>
      <slot name="tren" />
      <template v-if="cacNgay">
        <!-- 20/11/2026 (người dùng: "phần theo ngày ở đây cho select thay vì scroll area"): các ngày là một ô chọn (ngày · số) thay danh
             sách cuộn tối đa 30 % cột; đang tìm thì ô để trống (chọn ngày nào cũng về ngày đó). Cùng ngày bỏ chữ "Theo ngày" trước ô
             (người dùng: "bỏ đi") — tên chỉ còn ở aria-label / UTooltip -->
        <UTooltip :text="mucNgayTitle ? `${mucNgayHien} — ${mucNgayTitle}` : mucNgayHien">
          <div class="dl-ngay-chon">
            <USelect :model-value="tim.trim() ? undefined : ngayChon" :items="mucNgayChon" :icon="bieuTuong('calendar_month')" :placeholder="chu('chung.chon_ngay')"
                     :aria-label="mucNgayHien" class="min-w-0 flex-1" :ui="{ content: 'max-h-80' }"
                     @update:model-value="(v: unknown) => { if (typeof v === 'string' && v) emit('chonNgay', v) }" />
          </div>
        </UTooltip>
        <!-- 12/11/2026 (người dùng: "Đơn đã lưu 12.11.26 không cần hiển thị"): danh sách đứng ngay dưới các ngày; chỉ lúc tìm mới có dòng tiêu đề -->
        <p v-if="tim.trim()" class="dl-muc">{{ chu('chung.ket_qua_tim') }}</p>
        <slot name="truoc-ds" />
        <div class="dl-ds"><slot /></div>
        <div v-if="$slots.day" class="dl-day"><slot name="day" /></div>
      </template>
    </div>

    <UTooltip v-if="!thu" :text="chu('chung.keo_rong_cot')" :content="{ side: 'right' }">
      <div class="dl-khe" @pointerdown="keo" @dblclick="datRong(rongMacDinh)" />
    </UTooltip>
    <slot name="sau" />
  </div>
</template>

<style>
.dl-cot { position: relative; flex: var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--dl-rong, var(--gtdd-khoang-250)); min-width: var(--gtdd-khoang-0); border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); }
.dl-cot.thu { flex-basis: var(--gtdd-khoang-44); }
/* khe kéo đổi độ rộng cột: nằm trong khoảng hở 12 px giữa cột và khung bên cạnh */
.dl-khe { position: absolute; top: var(--gtdd-khoang-0); bottom: var(--gtdd-khoang-0); right: var(--gtdd-khoang-am-12); width: var(--gtdd-khoang-10); cursor: col-resize; touch-action: none; user-select: none; }
.dl-khe::after { content: ""; position: absolute; top: var(--gtdd-khoang-50-phan-tram); left: var(--gtdd-khoang-3); width: var(--gtdd-khoang-4); height: var(--gtdd-khoang-44); margin-top: var(--gtdd-khoang-am-22); border-radius: var(--gtdd-bo-goc-2); background: var(--gtdd-vien-ro); }
.dl-khe:hover::after { background: var(--gtdd-chinh); }
.dl-trong { position: absolute; inset: var(--gtdd-khoang-0); display: flex; flex-direction: column; gap: var(--gtdd-khoang-6); padding: var(--gtdd-khoang-10) var(--gtdd-khoang-8) var(--gtdd-khoang-0); overflow: hidden; }
.dl-ray { display: flex; flex-direction: column; align-items: center; gap: var(--gtdd-khoang-6); padding: var(--gtdd-khoang-8) var(--gtdd-khoang-0); }
.dl-so { min-width: var(--gtdd-so-ngay-rong-toi-thieu); padding: var(--gtdd-khoang-1) var(--gtdd-khoang-6); border-radius: var(--gtdd-bo-goc-vien); background: var(--gtdd-chinh); color: var(--gtdd-nen); font-size: var(--gtdd-co-chu-12); text-align: center;
  font-variant-numeric: tabular-nums; }
.dl-muc { margin: var(--gtdd-khoang-6) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-8); font-size: var(--gtdd-co-chu-12); font-weight: var(--gtdd-dam-600); color: var(--gtdd-chu-phu); }
.dl-ngay-chon { display: flex; flex: var(--gtdd-khong-gian); align-items: center; gap: var(--gtdd-khoang-8); }
.dl-ds { flex: var(--gtdd-gian-day); min-height: var(--gtdd-khoang-0); overflow-y: auto; }
.dl-trong-chu { padding: var(--gtdd-khoang-10) var(--gtdd-khoang-8); font-size: var(--gtdd-co-chu-13); line-height: var(--gtdd-dong-1-4); color: var(--gtdd-chu-phu); }
.dl-hang { display: flex; gap: var(--gtdd-khoang-4); padding-right: var(--gtdd-khoang-4); border-radius: var(--gtdd-bo-goc); }
.dl-hang:hover { background: var(--gtdd-nen-phu); }
.dl-hang.chon { background: var(--gtdd-muc-re); }
.dl-mo { display: flex; flex: var(--gtdd-gian-day); min-width: var(--gtdd-khoang-0); flex-direction: column; gap: var(--gtdd-khoang-1); padding: var(--gtdd-khoang-7) var(--gtdd-khoang-10); text-align: left; font-size: var(--gtdd-co-chu-13); }
.dl-mo strong, .dl-mo span, .dl-mo small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dl-mo strong { font-weight: var(--gtdd-dam-500); font-size: var(--gtdd-co-chu-14); }
.dl-mo.con-thieu strong { color: var(--gtdd-chu-canh); }
.dl-mo span { color: var(--gtdd-bieu-tuong); font-variant-numeric: tabular-nums; }
.dl-mo .dl-ten { display: flex; align-items: baseline; gap: var(--gtdd-khoang-8); color: inherit; }
.dl-ten strong { flex: var(--gtdd-gian-day); min-width: var(--gtdd-khoang-0); }
.dl-ten small { flex: var(--gtdd-khong-gian); }
.dl-ten .dl-loai { padding: var(--gtdd-khoang-0) var(--gtdd-khoang-6); border: var(--gtdd-khoang-1) solid var(--gtdd-vien-ro); border-radius: var(--gtdd-bo-goc-vien); font-size: var(--gtdd-co-chu-12); color: var(--gtdd-bieu-tuong); }
.dl-mo small { font-size: var(--gtdd-co-chu-12); color: var(--gtdd-chu-phu); }
.dl-khop em { font-style: normal; font-variant-numeric: tabular-nums; }
.dl-cot .thieu { color: var(--gtdd-chu-canh); }
.dl-day { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--gtdd-khoang-2) var(--gtdd-khoang-8); min-height: var(--gtdd-dong-ngay-cao-toi-thieu); padding: var(--gtdd-khoang-4) var(--gtdd-khoang-8);
  border-top: var(--gtdd-khoang-1) solid var(--gtdd-thanh-ben-vien); font-size: var(--gtdd-co-chu-13); }
@media (max-width: 859px) {
  .dl-cot { flex: var(--gtdd-khong-gian); height: var(--gtdd-khoang-300); }
  .dl-cot.thu { height: var(--gtdd-khoang-44); }
  .dl-khe { display: none; }
  .dl-ray { flex-direction: row; padding: var(--gtdd-khoang-4) var(--gtdd-khoang-8); }
}
</style>
