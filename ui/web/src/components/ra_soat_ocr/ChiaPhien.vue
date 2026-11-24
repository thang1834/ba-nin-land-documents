<script setup lang="ts">
// Hộp Chia phiên (trang Rà soát OCR, chế độ máy — 13/11/2026): chọn số phần → máy chia đều hồ sơ theo thứ tự bảng (sửa tay ở cột Phần),
// bấm Chia → máy chủ tạo mỗi phần một file ZIP (hồ sơ của phần đó + bảng rà soát đã lọc) trong thư mục lần chia; nút Mở thư mục để lấy
// file gửi đi. Phía dưới: các lần chia đã có và phần nào đã gộp. Không gõ tên người (người dùng 13/11: "chia mấy phần là được, cần gì
// quan tâm chia cho ai"): phần mang tên "Phần 1", "Phần 2"… Máy chủ: POST /api/ra-soat/chia-gop/chia.
// 16/11/2026: bảng ở máy chủ trung tâm (`nguon.trenTrungTam`) thì không có thư mục nào để mở — mỗi phần một nút Tải ZIP, máy chủ dựng
// file lúc tải (chia-gop-nguon.ts).
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { chiaDeu, demGiao, KHONG_GIAO, loiGiao, soPhanToiDa, tenPhan, thanGiao, type HoSoChia, type LanChia, type NguoiChia, type TongQuan } from './chia-gop'
import { cauDangTai, moLienKetTai, nguonChiaGopMay, type NguonChiaGop } from './chia-gop-nguon'

const props = withDefaults(defineProps<{ phien: string; bang: string; nguon?: NguonChiaGop }>(), { nguon: () => nguonChiaGopMay })
const mo = defineModel<boolean>('open', { required: true })

const tq = ref<TongQuan | null>(null)
const loiNap = ref('')
const soPhan = ref<number | null>(2)
const chiChua = ref(true)
const gan = ref<Record<string, number>>({})
const canhBao = ref<string[]>([])

const hoSo = computed<HoSoChia[]>(() => tq.value?.ho_so ?? [])
// phiên đã kiểm hết thì không có gì để "chỉ giao hồ sơ còn dòng Chưa kiểm": công tắc tắt, chia theo mọi dòng
const coChua = computed(() => hoSo.value.some(h => h.chua > 0))
const toiDa = computed(() => soPhanToiDa(hoSo.value, chiChua.value))
const phan = computed(() => Math.min(Math.max(1, Math.round(soPhan.value ?? 1) || 1), toiDa.value))

