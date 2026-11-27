<script setup lang="ts">
// Trang Chạy bước OCR (máy chủ trung tâm): nút "Đưa thư mục hồ sơ lên" — chọn thư mục hồ sơ quét chờ OCR của một đơn vị (chứa
// các thư mục <Mã>/, như dau_vao/ho_so_quet/<đơn vị>/ trên máy) hoặc từng file, rồi đưa lên máy chủ: chỉ tải file máy chủ chưa có (sha256),
// rồi ghi danh sách vào hồ sơ quét của đơn vị (PUT /dia-ban/{id}/ho-so-quet). Thay lệnh day_len --ho-so-quet của quản trị viên.
// 18/11/2026: nút Chọn file ZIP — một file .zip của đơn vị gửi nguyên lên, máy chủ giải nén an toàn (PUT /ho-so-quet/zip — lõi Bước 4
// ingest.check_zip, chỉ PDF / ảnh) như trang trên máy nhận .zip; đơn vị mặc định = tên file ZIP.
import { computed, ref } from 'vue'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capXaDangChon } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chuThonNho } from '../chung/cap-don-vi'
import OTruong from '../chung/OTruong.vue'
import { CO_TEP_TOI_DA, CO_ZIP_TOI_DA, cauTienDo, coMB, duaHoSoQuet, duaZipHoSoQuet, DUOI_HO_SO, taiLenTheoSha, tepTrongThuMuc, type TepDua,
  type TienDoDua } from './may-tho'

const props = defineProps<{ diaBanId: number }>()
const emit = defineEmits<{ xong: [] }>()

const mo = ref(false)
const oThuMuc = ref<HTMLInputElement | null>(null)
const oFile = ref<HTMLInputElement | null>(null)
const oZip = ref<HTMLInputElement | null>(null)
const zip = ref<File | null>(null)
const boQuaZip = ref<string[]>([])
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
  zip.value = null
  if (kq.thuMuc) donVi.value = kq.thuMuc
}
function chonZip(e: Event) {
  const o = e.target as HTMLInputElement
  const f = o.files?.[0] ?? null
  o.value = ''
  if (!f) return
  zip.value = f
  tep.value = []
  thuMuc.value = ''
  boQua.value = 0
  boQuaZip.value = []
  donVi.value = f.name.replace(/\.zip$/i, '')
}
const zipQuaLon = computed(() => !!zip.value && zip.value.size > CO_ZIP_TOI_DA)
function moHop() {
  tep.value = []
  zip.value = null
  boQuaZip.value = []
  thuMuc.value = ''
  boQua.value = 0
  tien.value = null
  mo.value = true
}

const dua = useHanhDong(async () => {
  if (zip.value) {
    const kq = await duaZipHoSoQuet(props.diaBanId, loai.value, donVi.value, zip.value)
    boQuaZip.value = kq.bo_qua.map(b => `${b.ten}: ${b.ly_do}`)
    thongBao(`Đã đưa ${kq.so_tep} file trong ${zip.value.name} của ${kq.don_vi} lên — thêm ${kq.them}, thay ${kq.thay}, giữ ${kq.giu}`
      + (kq.so_bo_qua ? `; bỏ qua ${kq.so_bo_qua} file.` : '.'), kq.so_bo_qua ? 'warning' : 'success')
    if (!kq.so_bo_qua) mo.value = false
    emit('xong')
    return
  }
  try {
    const { sha } = await taiLenTheoSha(props.diaBanId, tep.value, t => { tien.value = t })
    const kq = await duaHoSoQuet(props.diaBanId, loai.value, donVi.value, sha)
    thongBao(`Đã đưa ${tep.value.length} file của ${kq.don_vi} lên — thêm ${kq.them}, thay ${kq.thay}, giữ ${kq.giu}.`, 'success')
    mo.value = false
    emit('xong')
  } finally {
    tien.value = null
  }
})
</script>

