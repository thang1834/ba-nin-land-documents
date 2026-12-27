<script setup lang="ts">
// Hộp Chia phiên (trang Rà soát OCR — 13/11/2026): chọn số phần → chia đều hồ sơ theo thứ tự bảng (sửa tay ở cột Phần), bấm Chia thành
// các phần → máy chủ trung tâm ghi lần chia; mỗi phần một nút Tải ZIP (hồ sơ của phần đó + bảng rà soát đã lọc), máy chủ dựng file lúc
// tải (16/11/2026, chia-gop-nguon.ts). Phía dưới: các lần chia đã có và phần nào đã gộp. Không gõ tên người (người dùng 13/11: "chia mấy
// phần là được, cần gì quan tâm chia cho ai"): phần mang tên "Phần 1", "Phần 2"…
import { computed, ref, watch } from 'vue'
import { CAO_BANG_CHIA_PHIEN } from '../../kich-thuoc'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { chiaDeu, demGiao, KHONG_GIAO, loiGiao, soPhanToiDa, thanGiao, type HoSoChia, type LanChia, type NguoiChia, type TongQuan } from './chia-gop'
import { cauDangTai, moLienKetTai, type NguonChiaGop } from './chia-gop-nguon'
import { nhanCanhBaoChia, nhanCauChia } from './nhan-gop'

const props = defineProps<{ phien: string; bang: string; nguon: NguonChiaGop }>()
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
    loiNap.value = e instanceof LoiApi ? e.loi : chu('rscp.loi_nap')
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
// nhãn Phần qua khóa rscp.phan (#1046); tên phần gửi máy chủ (thanGiao/tenPhan) giữ nguyên
const luaChonPhan = computed(() => [{ label: chu('rscp.khong_giao'), value: KHONG_GIAO },
  ...Array.from({ length: phan.value }, (_, i) => ({ label: chu('rscp.phan', { so: i + 1 }), value: i }))])

