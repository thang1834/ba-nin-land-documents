<script setup lang="ts">
// Trang Cài đặt (16/11/2026, người dùng: "thêm phần chọn nơi làm là máy local hay máy chủ trung tâm vào page setting riêng; còn địa bàn
// làm việc đã có ở góc phải này rồi nha"). Chỉ có trong app Bá Nin trao được phiên máy chủ trung tâm (api/noi-lam.ts themTrangCaiDat —
// không có trong danh sách trang của máy chủ giao diện). Một mục: **Nơi làm** — Trên máy này / Máy chủ trung tâm, áp chung cho mọi trang
// (nhớ theo trình duyệt; trang khác chỉ còn dòng chỉ đọc ONoiLam). Đang chọn máy chủ trung tâm: kiểm địa bàn ở ô Địa bàn làm việc góc phải
// trên đã được cấp trên máy chủ chưa (chưa → câu báo + nút Thử lại; không tự chọn địa bàn khác).
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../api/client'
import { LUA_CHON_NOI_LAM, TRUNG_TAM, useNoiLam, type NoiLam } from '../api/noi-lam'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'

const CAU_CHI_TRONG_APP = 'Trang Cài đặt chỉ có trong app Bá Nin đã đăng nhập máy chủ trung tâm.'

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
  <div class="flex flex-col gap-4">
    <KhungCho v-if="!sanSang" kieu="form" :dong="2" />
    <HopThongBao v-else-if="!nl.tt.coTrungTam" muc="info" :cau="CAU_CHI_TRONG_APP" />
    <template v-else>
      <UFormField label="Nơi làm" description="Áp cho mọi trang của app." class="max-w-xl" :ui="{ label: 'text-base font-medium' }">
        <URadioGroup :model-value="nl.tt.noiLam" :items="LUA_CHON_NOI_LAM" variant="card" class="mt-2"
                     @update:model-value="(v: string) => doi(v)" />
      </UFormField>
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
    </template>
  </div>
</template>
