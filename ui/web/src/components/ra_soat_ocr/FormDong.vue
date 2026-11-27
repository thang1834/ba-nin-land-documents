<script setup lang="ts">
// Form một dòng người–thửa của trang Rà soát OCR (05 mục 3.6). Ô theo bố cục máy chủ (ra_soat.hang_form — thứ tự hàng là thứ tự Tab, đi
// ngang trong hàng), nhãn "<chữ cột> · <tên cột>" + 🟨 khi ô tô vàng. Giá trị form là CHỮ THÔ (bản nháp do trang giữ — `nhap`); máy chủ
// đổi kiểu khi Lưu (ô lịch D, ô J gõ / dán tự do, diện tích dấu chấm, giới tính chưa chọn = giữ, loại đất chữ hoa, C của dòng đơn).
// Bấm / đưa tiêu điểm vào ô dữ liệu → phát `tieu-diem(cột)` (khung ảnh tới ô). Enter trong ô chữ = Lưu; Enter trong ô có danh sách gợi ý
// chỉ nhận giá trị (ô I: gõ số rồi Enter vẫn Lưu — enterI). Ô có gợi ý là OChon (18/11/2026 — thay <datalist> của trình duyệt: Chrome cắt
// chữ mục dài, người dùng: "hiển thị chưa đủ nội dung nên không nhìn được để chọn"): danh sách rộng ít nhất bằng ô, mục dài tự xuống dòng,
// gõ tay giá trị ngoài danh sách vẫn được.
import { computed } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import OChon from '../chung/OChon.vue'
import { cauDau, type DauDong } from '../lich_su/lich-su'
import { chuanNgay, CHUA, DA, LOAI, type DongRs, type NhapForm } from './ra-soat'

type BoCuc = [string[], (number | string)[]][]

const props = defineProps<{
  dong: DongRs; boCuc: BoCuc; tenCot: Record<string, string>; goiY: { loai_dat: string[]; dia_chi: string[]; co_dinh: Record<string, string[]> }
  dang: boolean; xungDot: { cot: string; ly_do: string; hien_tai?: string; moi?: string }[]
  dau?: DauDong                  // ô đã có người sửa (máy chủ trung tâm): chấm ở nhãn, rê chuột thấy ai · lúc · giá trị cũ
}>()
const nhap = defineModel<NhapForm>('nhap', { required: true })
const emit = defineEmits<{ 'tieu-diem': [cot: string]; luu: [kieu: 'luu' | 'ke' | 'them'] }>()

const COT_LOAI_DAT = ['Z', 'AE', 'AJ']
const COT_CHON = ['I', 'X', 'R', 'M', 'N', 'AB', 'AG', 'AL']
const NUM = ['AA', 'AF', 'AK']

const hang = computed(() => props.boCuc.map(([cot, rong]) => ({
  cot,
  luoi: rong.includes('stretch') ? rong.map(w => (w === 'stretch' ? 'minmax(0,1fr)' : `${w}px`)).join(' ') : rong.map(w => `minmax(0,${w}fr)`).join(' '),
})))

function nhan(c: string) {
  return `${c} · ${props.tenCot[c] ?? c}` + (props.dong._yellow.includes(c) ? ' 🟨' : '')
}
function danhSach(c: string) {
  const ds = COT_LOAI_DAT.includes(c) ? props.goiY.loai_dat : c === 'X' ? props.goiY.dia_chi : props.goiY.co_dinh[c] ?? []
  return [...new Set(ds.filter(Boolean))]                   // OChon lấy giá trị làm khóa từng mục: bỏ trùng, bỏ rỗng
}
function coGoiY(c: string) {
  return COT_LOAI_DAT.includes(c) || COT_CHON.includes(c)
}

function enter(e: KeyboardEvent) {
  if (e.isComposing || e.ctrlKey || e.metaKey || e.shiftKey) return    // ô có gợi ý (OChon) không gọi hàm này: Enter chỉ nhận giá trị (05 mục 3.6)
  e.preventDefault()
  emit('luu', 'luu')
}
/** Ô I (22/11/2026): gõ số CCCD hoặc chọn "Chết" — ô thường gõ số nên Enter vẫn Lưu như ô chữ; chỉ Enter nhận "Chết" thì không Lưu. */
function enterI(e: KeyboardEvent) {
  if (!danhSach('I').includes(nhap.value.o.I ?? '')) enter(e)          // OChon đã chốt chữ đang gõ trước khi phím nổi lên tới đây
}
function danJ(e: ClipboardEvent) {
  const t = e.target as HTMLInputElement
  const dan = e.clipboardData?.getData('text') ?? ''
  const a = t.selectionStart ?? t.value.length, b = t.selectionEnd ?? a
  const kq = chuanNgay(t.value.slice(0, a) + dan + t.value.slice(b))
  if (!kq) return                                              // không phải ngày đủ: dán như thường (ô nhận mọi chữ)
  e.preventDefault()
  nhap.value.o.J = kq
}
function chonGioiTinh(v: string) {
  nhap.value.o.K = nhap.value.o.K === v ? '' : v
}

