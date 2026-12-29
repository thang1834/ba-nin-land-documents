<script setup lang="ts">
// Khung Lịch sử (23/11/2026) — trượt ra từ mép phải, dùng chung cho Rà soát OCR (dòng / cả hồ sơ / dòng đã xóa, khôi phục được), Sổ theo dõi,
// Nhập đơn, Bản đồ (chỉ xem). Dòng thời gian theo lượt ghi (mới nhất trước): ai, lúc nào, nguồn nào, từng ô giá trị cũ → mới; lọc theo người
// và nguồn; Xem cũ hơn tải tiếp. Mốc đầu là lần thêm dòng (giá trị máy đọc). Khôi phục (chỉ khi trang truyền `khoiPhuc` và máy chủ nói
// được sửa): một ô, cả lần sửa của dòng, cả lượt, hoặc thêm lại dòng đã xóa — hỏi lại trước; ô đã sửa tiếp thì hỏi thêm lần nữa.
// Tooltip không tự mở khi tiêu điểm về nút sau hộp hỏi (ignore-non-keyboard-focus): đang mở thì Esc đóng tooltip trước, khung phải bấm Esc hai lần.
import { useOverlay } from '@nuxt/ui/composables'
import { computed, ref, watch } from 'vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { chu } from '../../ngon-ngu'
import { DONG_CHO_4 } from '../../gioi-han'
import { bieuTuong } from '../../bieu-tuong'
import HopHoiRoiTrang from '../chung/HopHoiRoiTrang.vue'
import { dsNguoi, dsNguon, gioLs, locLuot, mauNguon, nhanGiaTriO, noiTrang, TAT_CA, tenNguoi, tenNguon, tenO, type DongDaXoa, type DongLs, type KhoiPhuc,
  type LuotLs, type OLs, type PhamVi } from './lich-su'

const props = defineProps<{ tieuDe: string; phamVi: PhamVi[]; khoiPhuc?: KhoiPhuc }>()
const mo = defineModel<boolean>('open', { required: true })
const overlay = useOverlay()

const chon = ref('')
const pv = computed(() => props.phamVi.find(p => p.ma === chon.value) ?? props.phamVi[0])
const the = computed(() => props.phamVi.map(p => ({ label: p.nhan, value: p.ma })))
const luot = ref<LuotLs[]>([])
const daXoa = ref<DongDaXoa[]>([])
const truocId = ref<number | null>(null)
const duocSua = ref(false)
const dangNap = ref(false)
const loi = ref('')
const nguoi = ref(TAT_CA)
const nguon = ref(TAT_CA)
let lan = 0

async function nap(them = false) {
  const p = pv.value
  if (!p) return
  const l = ++lan
  dangNap.value = true
  loi.value = ''
  try {
    if (p.napXoa) {
      const r = await p.napXoa()
      if (l !== lan) return
      daXoa.value = r.dong
      duocSua.value = r.duoc_sua
      truocId.value = null
    } else if (p.nap) {
      const r = await p.nap(them ? truocId.value : null)
      if (l !== lan) return
      luot.value = them ? noiTrang(luot.value, r.luot) : r.luot
      truocId.value = r.truoc_id
      duocSua.value = r.duoc_sua
    }
  } catch (e) {
    if (l === lan) loi.value = e instanceof LoiApi ? e.loi : chu('ls.loi_nap')
  } finally {
    if (l === lan) dangNap.value = false
  }
}
/** Mở khung / đổi thẻ: đọc lại từ đầu. */
watch(mo, m => {
  if (!m) return
  chon.value = props.phamVi[0]?.ma ?? ''
  nguoi.value = nguon.value = TAT_CA
}, { immediate: true, flush: 'sync' })
watch([mo, chon], ([m]) => {
  lan++
  luot.value = []
  daXoa.value = []
  truocId.value = null
  if (m) void nap()
}, { immediate: true })

const hien = computed(() => locLuot(luot.value, nguoi.value, nguon.value))
const coLoc = computed(() => luot.value.length > 1)

