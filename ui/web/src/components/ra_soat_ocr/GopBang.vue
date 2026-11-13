<script setup lang="ts">
// Màn hình Gộp bảng trả về (trang Rà soát OCR, chế độ máy — 13/11/2026): nạp các bảng rà soát đồng nghiệp gửi về → máy chủ so ba chiều
// (bản gốc lúc chia · bảng chính hiện tại · từng bảng trả về) → bảng so sánh từng ô. Ô chỉ một bên sửa đã chọn sẵn (tự gộp); ô xung đột
// phải bấm chọn giá trị (Gốc / Máy chính / từng người). Dòng thêm tay và dòng bị xóa ở bảng trả về hiện ở hai bảng riêng. Ghi một lần vào
// bảng chính (máy chủ sao lưu trước). Bảng không có dấu chia (chép cả phiên theo cách cũ) phải chọn bản gốc trong các bản sao lưu.
// Máy chủ: /api/ra-soat/chia-gop/nap · so-sanh · ghi.
import { computed, ref, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, type LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { baoLoi, thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import Uploader from '../chung/Uploader.vue'
import { CHINH, chonCua, conThieu, GOC, layHetTheo, themKhong, tomTatGhi, type BanNap, type Chon, type DongThem, type DongXoa, type KetQuaNap,
  type KetQuaSo, type OGop } from './chia-gop'

const props = defineProps<{ phien: string; bang: string }>()
const emit = defineEmits<{ xong: [] }>()
const mo = defineModel<boolean>('open', { required: true })

const nap = ref<KetQuaNap | null>(null)
const gocChon = ref<Record<string, string>>({})
const kq = ref<KetQuaSo | null>(null)
const chon = ref<Chon>({})
const chiXungDot = ref(false)
const hoiGhi = ref(false)
const canhBaoGhi = ref<string[]>([])

function datLai() {
  nap.value = null
  gocChon.value = {}
  kq.value = null
  chon.value = {}
  hoiGhi.value = false
  canhBaoGhi.value = []
}
watch(mo, v => { if (v) datLai() })

const urlNap = computed(() => `/api/ra-soat/chia-gop/nap?phien=${encodeURIComponent(props.phien)}&bang=${encodeURIComponent(props.bang)}`)
const thieuGoc = computed(() => (nap.value?.ban ?? []).some((b, i) => b.can_goc && !gocChon.value[String(i)]))

function daNap(ketQua: unknown[]) {
  const r = ketQua[ketQua.length - 1] as KetQuaNap | undefined
  if (!r) return
  nap.value = r
  gocChon.value = {}
  kq.value = null
  chon.value = {}
  if (!r.ban.some(b => b.can_goc)) void soSanh.chay()
}

const soSanh = useHanhDong(async () => {
  if (!nap.value || thieuGoc.value) return
  const r = await api.post<KetQuaSo>('/api/ra-soat/chia-gop/so-sanh', { token: nap.value.token, goc: gocChon.value })
  kq.value = r
  chon.value = {}
  chiXungDot.value = r.thong_ke.xung_dot > 0
})

const thieu = computed(() => (kq.value ? conThieu(kq.value, chon.value) : 0))
const tomTat = computed(() => (kq.value ? tomTatGhi(kq.value, chon.value) : { o: 0, them: 0, xoa: 0 }))
const coViec = computed(() => tomTat.value.o + tomTat.value.them + tomTat.value.xoa > 0)
const oHien = computed<OGop[]>(() => (kq.value ? (chiXungDot.value ? kq.value.o.filter(o => o.loai === 'xung_dot') : kq.value.o) : []))

const ghi = useHanhDong(async () => {
  if (!kq.value || thieu.value) return
  const r = await api.post<{ thong_bao: string; canh_bao: string[] }>('/api/ra-soat/chia-gop/ghi', { token: kq.value.token, chon: chon.value })
  hoiGhi.value = false
  thongBao(r.thong_bao, 'success', 8)
  emit('xong')
  if (r.canh_bao.length) {                                // có dòng không xóa được: ở lại cho người dùng đọc
    canhBaoGhi.value = r.canh_bao
    nap.value = null
    kq.value = null
  } else mo.value = false
})

function chonO(o: OGop, nguon: string) {
  chon.value = { ...chon.value, [o.khoa]: nguon }
}
function chonXoa(x: DongXoa, v: 'xoa' | 'giu') {
  chon.value = { ...chon.value, [x.khoa]: v }
}
function datThem(t: DongThem, v: boolean) {
  chon.value = { ...chon.value, [t.khoa]: v }
}
const menuLayHet = computed(() => [[
  { label: 'Giữ bảng chính', onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, CHINH) } },
  { label: 'Về bản gốc', onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, GOC) } },
  ...(kq.value?.nguon ?? []).map(n => ({ label: `Theo ${n.nhan}`, onSelect: () => { chon.value = layHetTheo(kq.value!, chon.value, n.ma) } })),
]])

