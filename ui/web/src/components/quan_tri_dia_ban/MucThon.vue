<script setup lang="ts">
// Mục Thôn / TDP của trang Quản trị (01 mục 4.2, D.12–D.16, D.72–D.73, D.110–D.112). 13/11/2026, người dùng: "sử dụng component table với
// các cột action, chứ không điền các tờ bản đồ, chọn tờ bản đồ trực tiếp như thế này" → bảng UTable CHỈ ĐỌC: Xã / phường · Thôn / TDP · Tờ
// bản đồ (dãy gọn "193, 196-197" + số tờ) · Thôn cũ gộp vào · Hồ sơ · cột thao tác Sửa / Bỏ. Không có nút Chọn (đổi thôn đang làm ở ô góc
// phải) — thôn đang làm chỉ có nhãn Đang làm.
// Cùng ngày (người dùng: trang quản trị chung cho mọi địa bàn → "Thôn mọi xã, chọn xã khi thêm"): bảng gộp thôn của MỌI xã có thư mục trên
// máy (GET /thon-moi-xa), ô lọc theo xã; hộp Thêm thôn có ô chọn xã (mặc định xã đang lọc, không lọc thì địa bàn đang làm); Sửa / Bỏ làm trên
// xã của dòng — mọi lệnh gửi kèm `dia_ban`, không phải đổi địa bàn đang làm.
// Thêm thôn (nút ở đầu bảng, hoặc bấm một tên gợi ý của một xã) và Sửa mở cùng một hộp: tên, tờ bản đồ (chọn nhiều trong danh sách tờ đã đọc
// của xã + gõ số mới, "234-236" là dãy), thôn cũ gộp vào ("Triệu: 26-27; Bưởi: 17"). Mỗi lần form đổi máy chủ kiểm cả bảng thôn của xã đó đã
// áp form (POST /thon/kiem): lỗi đỏ → nút Lưu khóa; trùng tên, đổi tên thôn đã có hồ sơ → cảnh báo vàng. Bỏ thôn hỏi lại trong hộp riêng
// (kèm cảnh báo của máy chủ khi thôn đã có hồ sơ — thư mục và phiên giữ nguyên). Lưu / Bỏ ghi NGAY cả bảng thôn của xã (PUT /thon) qua cổng
// ngữ cảnh — tab trình duyệt khác đổi địa bàn → 409, không ghi.
import { computed, onMounted, ref, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { apForm, chuoiThonCu, dongMoiXa, formThon, luaChonTo, MOI_XA, tenXaThon, thanGui, type DongBang, type FormThon,
  type XaThon } from './bang-thon'
import type { DiaBan } from './quan-tri'
import { chuoiDayTo } from './to-ban-do'

const CHU_THICH = 'Mỗi thôn là một đơn vị OCR: hồ sơ quét để ở `dau_vao/ho_so_quet/<thôn>/`, mỗi thôn một phiên OCR. Tờ bản đồ của thôn '
  + 'dùng cho trang Tiến độ, Báo cáo ngày và Bước 1 tách theo thôn; thôn cũ gộp vào ghi kèm tờ theo số của xã cũ.'

interface Kiem { loi: string[]; trung: string[]; canh_bao: string[]; ghi_chu: string[] }
const KIEM_TRONG: Kiem = { loi: [], trung: [], canh_bao: [], ghi_chu: [] }

const props = defineProps<{ dsXa: DiaBan[] }>()        // danh sách địa bàn của trang: thêm / cất xã ở mục Xã thì bảng đọc lại
const emit = defineEmits<{ doi: [] }>()
const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const dsXaThon = ref<XaThon[]>([])
const loiNap = ref('')
const daNap = ref(false)

async function nap() {
  loiNap.value = ''
  try {
    dsXaThon.value = (await api.get<{ xa: XaThon[] }>('/api/quan-tri-dia-ban/thon-moi-xa')).xa
    daNap.value = true
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách thôn.'
  }
}
onMounted(nap)
watch(() => props.dsXa.map(d => d.ma).join('|'), () => { void nap() })

// ---- lọc theo xã
const loc = ref(MOI_XA)
const lcLoc = computed(() => [{ value: MOI_XA, label: 'Mọi xã / phường' }, ...dsXaThon.value.map(x => ({ value: x.ma, label: tenXaThon(x) }))])
watch(dsXaThon, ds => { if (loc.value !== MOI_XA && !ds.some(x => x.ma === loc.value)) loc.value = MOI_XA })
const xaHien = computed(() => dsXaThon.value.filter(x => loc.value === MOI_XA || x.ma === loc.value))
const dong = computed(() => dongMoiXa(dsXaThon.value, loc.value))
const xaCua = (ma: string) => dsXaThon.value.find(x => x.ma === ma)
const nhanXa = (x: XaThon) => (loc.value === MOI_XA ? `${tenXaThon(x)}: ` : '')

const COT: TableColumn<DongBang>[] = [
  { id: 'xa', header: 'Xã / phường' },
  { id: 'ten', header: 'Thôn / TDP' },
  { id: 'to', header: 'Tờ bản đồ' },
  { id: 'thon_cu', header: 'Thôn cũ gộp vào' },
  { accessorKey: 'so_ho_so', header: 'Hồ sơ', meta: { class: { th: 'text-right', td: 'text-right tabular-nums' } } },
  { id: 'thao_tac', header: '' },
]
const dangLam = (d: DongBang) => d.dia_ban === nc.value?.dia_ban && d.ten === nc.value?.tdp
const META = { class: { tr: (row: { original: DongBang }) => (dangLam(row.original) ? 'gtdd-qt-dang-lam' : '') } }

async function ghi(diaBan: string, bang: XaThon['dong']) {
  const r = await api.put<{ thon: string[]; ngu_canh: NguCanh }>('/api/quan-tri-dia-ban/thon', thanGui(bang, diaBan))
  datNguCanh(r.ngu_canh, false)
  await nap()
  emit('doi')
  return r.thon.length
}

// ---- hộp sửa / thêm thôn (bảng của xã trong form: f.dia_ban)
const f = ref<FormThon | null>(null)
const mo = computed({ get: () => !!f.value, set: m => { if (!m) f.value = null } })
const xaForm = computed(() => (f.value ? xaCua(f.value.dia_ban) : undefined))
const dsForm = computed(() => xaForm.value?.dong ?? [])
const kq = ref<Kiem>(KIEM_TRONG)
const dangKiem = ref(false)
let hen: ReturnType<typeof setTimeout> | null = null
let lan = 0
/** Xã mặc định của nút Thêm thôn: xã đang lọc, không lọc thì địa bàn đang làm (nếu có trên máy), không thì xã đầu tiên. */
const xaMacDinh = computed(() => (loc.value !== MOI_XA ? loc.value
  : xaCua(nc.value?.dia_ban ?? '')?.ma ?? dsXaThon.value[0]?.ma ?? ''))
function moHop(diaBan: string, viTri: number, ten = '') {
  kq.value = KIEM_TRONG
  f.value = formThon(xaCua(diaBan)?.dong ?? [], viTri, ten, diaBan)
}
const lcXa = computed(() => dsXaThon.value.filter(x => !x.loi).map(x => ({ value: x.ma, label: `${tenXaThon(x)} (${x.ten_tinh})` })))
watch(f, form => {
  if (hen) clearTimeout(hen)
  if (!form || !form.dia_ban) return
  dangKiem.value = true
  hen = setTimeout(async () => {
    const so = ++lan
    try {
      const r = await api.post<Kiem>('/api/quan-tri-dia-ban/thon/kiem', thanGui(apForm(dsForm.value, form), form.dia_ban))
      if (so === lan) kq.value = r
    } catch (e) {
      if (so === lan) kq.value = { ...KIEM_TRONG, loi: [e instanceof LoiApi ? e.loi : 'Không kiểm được bảng.'] }
    } finally {
      if (so === lan) dangKiem.value = false
    }
  }, 250)
}, { deep: true })
const luaChon = computed(() => luaChonTo(xaForm.value?.to_chon ?? [], dsForm.value, f.value?.to_ban_do))
function themTo(s: string) {
  const t = s.trim()
  if (f.value && t && !f.value.to_ban_do.includes(t)) f.value.to_ban_do = [...f.value.to_ban_do, t]
}
const luu = useHanhDong(async () => {
  const form = f.value
  if (!form) return
  const x = xaForm.value
  const so = await ghi(form.dia_ban, apForm(dsForm.value, form))
  f.value = null
  thongBao(`Đã lưu ${form.ten.trim()}${x ? ` — ${tenXaThon(x)}` : ''} có ${so} thôn.`, 'success')
})

// ---- bỏ thôn (hỏi lại; cảnh báo của máy chủ khi thôn đã có hồ sơ)
const canBo = ref<DongBang | null>(null)
const moBo = computed({ get: () => !!canBo.value, set: m => { if (!m) canBo.value = null } })
const canhBaoBo = ref<string[]>([])
async function hoiBo(d: DongBang) {
  canhBaoBo.value = []
  canBo.value = d
  try {
    const con = (xaCua(d.dia_ban)?.dong ?? []).filter((_, i) => i !== d.vi_tri)
    canhBaoBo.value = (await api.post<Kiem>('/api/quan-tri-dia-ban/thon/kiem', thanGui(con, d.dia_ban))).canh_bao
  } catch { /* không kiểm được: vẫn cho bỏ, máy chủ kiểm lại lúc ghi */ }
}
const bo = useHanhDong(async () => {
  const d = canBo.value
  if (!d) return
  await ghi(d.dia_ban, (xaCua(d.dia_ban)?.dong ?? []).filter(x => x.ten !== d.ten))
  canBo.value = null
  thongBao(`Đã bỏ ${d.ten} khỏi danh sách thôn của ${d.xa} — thư mục hồ sơ và phiên của thôn giữ nguyên.`, 'success', 8)
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-start gap-3">
      <p class="min-w-0 flex-1 text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH" /></p>
      <USelect v-model="loc" :items="lcLoc" size="sm" class="w-56" aria-label="Lọc theo xã / phường" />
      <UButton label="Thêm thôn" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="dangChay || !daNap || !lcXa.length"
               @click="moHop(xaMacDinh, -1)" />
    </div>
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <UAlert v-for="x in xaHien.filter(x => x.loi)" :key="x.ma" color="error" variant="subtle" :description="`${tenXaThon(x)}: ${x.loi}`" />
    <UTable v-if="daNap && dsXaThon.length" :data="dong" :columns="COT" :meta="META" :get-row-id="(d: DongBang) => `${d.dia_ban}|${d.ten}`"
            class="gtdd-qt-bang" :ui="{ th: 'py-2 px-3 text-xs font-medium whitespace-nowrap', td: 'py-2 px-3 text-sm align-top whitespace-normal' }">
      <template #xa-cell="{ row }">
        <span class="whitespace-nowrap">{{ row.original.xa }}</span>
      </template>
      <template #ten-cell="{ row }">
        <span class="font-medium whitespace-nowrap">{{ row.original.ten }}</span>
        <UBadge v-if="dangLam(row.original)" label="Đang làm" color="neutral" variant="subtle" size="sm" class="ml-2" />
      </template>
      <template #to-cell="{ row }">
        <template v-if="row.original.to_ban_do.length">
          <span class="tabular-nums">{{ chuoiDayTo(row.original.to_ban_do) }}</span>
          <span class="ml-2 text-xs whitespace-nowrap text-[var(--gtdd-chu-phu)]">{{ row.original.to_ban_do.length }} tờ</span>
        </template>
        <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa gán tờ</span>
      </template>
      <template #thon_cu-cell="{ row }"><span class="text-[var(--gtdd-chu-phu)]">{{ chuoiThonCu(row.original.thon_cu) }}</span></template>
      <template #so_ho_so-cell="{ row }">{{ row.original.so_ho_so || '' }}</template>
      <template #thao_tac-cell="{ row }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :disabled="dangChay"
                   :aria-label="`Sửa ${row.original.ten} — ${row.original.xa}`" @click="moHop(row.original.dia_ban, row.original.vi_tri)" />
          <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :disabled="dangChay"
                   :aria-label="`Bỏ ${row.original.ten} — ${row.original.xa}`" @click="hoiBo(row.original)" />
        </div>
      </template>
      <template #empty>
        <UEmpty :icon="bieuTuong('holiday_village')" title="Chưa có thôn nào" description="Bấm Thêm thôn để khai thôn đầu tiên." variant="naked" size="sm" />
      </template>
    </UTable>
    <UEmpty v-else-if="daNap" :icon="bieuTuong('holiday_village')" title="Chưa có xã / phường nào trên máy"
            description="Thêm xã / phường ở mục Xã / phường rồi khai thôn ở đây." variant="naked" />
    <template v-for="x in xaHien" :key="x.ma">
      <div v-if="x.goi_y.length" class="flex flex-wrap items-center gap-1">
        <span class="mr-1 text-xs font-medium text-[var(--gtdd-chu-phu)]" title="Thư mục thôn đã có hồ sơ và TDP của các phiên Bước 1 chưa có trong danh sách">
          Gợi ý {{ tenXaThon(x) }} — bấm để thêm:</span>
        <UButton v-for="t in x.goi_y" :key="t" :label="t" :icon="bieuTuong('add')" size="xs" color="neutral" variant="outline" :disabled="dangChay"
                 @click="moHop(x.ma, -1, t)" />
      </div>
      <p v-for="g in x.ghi_chu" :key="g" class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanXa(x) }}{{ g }}</p>
    </template>

    <UModal v-model:open="mo" :title="f && f.vi_tri >= 0 ? `Sửa ${dsForm[f.vi_tri]?.ten ?? ''}` : 'Thêm thôn'" :ui="{ content: 'max-w-xl' }">
      <template #body>
        <div v-if="f" class="flex flex-col gap-3">
          <UFormField v-if="f.vi_tri < 0" label="Xã / phường">
            <USelect v-model="f.dia_ban" :items="lcXa" placeholder="Chọn xã / phường" class="w-full" />
          </UFormField>
          <p v-else-if="xaForm" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tenXaThon(xaForm) }} ({{ xaForm.ten_tinh }})</p>
          <UFormField label="Tên thôn"
                      :help="f.vi_tri >= 0 ? 'Đổi tên thì các tờ và thôn cũ của thôn đi theo; thư mục hồ sơ và phiên của tên cũ giữ nguyên.' : ''">
            <UInput v-model="f.ten" class="w-full" />
          </UFormField>
          <UFormField label="Tờ bản đồ" :help="`Chọn trong danh sách tờ đã đọc ở mục Bộ bản đồ; tờ chưa có thì gõ số rồi Enter (dãy liền ghi 234-236). Đang chọn ${f.to_ban_do.length} tờ.`">
            <UInputMenu v-model="f.to_ban_do" :items="luaChon" multiple create-item class="w-full" @create="themTo" />
          </UFormField>
          <UFormField label="Thôn cũ gộp vào" help="Tên thôn cũ, sau dấu hai chấm là tờ theo số của xã cũ; mỗi thôn cũ cách nhau dấu chấm phẩy.">
            <UTextarea v-model="f.thon_cu" :rows="2" autoresize placeholder="Triệu: 26-27, 34; Bưởi: 17" class="w-full" />
          </UFormField>
          <UAlert v-for="l in kq.loi" :key="l" color="error" variant="subtle" :description="l" />
          <UAlert v-for="c in kq.canh_bao" :key="c" color="warning" variant="subtle">
            <template #description><MarkdownNhe :cau="c" /></template>
          </UAlert>
          <p v-for="g in kq.ghi_chu" :key="g" class="text-xs text-[var(--gtdd-chu-phu)]">{{ g }}</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Lưu thôn" color="primary" class="flex-1 justify-center"
                   :disabled="dangChay || dangKiem || !!kq.loi.length || !f?.ten.trim() || !f?.dia_ban"
                   :loading="luu.dang.value" @click="luu.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="f = null" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moBo" title="Bỏ thôn" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="canBo" class="flex flex-col gap-3 text-sm">
          <p>Bỏ <strong>{{ canBo.ten }}</strong> khỏi danh sách thôn của {{ canBo.xa }}? Thôn không còn trong ô Thôn / TDP; tờ bản đồ và thôn
            cũ đã khai của thôn bị bỏ theo.</p>
          <UAlert v-for="c in canhBaoBo" :key="c" color="warning" variant="subtle">
            <template #description><MarkdownNhe :cau="c" /></template>
          </UAlert>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Bỏ thôn" color="primary" class="flex-1 justify-center" :disabled="dangChay" :loading="bo.dang.value" @click="bo.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="canBo = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