// ---------------------------------------------------------------- mở / thu các ô của dòng thêm, xóa (mốc đầu thường hơn 20 ô)
const moO = ref(new Set<number>())
function batTat(id: number) {
  const s = new Set(moO.value)
  if (!s.delete(id)) s.add(id)
  moO.value = s
}
const cacO = (d: DongLs): OLs[] => (d.viec === 'sua' || moO.value.has(d.lich_su_id) ? d.o : [])
const cauDong = (d: DongLs, l: LuotLs) => chu(d.viec === 'them' ? (l.nguon === 'ocr' ? 'ls.may_doc_lan_dau' : props.khoiPhuc ? 'ls.them_dong' : 'ls.tao_moi')
  : props.khoiPhuc ? 'ls.xoa_dong' : 'ls.xoa')

// ---------------------------------------------------------------- khôi phục
const kpO = (d: DongLs) => !!props.khoiPhuc && duocSua.value && d.viec === 'sua' && d.phien_ocr_id !== null && props.khoiPhuc.conDong(d)
const kpDong = (d: DongLs) => !!props.khoiPhuc && duocSua.value && d.viec === 'xoa' && d.phien_ocr_id !== null && !props.khoiPhuc.conDong(d)
const kpLuot = (l: LuotLs) => !!props.khoiPhuc && duocSua.value && !!pv.value?.nhieuDong && l.cac_dong.length > 1
  && l.cac_dong.some(d => d.phien_ocr_id !== null && d.viec !== 'them')

async function hoi(cau: string, nhan: string, tieuDe: string): Promise<boolean> {
  const hop = overlay.create(HopHoiRoiTrang, { destroyOnClose: true })
  return (await hop.open({ cau, tieuDe, nhanRoi: nhan, nhanO: chu('chung.huy'), mau: 'primary' })) === true
}
const lam = useHanhDong(async (viec: () => Promise<string>) => {
  thongBao(await viec(), 'success')
  await nap()
})
async function khoiPhucO(d: DongLs, o: OLs | null) {
  const kp = props.khoiPhuc
  if (!kp) return
  const cau = o ? chu('ls.dat_lai_o', { ten: tenO(o), ma: d.ma_dong, cu: nhanGiaTriO(o, o.cu) || chu('ls.trong') })
    : chu('ls.dat_lai_cac_o', { so: d.o.length, ma: d.ma_dong })
  if (!(await hoi(cau, chu('ls.khoi_phuc'), chu('ls.khoi_phuc_o_hoi')))) return
  await lam.chay(async () => {
    try {
      return await kp.o(d, o ? [o.cot] : null, false)
    } catch (e) {
      if (!(e instanceof LoiApi) || e.ma !== 'o_da_sua_tiep') throw e
      if (!(await hoi(e.loi, chu('ls.van_khoi_phuc'), chu('ls.o_da_sua_tiep')))) return chu('ls.khong_khoi_phuc')
      return await kp.o(d, o ? [o.cot] : null, true)
    }
  })
}
async function khoiPhucLuot(l: LuotLs) {
  if (!props.khoiPhuc || !(await hoi(chu('ls.khoi_phuc_luot_cau'), chu('ls.khoi_phuc_ca_luot'), chu('ls.khoi_phuc_ca_luot_hoi')))) return
  await lam.chay(() => props.khoiPhuc!.luot(l.luot))
}
async function themLai(id: number, maDong: string) {
  if (!props.khoiPhuc || !(await hoi(chu('ls.them_lai_cau', { ma: maDong }), chu('ls.them_lai_dong'), chu('ls.them_lai_dong_hoi')))) return
  await lam.chay(() => props.khoiPhuc!.dong(id))
}
</script>

