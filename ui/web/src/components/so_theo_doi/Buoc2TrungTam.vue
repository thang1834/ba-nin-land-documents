<script setup lang="ts">
// Hộp "Thêm thửa từ Bước 1" của trang Sổ theo dõi khi Nơi làm = Máy chủ trung tâm (16/11/2026): chọn phiên Bước 1 có danh sách phân
// loại trên máy chủ rồi chạy Bước 2 ở đó (việc do máy chủ làm — buoc-2-tt.ts). Sổ chỉ nhận thửa mới và ô xã / tờ-thửa 3 cấp còn
// trống; ô đã nhập không đổi. Xong thì phát `xong` để trang đọc lại sổ; "Xung đột nguồn" của lần chạy gần nhất hiện ngay trong hộp.
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import OTruong from '../chung/OTruong.vue'
import { choViec, dangMo, gioMay, type ViecTt } from '../ra_soat_ocr/bao-cao-tt'
import { CAU_CHUA_CO_PHIEN, CAU_QUA_HAN_BUOC_2, cauKetQua, cauViecBuoc2, cauXungDot, dongXungDot, HAN_CHO_BUOC_2_MS, ketQuaBuoc2, phienCuaViec,
  xemBuoc2, xepBuoc2, type PhienBuoc1 } from './buoc-2-tt'

const props = defineProps<{ diaBanId: number }>()
const emit = defineEmits<{ xong: [] }>()
const mo = defineModel<boolean>('open', { required: true })

const dsPhien = ref<PhienBuoc1[]>([])
const dot = ref('')
const dangTai = ref(false)
const loi = ref('')
const viec = ref<ViecTt | null>(null)          // việc Bước 2 gần nhất của địa bàn (đang chạy hoặc đã kết thúc)
const loiViec = ref('')

const luaChon = computed(() => dsPhien.value.map(p => ({ label: `${p.ma} — phân loại lúc ${gioMay(p.sua_luc)}`, value: p.ma })))
const ketQua = computed(() => ketQuaBuoc2(viec.value))
const cotXd = computed<Cot<Record<string, string | number>>[]>(() =>
  (ketQua.value?.xung_dot.cot ?? []).map((c, i) => ({ khoa: `c${i}`, nhan: c, lop: 'whitespace-normal' })))

// mỗi lần mở hộp / đổi địa bàn là một "lượt": phản hồi và việc đang theo dõi của lượt trước không ghi vào lượt sau
let luot = 0
async function theoDoi(v: ViecTt) {
  const l = luot
  viec.value = v
  loiViec.value = ''
  try {
    const cuoi = await choViec(v, { capNhat: x => { if (l === luot) viec.value = x }, conTheoDoi: () => l === luot && mo.value, han: HAN_CHO_BUOC_2_MS })
    if (!cuoi || l !== luot) return
    viec.value = cuoi
    if (cuoi.trang_thai === 'xong') emit('xong')
  } catch (e) {
    if (l !== luot) return
    loiViec.value = e instanceof LoiApi ? (e.ma === 'qua_han' ? CAU_QUA_HAN_BUOC_2 : e.loi) : 'Không hỏi được máy chủ về việc Bước 2.'
  }
}
watch(() => [mo.value, props.diaBanId], async ([dang]) => {
  luot++
  loiViec.value = ''
  if (!dang) return
  const l = luot
  dangTai.value = true
  try {
    const r = await xemBuoc2(props.diaBanId)
    if (l !== luot) return
    dsPhien.value = r.phien
    if (!r.phien.some(p => p.ma === dot.value)) dot.value = r.phien[0]?.ma ?? ''
    viec.value = r.viec
    loi.value = ''
    if (dangMo(r.viec)) void theoDoi(r.viec!)            // người khác vừa bấm, hay mình đóng hộp giữa chừng
  } catch (e) {
    if (l === luot) loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách phiên trên máy chủ.'
  } finally {
    if (l === luot) dangTai.value = false
  }
}, { immediate: true })

const bamChay = useHanhDong(async () => {
  loiViec.value = ''
  try {
    void theoDoi(await xepBuoc2(props.diaBanId, dot.value))
  } catch (e) {
    if (!(e instanceof LoiApi)) throw e
    loiViec.value = e.loi
  }
}, { imLang: true })
const dangChay = computed(() => bamChay.dang.value || dangMo(viec.value))
const cauLoiViec = computed(() => loiViec.value || (viec.value?.trang_thai === 'loi' ? (viec.value.loi || 'Máy chủ không chạy được Bước 2 — thử lại.')
  : viec.value?.trang_thai === 'huy' ? 'Việc Bước 2 đã bị hủy.' : ''))
</script>

<template>
  <UModal v-model:open="mo" title="Thêm thửa từ Bước 1" description="Sổ nhận thửa mới của phiên và ô xã / tờ-thửa 3 cấp còn trống; ô đã nhập không đổi."
          :ui="{ content: 'max-w-4xl' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
        <UAlert v-else-if="!dangTai && !dsPhien.length" color="warning" variant="subtle" :description="CAU_CHUA_CO_PHIEN" />
        <div v-else class="grid items-end gap-3 md:grid-cols-[1fr_auto]">
          <OTruong nhan="Phiên Bước 1">
            <USelect v-model="dot" :items="luaChon" :loading="dangTai" class="w-full" />
          </OTruong>
          <UButton label="Chạy Bước 2" :icon="bieuTuong('chay')" color="primary" :loading="dangChay" :disabled="!dot" @click="bamChay.chay()" />
        </div>
        <UAlert v-if="viec && dangMo(viec)" color="info" variant="subtle" :icon="bieuTuong('hourglass_top')"
                :description="`${cauViecBuoc2(viec)}${phienCuaViec(viec) ? ` (phiên ${phienCuaViec(viec)})` : ''}`" />
        <UAlert v-if="cauLoiViec" color="error" variant="subtle" :description="cauLoiViec" class="whitespace-pre-line" />

        <template v-if="ketQua && viec">
          <UAlert color="success" variant="subtle" :icon="bieuTuong('check_circle')" :title="`Lần chạy gần nhất — phiên ${phienCuaViec(viec)}`"
                  :description="cauKetQua(ketQua)" />
          <template v-if="ketQua.xung_dot.tong">
            <UAlert color="warning" variant="subtle" :description="cauXungDot(ketQua)" />
            <BangDuLieu :cot="cotXd" :dong="dongXungDot(ketQua)" khoa-dong="id" :co-trang="20" :cao="360" ten-csv="xung_dot_nguon" />
          </template>
        </template>
      </div>
    </template>
  </UModal>
</template>
