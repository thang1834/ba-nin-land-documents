<script setup lang="ts">
// Form một dòng người–thửa của trang Rà soát OCR (05 mục 3.6). Ô theo bố cục máy chủ (ra_soat.hang_form — thứ tự hàng là thứ tự Tab, đi
// ngang trong hàng), nhãn "<chữ cột> · <tên cột>" + 🟨 khi ô tô vàng. Giá trị form là CHỮ THÔ (bản nháp do trang giữ — `nhap`); máy chủ
// đổi kiểu khi Lưu (ô lịch D, ô J gõ / dán tự do, diện tích dấu chấm, giới tính chưa chọn = giữ, loại đất chữ hoa, C của dòng đơn).
// Bấm / đưa tiêu điểm vào ô dữ liệu → phát `tieu-diem(cột)` (khung ảnh tới ô). Enter trong ô chữ = Lưu; Enter trong ô có danh sách gợi ý
// chỉ nhận giá trị (ô I: gõ số rồi Enter vẫn Lưu — enterI). Ô có gợi ý là OChon (18/11/2026 — thay <datalist> của trình duyệt: Chrome cắt
// chữ mục dài, người dùng: "hiển thị chưa đủ nội dung nên không nhìn được để chọn"): danh sách rộng ít nhất bằng ô, mục dài tự xuống dòng,
// gõ tay giá trị ngoài danh sách vẫn được.
import { computed } from 'vue'
import type { ToggleGroupItem } from '@nuxt/ui'
import { PHIM_RA_SOAT } from '../../api/bang-phim'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import OChon from '../chung/OChon.vue'
import { cauDau, type DauDong } from '../lich_su/lich-su'
import { canXemDong } from './can-xem'
import { nhanGoiYD } from './nhan-van-de'
import { chuanNgay, CHUA, DA, LOAI, mucGoiYRs, nhanTenCotRs, type DongRs, type NhapForm } from './ra-soat'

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
  luoi: rong.includes('stretch') ? rong.map(w => (w === 'stretch' ? 'minmax(0,var(--gtdd-phan-1))' : `${w}px`)).join(' ') : rong.map(w => `minmax(0,${w}fr)`).join(' '),
})))

const canXem = computed(() => canXemDong(props.dong))          // CN-8: ô cần xem theo RapidOCR (cờ TO_O_CAN_XEM, tắt sẵn)

