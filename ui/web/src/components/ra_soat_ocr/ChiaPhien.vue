<script setup lang="ts">
// Hộp Chia phiên (trang Rà soát OCR, chế độ máy — 13/11/2026): gõ tên từng người, giao hồ sơ (mặc định chia đều theo thứ tự bảng, sửa tay ở
// cột Người), bấm Chia → máy chủ tạo mỗi người một file ZIP (hồ sơ được giao + bảng rà soát đã lọc) trong thư mục lần chia; nút Mở thư
// mục để lấy file gửi đi. Phía dưới: các lần chia đã có và ai đã gộp. Máy chủ: POST /api/ra-soat/chia-gop/chia.
import { computed, ref, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chiaDeu, demGiao, KHONG_GIAO, loiGiao, thanGiao, type HoSoChia, type LanChia, type TongQuan } from './chia-gop'

const props = defineProps<{ phien: string; bang: string }>()
const mo = defineModel<boolean>('open', { required: true })

const tq = ref<TongQuan | null>(null)
const loiNap = ref('')
const ten = ref<string[]>(['', ''])
const chiChua = ref(true)
const gan = ref<Record<string, number>>({})
const canhBao = ref<string[]>([])

function chiaLai() {
  gan.value = chiaDeu(tq.value?.ho_so ?? [], ten.value.length, chiChua.value)
}
async function nap() {
  loiNap.value = ''
  try {
    tq.value = await api.get<TongQuan>('/api/ra-soat/chia-gop', { phien: props.phien, bang: props.bang || undefined })
    chiaLai()
  } catch (e) {
    tq.value = null
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách hồ sơ của bảng.'
  }
}
watch(mo, v => {
  if (!v) return
  canhBao.value = []
  void nap()
}, { immediate: true })
watch(chiChua, chiaLai)

function themNguoi() {
  ten.value = [...ten.value, '']
  chiaLai()
}
function botNguoi(i: number) {
  ten.value = ten.value.filter((_, j) => j !== i)
  chiaLai()
}

const hoSo = computed<HoSoChia[]>(() => tq.value?.ho_so ?? [])
const dem = computed(() => demGiao(hoSo.value, gan.value, ten.value.length))
const loi = computed(() => loiGiao(ten.value, hoSo.value, gan.value))
const luaChonNguoi = computed(() => [{ label: 'Không giao', value: KHONG_GIAO },
  ...ten.value.map((t, i) => ({ label: t.trim() || `Người ${i + 1}`, value: i }))])

const COT: TableColumn<HoSoChia>[] = [
  { id: 'stt', header: 'STT', size: 56 },
  { accessorKey: 'ma', header: 'Mã hồ sơ' },
  { accessorKey: 'so_dong', header: 'Số dòng', size: 90 },
  { accessorKey: 'chua', header: 'Chưa kiểm', size: 100 },
  { id: 'nguoi', header: 'Người', size: 200 },
]
const COT_LAN: TableColumn<LanChia>[] = [
  { id: 'stt', header: 'STT', size: 56 },
  { accessorKey: 'luc', header: 'Lúc chia', size: 150 },
  { id: 'nguoi', header: 'Người nhận' },
  { id: 'thao_tac', header: '', size: 130 },
]
const UI_BANG = { th: 'py-1.5 px-3 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]', td: 'py-1.5 px-3 text-sm' }

const chia = useHanhDong(async () => {
  if (!tq.value || loi.value) return
  const r = await api.post<{ lan_chia: LanChia; cau: string; canh_bao: string[] }>('/api/ra-soat/chia-gop/chia', {
    phien: tq.value.phien, bang: tq.value.bang, giao: thanGiao(ten.value, hoSo.value, gan.value),
  })
  canhBao.value = r.canh_bao
  thongBao(r.cau, 'success', 8)
  tq.value.lan_chia = [r.lan_chia, ...tq.value.lan_chia]
})
const moThuMuc = useHanhDong(async (id: string) => {
  const r = await api.post<{ cau: string }>('/api/ra-soat/chia-gop/mo-thu-muc', { phien: props.phien, id })
  thongBao(r.cau, 'success')
})
</script>

