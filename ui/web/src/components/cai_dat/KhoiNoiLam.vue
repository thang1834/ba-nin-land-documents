<script setup lang="ts">
// Khối **Nơi làm** của trang Cài đặt (pages/cai_dat.vue; 16/11/2026, người dùng: "thêm phần chọn nơi làm là máy local hay máy chủ trung
// tâm vào page setting riêng; còn địa bàn làm việc đã có ở góc phải này rồi nha"): Trên máy này / Máy chủ trung tâm, áp chung cho mọi trang
// (nhớ theo trình duyệt — api/noi-lam.ts; trang khác chỉ còn dòng chỉ đọc ONoiLam). Đang chọn máy chủ trung tâm: kiểm địa bàn ở ô Địa bàn
// làm việc góc phải trên đã được cấp trên máy chủ chưa (chưa → câu báo + nút Thử lại; không tự chọn địa bàn khác). Không có phiên máy chủ
// trung tâm (trình duyệt thường, chưa đăng nhập trong app) → câu nhắc, không có ô chọn. Khối tự đủ (UCard riêng) để trang Cài đặt xếp thêm
// khối khác mà không sửa khối này.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { LUA_CHON_NOI_LAM, TRUNG_TAM, useNoiLam, type NoiLam } from '../../api/noi-lam'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { bieuTuong } from '../../bieu-tuong'
import HopThongBao from '../chung/HopThongBao.vue'
import KhungCho from '../chung/KhungCho.vue'

const CAU_CHUA_CO_PHIEN = 'Chọn Nơi làm chỉ có trong app Bá Nin đã đăng nhập máy chủ trung tâm — ở đây luôn làm trên máy này.'

const nl = useNoiLam()
const sanSang = ref(false)
const dangKiem = ref(false)
const loi = ref('')
const tren = computed(() => nl.tt.noiLam === TRUNG_TAM)
const tenDiaBan = computed(() => {
  const d = nl.tt.dsDiaBan.find(x => x.id === nl.tt.diaBanId)
  return d ? `${d.ten_xa} — ${d.ten_tinh}` : ''
})

let lanKiem = 0
async function kiemDiaBan() {
  const lan = ++lanKiem
  loi.value = ''
  if (!tren.value) return
  dangKiem.value = true
  try {
    await nl.napDiaBan()
  } catch (e) {
    if (lan === lanKiem) loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách địa bàn trên máy chủ trung tâm.'
  } finally {
    if (lan === lanKiem) dangKiem.value = false
  }
}
void nl.sanSang.then(kiemDiaBan).finally(() => { sanSang.value = true })
watch(() => trangThai.nguCanh?.dia_ban, () => { void kiemDiaBan() })

function doi(v: string) {
  if (!nl.chon(v as NoiLam)) return
  const ten = LUA_CHON_NOI_LAM.find(x => x.value === v)?.label ?? v
  thongBao(`Nơi làm: ${ten} — áp cho mọi trang.`, 'success')
  void kiemDiaBan()
}
async function thuLai() {
  await nl.hoiLaiApp()
  await kiemDiaBan()
}
</script>

<template>
  <UCard>
    <template #header>
      <h2 class="text-lg font-semibold">Nơi làm</h2>
      <p class="text-sm text-muted">Áp cho mọi trang của app.</p>
    </template>
    <KhungCho v-if="!sanSang" kieu="form" :dong="2" />
    <HopThongBao v-else-if="!nl.tt.coTrungTam" muc="info" :cau="CAU_CHUA_CO_PHIEN" />
    <div v-else class="flex flex-col gap-4">
      <URadioGroup :model-value="nl.tt.noiLam" :items="LUA_CHON_NOI_LAM" variant="card" class="max-w-xl" aria-label="Nơi làm"
                   @update:model-value="(v: string) => doi(v)" />
      <template v-if="tren">
        <KhungCho v-if="dangKiem" kieu="chu" :dong="1" />
        <template v-else-if="loi">
          <HopThongBao muc="error" :cau="loi" />
          <div><UButton label="Thử lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" @click="thuLai" /></div>
        </template>
        <p v-else-if="tenDiaBan" class="flex items-center gap-1.5 text-sm text-muted">
          <UIcon :name="bieuTuong('check_circle')" class="size-4" />
          Địa bàn trên máy chủ: {{ tenDiaBan }} — đổi ở ô Địa bàn làm việc góc phải trên.
        </p>
      </template>
    </div>
  </UCard>
</template>