<template>
  <USlideover v-model:open="mo" :title="tieuDe" :ui="{ content: 'sm:max-w-xl', body: 'flex flex-col gap-3' }">
    <template #body>
      <UTabs v-if="phamVi.length > 1" :model-value="pv?.ma" :items="the" :content="false" size="sm" @update:model-value="(v: string | number) => (chon = String(v))" />
      <div v-if="coLoc && pv?.nap" class="flex flex-wrap gap-2">
        <USelect v-model="nguoi" :items="dsNguoi(luot)" size="sm" class="w-48 max-w-full" :aria-label="chu('ls.loc_nguoi')" />
        <USelect v-model="nguon" :items="dsNguon(luot)" size="sm" class="w-44 max-w-full" :aria-label="chu('ls.loc_nguon')" />
      </div>
      <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />

      <!-- dòng thời gian: một lượt một khối -->
      <template v-if="pv?.nap">
        <article v-for="l in hien" :key="l.luot" class="ls-luot" data-luot>
          <header class="ls-dau">
            <UTooltip ignore-non-keyboard-focus :text="l.email || undefined" :disabled="!l.email"><strong class="truncate">{{ tenNguoi(l) }}</strong></UTooltip>
            <UTooltip ignore-non-keyboard-focus :text="l.thiet_bi || tenNguon(l.nguon)"><UBadge :label="tenNguon(l.nguon)" :color="mauNguon(l.nguon)" variant="subtle" size="sm" /></UTooltip>
            <time class="ls-phu ml-auto" :datetime="l.luc">{{ gioLs(l.luc) }}</time>
            <UTooltip ignore-non-keyboard-focus v-if="kpLuot(l)" :text="chu('ls.khoi_phuc_ca_luot')">
              <UButton :icon="bieuTuong('restore_page')" color="neutral" variant="ghost" size="xs" :aria-label="chu('ls.khoi_phuc_ca_luot')" :disabled="lam.dang.value"
                       @click="khoiPhucLuot(l)" />
            </UTooltip>
          </header>
          <section v-for="d in l.cac_dong" :key="d.lich_su_id" class="ls-dong">
            <div v-if="pv.nhieuDong || d.viec !== 'sua' || d.o.length > 1" class="flex items-center gap-2">
              <span v-if="pv.nhieuDong" class="ls-phu">{{ d.ma_dong }}</span>
              <UButton v-if="d.viec !== 'sua'" :label="`${cauDong(d, l)} · ${chu('ls.so_o', { so: d.o.length })}`" color="neutral" variant="link" size="xs" class="px-0"
                       :trailing-icon="bieuTuong(moO.has(d.lich_su_id) ? 'keyboard_arrow_up' : 'keyboard_arrow_down')" @click="batTat(d.lich_su_id)" />
              <UTooltip ignore-non-keyboard-focus v-if="kpO(d) && d.o.length > 1" :text="chu('ls.khoi_phuc_cac_o', { so: d.o.length })">
                <UButton :icon="bieuTuong('undo')" :label="chu('ls.so_o', { so: d.o.length })" color="neutral" variant="ghost" size="xs" class="ml-auto"
                         :aria-label="chu('ls.khoi_phuc_cac_o', { so: d.o.length })" :disabled="lam.dang.value" @click="khoiPhucO(d, null)" />
              </UTooltip>
              <UTooltip ignore-non-keyboard-focus v-if="kpDong(d)" :text="chu('ls.them_lai_giai')">
                <UButton :icon="bieuTuong('undo')" :label="chu('ls.them_lai')" color="neutral" variant="ghost" size="xs" class="ml-auto" :disabled="lam.dang.value"
                         @click="themLai(d.lich_su_id, d.ma_dong)" />
              </UTooltip>
            </div>
            <div v-for="o in cacO(d)" :key="o.cot" class="ls-o">
              <span class="ls-phu">{{ tenO(o) }}</span>
              <span class="ls-gt">
                <template v-if="d.viec !== 'them'"><del v-if="o.cu">{{ nhanGiaTriO(o, o.cu) }}</del><i v-else class="ls-phu">{{ chu('ls.trong') }}</i></template>
                <UIcon v-if="d.viec === 'sua'" :name="bieuTuong('arrow_forward')" class="size-4 shrink-0" />
                <template v-if="d.viec !== 'xoa'"><ins v-if="o.moi">{{ nhanGiaTriO(o, o.moi) }}</ins><i v-else class="ls-phu">{{ chu('ls.trong') }}</i></template>
              </span>
              <UTooltip ignore-non-keyboard-focus v-if="kpO(d)" :text="chu('ls.khoi_phuc_o_giai')">
                <UButton :icon="bieuTuong('undo')" color="neutral" variant="ghost" size="xs" :aria-label="chu('ls.khoi_phuc_o_aria', { ten: tenO(o) })"
                         :disabled="lam.dang.value" @click="khoiPhucO(d, o)" />
              </UTooltip>
            </div>
          </section>
        </article>
        <UEmpty v-if="!dangNap && !loi && !hien.length" :icon="bieuTuong('lich_su')" :title="chu(luot.length ? 'ls.trong_loc' : 'ls.chua_co')"
                variant="naked" size="sm" />
        <UButton v-if="truocId !== null" :label="chu('ls.xem_cu_hon')" :icon="bieuTuong('keyboard_arrow_down')" color="neutral" variant="outline" size="sm" class="self-start"
                 :loading="dangNap" @click="nap(true)" />
      </template>

      <!-- dòng đã xóa -->
      <template v-else>
        <article v-for="d in daXoa" :key="d.lich_su_id" class="ls-luot" data-da-xoa>
          <header class="ls-dau">
            <strong class="truncate">{{ d.ma_dong }}</strong><span class="truncate">{{ d.ho_ten }}</span>
            <UTooltip ignore-non-keyboard-focus v-if="khoiPhuc && duocSua" :text="chu('ls.them_lai_giai')">
              <UButton :icon="bieuTuong('undo')" :label="chu('ls.them_lai')" color="neutral" variant="ghost" size="xs" class="ml-auto" :disabled="lam.dang.value"
                       @click="themLai(d.lich_su_id, d.ma_dong)" />
            </UTooltip>
          </header>
          <div class="flex items-center gap-2">
            <span class="ls-phu">{{ chu('ls.da_xoa_luc', { ten: tenNguoi(d), luc: gioLs(d.luc), nguon: tenNguon(d.nguon) }) }}</span>
            <UButton :label="chu('ls.so_o', { so: d.o.length })" color="neutral" variant="link" size="xs" class="px-0"
                     :trailing-icon="bieuTuong(moO.has(d.lich_su_id) ? 'keyboard_arrow_up' : 'keyboard_arrow_down')" @click="batTat(d.lich_su_id)" />
          </div>
          <template v-if="moO.has(d.lich_su_id)">
            <div v-for="o in d.o" :key="o.cot" class="ls-o"><span class="ls-phu">{{ tenO(o) }}</span><span class="ls-gt">{{ nhanGiaTriO(o, o.cu) }}</span></div>
          </template>
        </article>
        <UEmpty v-if="!dangNap && !loi && !daXoa.length" :icon="bieuTuong('delete')" :title="chu('ls.trong_da_xoa')" variant="naked" size="sm" />
      </template>
      <div v-if="dangNap && !luot.length && !daXoa.length" class="flex flex-col gap-2"><USkeleton v-for="i in DONG_CHO_4" :key="i" class="h-16 w-full" /></div>
    </template>
  </USlideover>
