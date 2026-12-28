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
import { chu } from '../../ngon-ngu'
import { SO_MUC_LIET_KE, SO_MUC_TOM_TAT } from '../../gioi-han'
import { chuThonNho } from '../chung/cap-don-vi'
import OTruong from '../chung/OTruong.vue'
import { nhanLyDoBoQuaZip } from './nhan-may-tho'
import { CO_TEP_TOI_DA, CO_ZIP_TOI_DA, cauTienDo, coMB, duaHoSoQuet, duaZipHoSoQuet, DUOI_HO_SO, taiLenTheoSha, tepTrongThuMuc, type TepDua,
  type TienDoDua } from './may-tho'

const props = defineProps<{ diaBanId: number }>()
const emit = defineEmits<{ xong: [] }>()

const mo = ref(false)
const oThuMuc = ref<HTMLInputElement | null>(null)
const oFile = ref<HTMLInputElement | null>(null)
const oZip = ref<HTMLInputElement | null>(null)
const zip = ref<File | null>(null)
const boQuaZip = ref<{ ten: string; ly_do: string }[]>([])
const loai = ref<'gcn' | 'ddk'>('gcn')
const donVi = ref('')
const tep = ref<TepDua[]>([])
const thuMuc = ref('')
const boQua = ref(0)
const tien = ref<TienDoDua | null>(null)
const LOAI = computed(() => [{ label: chu('dhq.loai_gcn'), value: 'gcn' }, { label: chu('dhq.loai_ddk'), value: 'ddk' }])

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
    boQuaZip.value = kq.bo_qua
    thongBao(chu('dhq.da_dua_zip', { so: kq.so_tep, ten: zip.value.name, don_vi: kq.don_vi, them: kq.them, thay: kq.thay, giu: kq.giu })
      + (kq.so_bo_qua ? chu('dhq.bo_qua_them', { so: kq.so_bo_qua }) : '.'), kq.so_bo_qua ? 'warning' : 'success')
    if (!kq.so_bo_qua) mo.value = false
    emit('xong')
    return
  }
  try {
    const { sha } = await taiLenTheoSha(props.diaBanId, tep.value, t => { tien.value = t })
    const kq = await duaHoSoQuet(props.diaBanId, loai.value, donVi.value, sha)
    thongBao(chu('dhq.da_dua', { so: tep.value.length, don_vi: kq.don_vi, them: kq.them, thay: kq.thay, giu: kq.giu }), 'success')
    mo.value = false
    emit('xong')
  } finally {
    tien.value = null
  }
})
</script>

<template>
  <UButton :label="chu('dhq.nut_mo')" :icon="bieuTuong('upload')" color="neutral" variant="outline" @click="moHop" />
  <UModal v-model:open="mo" :title="chu('dhq.tieu_de')" :dismissible="!dua.dang.value"
          :description="chu('dhq.mo_ta')">
    <template #body>
      <div class="flex flex-col gap-4">
        <input ref="oThuMuc" type="file" multiple class="hidden" v-bind="{ webkitdirectory: '' }" :aria-label="chu('dhq.chon_thu_muc_aria')" @change="chon">
        <input ref="oFile" type="file" multiple :accept="DUOI_HO_SO.join(',')" class="hidden" :aria-label="chu('dhq.chon_file_aria')" @change="chon">
        <input ref="oZip" type="file" accept=".zip" class="hidden" :aria-label="chu('dhq.chon_zip_aria')" @change="chonZip">
        <div class="flex flex-wrap items-center gap-2">
          <UButton :label="chu('dhq.chon_thu_muc')" :icon="bieuTuong('folder')" color="neutral" variant="outline" :disabled="dua.dang.value" @click="oThuMuc?.click()" />
          <UButton :label="chu('dhq.chon_file')" :icon="bieuTuong('draft')" color="neutral" variant="ghost" :disabled="dua.dang.value" @click="oFile?.click()" />
          <UButton :label="chu('dhq.chon_zip')" :icon="bieuTuong('attach_file')" color="neutral" variant="ghost" :disabled="dua.dang.value" @click="oZip?.click()" />
        </div>
        <p v-if="zip" class="text-sm">{{ chu('dhq.zip_file') }} <span class="font-medium">{{ zip.name }}</span> ({{ coMB(zip.size) }}){{ chu('dhq.zip_giai_nen') }}</p>
        <UAlert v-if="zipQuaLon" color="error" variant="subtle" :description="chu('dhq.zip_qua_lon', { co: coMB(CO_ZIP_TOI_DA) })" />
        <UAlert v-if="boQuaZip.length" color="warning" variant="subtle" :title="chu('dhq.bo_qua_zip', { so: boQuaZip.length })"
                :description="boQuaZip.slice(0, SO_MUC_LIET_KE).map(b => `${b.ten}: ${nhanLyDoBoQuaZip(b.ly_do)}`).join(' · ')" />
        <p v-if="tep.length" class="text-sm">
          <span v-if="thuMuc">{{ chu('dhq.thu_muc') }} <span class="font-medium">{{ thuMuc }}</span>: </span>{{ chu('dhq.so_file', { so: tep.length, co: coMB(tongByte) }) }}
          <span v-if="boQua" class="text-[var(--gtdd-chu-phu)]">{{ chu('dhq.bo_qua_khong_pdf', { so: boQua }) }}</span>
        </p>
        <p v-else-if="boQua" class="text-sm">{{ chu('dhq.thu_muc_trong') }}</p>
        <UAlert v-if="quaLon.length" color="error" variant="subtle"
                :description="chu('dhq.file_qua_lon', { so: quaLon.length, co: coMB(CO_TEP_TOI_DA), ds: quaLon.slice(0, SO_MUC_TOM_TAT).map(t => t.duong).join(', ') })" />
        <div class="flex flex-wrap items-end gap-3">
          <OTruong :nhan="chu('dhq.loai')" class="w-48"><USelect v-model="loai" :items="LOAI" class="w-full" :disabled="dua.dang.value" /></OTruong>
          <OTruong :nhan="chu('dhq.don_vi', { cap: chuThonNho(capXaDangChon()) })" class="w-64"><UInput v-model="donVi" class="w-full" :disabled="dua.dang.value" /></OTruong>
          <UButton :label="chu('dhq.dua_len')" :icon="bieuTuong('upload')" color="primary" :loading="dua.dang.value"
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
