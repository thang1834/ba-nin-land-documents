<script setup lang="ts">
// Trang Chạy bước Excel, Nơi làm = Máy chủ trung tâm: Bước 1 (phân loại / tách theo thôn / thôn cũ) chạy ở MÁY THỢ. File Excel TDP tải lên
// cây tệp của địa bàn trên máy chủ (dau_vao/excel/); kết quả của phiên nằm ở dot/<mã phiên>/ trên máy chủ, tải về ở bảng Kết quả. Bước 2 chạy trên máy chủ
// (docs/may-chu-trung-tam.md mục 5h — trang Sổ theo dõi); Bước 3 (đơn Word) máy chủ tự làm cho phiên đang chọn ở khung dưới (Buoc3TrungTam.vue —
// đơn của phiên không nằm trong bảng Kết quả).
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import OTruong from '../chung/OTruong.vue'
import { gioMay } from '../ra_soat_ocr/bao-cao-tt'
import { cacPhien, dsTep, luuVe, moTa, NHAN_KIEU_BUOC_1, taiLenExcel, taiTep, THU_MUC_EXCEL, thuMucBieuMau, xepBuoc1, type TepCay, type ThamSoBuoc1 } from './may-tho'
import Buoc3TrungTam from './Buoc3TrungTam.vue'
import ViecMayTho from './ViecMayTho.vue'

const props = defineProps<{ diaBanId: number }>()

const MOI = '(Phiên mới)'
const KHONG = '(Không chọn)'
const LOC_CHU = [{ value: 'tat_ca', label: 'Tất cả' }, { value: 'co_chu', label: 'Đã có chủ' }, { value: 'can_quy_chu', label: 'Cần quy chủ' }]
const CHE_DO = Object.entries(NHAN_KIEU_BUOC_1).map(([value, label]) => ({ value, label }))
const goiY = `phien_${new Date().toLocaleDateString('sv')}`

const excel = ref<TepCay[]>([])
const ketQua = ref<TepCay[]>([])
const dangTai = ref(true)
const loi = ref('')
const lanNap = ref(0)
const chonPhien = ref(MOI)
const maMoi = ref('')
const ts = ref<ThamSoBuoc1>({ kieu: 'phan_loai', dot: '', moi: '', cu: '', da_xu_ly: '', da_xu_ly_sheet: 'BIEU 01', tdp: '', loc_chu: 'tat_ca' })

const dot = computed(() => (chonPhien.value === MOI ? maMoi.value.trim() || goiY : chonPhien.value))
const phien = computed(() => cacPhien(ketQua.value))
const luaChonPhien = computed(() => [MOI, ...phien.value])
const tenFile = (d: string) => d.slice(THU_MUC_EXCEL.length)
const luaChonExcel = computed(() => excel.value.map(t => ({ label: tenFile(t.duong), value: t.duong })))
const luaChonExcelKhong = computed(() => [{ label: KHONG, value: KHONG }, ...luaChonExcel.value])
const ketQuaPhien = computed(() => ketQua.value.filter(t => t.duong.startsWith(`dot/${dot.value}/`) && !t.duong.startsWith(thuMucBieuMau(dot.value))))

async function nap() {
  dangTai.value = true
  try {
    const [e, k] = await Promise.all([dsTep(props.diaBanId, THU_MUC_EXCEL), dsTep(props.diaBanId, 'dot/')])
    excel.value = e
    ketQua.value = k
    loi.value = ''
  } catch (er) {
    loi.value = er instanceof LoiApi ? er.loi : 'Không đọc được file trên máy chủ.'
  } finally {
    dangTai.value = false
  }
}
watch(() => props.diaBanId, () => { excel.value = []; ketQua.value = []; void nap() }, { immediate: true })

// ---------------------------------------------------------------- tải Excel lên
const tepChon = ref<File[] | null>(null)
const taiLen = useHanhDong(async (ds: File[]) => {
  for (const f of ds) await taiLenExcel(props.diaBanId, f)
  thongBao(`Đã đưa ${ds.length} file lên máy chủ`, 'success')
  await nap()
})
watch(tepChon, ds => {
  if (ds?.length) void taiLen.chay([...ds]).finally(() => { tepChon.value = null })
})

// ---------------------------------------------------------------- xếp việc
const thieu = computed(() => (ts.value.kieu === 'phan_loai' && !ts.value.moi ? 'Chọn file TDP mới.' : ''))
const xep = useHanhDong(async () => {
  const t = { ...ts.value, dot: dot.value, cu: ts.value.cu === KHONG ? '' : ts.value.cu, da_xu_ly: ts.value.da_xu_ly === KHONG ? '' : ts.value.da_xu_ly }
  const r = await xepBuoc1(props.diaBanId, t)
  thongBao(r.daCo ? `${moTa(r.viec)} đang chờ / đang chạy rồi — theo dõi ở bảng dưới` : `Đã xếp ${moTa(r.viec)} cho máy thợ`, r.daCo ? 'info' : 'success')
  lanNap.value++
})

