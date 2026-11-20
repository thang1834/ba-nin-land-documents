<script setup lang="ts">
// Cột trái theo ngày dùng chung (20/11/2026, P3 kế hoạch UI/UX trang Tiếp nhận — trước đó DonDaLuu.vue, nhap_don/DonTrungTam.vue chép
// nguyên khung + CSS của nhau, trang Tiếp nhận có cột riêng kiểu khác): ô tìm + nút thu gọn (nhớ `khoaThu`), các ngày (mỗi ngày một số,
// cuộn riêng tối đa 30 % cột), danh sách (slot mặc định, cuộn riêng), dòng đáy (slot `day`), khe kéo đổi độ rộng ở mép phải (nhớ `khoaRong`,
// nhấp đúp về mặc định — nhap_don/da-luu.ts). Cột cao theo khung bên cạnh (flex stretch), nội dung đặt tuyệt đối nên danh sách dài cuộn
// bên trong, không đẩy cao cả trang. Cửa sổ hẹp hơn 860 px: cột nằm trên, cao 300 px, không có khe.
// Slot: `canh-tim` (cùng hàng ô tìm, trước nút thu gọn — ô Người làm của trang Tiếp nhận, 20/11/2026), `tren` (dưới ô tìm: nút…), `truoc-ds` (trên danh sách: nút lọc), mặc định (các hàng — lớp dl-hang / dl-mo / dl-ten …
// ở CSS dưới), `day`, `sau` (hộp thoại). CSS không scoped vì hàng nằm trong slot của trang dùng cột; mọi lớp có tiền tố `dl-`.
import { ref } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { docRongCot, ghiRongCot, kepRongCot, KHOA_RONG_COT, RONG_COT_MAC_DINH } from '../nhap_don/da-luu'

export interface NgayCot { ngay: string; nhan: string; so: number }

const props = withDefaults(defineProps<{
  khoaThu: string; nutThu: string; nutMo: string; nhanTim: string; nhanTimDayDu: string; cauTim?: string
  /** null = chưa nạp: chỉ có ô tìm + slot `tren`. */
  cacNgay: NgayCot[] | null; ngayChon?: string; mucNgay?: string; mucNgayTitle?: string; donVi?: string
  /** Số trên ray khi cột thu gọn (null = không hiện). */
  soRay?: number | null; cauRay?: string
  khoaRong?: string; rongMacDinh?: number
}>(), { cauTim: undefined, ngayChon: '', mucNgay: 'Theo ngày', mucNgayTitle: undefined, donVi: '', soRay: null, cauRay: undefined,
  khoaRong: KHOA_RONG_COT, rongMacDinh: RONG_COT_MAC_DINH })
const tim = defineModel<string>('tim', { default: '' })
const emit = defineEmits<{ chonNgay: [ngay: string] }>()

const KEO_RONG = 'Kéo để đổi độ rộng cột; nhấp đúp về mặc định'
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
      <span v-if="soRay != null" class="dl-so" :title="cauRay">{{ soRay }}</span>
    </div>
    <div v-else class="dl-trong">
      <div class="flex items-center gap-1">
        <UInput v-model="tim" :icon="bieuTuong('search')" :placeholder="nhanTim" :aria-label="nhanTimDayDu" :title="cauTim" class="dl-tim min-w-0 flex-1" />
        <slot name="canh-tim" />
        <UTooltip :text="nutThu">
          <UButton :icon="bieuTuong('thu_thanh_ben')" color="neutral" variant="ghost" size="sm" :aria-label="nutThu" @click="datThu(true)" />
        </UTooltip>
      </div>
      <slot name="tren" />
      <template v-if="cacNgay">
        <p class="dl-muc" :title="mucNgayTitle">{{ mucNgay }}</p>
        <div class="dl-ngay-ds">
          <button v-for="n in cacNgay" :key="n.ngay" type="button" class="dl-ngay" :class="{ chon: !tim.trim() && n.ngay === ngayChon }"
                  :title="`${n.so} ${donVi}`.trim()" @click="emit('chonNgay', n.ngay)">
            <UIcon :name="bieuTuong('calendar_month')" /><strong>{{ n.nhan }}</strong><em>{{ n.so }}</em>
          </button>
        </div>
        <!-- 12/11/2026 (người dùng: "Đơn đã lưu 12.11.26 không cần hiển thị"): danh sách đứng ngay dưới các ngày; chỉ lúc tìm mới có dòng tiêu đề -->
        <p v-if="tim.trim()" class="dl-muc">Kết quả tìm</p>
        <slot name="truoc-ds" />
        <div class="dl-ds"><slot /></div>
        <div v-if="$slots.day" class="dl-day"><slot name="day" /></div>
      </template>
    </div>

    <div v-if="!thu" class="dl-khe" :title="KEO_RONG" @pointerdown="keo" @dblclick="datRong(rongMacDinh)" />
    <slot name="sau" />
  </div>
