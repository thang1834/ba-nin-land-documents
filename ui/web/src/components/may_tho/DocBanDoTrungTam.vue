<script setup lang="ts">
// Trang Bản đồ, Nơi làm = Máy chủ trung tâm: nút "Đọc DGN ở máy thợ" — xếp việc đọc .dgn của một bộ (MicroStation chạy ở máy thợ; file .dgn
// đã nằm trên máy chủ ở dau_vao/ban_do/<bộ>/ — đưa lên bằng nút Đưa file .dgn lên trong hộp, hoặc day_len --tep), tờ đọc xong vào bản đồ
// trên máy chủ. Phát `xong` khi một việc đọc xong — trang đọc lại tờ.
import { computed, ref } from 'vue'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import OTruong from '../chung/OTruong.vue'
import { CO_TEP_TOI_DA, cauTienDo, coMB, duaDgn, moTa, taiLenTheoSha, tepTrongThuMuc, xepDocBanDo, type TienDoDua } from './may-tho'
import ViecMayTho from './ViecMayTho.vue'

const props = defineProps<{ diaBanId: number; bo: { ma: string; ten: string }[] }>()
const emit = defineEmits<{ xong: [] }>()

const mo = ref(false)
const chonBo = ref('')
const ghiDe = ref(false)
const lanNap = ref(0)
const luaChonBo = computed(() => props.bo.map(b => ({ label: b.ten || b.ma, value: b.ma })))
function moHop() {
  if (!props.bo.some(b => b.ma === chonBo.value)) chonBo.value = props.bo[0]?.ma ?? ''
  mo.value = true
}
const xep = useHanhDong(async () => {
  const r = await xepDocBanDo(props.diaBanId, chonBo.value, ghiDe.value)
  thongBao(r.daCo ? `${moTa(r.viec)} đang chờ / đang chạy rồi` : `Đã xếp ${moTa(r.viec)} cho máy thợ`, r.daCo ? 'info' : 'success')
  ghiDe.value = false
  lanNap.value++
})
const oDgn = ref<HTMLInputElement | null>(null)
const tien = ref<TienDoDua | null>(null)
const duaLen = useHanhDong(async (e: Event) => {
  const o = e.target as HTMLInputElement
  const { tep, boQua } = tepTrongThuMuc(o.files ?? [], ['.dgn'])
  o.value = ''
  if (boQua) thongBao(`Bỏ qua ${boQua} file không phải .dgn`, 'info')
  if (!tep.length) return
  const lon = tep.filter(t => t.tep.size > CO_TEP_TOI_DA)
  if (lon.length) {
    thongBao(`${lon.map(t => t.duong).join(', ')} lớn hơn ${coMB(CO_TEP_TOI_DA)}, máy chủ không nhận`, 'error')
    return
  }
  try {
    const { sha } = await taiLenTheoSha(props.diaBanId, tep, t => { tien.value = t })
    const kq = await duaDgn(props.diaBanId, chonBo.value, sha)
    thongBao(`Đã đưa ${tep.length} file .dgn lên bộ ${kq.bo} — thêm ${kq.them}, thay ${kq.thay}, giữ ${kq.giu}`, 'success')
  } finally {
    tien.value = null
  }
})
function sauViec() {
  thongBao('Máy thợ đã đọc xong bản đồ', 'success')
  emit('xong')
}
</script>

<template>
  <UTooltip :text="bo.length ? '' : 'Máy chủ chưa có bộ bản đồ nào của địa bàn này — báo quản trị viên đưa bộ bản đồ lên.'" :disabled="!!bo.length">
    <UButton label="Đọc DGN ở máy thợ" :icon="bieuTuong('map')" color="neutral" variant="outline" :disabled="!bo.length" @click="moHop" />
  </UTooltip>
  <UModal v-model:open="mo" title="Đọc bản đồ DGN ở máy thợ" description="Máy thợ có MicroStation đọc file .dgn của bộ đã có trên máy chủ; tờ đọc xong hiện ở trang này."
          :ui="{ content: 'max-w-4xl' }">
    <template #body>
      <div class="flex flex-col gap-4">
        <div class="flex flex-wrap items-end gap-3">
          <OTruong nhan="Bộ bản đồ" class="w-64"><USelect v-model="chonBo" :items="luaChonBo" class="w-full" /></OTruong>
          <UCheckbox v-model="ghiDe" label="Đọc lại cả tờ đã đọc" />
          <UButton label="Xếp việc đọc" :icon="bieuTuong('chay')" color="primary" :disabled="!chonBo" :loading="xep.dang.value" @click="xep.chay()" />
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <input ref="oDgn" type="file" multiple accept=".dgn" class="hidden" aria-label="Chọn file .dgn" @change="duaLen.chay($event)">
          <UButton label="Đưa file .dgn lên bộ này" :icon="bieuTuong('upload')" color="neutral" variant="outline" :disabled="!chonBo"
                   :loading="duaLen.dang.value" @click="oDgn?.click()" />
          <span v-if="tien" class="text-sm text-[var(--gtdd-chu-phu)]">{{ cauTienDo(tien) }}</span>
        </div>
        <ViecMayTho :dia-ban-id="diaBanId" :loai="['doc_ban_do']" :lan-nap="lanNap" @xong="sauViec" />
      </div>
    </template>
  </UModal>
</template>