<template>
  <UModal v-model:open="mo" :title="`Chia phiên ${phien} cho nhiều người`" :ui="{ content: 'max-w-4xl' }">
    <template #body>
      <div class="flex flex-col gap-4">
        <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
        <template v-else-if="tq">
          <UAlert v-for="(c, i) in canhBao" :key="i" color="warning" variant="subtle" :description="c" />
          <div class="flex flex-col gap-2">
            <span class="text-sm font-medium">Người nhận</span>
            <div class="flex flex-wrap items-center gap-2">
              <div v-for="(_, i) in ten" :key="i" class="flex items-center gap-1">
                <UInput v-model="ten[i]" :placeholder="`Tên người ${i + 1}`" class="w-40" :aria-label="`Tên người ${i + 1}`" />
                <UBadge :label="`${dem[i]?.hoSo ?? 0} hồ sơ · ${dem[i]?.chua ?? 0} dòng chưa kiểm`" color="neutral" variant="subtle" />
                <UButton v-if="ten.length > 1" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs"
                         :aria-label="`Bớt người ${i + 1}`" @click="botNguoi(i)" />
              </div>
              <UButton label="Thêm người" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm" @click="themNguoi" />
            </div>
            <div class="flex flex-wrap items-center gap-3">
              <USwitch v-model="chiChua" label="Chỉ giao hồ sơ còn dòng Chưa kiểm" />
              <UButton label="Chia đều lại" :icon="bieuTuong('autorenew')" color="neutral" variant="ghost" size="sm" @click="chiaLai" />
            </div>
          </div>
          <UTable :data="hoSo" :columns="COT" :get-row-id="(h: HoSoChia) => h.ma" :virtualize="{ estimateSize: 45, overscan: 8 }" sticky="header"
                  class="gtdd-qt-bang" :style="{ maxHeight: '340px' }" :ui="UI_BANG">
            <template #stt-cell="{ row }"><span class="tabular-nums text-[var(--gtdd-chu-phu)]">{{ row.index + 1 }}</span></template>
            <template #ma-cell="{ row }"><span class="font-medium">{{ row.original.ma }}</span></template>
            <template #nguoi-cell="{ row }">
              <USelect :model-value="gan[row.original.ma] ?? KHONG_GIAO" :items="luaChonNguoi" size="xs" class="w-44"
                       :aria-label="`Người nhận hồ sơ ${row.original.ma}`" @update:model-value="(v: number) => (gan[row.original.ma] = v)" />
            </template>
            <template #empty><UEmpty :icon="bieuTuong('inbox')" title="Bảng chưa có hồ sơ nào." variant="naked" size="sm" /></template>
          </UTable>

          <template v-if="tq.lan_chia.length">
            <span class="text-sm font-medium">Các lần đã chia</span>
            <UTable :data="tq.lan_chia" :columns="COT_LAN" :get-row-id="(c: LanChia) => c.id" class="gtdd-qt-bang" :ui="UI_BANG">
              <template #stt-cell="{ row }"><span class="tabular-nums text-[var(--gtdd-chu-phu)]">{{ row.index + 1 }}</span></template>
              <template #nguoi-cell="{ row }">
                <div class="flex flex-wrap gap-1">
                  <UBadge v-for="n in row.original.nguoi" :key="n.ten" :label="`${n.ten}: ${n.so_ho_so} hồ sơ${n.gop ? ` · đã gộp ${n.gop}` : ''}`"
                          :color="n.gop ? 'success' : 'neutral'" variant="subtle" />
                </div>
              </template>
              <template #thao_tac-cell="{ row }">
                <UButton label="Mở thư mục" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" size="xs"
                         :loading="moThuMuc.dang.value" @click="moThuMuc.chay(row.original.id)" />
              </template>
            </UTable>
          </template>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full items-center gap-2">
        <span class="min-w-0 flex-1 text-sm text-[var(--gtdd-chu-phu)]">{{ loi }}</span>
        <UButton label="Đóng" color="neutral" variant="outline" @click="mo = false" />
        <UButton label="Chia và tạo file ZIP" :icon="bieuTuong('call_split')" color="primary" :disabled="!tq || !!loi" :loading="chia.dang.value"
                 @click="chia.chay()" />
      </div>
    </template>
  </UModal>
</template>