function chiaLai() {
  gan.value = chiaDeu(hoSo.value, phan.value, chiChua.value)
}
async function nap() {
  loiNap.value = ''
  try {
    tq.value = await props.nguon.tongQuan(props.phien, props.bang)
    chiChua.value = coChua.value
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
watch([phan, chiChua], chiaLai)

const dem = computed(() => demGiao(hoSo.value, gan.value, phan.value))
const loi = computed(() => loiGiao(phan.value, hoSo.value, gan.value))
const luaChonPhan = computed(() => [{ label: 'Không giao', value: KHONG_GIAO },
  ...Array.from({ length: phan.value }, (_, i) => ({ label: tenPhan(i), value: i }))])

// cột Phần không sắp: đổi phần ở một dòng không làm dòng nhảy chỗ
const COT: Cot<HoSoChia>[] = [
  { khoa: 'ma', nhan: 'Mã hồ sơ' },
  { khoa: 'so_dong', nhan: 'Số dòng', so: true },
  { khoa: 'chua', nhan: 'Chưa kiểm', so: true },
  { khoa: 'nguoi', nhan: 'Phần', khongSap: true },
]
const COT_LAN: Cot<LanChia>[] = [
  { khoa: 'luc', nhan: 'Lúc chia' },
  { khoa: 'nguoi', nhan: 'Các phần', lop: 'whitespace-normal', giaTri: c => c.nguoi.map(n => n.ten).join(', ') },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]

const chia = useHanhDong(async () => {
  if (!tq.value || loi.value) return
  const r = await props.nguon.chia(tq.value, thanGiao(phan.value, hoSo.value, gan.value))
  canhBao.value = r.canh_bao
  thongBao(r.cau, 'success', 8)
  tq.value.lan_chia = [r.lan_chia, ...tq.value.lan_chia]
})
const moThuMuc = useHanhDong(async (id: string) => {
  if (!props.nguon.moThuMuc) return
  const r = await props.nguon.moThuMuc(props.phien, id)
  thongBao(r.cau, 'success')
})
// máy chủ trung tâm: xin vé tải rồi cho trình duyệt tải thẳng file ZIP của một phần xuống đĩa (dạng luồng — phần nhiều GB cũng được)
const dangTaiZip = ref('')
const taiZip = useHanhDong(async (lan: LanChia, n: NguoiChia) => {
  if (!props.nguon.taiZip) return
  dangTaiZip.value = `${lan.id}|${n.ten}`
  try {
    const v = await props.nguon.taiZip(lan, n)
    moLienKetTai(v.url, v.ten)
    const [cau, giay] = cauDangTai(v.ten, v.co, 'Tải ZIP')
    thongBao(cau, 'success', giay)
  } finally {
    dangTaiZip.value = ''
  }
})
const menuZip = (lan: LanChia) => [lan.nguoi.map(n => ({ label: `${n.ten} — ${n.so_ho_so} hồ sơ`, icon: bieuTuong('tai'), onSelect: () => { void taiZip.chay(lan, n) } }))]
</script>

<template>
  <UModal v-model:open="mo" :title="`Chia phiên ${phien}`" :ui="{ content: 'max-w-4xl' }">
    <template #body>
      <div class="flex flex-col gap-4">
        <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
        <template v-else-if="tq">
          <UAlert v-for="(c, i) in canhBao" :key="i" color="warning" variant="subtle" :description="c" />
          <div class="flex flex-wrap items-center gap-x-6 gap-y-3">
            <div class="flex items-center gap-2">
              <span class="text-sm font-medium">Chia thành</span>
              <UInputNumber v-model="soPhan" :min="1" :max="toiDa" class="w-28" aria-label="Số phần" />
              <span class="text-sm font-medium">phần</span>
            </div>
            <UTooltip :text="coChua ? '' : 'Phiên không còn dòng Chưa kiểm nào'" :disabled="coChua">
              <USwitch v-model="chiChua" :disabled="!coChua" label="Chỉ giao hồ sơ còn dòng Chưa kiểm" />
            </UTooltip>
            <UButton label="Chia đều lại" :icon="bieuTuong('autorenew')" color="neutral" variant="ghost" size="sm" @click="chiaLai" />
          </div>
          <div class="flex flex-wrap gap-2">
            <UBadge v-for="(d, i) in dem" :key="i" color="neutral" variant="subtle" class="rounded-full"
                    :label="`${tenPhan(i)}: ${d.hoSo} hồ sơ · ${d.dong} dòng${d.chua ? ` · ${d.chua} chưa kiểm` : ''}`" />
          </div>
          <BangDuLieu :cot="COT" :dong="hoSo" khoa-dong="ma" :cao="340" trong="Bảng chưa có hồ sơ nào.">
            <template #o-ma="{ dong }"><span class="font-medium">{{ dong.ma }}</span></template>
            <template #o-nguoi="{ dong }">
              <USelect :model-value="gan[dong.ma] ?? KHONG_GIAO" :items="luaChonPhan" size="xs" class="w-32"
                       :aria-label="`Phần của hồ sơ ${dong.ma}`" @update:model-value="(v: number) => (gan[dong.ma] = v)" />
            </template>
          </BangDuLieu>

          <template v-if="tq.lan_chia.length">
            <span class="text-sm font-medium">Các lần đã chia</span>
            <BangDuLieu :cot="COT_LAN" :dong="tq.lan_chia" khoa-dong="id">
              <template #o-nguoi="{ dong }">
                <div class="flex flex-wrap gap-1">
                  <UBadge v-for="n in dong.nguoi" :key="n.ten" :label="`${n.ten}: ${n.so_ho_so} hồ sơ${n.gop ? ` · đã gộp ${n.gop}` : ''}`"
                          :color="n.gop ? 'success' : 'neutral'" variant="subtle" />
                </div>
              </template>
              <template #o-thao_tac="{ dong }">
                <UDropdownMenu v-if="nguon.trenTrungTam" :items="menuZip(dong)" :content="{ align: 'end' }">
                  <UButton label="Tải ZIP" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs"
                           :loading="dangTaiZip.startsWith(`${dong.id}|`)" :aria-label="`Tải ZIP của lần chia ${dong.luc}`" />
                </UDropdownMenu>
                <UButton v-else label="Mở thư mục" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" size="xs"
                         :loading="moThuMuc.dang.value" @click="moThuMuc.chay(dong.id)" />
              </template>
            </BangDuLieu>
          </template>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full items-center gap-2">
        <span class="min-w-0 flex-1 text-sm text-[var(--gtdd-chu-phu)]">{{ loi }}</span>
        <UButton label="Đóng" color="neutral" variant="outline" @click="mo = false" />
        <UButton v-if="nguon.trenTrungTam" label="Chia thành các phần" :icon="bieuTuong('call_split')" color="primary" :disabled="!tq || !!loi" :loading="chia.dang.value"
                 @click="chia.chay()" />
        <UButton v-else label="Chia và tạo file ZIP" :icon="bieuTuong('call_split')" color="primary" :disabled="!tq || !!loi" :loading="chia.dang.value"
                 @click="chia.chay()" />
      </div>
    </template>
  </UModal>
</template>
