<script setup lang="ts">
// Mục Thôn / TDP của trang Quản trị (01 mục 4.2, D.12–D.16, D.72–D.73, D.110–D.112). 13/11/2026, người dùng: "sử dụng component table với
// các cột action, chứ không điền các tờ bản đồ, chọn tờ bản đồ trực tiếp như thế này" → bảng dùng chung (BangDuLieu) CHỈ ĐỌC: Xã / phường · Thôn / TDP · Tờ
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
// 14/11/2026 (người dùng: "phần thôn cũ cho vào thôn"): cột + ô "Tên cũ trong địa chỉ" — thôn cũ ghi trong địa chỉ người sử dụng thì đổi
// sang thôn này (Địa chỉ 2 cấp, "thon_doi" của dia_ban.json — trước là bảng Thôn cũ đổi tên / gộp ở mục Xã / phường); Lưu thôn ghi cả
// phần này. Xã chưa khai Địa chỉ 2 cấp (chưa chọn cấp xã ở hộp Sửa xã) thì máy chủ báo lỗi khi có tên cũ.
import { computed, onMounted, ref, watch } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { capXaChung, chuThon, chuThonNho } from '../chung/cap-don-vi'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { apNguCanh, qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { apForm, chuoiThonCu, dongMoiXa, formThon, luaChonTo, MOI_XA, tenXaThon, thanGui, type DongBang, type FormThon,
  type XaThon } from './bang-thon'
import type { DiaBan } from './quan-tri'
import { chuoiDayTo } from './to-ban-do'

interface Kiem { loi: string[]; trung: string[]; canh_bao: string[]; ghi_chu: string[] }
const KIEM_TRONG: Kiem = { loi: [], trung: [], canh_bao: [], ghi_chu: [] }

const props = defineProps<{ dsXa: DiaBan[] }>()        // danh sách địa bàn của trang: thêm / cất xã ở mục Xã thì bảng đọc lại
const emit = defineEmits<{ doi: [] }>()
const nc = computed(() => trangThai.nguCanh)
const dsXaThon = ref<XaThon[]>([])
const loiNap = ref('')
const daNap = ref(false)

async function nap() {
  loiNap.value = ''
  try {
    dsXaThon.value = (await qt.get<{ xa: XaThon[] }>('/thon-moi-xa')).xa
    daNap.value = true
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách thôn / TDP.'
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
// chữ thôn theo cấp (27/11/2026, người dùng: "phường Việt Yên có tổ dân phố Minh Đức chứ không phải thôn Minh Đức"): xã → Thôn,
// phường → TDP; bảng lẫn xã với phường → 'Thôn / TDP'. Nút Thêm theo xã mặc định của hộp; hộp Thêm / Sửa / Bỏ theo xã của hộp.
const nhoCua = (ma: string | undefined) => chuThonNho(ma ? xaCua(ma)?.cap_xa : '')
// nút Lưu / Bỏ ghi đủ chữ, không ghép chuỗi mẫu: bộ so khớp nhãn của tests/test_tai_lieu_khop_ma.py coi "Lưu + phần tính" là "Lưu <bất kỳ>"
const NUT_LUU: Record<string, string> = { 'thôn': 'Lưu thôn', 'TDP': 'Lưu TDP', 'thôn / TDP': 'Lưu thôn / TDP' }
const NUT_BO: Record<string, string> = { 'thôn': 'Bỏ thôn', 'TDP': 'Bỏ TDP', 'thôn / TDP': 'Bỏ thôn / TDP' }
const capBang = computed(() => capXaChung(xaHien.value.map(x => x.cap_xa)))

// bảng dùng chung (13/11/2026): STT, sắp xếp, tìm, phân trang; bấm vào dòng = Sửa
const COT = computed<Cot<DongBang>[]>(() => [
  { khoa: 'xa', nhan: 'Xã / phường' },
  { khoa: 'ten', nhan: chuThon(capBang.value) },
  { khoa: 'to', nhan: 'Tờ bản đồ', giaTri: d => chuoiDayTo(d.to_ban_do), lop: 'whitespace-normal' },
  { khoa: 'thon_cu', nhan: 'Thôn cũ gộp vào', giaTri: d => chuoiThonCu(d.thon_cu), lop: 'whitespace-normal' },
  { khoa: 'ten_cu', nhan: 'Tên cũ trong địa chỉ', giaTri: d => d.ten_cu.join(', '), lop: 'whitespace-normal' },
  { khoa: 'so_ho_so', nhan: 'Hồ sơ', so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])
const dangLam = (d: DongBang) => d.dia_ban === nc.value?.dia_ban && d.ten === nc.value?.tdp

async function ghi(diaBan: string, bang: XaThon['dong']) {
  const r = await qt.put<{ thon: string[] }>('/thon', thanGui(bang, diaBan))
  await apNguCanh(false)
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
      const r = await qt.post<Kiem>('/thon/kiem', thanGui(apForm(dsForm.value, form), form.dia_ban))
      if (so === lan) kq.value = r
    } catch (e) {
      if (so === lan) kq.value = { ...KIEM_TRONG, loi: [e instanceof LoiApi ? e.loi : 'Không kiểm được bảng.'] }
    } finally {
      if (so === lan) dangKiem.value = false
    }
  }, 250)
}, { deep: true })
const luaChon = computed(() => luaChonTo(xaForm.value?.to_chon ?? [], dsForm.value, f.value?.to_ban_do))
function themTenCu(s: string) {
  const t = s.trim()
  if (f.value && t && !f.value.ten_cu.includes(t)) f.value.ten_cu = [...f.value.ten_cu, t]
}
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
  thongBao(`Đã lưu ${form.ten.trim()}${x ? ` — ${tenXaThon(x)}` : ''} có ${so} ${chuThonNho(x?.cap_xa)}.`, 'success')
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
    canhBaoBo.value = (await qt.post<Kiem>('/thon/kiem', thanGui(con, d.dia_ban))).canh_bao
  } catch { /* không kiểm được: vẫn cho bỏ, máy chủ kiểm lại lúc ghi */ }
}
const bo = useHanhDong(async () => {
  const d = canBo.value
  if (!d) return
  await ghi(d.dia_ban, (xaCua(d.dia_ban)?.dong ?? []).filter(x => x.ten !== d.ten))
  canBo.value = null
  const t = nhoCua(d.dia_ban)
  thongBao(`Đã bỏ ${d.ten} khỏi danh sách ${t} của ${d.xa}; hồ sơ của ${t} vẫn giữ.`, 'success', 8)
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <!-- không có câu giải thích đầu mục (13/11/2026, người dùng chọn đoạn "Mỗi thôn là một đơn vị OCR…" rồi gõ "bỏ") -->
    <div class="flex flex-wrap items-center justify-end gap-3">
      <USelect v-model="loc" :items="lcLoc" size="sm" class="w-56" aria-label="Lọc theo xã / phường" />
      <UButton :label="`Thêm ${nhoCua(xaMacDinh)}`" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="!daNap || !lcXa.length"
               @click="moHop(xaMacDinh, -1)" />
    </div>
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <UAlert v-for="x in xaHien.filter(x => x.loi)" :key="x.ma" color="error" variant="subtle" :description="`${tenXaThon(x)}: ${x.loi}`" />
    <BangDuLieu v-if="daNap && dsXaThon.length" :cot="COT" :dong="dong" :khoa-dong="d => `${d.dia_ban}|${d.ten}`" :nhan-dong="d => d.ten"
                :lop-dong="d => (dangLam(d) ? 'gtdd-qt-dang-lam' : '')" @bam="d => { moHop(d.dia_ban, d.vi_tri) }">
      <template #o-xa="{ dong }">
        <span class="whitespace-nowrap">{{ dong.xa }}</span>
      </template>
      <template #o-ten="{ dong }">
        <span class="font-medium whitespace-nowrap">{{ dong.ten }}</span>
        <UBadge v-if="dangLam(dong)" label="Đang làm" color="neutral" variant="subtle" size="sm" class="ml-2" />
      </template>
      <template #o-to="{ dong }">
        <template v-if="dong.to_ban_do.length">
          <span class="tabular-nums">{{ chuoiDayTo(dong.to_ban_do) }}</span>
          <span class="ml-2 text-xs whitespace-nowrap text-[var(--gtdd-chu-phu)]">{{ dong.to_ban_do.length }} tờ</span>
        </template>
        <span v-else class="text-[var(--gtdd-chu-phu)]">Chưa gán tờ</span>
      </template>
      <template #o-thon_cu="{ dong }"><span class="text-[var(--gtdd-chu-phu)]">{{ chuoiThonCu(dong.thon_cu) }}</span></template>
      <template #o-ten_cu="{ dong }"><span class="text-[var(--gtdd-chu-phu)]">{{ dong.ten_cu.join(', ') }}</span></template>
      <template #o-so_ho_so="{ dong }">{{ dong.so_ho_so || '' }}</template>
      <template #o-thao_tac="{ dong }">
        <div class="flex justify-end gap-1 whitespace-nowrap">
          <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs"
                   :aria-label="`Sửa ${dong.ten} — ${dong.xa}`" @click="moHop(dong.dia_ban, dong.vi_tri)" />
          <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs"
                   :aria-label="`Bỏ ${dong.ten} — ${dong.xa}`" @click="hoiBo(dong)" />
        </div>
      </template>
      <template #trong>
        <UEmpty :icon="bieuTuong('holiday_village')" :title="`Chưa có ${chuThonNho(capBang)} nào`"
                :description="`Bấm Thêm ${nhoCua(xaMacDinh)} để khai ${nhoCua(xaMacDinh)} đầu tiên.`" variant="naked" size="sm" />
      </template>
    </BangDuLieu>
    <UEmpty v-else-if="daNap" :icon="bieuTuong('holiday_village')" title="Chưa có xã / phường nào"
            description="Thêm xã / phường ở mục Xã / phường trước." variant="naked" />
    <template v-for="x in xaHien" :key="x.ma">
      <div v-if="x.goi_y.length" class="flex flex-wrap items-center gap-1">
        <span class="mr-1 text-xs font-medium text-[var(--gtdd-chu-phu)]" :title="`${chuThon(x.cap_xa)} đã có hồ sơ nhưng chưa có trong danh sách`">
          Gợi ý {{ tenXaThon(x) }}:</span>
        <UButton v-for="t in x.goi_y" :key="t" :label="t" :icon="bieuTuong('add')" size="xs" color="neutral" variant="outline"
                 @click="moHop(x.ma, -1, t)" />
      </div>
      <p v-for="g in x.ghi_chu" :key="g" class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanXa(x) }}{{ g }}</p>
    </template>

    <UModal v-model:open="mo" :title="f && f.vi_tri >= 0 ? `Sửa ${dsForm[f.vi_tri]?.ten ?? ''}` : `Thêm ${nhoCua(f?.dia_ban)}`" :ui="{ content: 'max-w-xl' }">
      <template #body>
        <div v-if="f" class="flex flex-col gap-3">
          <UFormField v-if="f.vi_tri < 0" label="Xã / phường">
            <USelect v-model="f.dia_ban" :items="lcXa" placeholder="Chọn xã / phường" class="w-full" />
          </UFormField>
          <p v-else-if="xaForm" class="text-sm text-[var(--gtdd-chu-phu)]">{{ tenXaThon(xaForm) }} ({{ xaForm.ten_tinh }})</p>
          <UFormField :label="`Tên ${nhoCua(f.dia_ban)}`"
                      :help="f.vi_tri >= 0 ? 'Đổi tên không chuyển hồ sơ đã có của tên cũ.' : ''">
            <UInput v-model="f.ten" class="w-full" />
          </UFormField>
          <UFormField label="Tờ bản đồ" :help="`Tờ chưa có thì gõ số rồi Enter (dãy ghi 234-236). Đang chọn ${f.to_ban_do.length} tờ.`">
            <UInputMenu v-model="f.to_ban_do" :items="luaChon" multiple create-item class="w-full" @create="themTo" />
          </UFormField>
          <UFormField label="Thôn cũ gộp vào" help="Sau dấu hai chấm là tờ theo số của xã cũ; các thôn cách nhau dấu chấm phẩy.">
            <UTextarea v-model="f.thon_cu" :rows="2" autoresize placeholder="Triệu: 26-27, 34; Bưởi: 17" class="w-full" />
          </UFormField>
          <UFormField label="Tên cũ trong địa chỉ"
                      :help="`Địa chỉ ghi tên cũ này thì đổi sang ${nhoCua(f.dia_ban)} này. Gõ tên rồi Enter.`">
            <UInputMenu v-model="f.ten_cu" :items="f.ten_cu" multiple create-item class="w-full" aria-label="Tên cũ trong địa chỉ" @create="themTenCu" />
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
          <UButton :label="NUT_LUU[nhoCua(f?.dia_ban)]" color="primary" class="flex-1 justify-center"
                   :disabled="dangKiem || !!kq.loi.length || !f?.ten.trim() || !f?.dia_ban"
                   :loading="luu.dang.value" @click="luu.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="f = null" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moBo" :title="NUT_BO[nhoCua(canBo?.dia_ban)]" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div v-if="canBo" class="flex flex-col gap-3 text-sm">
          <p>Bỏ <strong>{{ canBo.ten }}</strong> khỏi danh sách {{ nhoCua(canBo.dia_ban) }} của {{ canBo.xa }}? Tờ bản đồ và thôn cũ đã khai của
            {{ nhoCua(canBo.dia_ban) }} bị bỏ theo.</p>
          <UAlert v-for="c in canhBaoBo" :key="c" color="warning" variant="subtle">
            <template #description><MarkdownNhe :cau="c" /></template>
          </UAlert>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton :label="NUT_BO[nhoCua(canBo?.dia_ban)]" color="primary" class="flex-1 justify-center" :loading="bo.dang.value" @click="bo.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="canBo = null" />
        </div>
      </template>
    </UModal>
  </div>
</template>