// cột Phần không sắp: đổi phần ở một dòng không làm dòng nhảy chỗ
// computed để nhãn cột vẽ lại khi đổi ngôn ngữ (#1046)
const COT = computed<Cot<HoSoChia>[]>(() => [
  { khoa: 'ma', nhan: chu('rscp.cot_ma') },
  { khoa: 'so_dong', nhan: chu('rscp.cot_so_dong'), so: true },
  { khoa: 'chua', nhan: chu('rscp.cot_chua'), so: true },
  { khoa: 'nguoi', nhan: chu('rscp.cot_phan'), khongSap: true },
])
const COT_LAN = computed<Cot<LanChia>[]>(() => [
  { khoa: 'luc', nhan: chu('rscp.cot_luc') },
  { khoa: 'nguoi', nhan: chu('rscp.cot_cac_phan'), lop: 'whitespace-normal', giaTri: c => c.nguoi.map(n => n.ten).join(', ') },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

const chia = useHanhDong(async () => {
  if (!tq.value || loi.value) return
  const r = await props.nguon.chia(tq.value, thanGiao(phan.value, hoSo.value, gan.value))
  canhBao.value = r.canh_bao
  thongBao(nhanCauChia(r.cau), 'success', 8)
  tq.value.lan_chia = [r.lan_chia, ...tq.value.lan_chia]
})
// máy chủ trung tâm: xin vé tải rồi cho trình duyệt tải thẳng file ZIP của một phần xuống đĩa (dạng luồng — phần nhiều GB cũng được)
const dangTaiZip = ref('')
const taiZip = useHanhDong(async (lan: LanChia, n: NguoiChia) => {
  dangTaiZip.value = `${lan.id}|${n.ten}`
  try {
    const v = await props.nguon.taiZip(lan, n)
    moLienKetTai(v.url, v.ten)
    const [cau, giay] = cauDangTai(v.ten, v.co, chu('rscp.tai_zip'))
    thongBao(cau, 'success', giay)
  } finally {
    dangTaiZip.value = ''
  }
})
const menuZip = (lan: LanChia) => [lan.nguoi.map(n => ({ label: chu('rscp.menu_zip', { ten: n.ten, so: n.so_ho_so }), icon: bieuTuong('tai'), onSelect: () => { void taiZip.chay(lan, n) } }))]
</script>

<template>
  <UModal v-model:open="mo" :title="chu('rscp.tieu_de', { phien })" :ui="{ content: 'max-w-4xl' }">
    <template #body>
      <div class="flex flex-col gap-4">
        <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
        <template v-else-if="tq">
          <UAlert v-for="(c, i) in canhBao" :key="i" color="warning" variant="subtle" :description="nhanCanhBaoChia(c)" />
          <div class="flex flex-wrap items-center gap-x-6 gap-y-3">
            <div class="flex items-center gap-2">
              <span class="text-sm font-medium">{{ chu('rscp.chia_thanh') }}</span>
              <UInputNumber v-model="soPhan" :min="1" :max="toiDa" class="w-28" :aria-label="chu('rscp.so_phan')" />
              <span class="text-sm font-medium">{{ chu('rscp.phan_don_vi') }}</span>
            </div>
            <UTooltip :text="coChua ? '' : chu('rscp.khong_con_chua')" :disabled="coChua">
              <USwitch v-model="chiChua" :disabled="!coChua" :label="chu('rscp.chi_chua')" />
            </UTooltip>
            <UButton :label="chu('rscp.chia_deu_lai')" :icon="bieuTuong('autorenew')" color="neutral" variant="ghost" size="sm" @click="chiaLai" />
          </div>
          <div class="flex flex-wrap gap-2">
            <UBadge v-for="(d, i) in dem" :key="i" color="neutral" variant="subtle" class="rounded-full"
                    :label="chu('rscp.dem_phan', { ten: chu('rscp.phan', { so: i + 1 }), ho_so: d.hoSo, dong: d.dong, chua: d.chua ? chu('rscp.dem_chua', { chua: d.chua }) : '' })" />
          </div>
          <BangDuLieu :cot="COT" :dong="hoSo" khoa-dong="ma" :cao="CAO_BANG_CHIA_PHIEN" :trong="chu('rscp.bang_trong')">
            <template #o-ma="{ dong }"><span class="font-medium">{{ dong.ma }}</span></template>
            <template #o-nguoi="{ dong }">
              <USelect :model-value="gan[dong.ma] ?? KHONG_GIAO" :items="luaChonPhan" size="xs" class="w-32"
                       :aria-label="chu('rscp.aria_phan_ho_so', { ma: dong.ma })" @update:model-value="(v: number) => (gan[dong.ma] = v)" />
            </template>
          </BangDuLieu>

          <template v-if="tq.lan_chia.length">
            <span class="text-sm font-medium">{{ chu('rscp.cac_lan') }}</span>
            <BangDuLieu :cot="COT_LAN" :dong="tq.lan_chia" khoa-dong="id">
              <template #o-nguoi="{ dong }">
                <div class="flex flex-wrap gap-1">
                  <UBadge v-for="n in dong.nguoi" :key="n.ten" :label="chu('rscp.nhan_phan_gop', { ten: n.ten, so: n.so_ho_so, gop: n.gop ? chu('rscp.da_gop', { gop: n.gop }) : '' })"
                          :color="n.gop ? 'success' : 'neutral'" variant="subtle" />
                </div>
              </template>
              <template #o-thao_tac="{ dong }">
                <UDropdownMenu :items="menuZip(dong)" :content="{ align: 'end' }">
                  <UButton :label="chu('rscp.tai_zip')" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs"
                           :loading="dangTaiZip.startsWith(`${dong.id}|`)" :aria-label="chu('rscp.aria_tai_zip', { luc: dong.luc })" />
                </UDropdownMenu>
              </template>
            </BangDuLieu>
          </template>
        </template>
      </div>
    </template>
    <template #footer>
      <div class="flex w-full items-center gap-2">
        <span class="min-w-0 flex-1 text-sm text-[var(--gtdd-chu-phu)]">{{ loi }}</span>
        <UButton :label="chu('chung.huy')" color="neutral" variant="outline" @click="mo = false" />
        <UButton :label="chu('rscp.chia_cac_phan')" :icon="bieuTuong('call_split')" color="primary" :disabled="!tq || !!loi" :loading="chia.dang.value"
                 @click="chia.chay()" />
      </div>
    </template>
  </UModal>
</template>