<template>
  <UButton label="Đưa thư mục hồ sơ lên" :icon="bieuTuong('upload')" color="neutral" variant="outline" size="xs" @click="moHop" />
  <UModal v-model:open="mo" title="Đưa hồ sơ quét lên" :dismissible="!dua.dang.value"
          description="Chọn thư mục của một đơn vị, từng file PDF / ảnh, hoặc một file ZIP.">
    <template #body>
      <div class="flex flex-col gap-4">
        <input ref="oThuMuc" type="file" multiple class="hidden" v-bind="{ webkitdirectory: '' }" aria-label="Chọn thư mục hồ sơ" @change="chon">
        <input ref="oFile" type="file" multiple :accept="DUOI_HO_SO.join(',')" class="hidden" aria-label="Chọn file hồ sơ" @change="chon">
        <input ref="oZip" type="file" accept=".zip" class="hidden" aria-label="Chọn file ZIP hồ sơ" @change="chonZip">
        <div class="flex flex-wrap items-center gap-2">
          <UButton label="Chọn thư mục" :icon="bieuTuong('folder')" color="neutral" variant="outline" :disabled="dua.dang.value" @click="oThuMuc?.click()" />
          <UButton label="Chọn file" :icon="bieuTuong('draft')" color="neutral" variant="ghost" :disabled="dua.dang.value" @click="oFile?.click()" />
          <UButton label="Chọn file ZIP" :icon="bieuTuong('attach_file')" color="neutral" variant="ghost" :disabled="dua.dang.value" @click="oZip?.click()" />
        </div>
        <p v-if="zip" class="text-sm">File <span class="font-medium">{{ zip.name }}</span> ({{ coMB(zip.size) }}) — máy chủ giải nén, chỉ lấy PDF / ảnh.</p>
        <UAlert v-if="zipQuaLon" color="error" variant="subtle" :description="`File ZIP lớn hơn ${coMB(CO_ZIP_TOI_DA)} — chia nhỏ hoặc chọn cả thư mục.`" />
        <UAlert v-if="boQuaZip.length" color="warning" variant="subtle" :title="`Bỏ qua ${boQuaZip.length} file trong ZIP`"
                :description="boQuaZip.slice(0, 10).join(' · ')" />
        <p v-if="tep.length" class="text-sm">
          <span v-if="thuMuc">Thư mục <span class="font-medium">{{ thuMuc }}</span>: </span>{{ tep.length }} file ({{ coMB(tongByte) }})
          <span v-if="boQua" class="text-[var(--gtdd-chu-phu)]"> — bỏ qua {{ boQua }} file không phải PDF / ảnh</span>
        </p>
        <p v-else-if="boQua" class="text-sm">Thư mục không có file PDF / ảnh nào.</p>
        <UAlert v-if="quaLon.length" color="error" variant="subtle"
                :description="`${quaLon.length} file lớn hơn ${coMB(CO_TEP_TOI_DA)}, không đưa lên được: ${quaLon.slice(0, 5).map(t => t.duong).join(', ')}`" />
        <div class="flex flex-wrap items-end gap-3">
          <OTruong nhan="Loại" class="w-48"><USelect v-model="loai" :items="LOAI" class="w-full" :disabled="dua.dang.value" /></OTruong>
          <OTruong :nhan="`Đơn vị (${chuThonNho(capXaDangChon())})`" class="w-64"><UInput v-model="donVi" class="w-full" :disabled="dua.dang.value" /></OTruong>
          <UButton label="Đưa lên máy chủ" :icon="bieuTuong('upload')" color="primary" :loading="dua.dang.value"
                   :disabled="!(tep.length || zip) || !!quaLon.length || zipQuaLon || !donVi.trim()" @click="dua.chay()" />
        </div>
        <div v-if="tien" class="flex flex-col gap-1">
          <span class="text-sm text-[var(--gtdd-chu-phu)]">{{ cauTienDo(tien) }}</span>
          <UProgress :model-value="phanTram" size="sm" />
        </div>
      </div>
    </template>
  </UModal>
</template>
