<script setup lang="ts">
// Trang Chạy bước OCR, Nơi làm = Máy chủ trung tâm: nút "Đưa thư mục hồ sơ lên" — chọn thư mục hồ sơ quét chờ OCR của một đơn vị (chứa
// các thư mục <Mã>/, như dau_vao/ho_so_quet/<đơn vị>/ trên máy) hoặc từng file, rồi đưa lên máy chủ: chỉ tải file máy chủ chưa có (sha256),
// rồi ghi danh sách vào hồ sơ quét của đơn vị (PUT /dia-ban/{id}/ho-so-quet). Thay lệnh day_len --ho-so-quet của quản trị viên.
import { computed, ref } from 'vue'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import OTruong from '../chung/OTruong.vue'
import { CO_TEP_TOI_DA, cauTienDo, coMB, duaHoSoQuet, DUOI_HO_SO, taiLenTheoSha, tepTrongThuMuc, type TepDua, type TienDoDua } from './may-tho'

const props = defineProps<{ diaBanId: number }>()
const emit = defineEmits<{ xong: [] }>()

const mo = ref(false)
const oThuMuc = ref<HTMLInputElement | null>(null)
const oFile = ref<HTMLInputElement | null>(null)
const loai = ref<'gcn' | 'ddk'>('gcn')
const donVi = ref('')
const tep = ref<TepDua[]>([])
const thuMuc = ref('')
const boQua = ref(0)
const tien = ref<TienDoDua | null>(null)
const LOAI = [{ label: 'Hồ sơ GCN', value: 'gcn' }, { label: 'Đơn ĐKĐĐ đã ký', value: 'ddk' }]

const tongByte = computed(() => tep.value.reduce((s, t) => s + t.tep.size, 0))
const quaLon = computed(() => tep.value.filter(t => t.tep.size > CO_TEP_TOI_DA))
const phanTram = computed(() => (tien.value?.tong ? Math.round((100 * tien.value.xong) / tien.value.tong) : 0))

function chon(e: Event) {
  const o = e.target as HTMLInputElement
  const kq = tepTrongThuMuc(o.files ?? [], DUOI_HO_SO)
  o.value = ''
  tep.value = kq.tep
  thuMuc.value = kq.thuMuc
  boQua.value = kq.boQua
  if (kq.thuMuc) donVi.value = kq.thuMuc
}
function moHop() {
  tep.value = []
  thuMuc.value = ''
  boQua.value = 0
  tien.value = null
  mo.value = true
}

const dua = useHanhDong(async () => {
  try {
    const { sha, daTai, byteTai } = await taiLenTheoSha(props.diaBanId, tep.value, t => { tien.value = t })
    const kq = await duaHoSoQuet(props.diaBanId, loai.value, donVi.value, sha)
    thongBao(`Đã đưa ${tep.value.length} file của ${kq.don_vi} lên máy chủ — thêm ${kq.them}, thay ${kq.thay}, giữ ${kq.giu}; tải ${daTai} file`
      + ` (${coMB(byteTai)})`, 'success')
    mo.value = false
    emit('xong')
  } finally {
    tien.value = null
  }
})
</script>

<template>
  <UButton label="Đưa thư mục hồ sơ lên" :icon="bieuTuong('upload')" color="neutral" variant="outline" size="xs" @click="moHop" />
  <UModal v-model:open="mo" title="Đưa hồ sơ quét lên máy chủ" :dismissible="!dua.dang.value"
          description="Chọn thư mục của một đơn vị (chứa các thư mục hồ sơ) hoặc từng file PDF / ảnh. Chỉ file máy chủ chưa có mới phải tải lên.">
    <template #body>
      <div class="flex flex-col gap-4">
        <input ref="oThuMuc" type="file" multiple class="hidden" v-bind="{ webkitdirectory: '' }" aria-label="Chọn thư mục hồ sơ" @change="chon">
        <input ref="oFile" type="file" multiple :accept="DUOI_HO_SO.join(',')" class="hidden" aria-label="Chọn file hồ sơ" @change="chon">
        <div class="flex flex-wrap items-center gap-2">
          <UButton label="Chọn thư mục" :icon="bieuTuong('folder')" color="neutral" variant="outline" :disabled="dua.dang.value" @click="oThuMuc?.click()" />
          <UButton label="Chọn file" :icon="bieuTuong('draft')" color="neutral" variant="ghost" :disabled="dua.dang.value" @click="oFile?.click()" />
        </div>
        <p v-if="tep.length" class="text-sm">
          <span v-if="thuMuc">Thư mục <span class="font-medium">{{ thuMuc }}</span>: </span>{{ tep.length }} file ({{ coMB(tongByte) }})
          <span v-if="boQua" class="text-[var(--gtdd-chu-phu)]"> — bỏ qua {{ boQua }} file không phải PDF / ảnh</span>
        </p>
        <p v-else-if="boQua" class="text-sm">Thư mục không có file PDF / ảnh nào.</p>
        <UAlert v-if="quaLon.length" color="error" variant="subtle"
                :description="`${quaLon.length} file lớn hơn ${coMB(CO_TEP_TOI_DA)}, máy chủ không nhận: ${quaLon.slice(0, 5).map(t => t.duong).join(', ')}`" />
        <div class="flex flex-wrap items-end gap-3">
          <OTruong nhan="Loại" class="w-48"><USelect v-model="loai" :items="LOAI" class="w-full" :disabled="dua.dang.value" /></OTruong>
          <OTruong nhan="Đơn vị (thôn)" class="w-64"><UInput v-model="donVi" class="w-full" :disabled="dua.dang.value" /></OTruong>
          <UButton label="Đưa lên máy chủ" :icon="bieuTuong('upload')" color="primary" :loading="dua.dang.value"
                   :disabled="!tep.length || !!quaLon.length || !donVi.trim()" @click="dua.chay()" />
        </div>
        <div v-if="tien" class="flex flex-col gap-1">
          <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cauTienDo(tien) }}</span>
          <UProgress :model-value="phanTram" size="sm" />
        </div>
      </div>
    </template>
  </UModal>
</template>