const COT_BAN: TableColumn<BanNap>[] = [
  { id: 'stt', header: 'STT', size: 56 },
  { accessorKey: 'ten_tep', header: 'File' },
  { accessorKey: 'nguoi', header: 'Người làm' },
  { accessorKey: 'so_dong', header: 'Số dòng', size: 90 },
  { id: 'goc', header: 'Bản gốc để so' },
]
const cotO = computed<TableColumn<OGop>[]>(() => [
  { id: 'stt', header: 'STT', size: 56 },
  { accessorKey: 'ma', header: 'Mã hồ sơ', size: 130 },
  { accessorKey: 'id', header: 'ID dòng', size: 140 },
  { accessorKey: 'cot', header: 'Cột', size: 210 },
  { id: 'loai', header: '', size: 110 },
  { id: GOC, header: 'Gốc lúc chia' },
  { id: CHINH, header: 'Bảng chính' },
  ...(kq.value?.nguon ?? []).map(n => ({ id: n.ma, header: n.nhan })),
])
const COT_THEM: TableColumn<DongThem>[] = [
  { id: 'stt', header: 'STT', size: 56 },
  { accessorKey: 'nguoi', header: 'Người thêm', size: 150 },
  { accessorKey: 'ma', header: 'Mã hồ sơ', size: 130 },
  { accessorKey: 'trang_thai', header: 'Trạng thái', size: 110 },
  { id: 'o', header: 'Nội dung dòng' },
  { id: 'them', header: 'Thêm', size: 80 },
]
const COT_XOA: TableColumn<DongXoa>[] = [
  { id: 'stt', header: 'STT', size: 56 },
  { accessorKey: 'ma', header: 'Mã hồ sơ', size: 130 },
  { accessorKey: 'id', header: 'ID dòng', size: 140 },
  { accessorKey: 'ten', header: 'Họ và tên' },
  { id: 'nguoi', header: 'Người xóa', size: 160 },
  { id: 'ghi_chu', header: 'Lưu ý' },
  { id: 'chon', header: 'Xử lý', size: 190 },
]
const UI_BANG = { th: 'py-1.5 px-3 text-xs font-medium whitespace-nowrap bg-[var(--gtdd-nen-phu)]', td: 'py-1 px-3 text-sm' }
const chu = (v: string) => (v === '' ? '(trống)' : v)
</script>