function nhan(c: string) {
  return `${c} · ${nhanTenCotRs(props.tenCot[c] ?? c)}` + (props.dong._yellow.includes(c) ? ' 🟨' : '')
}
function danhSach(c: string) {
  const ds = COT_LOAI_DAT.includes(c) ? props.goiY.loai_dat : c === 'X' ? props.goiY.dia_chi : props.goiY.co_dinh[c] ?? []
  // bỏ trùng, bỏ rỗng; nhãn gợi ý cố định theo ngôn ngữ, giá trị giữ nguyên (#1046 đợt 141)
  return [...new Set(ds.filter(Boolean))].map(mucGoiYRs)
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
  if (!danhSach('I').some(m => m.value === (nhap.value.o.I ?? ''))) enter(e)          // OChon đã chốt chữ đang gõ trước khi phím nổi lên tới đây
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
/** Nam / Nữ: bấm lại nút đang chọn thì bỏ chọn (về '' = giữ giá trị cũ khi Lưu) — UToggleGroup trả rỗng khi bỏ chọn. */
function chonGioiTinh(v: unknown) {
  nhap.value.o.K = typeof v === 'string' ? v : ''
}
/** Trạng thái luôn có một giá trị: bấm lại nút đang chọn (UToggleGroup trả rỗng) thì giữ nguyên. */
function chonTrangThai(v: unknown) {
  if (typeof v === 'string' && v) nhap.value.tt = v
}

// nhãn qua khóa rsfd.* (#1046), giá trị Nam/Nữ gửi máy chủ giữ nguyên; computed để đổi ngôn ngữ vẽ lại ngay
const GIOI_TINH = computed(() => [{ label: chu('rsfd.nam'), value: 'Nam' }, { label: chu('rsfd.nu'), value: 'Nữ' }])
// 12/11/2026: thứ tự ba nút = TRANG_THAI của ra-soat.ts = phím Alt+1 / 2 / 3 (trang bắt phím — ra_soat_ocr.vue `phim`); phím ghi ở tooltip.
// 28/11/2026: UToggleGroup (Nuxt UI 4.13) — màu nút đang chọn theo trạng thái: xám / xanh lá / đỏ
const TT = computed((): ToggleGroupItem[] => [
  { value: CHUA, label: chu('rsfd.tt_chua'), icon: bieuTuong('schedule'), activeColor: 'neutral', class: 'data-[state=on]:bg-(--gtdd-chu-phu)' },
  { value: DA, label: chu('rsfd.tt_da'), icon: bieuTuong('check_circle'), activeColor: 'success' },
  { value: LOAI, label: chu('rsfd.tt_loai'), icon: bieuTuong('block'), activeColor: 'error' },
])
</script>

<template>
  <div class="gtdd-form">
    <UAlert v-for="(x, i) in xungDot" :key="`xd${i}`" color="warning" variant="subtle"
            :description="chu('rsfd.xung_dot', { cot: x.cot, ly_do: x.ly_do, hien_tai: x.hien_tai !== undefined ? chu('rsfd.xung_dot_hien_tai', { gia_tri: x.hien_tai }) : '', moi: x.moi !== undefined ? chu('rsfd.xung_dot_moi', { gia_tri: x.moi }) : '' })" />
    <div v-for="(h, ih) in hang" :key="ih" class="hang" :style="{ gridTemplateColumns: h.luoi }">
      <UFormField v-for="c in h.cot" :key="c" class="o" :ui="{ label: 'text-[length:var(--gtdd-co-chu-13)] leading-[var(--gtdd-dong-1-3)] font-normal', container: 'mt-0.5' }"
                  @focusin="emit('tieu-diem', c)" @click="emit('tieu-diem', c)">
        <template #label>
          <UTooltip v-if="dau?.[c]" :text="cauDau(dau[c]!)" :content="{ side: 'top', align: 'start' }" :ui="{ content: 'h-auto max-w-sm', text: 'whitespace-normal' }">
            <span class="nhan--sua">{{ nhan(c) }}</span>
          </UTooltip>
          <template v-else>{{ nhan(c) }}</template>
          <UBadge v-if="canXem.includes(c)" :label="chu('rsfd.can_xem')" color="warning" variant="subtle" size="sm" class="ml-1" />
        </template>
        <!-- D: ô lịch dd/mm/yyyy, năm 1800–2100 -->
        <UTooltip v-if="c === 'D'" :text="nhanGoiYD(dong._goi_y_D) || undefined">
          <UInput v-model="nhap.o.D" type="date" min="1800-01-01" max="2100-12-31" class="w-full" @keydown.enter="enter($event)" />
        </UTooltip>
        <!-- J: gõ / dán tự do (#133): dán ngày kiểu khác → dd/mm/yyyy ngay -->
        <UTooltip v-else-if="c === 'J'" :text="chu('rsfd.tooltip_j')">
          <UInput v-model="nhap.o.J" :placeholder="chu('rsfd.ngay_ph')" class="w-full" @paste="danJ" @keydown.enter="enter($event)" />
        </UTooltip>
        <!-- K: Nam / Nữ; chưa chọn = giữ nguyên giá trị cũ -->
        <UToggleGroup v-else-if="c === 'K'" type="single" :items="GIOI_TINH" :model-value="nhap.o.K || undefined" :aria-label="nhan(c)"
                      color="neutral" variant="ghost" active-color="primary" active-variant="solid" attached class="gioi-tinh"
                      @update:model-value="chonGioiTinh" />
        <UTooltip v-else-if="c === 'C' && dong.la_dong_don" :text="chu('rsfd.tooltip_c')">
          <div><UInput :model-value="nhap.o.C" disabled class="w-full" /></div>
        </UTooltip>
        <OChon v-else-if="coGoiY(c)" v-model="nhap.o[c]" :items="danhSach(c)" :aria-label="nhan(c)" :class="{ hoa: COT_LOAI_DAT.includes(c) }"
               :giu-con-tro="c === 'I'" @keydown.enter="c === 'I' && enterI($event)" />
        <UInput v-else v-model="nhap.o[c]" :inputmode="NUM.includes(c) ? 'decimal' : undefined" class="w-full" @keydown.enter="enter($event)" />
      </UFormField>
    </div>

    <UToggleGroup type="single" :items="TT" :model-value="nhap.tt" :aria-label="chu('rsfd.aria_trang_thai')" color="neutral" variant="ghost"
                  active-variant="solid" attached class="trang-thai" @update:model-value="chonTrangThai">
      <template #default="{ item, index }">
        <UTooltip :text="`${item.label} (Alt+${index + 1})`">
          <span class="inline-flex items-center gap-1.5">{{ item.label }}</span>
        </UTooltip>
      </template>
    </UToggleGroup>
    <div class="cuoi">
      <UTooltip :text="dau?.ghi_chu ? cauDau(dau.ghi_chu) : undefined">
        <UInput v-model="nhap.gc" class="ghi-chu" :placeholder="chu('rsfd.ghi_chu')" :aria-label="chu('rsfd.ghi_chu')" @keydown.enter="enter($event)" />
      </UTooltip>
      <UTooltip :text="chu('rsfd.luu')" :kbds="PHIM_RA_SOAT.luu">
        <UButton :icon="bieuTuong('save')" color="primary" :loading="dang" :aria-label="chu('rsfd.luu')" block @click="emit('luu', 'luu')" />
      </UTooltip>
      <UTooltip :text="chu('rsfd.luu_ke')" :kbds="PHIM_RA_SOAT.luu_ke">
        <UButton :icon="bieuTuong('arrow_forward')" color="neutral" variant="outline" :disabled="dang" :aria-label="chu('rsfd.luu_ke')" block
                 @click="emit('luu', 'ke')" />
      </UTooltip>
      <UTooltip :text="chu('rsfd.them_dong_chep')">
        <UButton :icon="bieuTuong('add')" color="neutral" variant="outline" :disabled="dang" :aria-label="chu('rsfd.them_dong_chep')" block
                 @click="emit('luu', 'them')" />
      </UTooltip>
    </div>
  </div>
</template>

<style scoped>
.gtdd-form { padding: var(--gtdd-khoang-16); display: flex; flex-direction: column; gap: var(--gtdd-khoang-8); }
.hang { display: grid; gap: var(--gtdd-khoang-8); align-items: end; }
.o { min-width: var(--gtdd-khoang-0); }
/* ô đã có người sửa: chấm xanh cuối nhãn (tooltip: ai · lúc · giá trị cũ) */
.nhan--sua { align-self: flex-start; max-width: var(--gtdd-khoang-100-phan-tram); }
.nhan--sua::after { content: ''; display: inline-block; width: var(--gtdd-khoang-6); height: var(--gtdd-khoang-6); margin-left: var(--gtdd-khoang-5); border-radius: var(--gtdd-bo-goc-tron); background: var(--gtdd-cham-sua);
  vertical-align: var(--gtdd-khoang-1); }
/* ô nhập (UInput, ô có gợi ý OChon — UInputMenu) cao 34 px như nút ở hàng cuối */
.o :deep(input), .ghi-chu :deep(input) { height: var(--gtdd-khoang-34); font-size: var(--gtdd-co-chu-14); }
.o .hoa :deep(input) { text-transform: uppercase; }
/* Nam / Nữ và ba nút Trạng thái: giữ hình thanh chia ô như trước UToggleGroup (khung viền, vạch ngăn, góc vuông bên trong) — không có
   khung thì nút chưa chọn trông như chữ thường; chữ một dòng (máy tính bảng 1024 px: "Chưa kiểm" không xuống dòng) */
.gioi-tinh { display: grid; grid-template-columns: var(--gtdd-luoi-2); height: var(--gtdd-khoang-34); border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc); overflow: hidden; }
.gioi-tinh :deep(button) { justify-content: center; min-width: var(--gtdd-khoang-0); height: var(--gtdd-khoang-32); padding-inline: var(--gtdd-khoang-2); border-radius: var(--gtdd-khoang-0); }
/* minmax(0, …) + đệm ngang 2 px (01/12/2026, UX-6): ô K hẹp (khung form ở 1024 / 390 px) thì hai nút co lại, không cắt mất nút Nữ */
.gioi-tinh :deep(button + button) { border-left: var(--gtdd-khoang-1) solid var(--gtdd-vien); }
.trang-thai { display: grid; grid-template-columns: var(--gtdd-luoi-3-deu); margin-top: var(--gtdd-khoang-4); border: var(--gtdd-khoang-1) solid var(--gtdd-vien-trang-thai); border-radius: var(--gtdd-bo-goc); overflow: hidden;
  background: var(--gtdd-nen-trang-thai); }
.trang-thai :deep(button) { justify-content: center; height: var(--gtdd-khoang-38); border-radius: var(--gtdd-khoang-0); padding-inline: var(--gtdd-khoang-4); white-space: nowrap; }
.trang-thai :deep(button + button) { border-left: var(--gtdd-khoang-1) solid var(--gtdd-vien-trang-thai); }
/* khung overflow: hidden cắt viền tiêu điểm phía ngoài nút → vẽ viền vào trong để Tab bằng bàn phím vẫn thấy nút đang đứng */
.gioi-tinh :deep(button:focus-visible), .trang-thai :deep(button:focus-visible) { outline: var(--gtdd-khoang-2) solid var(--gtdd-chinh); outline-offset: var(--gtdd-khoang-am-4); }
.cuoi { display: grid; grid-template-columns: var(--gtdd-phan-5) var(--gtdd-phan-1) var(--gtdd-phan-1) var(--gtdd-phan-1); gap: var(--gtdd-khoang-8); align-items: center; }
.cuoi :deep(button) { height: var(--gtdd-khoang-34); }                /* ba nút cao bằng ô Ghi chú (34 px) — thẳng đáy cả hàng */
</style>