const dangTaiVe = ref('')
const taiVe = useHanhDong(async (t: TepCay) => {
  dangTaiVe.value = t.duong
  try {
    luuVe(await taiTep(props.diaBanId, t.duong), t.duong.split('/').pop()!)
  } finally {
    dangTaiVe.value = ''
  }
})
const COT_KQ: Cot<TepCay>[] = [
  { khoa: 'duong', nhan: 'File', giaTri: t => t.duong.slice(`dot/${dot.value}/`.length), lop: 'whitespace-normal' },
  { khoa: 'co', nhan: 'Cỡ (KB)', so: true, giaTri: t => Math.ceil(t.co / 1024) },
  { khoa: 'sua_luc', nhan: 'Cập nhật', giaTri: t => gioMay(t.sua_luc) },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]
function sauViec(v: { tham_so: Record<string, unknown> }) {
  void nap().then(() => {
    const d = String(v.tham_so.dot ?? '')
    if (d && phien.value.includes(d)) chonPhien.value = d
  })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <section class="flex flex-col gap-4 rounded-xl border border-[var(--gtdd-vien)] p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h4 class="text-lg font-semibold">Bước 1 — ở máy thợ</h4>
        <UButton label="Đọc lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" size="xs" :loading="dangTai" @click="nap()" />
      </div>
      <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
      <div class="flex flex-wrap items-end gap-3">
        <OTruong nhan="Chế độ" class="w-56">
          <USelect v-model="ts.kieu" :items="CHE_DO" class="w-full" />
        </OTruong>
        <OTruong nhan="Mã phiên" class="w-72">
          <USelect v-model="chonPhien" :items="luaChonPhien" class="w-full" />
        </OTruong>
        <OTruong v-if="chonPhien === MOI" nhan="Mã phiên mới" class="w-72">
          <UInput v-model="maMoi" :placeholder="goiY" class="w-full" />
        </OTruong>
      </div>

      <template v-if="ts.kieu === 'phan_loai'">
        <UFileUpload v-model="tepChon" multiple accept=".xlsx,.xlsm,.xls" :preview="false" label="Tải file Excel TDP lên máy chủ"
                     description="Kéo thả hoặc bấm để chọn — trùng tên thì thay file cũ" :icon="bieuTuong('tai_len')" :disabled="taiLen.dang.value"
                     class="w-full" />
        <div class="grid gap-3 md:grid-cols-2">
          <OTruong nhan="TDP mới">
            <USelect v-model="ts.moi" :items="luaChonExcel" placeholder="Chọn file" class="w-full" />
          </OTruong>
          <OTruong nhan="TDP cũ">
            <USelect v-model="ts.cu" :items="luaChonExcelKhong" :placeholder="KHONG" class="w-full" />
          </OTruong>
          <OTruong nhan="Danh sách đã làm (Biểu 1)">
            <USelect v-model="ts.da_xu_ly" :items="luaChonExcelKhong" :placeholder="KHONG" class="w-full" />
          </OTruong>
          <OTruong nhan="Sheet Biểu 1">
            <UInput v-model="ts.da_xu_ly_sheet" class="w-full" />
          </OTruong>
          <OTruong nhan="Tổ dân phố">
            <UInput v-model="ts.tdp" placeholder="Để trống: theo tên file" class="w-full" />
          </OTruong>
        </div>
      </template>
      <OTruong v-else nhan="Lọc theo chủ" class="w-56">
        <USelect v-model="ts.loc_chu" :items="LOC_CHU" class="w-full" />
      </OTruong>

      <div>
        <UTooltip :text="thieu" :disabled="!thieu">
          <UButton label="Xếp Bước 1 cho máy thợ" :icon="bieuTuong('chay')" color="primary" size="lg" :disabled="!!thieu" :loading="xep.dang.value"
                   @click="xep.chay()" />
        </UTooltip>
      </div>
    </section>

    <ViecMayTho :dia-ban-id="diaBanId" :loai="['buoc_1']" :lan-nap="lanNap" @xong="sauViec" />

    <section class="flex flex-col gap-2">
      <p class="text-sm font-medium">Kết quả phiên {{ dot }} trên máy chủ</p>
      <BangDuLieu :cot="COT_KQ" :dong="ketQuaPhien" khoa-dong="duong" :nhan-dong="t => t.duong" :dang-tai="dangTai" :co-trang="0" khong-tim
                  trong="Phiên này chưa có file kết quả trên máy chủ.">
        <template #o-thao_tac="{ dong }">
          <div class="flex justify-end">
            <UButton label="Tải về" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs" :loading="dangTaiVe === dong.duong"
                     :aria-label="`Tải về ${dong.duong}`" @click="taiVe.chay(dong)" />
          </div>
        </template>
      </BangDuLieu>
    </section>

    <Buoc3TrungTam :dia-ban-id="diaBanId" :dot="dot" :tep="ketQua" :dang-tai="dangTai" @xong="nap()" />
  </div>
</template>