// 12/11/2026: thứ tự ba nút = TRANG_THAI của ra-soat.ts = phím Alt+1 / 2 / 3 (trang bắt phím — ra_soat_ocr.vue `phim`); phím ghi ở title
const TT = [
  { v: CHUA, bt: 'schedule', mau: '#64748b' },
  { v: DA, bt: 'check_circle', mau: '#16a34a' },
  { v: LOAI, bt: 'block', mau: '#dc2626' },
] as const
const TOOLTIP_C = 'Tự tính từ mã xã + V + W (V / W trống thì T + U)'
const TOOLTIP_J = 'Ngày hoặc năm; ngày viết kiểu khác tự thành dd/mm/yyyy'
</script>

<template>
  <div class="gtdd-form">
    <UAlert v-for="(x, i) in xungDot" :key="`xd${i}`" color="warning" variant="subtle"
            :description="`Không lưu &quot;${x.cot}&quot;: ${x.ly_do}${x.hien_tai !== undefined ? ` — giờ là &quot;${x.hien_tai}&quot;` : ''}${x.moi !== undefined ? `, bạn nhập &quot;${x.moi}&quot;` : ''}. Form đã theo giá trị hiện có — sửa lại nếu cần rồi Lưu.`" />
    <div v-for="(h, ih) in hang" :key="ih" class="hang" :style="{ gridTemplateColumns: h.luoi }">
      <label v-for="c in h.cot" :key="c" class="o" @focusin="emit('tieu-diem', c)" @click="emit('tieu-diem', c)">
        <UTooltip v-if="dau?.[c]" :text="cauDau(dau[c]!)" :content="{ side: 'top', align: 'start' }" :ui="{ content: 'h-auto max-w-sm', text: 'whitespace-normal' }">
          <span class="nhan nhan--sua">{{ nhan(c) }}</span>
        </UTooltip>
        <span v-else class="nhan">{{ nhan(c) }}</span>
        <!-- D: ô lịch dd/mm/yyyy, năm 1800–2100 -->
        <input v-if="c === 'D'" v-model="nhap.o.D" type="date" min="1800-01-01" max="2100-12-31" :title="dong._goi_y_D || undefined"
               @keydown.enter="enter($event)" />
        <!-- J: gõ / dán tự do (#133): dán ngày kiểu khác → dd/mm/yyyy ngay -->
        <input v-else-if="c === 'J'" v-model="nhap.o.J" placeholder="dd/mm/yyyy hoặc năm" :title="TOOLTIP_J" @paste="danJ"
               @keydown.enter="enter($event)" />
        <!-- K: Nam / Nữ; chưa chọn = giữ nguyên giá trị cũ -->
        <span v-else-if="c === 'K'" class="gioi-tinh" role="radiogroup" :aria-label="nhan(c)">
          <button v-for="g in ['Nam', 'Nữ']" :key="g" type="button" role="radio" :aria-checked="nhap.o.K === g" :class="{ on: nhap.o.K === g }"
                  @click.prevent="chonGioiTinh(g)">{{ g }}</button>
        </span>
        <input v-else-if="c === 'C' && dong.la_dong_don" :value="nhap.o.C" disabled :title="TOOLTIP_C" />
        <OChon v-else-if="coGoiY(c)" v-model="nhap.o[c]" :items="danhSach(c)" :aria-label="nhan(c)" :class="{ hoa: COT_LOAI_DAT.includes(c) }"
               :giu-con-tro="c === 'I'" @keydown.enter="c === 'I' && enterI($event)" />
        <input v-else v-model="nhap.o[c]" :inputmode="NUM.includes(c) ? 'decimal' : undefined" @keydown.enter="enter($event)" />
      </label>
    </div>

    <div class="trang-thai" role="radiogroup" aria-label="Trạng thái rà soát">
      <button v-for="(t, i) in TT" :key="t.v" type="button" role="radio" :aria-checked="nhap.tt === t.v" :title="`${t.v} (Alt+${i + 1})`"
              :style="nhap.tt === t.v ? { background: t.mau, color: '#fff', fontWeight: 600 } : undefined" @click="nhap.tt = t.v">
        <UIcon :name="bieuTuong(t.bt)" class="size-[18px]" /> {{ t.v }}
      </button>
    </div>
    <div class="cuoi">
      <input v-model="nhap.gc" class="ghi-chu" placeholder="Ghi chú người kiểm" aria-label="Ghi chú người kiểm"
             :title="dau?.ghi_chu ? cauDau(dau.ghi_chu) : undefined"
             @keydown.enter="enter($event)" />
      <UTooltip text="Lưu" :kbds="['meta', 'enter']">
        <UButton :icon="bieuTuong('save')" color="primary" :loading="dang" aria-label="Lưu" block @click="emit('luu', 'luu')" />
      </UTooltip>
      <UTooltip text="Lưu và sang dòng kế" :kbds="['meta', 'shift', 'enter']">
        <UButton :icon="bieuTuong('arrow_forward')" color="neutral" variant="outline" :disabled="dang" aria-label="Lưu và sang dòng kế" block
                 @click="emit('luu', 'ke')" />
      </UTooltip>
      <UTooltip text="Thêm dòng chép">
        <UButton :icon="bieuTuong('add')" color="neutral" variant="outline" :disabled="dang" aria-label="Thêm dòng chép" block
                 @click="emit('luu', 'them')" />
      </UTooltip>
    </div>
  </div>
</template>

<style scoped>
.gtdd-form { padding: 16px; display: flex; flex-direction: column; gap: 8px; }
.hang { display: grid; gap: 8px; align-items: end; }
.o { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.nhan { font-size: 13px; line-height: 1.3; color: #374151; }
/* ô đã có người sửa: chấm xanh cuối nhãn (tooltip: ai · lúc · giá trị cũ) */
.nhan--sua { align-self: flex-start; max-width: 100%; }
.nhan--sua::after { content: ''; display: inline-block; width: 6px; height: 6px; margin-left: 5px; border-radius: 50%; background: #3b82f6;
  vertical-align: 1px; }
.o input, .ghi-chu { height: 34px; border: 1px solid var(--gtdd-vien); border-radius: 8px; padding: 0 8px; font: inherit; font-size: 14px; background: #fff;
  min-width: 0; width: 100%; }
.o input:focus, .ghi-chu:focus { outline: 2px solid var(--gtdd-chinh); outline-offset: -1px; }
.o input:disabled { background: var(--gtdd-nen-phu); color: var(--gtdd-chu-phu); }
.o input.hoa { text-transform: uppercase; }
/* ô có gợi ý (OChon): cùng cỡ, cùng viền với các ô chữ của form */
.o :deep(.o-chon__o) { height: 34px; border-radius: 8px; padding: 0 26px 0 8px; background: #fff; }
.o :deep(.o-chon__o:focus) { outline: 2px solid var(--gtdd-chinh); outline-offset: -1px; border-color: var(--gtdd-vien); box-shadow: none; }
.o .hoa :deep(.o-chon__o) { text-transform: uppercase; }
.gioi-tinh { display: grid; grid-template-columns: 1fr 1fr; height: 34px; border: 1px solid var(--gtdd-vien); border-radius: 8px; overflow: hidden; }
.gioi-tinh button { font-size: 14px; color: #4b5563; }
.gioi-tinh button + button { border-left: 1px solid var(--gtdd-vien); }
.gioi-tinh button.on { background: var(--gtdd-chinh); color: #fff; font-weight: 600; }
.trang-thai { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid #dbe3ef; border-radius: 8px; overflow: hidden; background: #f3f6fb;
  margin-top: 4px; }
.trang-thai button { height: 38px; display: flex; justify-content: center; align-items: center; gap: 6px; font-size: 14px; color: #4b5563; }
.trang-thai button + button { border-left: 1px solid #dbe3ef; }
.trang-thai button:hover { background: #e6ebf3; }
.cuoi { display: grid; grid-template-columns: 5fr 1fr 1fr 1fr; gap: 8px; align-items: center; }
.cuoi :deep(button) { height: 34px; }                /* ba nút cao bằng ô Ghi chú (34 px) — thẳng đáy cả hàng */
</style>