<template>
  <UModal v-model:open="mo" fullscreen :title="`Gộp bảng trả về vào ${bang} — phiên ${phien}`">
    <template #body>
      <div class="flex flex-col gap-4">
        <UAlert v-for="(c, i) in canhBaoGhi" :key="`g${i}`" color="warning" variant="subtle" :description="c" />

        <!-- bước 1: nạp bảng trả về -->
        <div class="flex flex-wrap items-end gap-4">
          <Uploader :url="urlNap" accept=".xlsx" kieu="nut" nhan="Bảng rà soát đồng nghiệp gửi về (chọn được nhiều file)" nhan-nut="Nạp bảng"
                    cau-dang="Đang nạp {n} bảng…" @xong="daNap" @loi="(e: LoiApi) => baoLoi(e)" />
        </div>
        <template v-if="nap">
          <UAlert v-for="b in nap.bo_qua" :key="b.ten" color="warning" variant="subtle" :description="`Không nạp ${b.ten}: ${b.ly_do}`" />
          <UTable :data="nap.ban" :columns="COT_BAN" class="gtdd-qt-bang" :ui="UI_BANG">
            <template #stt-cell="{ row }"><span class="tabular-nums text-[var(--gtdd-chu-phu)]">{{ row.index + 1 }}</span></template>
            <template #nguoi-cell="{ row }">
              <span>{{ row.original.nguoi || '—' }}</span>
              <UBadge v-if="row.original.da_gop" :label="`đã gộp ${row.original.da_gop}`" color="warning" variant="subtle" class="ml-2" />
            </template>
            <template #goc-cell="{ row }">
              <USelect v-if="row.original.can_goc" v-model="gocChon[String(row.index)]" :items="nap.ung_vien" value-key="khoa" label-key="nhan"
                       placeholder="Chọn bản lúc chép bảng này đi" size="xs" class="w-80" :aria-label="`Bản gốc của ${row.original.ten_tep}`" />
              <span v-else class="text-[var(--gtdd-chu-phu)]">Bảng lúc chia</span>
            </template>
          </UTable>
          <UAlert v-if="nap.ban.some(b => b.can_goc) && !nap.ung_vien.length" color="error" variant="subtle"
                  description="Bảng này không có dấu chia và phiên không còn bản sao lưu nào để làm bản gốc — không so ba chiều được." />
          <div v-if="nap.ban.some(b => b.can_goc) || !kq">
            <UButton label="So sánh" :icon="bieuTuong('compare_arrows')" color="primary" :disabled="thieuGoc" :loading="soSanh.dang.value"
                     @click="soSanh.chay()" />
          </div>
        </template>

        <!-- bước 2: bảng so sánh -->
        <template v-if="kq">
          <UAlert v-for="(c, i) in kq.canh_bao" :key="`c${i}`" color="warning" variant="subtle" :description="c" />
          <div class="flex flex-wrap items-center gap-2">
            <UBadge :label="`Tự gộp ${kq.thong_ke.tu_gop} ô`" :icon="bieuTuong('check_circle')" color="success" variant="subtle" class="rounded-full" />
            <UBadge :label="`Xung đột ${kq.thong_ke.xung_dot} ô`" :icon="bieuTuong('warning')" :color="kq.thong_ke.xung_dot ? 'warning' : 'neutral'"
                    variant="subtle" class="rounded-full" />
            <UBadge :label="`Dòng thêm ${kq.thong_ke.them}`" :icon="bieuTuong('add')" color="neutral" variant="subtle" class="rounded-full" />
            <UBadge :label="`Dòng xóa ${kq.thong_ke.xoa}`" :icon="bieuTuong('delete')" color="neutral" variant="subtle" class="rounded-full" />
            <span class="flex-1" />
            <USwitch v-model="chiXungDot" label="Chỉ ô xung đột" :disabled="!kq.thong_ke.xung_dot" />
            <UDropdownMenu :items="menuLayHet" :disabled="!kq.thong_ke.xung_dot">
              <UButton label="Ô xung đột: lấy hết…" color="neutral" variant="outline" size="sm" :disabled="!kq.thong_ke.xung_dot"
                       :trailing-icon="bieuTuong('keyboard_arrow_down')" />
            </UDropdownMenu>
          </div>

          <UTable :data="oHien" :columns="cotO" :get-row-id="(o: OGop) => o.khoa" :virtualize="{ estimateSize: 41, overscan: 10 }" sticky="header"
                  class="gtdd-qt-bang" :style="{ maxHeight: 'max(260px, calc(100vh - 470px))' }" :ui="UI_BANG">
            <template #stt-cell="{ row }"><span class="tabular-nums text-[var(--gtdd-chu-phu)]">{{ row.index + 1 }}</span></template>
            <template #loai-cell="{ row }">
              <UBadge v-if="row.original.loai === 'tu_gop'" label="Tự gộp" color="success" variant="subtle" size="sm" />
              <UBadge v-else-if="chonCua(row.original, chon) === null" label="Chưa chọn" color="error" variant="solid" size="sm" />
              <UBadge v-else label="Xung đột" color="warning" variant="subtle" size="sm" />
            </template>
            <template #goc-cell="{ row }">
              <UButton :label="chu(row.original.goc)" size="xs" class="max-w-64 truncate" :color="chonCua(row.original, chon) === GOC ? 'primary' : 'neutral'"
                       :variant="chonCua(row.original, chon) === GOC ? 'solid' : 'ghost'" :title="`Lấy giá trị gốc: ${chu(row.original.goc)}`"
                       @click="chonO(row.original, GOC)" />
            </template>
            <template #chinh-cell="{ row }">
              <UButton :label="chu(row.original.chinh)" size="xs" class="max-w-64 truncate" :color="chonCua(row.original, chon) === CHINH ? 'primary' : 'neutral'"
                       :variant="chonCua(row.original, chon) === CHINH ? 'solid' : 'ghost'" :title="`Giữ bảng chính: ${chu(row.original.chinh)}`"
                       @click="chonO(row.original, CHINH)" />
            </template>
            <template v-for="n in kq.nguon" :key="n.ma" #[`${n.ma}-cell`]="{ row }">
              <UButton v-if="n.ma in row.original.ban" :label="chu(row.original.ban[n.ma]!)" size="xs" class="max-w-64 truncate"
                       :color="chonCua(row.original, chon) === n.ma ? 'primary' : 'neutral'"
                       :variant="chonCua(row.original, chon) === n.ma ? 'solid' : 'outline'" :title="`Lấy theo ${n.nhan}: ${chu(row.original.ban[n.ma]!)}`"
                       @click="chonO(row.original, n.ma)" />
            </template>
            <template #empty>
              <UEmpty :icon="bieuTuong('task_alt')" variant="naked" size="sm"
                      :title="kq.o.length ? 'Không còn ô xung đột.' : 'Không có ô nào khác bảng chính.'" />
            </template>
          </UTable>

          <template v-if="kq.them.length">
            <span class="text-sm font-medium">Dòng thêm tay ở bảng trả về</span>
            <UTable :data="kq.them" :columns="COT_THEM" :get-row-id="(t: DongThem) => t.khoa" class="gtdd-qt-bang" :ui="UI_BANG">
              <template #stt-cell="{ row }"><span class="tabular-nums text-[var(--gtdd-chu-phu)]">{{ row.index + 1 }}</span></template>
              <template #o-cell="{ row }">
                <div class="flex flex-wrap gap-1">
                  <UBadge v-for="[c, v] in row.original.o" :key="c" :label="`${c}: ${v}`" color="neutral" variant="subtle" size="sm" />
                </div>
              </template>
              <template #them-cell="{ row }">
                <USwitch :model-value="themKhong(row.original, chon)" :aria-label="`Thêm dòng của ${row.original.nguoi} vào hồ sơ ${row.original.ma}`"
                         @update:model-value="(v: boolean) => datThem(row.original, v)" />
              </template>
            </UTable>
          </template>

          <template v-if="kq.xoa.length">
            <span class="text-sm font-medium">Dòng đã bị xóa ở bảng trả về</span>
            <UTable :data="kq.xoa" :columns="COT_XOA" :get-row-id="(x: DongXoa) => x.khoa" class="gtdd-qt-bang" :ui="UI_BANG">
              <template #stt-cell="{ row }"><span class="tabular-nums text-[var(--gtdd-chu-phu)]">{{ row.index + 1 }}</span></template>
              <template #nguoi-cell="{ row }">{{ row.original.nguoi.join(', ') }}</template>
              <template #ghi_chu-cell="{ row }">
                <span v-if="row.original.ly_do" class="text-[var(--gtdd-chu-phu)]">{{ row.original.ly_do }}</span>
                <UBadge v-else-if="row.original.chinh_da_sua" label="Bảng chính đã sửa dòng này sau khi chia" color="warning" variant="subtle" size="sm" />
              </template>
              <template #chon-cell="{ row }">
                <UFieldGroup>
                  <UButton label="Xóa" size="xs" :disabled="!!row.original.ly_do" :color="chonCua(row.original, chon) === 'xoa' ? 'primary' : 'neutral'"
                           :variant="chonCua(row.original, chon) === 'xoa' ? 'solid' : 'outline'" @click="chonXoa(row.original, 'xoa')" />
                  <UButton label="Giữ" size="xs" :color="chonCua(row.original, chon) === 'giu' ? 'primary' : 'neutral'"
                           :variant="chonCua(row.original, chon) === 'giu' ? 'solid' : 'outline'" @click="chonXoa(row.original, 'giu')" />
                </UFieldGroup>
                <UBadge v-if="chonCua(row.original, chon) === null" label="Chưa chọn" color="error" variant="solid" size="sm" class="ml-2" />
              </template>
            </UTable>
          </template>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full items-center gap-3">
        <span v-if="kq" class="min-w-0 flex-1 text-sm">
          <template v-if="thieu"><b>Còn {{ thieu }} chỗ xung đột chưa chọn</b> — bấm vào giá trị muốn giữ.</template>
          <template v-else-if="coViec">Sẽ ghi: sửa {{ tomTat.o }} ô, thêm {{ tomTat.them }} dòng, xóa {{ tomTat.xoa }} dòng.</template>
          <template v-else>Không có gì phải ghi — bảng chính đã đủ.</template>
        </span>
        <span v-else class="flex-1" />
        <UButton label="Đóng" color="neutral" variant="outline" @click="mo = false" />
        <UButton label="Ghi vào bảng chính" :icon="bieuTuong('call_merge')" color="primary" :disabled="!kq || !!thieu || !coViec" @click="hoiGhi = true" />
      </div>
    </template>
  </UModal>

  <UModal v-model:open="hoiGhi" title="Ghi kết quả gộp vào bảng chính" :ui="{ content: 'max-w-md' }">
    <template #body>
      <div class="flex flex-col gap-2 text-sm">
        <p>Sửa <b>{{ tomTat.o }}</b> ô, thêm <b>{{ tomTat.them }}</b> dòng, xóa <b>{{ tomTat.xoa }}</b> dòng trong <b>{{ bang }}</b> của phiên {{ phien }}?</p>
        <p class="text-xs text-[var(--gtdd-chu-phu)]">Bảng được sao lưu trước khi ghi. Ô đang gõ dở trên form Rà soát của phiên này sẽ nạp lại theo bảng mới.</p>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full gap-2">
        <UButton label="Thôi" color="neutral" variant="outline" class="flex-1 justify-center" @click="hoiGhi = false" />
        <UButton label="Ghi" color="primary" class="flex-1 justify-center" :loading="ghi.dang.value" @click="ghi.chay()" />
      </div>
    </template>
  </UModal>
</template>
