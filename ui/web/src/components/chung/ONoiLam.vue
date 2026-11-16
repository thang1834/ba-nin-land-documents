<script setup lang="ts">
// Hàng ô chọn "Nơi làm" (Trên máy này / Máy chủ trung tâm) + "Địa bàn trên máy chủ" + nút Thử lại — dùng chung cho các trang đã nối máy
// chủ trung tâm (api/noi-lam.ts). Không có phiên máy chủ trung tâm (mở bằng trình duyệt thường) thì không vẽ gì. `doi`: lựa chọn vừa
// đổi (trang bỏ dữ liệu của nơi cũ rồi đọc lại); `thu-lai`: người dùng bấm Thử lại sau khi đăng nhập ở cửa sổ Bá Nin. Khe mặc định: thứ
// trang muốn đặt cùng hàng (nhãn mất kết nối…). `co-dinh` (trang Tiếp nhận — chỉ có máy chủ trung tâm, 16/11/2026): ẩn ô Nơi làm, chỉ
// còn Địa bàn trên máy chủ + Thử lại.
import { computed } from 'vue'
import { LUA_CHON_NOI_LAM, TRUNG_TAM, type NoiLam, type NoiLamDung } from '../../api/noi-lam'
import { bieuTuong } from '../../bieu-tuong'

const props = defineProps<{ nl: NoiLamDung; coLoi?: boolean; coDinh?: boolean }>()
const emit = defineEmits<{ doi: []; 'thu-lai': [] }>()
const tren = computed(() => props.nl.tt.noiLam === TRUNG_TAM)
const luaChonDiaBan = computed(() => props.nl.tt.dsDiaBan.map(d => ({ label: `${d.ten_xa} — ${d.ten_tinh}`, value: d.id })))
function doi(v: string) {
  if (props.nl.chon(v as NoiLam)) emit('doi')
}
function doiDiaBan(id: number) {
  if (props.nl.chonDiaBan(id)) emit('doi')
}
</script>

<template>
  <div v-if="nl.tt.coTrungTam" class="flex flex-wrap items-end gap-3">
    <label v-if="!coDinh" class="flex flex-col gap-1 text-sm">Nơi làm
      <USelect :model-value="nl.tt.noiLam" :items="LUA_CHON_NOI_LAM" class="w-56" @update:model-value="(v: string) => doi(v)" />
    </label>
    <label v-if="tren && nl.tt.dsDiaBan.length" class="flex flex-col gap-1 text-sm">Địa bàn trên máy chủ
      <USelect :model-value="nl.tt.diaBanId ?? undefined" :items="luaChonDiaBan" class="w-72" @update:model-value="(v: number) => doiDiaBan(v)" />
    </label>
    <slot />
    <UButton v-if="tren && coLoi" label="Thử lại" :icon="bieuTuong('doc_lai')" color="neutral" variant="outline" @click="emit('thu-lai')" />
  </div>
</template>
