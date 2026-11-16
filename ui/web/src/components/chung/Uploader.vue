<script setup lang="ts">
// Tải file lên (03 mục 8, 10-tong-hop mục 3 Uploader): kiểu `menu` = nút 📎 mở menu "Chọn File" (nhiều file) / "Chọn Thư mục" (cả thư mục,
// giữ đường dẫn tương đối) — chọn xong là tải luôn; kiểu `nut` = chọn file rồi bấm nút (⬆ Tải lên kho); kiểu `mot_nut` = một nút có
// nhãn `nhanNut` mở hộp chọn file, chọn xong là tải luôn (`chinh` = nút chính màu đậm). Lọc đuôi theo `accept` ở trình
// duyệt (máy chủ lọc lại), chia lô ≤ 1 GB / 400 file (src/api/tai-len.ts), thanh tiến độ. `khoa` (lý do) → nút tắt, file lỡ chọn không
// gửi. Kết quả từng lô trả qua sự kiện `xong`; lỗi (409 ngữ cảnh, 423, 507 kho đầy…) qua `loi` — trang hiện câu.
// `gui` (16/11/2026): hàm gửi riêng thay cho `url` — nơi nhận không phải máy chủ giao diện trên máy (máy chủ trung tâm nhận từng file).
import { computed, ref } from 'vue'
import type { LoiApi } from '../../api/client'
import { taiLenLo, tuInput, type KetQuaLo, type TepChon } from '../../api/tai-len'
import { bieuTuong } from '../../bieu-tuong'

const props = withDefaults(defineProps<{
  url?: string
  gui?: (ds: TepChon[], tienDo: (da: number, tong: number) => void) => Promise<KetQuaLo<unknown>>
  accept: string
  kieu?: 'menu' | 'nut' | 'mot_nut'
  chinh?: boolean
  khoa?: string
  goiY?: string
  nhanNut?: string
  nhan?: string
  cauDang?: string
}>(), { url: '', gui: undefined, kieu: 'menu', chinh: false, khoa: '', goiY: '', nhanNut: '⬆ Tải lên', nhan: '', cauDang: 'Đang tải {n} file…' })

const emit = defineEmits<{ xong: [ketQua: unknown[], quaLon: TepChon[]]; loi: [loi: LoiApi]; batDau: []; dangTai: [dang: boolean] }>()

const oFile = ref<HTMLInputElement | null>(null)
const oThuMuc = ref<HTMLInputElement | null>(null)
const dang = ref(false)
const tien = ref(0)
const soDang = ref(0)
const daChon = ref<TepChon[]>([])
const duoi = computed(() => props.accept.split(',').map(x => x.trim().toLowerCase()).filter(Boolean))

function hopLe(t: TepChon) {
  const ten = t.file.name.toLowerCase()
  return !duoi.value.length || duoi.value.some(d => ten.endsWith(d))
}

async function gui(ds: TepChon[]) {
  if (!ds.length || props.khoa || dang.value) return
  dang.value = true
  emit('dangTai', true)
  tien.value = 0
  soDang.value = ds.length
  emit('batDau')
  try {
    const tienDo = (da: number, tong: number) => { tien.value = tong ? Math.round((100 * da) / tong) : 0 }
    const kq = props.gui ? await props.gui(ds, tienDo) : await taiLenLo(props.url, ds, tienDo)
    if (kq.ketQua.length || kq.quaLon.length) emit('xong', kq.ketQua, kq.quaLon)
    if (kq.loi) emit('loi', kq.loi)
  } finally {
    dang.value = false
    emit('dangTai', false)
    daChon.value = []
  }
}

function chon(e: Event, thuMuc: boolean) {
  const o = e.target as HTMLInputElement
  const ds = tuInput(o.files).filter(t => !thuMuc || hopLe(t))    // thư mục: chỉ file đúng loại được gửi (như type= của Streamlit)
  o.value = ''
  if (props.kieu === 'nut') daChon.value = ds
  else void gui(ds)
}

const menu = computed(() => [[
  { label: 'Chọn File', icon: bieuTuong('draft'), onSelect: () => oFile.value?.click() },
  { label: 'Chọn Thư mục', icon: bieuTuong('folder'), onSelect: () => oThuMuc.value?.click() },
]])
const cau = computed(() => props.cauDang.replace('{n}', String(soDang.value)))
</script>

<template>
  <div class="flex flex-col gap-2">
    <input ref="oFile" type="file" multiple :accept="accept" class="hidden" @change="chon($event, false)">
    <input ref="oThuMuc" type="file" multiple class="hidden" v-bind="{ webkitdirectory: '' }" @change="chon($event, true)">
    <template v-if="kieu === 'menu'">
      <UDropdownMenu :items="menu" :disabled="!!khoa || dang" :content="{ align: 'start' }">
        <UTooltip :text="goiY" :disabled="!goiY">
          <UButton :icon="bieuTuong('attach_file')" color="neutral" variant="outline" :disabled="!!khoa || dang" :loading="dang"
                   :aria-label="goiY || 'Tải lên'" />
        </UTooltip>
      </UDropdownMenu>
    </template>
    <template v-else-if="kieu === 'mot_nut'">
      <UTooltip :text="khoa || goiY" :disabled="!(khoa || goiY)">
        <UButton :label="nhanNut" :icon="bieuTuong('upload')" :color="chinh ? 'primary' : 'neutral'" :variant="chinh ? 'solid' : 'outline'"
                 :disabled="!!khoa || dang" :loading="dang" @click="oFile?.click()" />
      </UTooltip>
    </template>
    <template v-else>
      <span v-if="nhan" class="text-sm">{{ nhan }}</span>
      <div class="flex flex-wrap items-center gap-2">
        <UButton label="Chọn file" :icon="bieuTuong('draft')" color="neutral" variant="outline" :disabled="!!khoa || dang"
                 @click="oFile?.click()" />
        <span v-if="daChon.length" class="text-sm text-[var(--gtdd-chu-phu)]">{{ daChon.map(t => t.file.name).join(', ') }}</span>
        <UButton :label="nhanNut" color="primary" :disabled="!daChon.length || !!khoa || dang" :loading="dang" @click="gui(daChon)" />
      </div>
    </template>
    <div v-if="dang" class="flex min-w-48 flex-col gap-1">
      <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cau }}</span>
      <UProgress :model-value="tien" size="sm" />
    </div>
  </div>
</template>
