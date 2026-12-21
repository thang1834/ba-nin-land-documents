<script setup lang="ts">
// Tải file lên (03 mục 8, 10-tong-hop mục 3 Uploader, đã xoá 17/12/2026): kiểu `menu` = nút 📎 mở menu "Chọn File" (nhiều file) / "Chọn Thư mục" (cả thư mục,
// giữ đường dẫn tương đối) — chọn xong là tải luôn; kiểu `mot_nut` = một nút có
// nhãn `nhanNut` mở hộp chọn file, chọn xong là tải luôn (`chinh` = nút chính màu đậm). Lọc đuôi theo `accept` ở trình
// duyệt (máy chủ lọc lại), thanh tiến độ. `khoa` (lý do) → nút tắt, file lỡ chọn không gửi. `gui` (16/11/2026): hàm gửi của trang (máy
// chủ trung tâm nhận từng file — vd ra_soat_ocr/chia-gop-nguon.ts). Kết quả trả qua sự kiện `xong`; lỗi qua `loi` — trang hiện câu.
import { computed, ref } from 'vue'
import type { LoiApi } from '../../api/client'
import { tuInput, type KetQuaLo, type TepChon } from '../../api/tai-len'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'

const props = withDefaults(defineProps<{
  gui: (ds: TepChon[], tienDo: (da: number, tong: number) => void) => Promise<KetQuaLo<unknown>>
  accept: string
  kieu?: 'menu' | 'mot_nut'
  chinh?: boolean
  khoa?: string
  goiY?: string
  nhanNut?: string
  cauDang?: string
}>(), { kieu: 'menu', chinh: false, khoa: '', goiY: '', nhanNut: undefined, cauDang: undefined })

const emit = defineEmits<{ xong: [ketQua: unknown[], quaLon: TepChon[]]; loi: [loi: LoiApi]; batDau: []; dangTai: [dang: boolean] }>()

const oFile = ref<HTMLInputElement | null>(null)
const oThuMuc = ref<HTMLInputElement | null>(null)
const dang = ref(false)
const tien = ref(0)
const soDang = ref(0)
const duoi = computed(() => props.accept.split(',').map(x => x.trim().toLowerCase()).filter(Boolean))

function hopLe(t: TepChon) {
  const ten = t.file.name.toLowerCase()
  return !duoi.value.length || duoi.value.some(d => ten.endsWith(d))
}

async function guiTep(ds: TepChon[]) {
  if (!ds.length || props.khoa || dang.value) return
  dang.value = true
  emit('dangTai', true)
  tien.value = 0
  soDang.value = ds.length
  emit('batDau')
  try {
    const tienDo = (da: number, tong: number) => { tien.value = tong ? Math.round((100 * da) / tong) : 0 }
    const kq = await props.gui(ds, tienDo)
    if (kq.ketQua.length || kq.quaLon.length) emit('xong', kq.ketQua, kq.quaLon)
    if (kq.loi) emit('loi', kq.loi)
  } finally {
    dang.value = false
    emit('dangTai', false)
  }
}

function chon(e: Event, thuMuc: boolean) {
  const o = e.target as HTMLInputElement
  const ds = tuInput(o.files).filter(t => !thuMuc || hopLe(t))    // thư mục: chỉ file đúng loại được gửi (như type= của Streamlit)
  o.value = ''
  void guiTep(ds)
}

const menu = computed(() => [[
  { label: chu('chung.chon_file'), icon: bieuTuong('draft'), onSelect: () => oFile.value?.click() },
  { label: chu('chung.chon_thu_muc'), icon: bieuTuong('folder'), onSelect: () => oThuMuc.value?.click() },
]])
const cau = computed(() => (props.cauDang ?? chu('chung.tai_len_dang')).replace('{n}', String(soDang.value)))
</script>

<template>
  <div class="flex flex-col gap-2">
    <input ref="oFile" type="file" multiple :accept="accept" class="hidden" @change="chon($event, false)">
    <input ref="oThuMuc" type="file" multiple class="hidden" v-bind="{ webkitdirectory: '' }" @change="chon($event, true)">
    <template v-if="kieu === 'menu'">
      <UDropdownMenu :items="menu" :disabled="!!khoa || dang" :content="{ align: 'start' }">
        <UTooltip :text="goiY" :disabled="!goiY">
          <UButton :icon="bieuTuong('attach_file')" color="neutral" variant="outline" :disabled="!!khoa || dang" :loading="dang"
                   :aria-label="goiY || chu('chung.tai_len')" />
        </UTooltip>
      </UDropdownMenu>
    </template>
    <template v-else>
      <UTooltip :text="khoa || goiY" :disabled="!(khoa || goiY)">
        <UButton :label="nhanNut ?? chu('chung.tai_len_nut')" :icon="bieuTuong('upload')" :color="chinh ? 'primary' : 'neutral'" :variant="chinh ? 'solid' : 'outline'"
                 :disabled="!!khoa || dang" :loading="dang" @click="oFile?.click()" />
      </UTooltip>
    </template>
    <div v-if="dang" class="flex min-w-48 flex-col gap-1">
      <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cau }}</span>
      <UProgress :model-value="tien" size="sm" />
    </div>
  </div>
</template>