</template>

<style scoped>
.ls-luot { border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); padding: var(--gtdd-khoang-10) var(--gtdd-khoang-12); display: flex; flex-direction: column; gap: var(--gtdd-khoang-6); font-size: var(--gtdd-co-chu-14); }
.ls-dau { display: flex; align-items: center; gap: var(--gtdd-khoang-8); min-width: var(--gtdd-khoang-0); }
.ls-dong + .ls-dong { border-top: var(--gtdd-khoang-1) solid var(--gtdd-thanh-ben-vien); padding-top: var(--gtdd-khoang-6); }
.ls-phu { font-size: var(--gtdd-co-chu-12); color: var(--gtdd-chu-phu); white-space: nowrap; }
.ls-o { display: grid; grid-template-columns: var(--gtdd-luoi-lich-su); gap: var(--gtdd-khoang-8); align-items: center; min-height: var(--gtdd-o-lich-su-cao-toi-thieu); }
.ls-o > .ls-phu { overflow: hidden; text-overflow: ellipsis; }
.ls-gt { display: flex; flex-wrap: wrap; align-items: center; gap: var(--gtdd-khoang-2) var(--gtdd-khoang-6); overflow-wrap: anywhere; }
.ls-gt del { color: var(--gtdd-chu-xoa); text-decoration-thickness: var(--gtdd-khoang-1); }
.ls-gt ins { color: var(--gtdd-chu-them); text-decoration: none; font-weight: var(--gtdd-dam-500); }
</style>