</template>

<style>
.dl-cot { position: relative; flex: 0 0 var(--dl-rong, 250px); min-width: 0; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.dl-cot.thu { flex-basis: 44px; }
/* khe kéo đổi độ rộng cột: nằm trong khoảng hở 12 px giữa cột và khung bên cạnh */
.dl-khe { position: absolute; top: 0; bottom: 0; right: -12px; width: 10px; cursor: col-resize; touch-action: none; user-select: none; }
.dl-khe::after { content: ""; position: absolute; top: 50%; left: 3px; width: 4px; height: 44px; margin-top: -22px; border-radius: 2px; background: #d9d9d9; }
.dl-khe:hover::after { background: #0d0d0d; }
.dl-trong { position: absolute; inset: 0; display: flex; flex-direction: column; gap: 6px; padding: 10px 8px 0; overflow: hidden; }
.dl-ray { display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 8px 0; }
.dl-so { min-width: 22px; padding: 1px 6px; border-radius: 999px; background: #0d0d0d; color: #fff; font-size: 12px; text-align: center;
  font-variant-numeric: tabular-nums; }
.dl-muc { margin: 6px 0 0 8px; font-size: 12px; font-weight: 600; color: #8f8f8f; }
.dl-ngay-ds { display: flex; flex: 0 1 auto; flex-direction: column; gap: 2px; max-height: 30%; overflow-y: auto; }
.dl-ngay { display: flex; flex: none; align-items: center; gap: 8px; padding: 6px 10px; border-radius: 8px; font-size: 14px; text-align: left; }
.dl-ngay:hover { background: #f4f4f4; }
.dl-ngay strong { font-weight: 500; font-variant-numeric: tabular-nums; }
.dl-ngay em { margin-left: auto; font-style: normal; color: #8f8f8f; }
.dl-ngay.chon, .dl-ngay.chon:hover { background: #0d0d0d; color: #fff; }
.dl-ngay.chon em { color: #fff; }
.dl-ds { flex: 1 1 0; min-height: 0; overflow-y: auto; }
.dl-trong-chu { padding: 10px 8px; font-size: 13px; line-height: 1.4; color: var(--gtdd-chu-phu); }
.dl-hang { display: flex; gap: 4px; padding-right: 4px; border-radius: 8px; }
.dl-hang:hover { background: #f4f4f4; }
.dl-hang.chon { background: #ececec; }
.dl-mo { display: flex; flex: 1 1 0; min-width: 0; flex-direction: column; gap: 1px; padding: 7px 10px; text-align: left; font-size: 13px; }
.dl-mo strong, .dl-mo span, .dl-mo small { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dl-mo strong { font-weight: 500; font-size: 14px; }
.dl-mo.con-thieu strong { color: #c2410c; }
.dl-mo span { color: #5d5d5d; font-variant-numeric: tabular-nums; }
.dl-mo .dl-ten { display: flex; align-items: baseline; gap: 8px; color: inherit; }
.dl-ten strong { flex: 1 1 0; min-width: 0; }
.dl-ten small { flex: none; }
.dl-ten .dl-loai { padding: 0 6px; border: 1px solid #d9d9d9; border-radius: 999px; font-size: 11px; color: #5d5d5d; }
.dl-mo small { font-size: 12px; color: #8f8f8f; }
.dl-khop em { font-style: normal; font-variant-numeric: tabular-nums; }
.dl-cot .thieu { color: #c2410c; }
.dl-day { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 2px 8px; min-height: 40px; padding: 4px 8px;
  border-top: 1px solid #ececec; font-size: 13px; }
@media (max-width: 859px) {
  .dl-cot { flex: none; height: 300px; }
  .dl-cot.thu { height: 44px; }
  .dl-khe { display: none; }
  .dl-ray { flex-direction: row; padding: 4px 8px; }
}
</style>
