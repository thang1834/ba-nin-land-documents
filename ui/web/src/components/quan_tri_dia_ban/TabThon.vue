<script setup lang="ts">
// Bảng thôn — mục Thôn / TDP của giao diện quản trị địa bàn (13/11/2026; 12/11/2026 là tab Thôn của trang —nội dung hộp Danh sách thôn / TDP cũ đưa ra mặt trang; 01 mục 4.2, D.12–D.16,
// D.72–D.73, D.110–D.112): bảng sửa tại chỗ — Thôn / TDP (bắt buộc), Tờ bản đồ (chọn nhiều + gõ số mới, "234-236" là dãy), Thôn cũ gộp
// vào (một ô chữ "Triệu: 26, 27; Bưởi: 17" — tên thôn cũ và tờ theo số của xã cũ; bang-thon.ts), Hồ sơ (chỉ đọc), cột Chọn để làm theo
// thôn đó. Dòng trống cuối để thêm, tích ô đầu dòng + thùng rác để bỏ; gợi ý — bấm để thêm. Mỗi lần bảng đổi máy chủ kiểm (POST
// /thon/kiem): lỗi đỏ → Lưu khóa; trùng tên, bỏ / đổi tên thôn đã có hồ sơ → cảnh báo vàng; ghi chú xám về tờ gán cho nhiều thôn và tờ
// đã đọc chưa gán thôn nào — đều không khóa Lưu. Lưu (PUT /thon) qua cổng ngữ cảnh — tab khác đổi địa bàn → 409, không ghi.
import { computed, onMounted, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { chuThon } from '../chung/cap-don-vi'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { boDongDaChon, chuoiThonCu, dongMoi, giuDongTrongCuoi, luaChonTo, thanGui, type DongThon, type ThonCu } from './bang-thon'

const CHU_THICH = 'Mỗi thôn là một đơn vị OCR: hồ sơ quét để ở `dau_vao/ho_so_quet/<thôn>/`, mỗi thôn một phiên OCR. Thêm ở dòng cuối '
  + 'bảng, sửa thẳng trong ô để đổi tên, tích ô đầu dòng rồi bấm thùng rác để bỏ. Cột *Tờ bản đồ*: chọn các tờ BĐĐC của thôn trong danh '
  + 'sách tờ đã đọc ở trang Bản đồ (tờ chưa có: gõ số rồi Enter, dãy ghi `234-236`) — trang Tiến độ, Báo cáo ngày, Bước 1 tách theo thôn '
  + 'dùng bảng tờ này. Cột *Thôn cũ gộp vào*: gõ `Triệu: 26, 27; Bưởi: 17` — tên thôn cũ, sau dấu hai chấm là tờ theo số của xã cũ.'
const CA_XA = '(cả xã)'

interface Bang { dong: { ten: string; to_ban_do: string[]; so_ho_so: number; thon_cu: ThonCu[] }[]; to_chon: string[]; goi_y: string[]; ghi_chu: string[] }
interface Kiem { loi: string[]; trung: string[]; canh_bao: string[]; ghi_chu: string[] }

const props = defineProps<{ capXa?: string }>()
const emit = defineEmits<{ doi: [] }>()
const v = useViec()
const nc = computed(() => trangThai.nguCanh)
const dangChay = computed(() => !!(v.tt?.dang_chay ?? nc.value?.dang_chay))
const dong = ref<DongThon[]>([])
const toChon = ref<string[]>([])
const goiY = ref<string[]>([])
const them = ref<string[]>([])
const kq = ref<Kiem>({ loi: [], trung: [], canh_bao: [], ghi_chu: [] })
const loiNap = ref('')
const daNap = ref(false)
const goc = ref('')                       // thân gửi của bảng lúc vừa đọc — so để biết bảng đã đổi chưa
const tenDaLuu = ref<string[]>([])

async function nap() {
  daNap.value = false
  loiNap.value = ''
  them.value = []
  try {
    const b = await api.get<Bang>('/api/quan-tri-dia-ban/thon')
    dong.value = giuDongTrongCuoi(b.dong.map(d => dongMoi(d.ten, d.to_ban_do, d.so_ho_so, chuoiThonCu(d.thon_cu))))
    toChon.value = b.to_chon
    goiY.value = b.goi_y
    tenDaLuu.value = b.dong.map(d => d.ten)
    kq.value = { loi: [], trung: [], canh_bao: [], ghi_chu: b.ghi_chu }
    goc.value = JSON.stringify(thanGui(dong.value, []))
    daNap.value = true
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách thôn.'
  }
}
onMounted(nap)

const daDoi = computed(() => daNap.value && JSON.stringify(thanGui(dong.value, them.value)) !== goc.value)
let hen: ReturnType<typeof setTimeout> | null = null
let lan = 0
watch([dong, them], () => {
  if (!daNap.value) return
  const moi = giuDongTrongCuoi(dong.value)
  if (moi.length !== dong.value.length) {
    dong.value = moi
    return
  }
  if (hen) clearTimeout(hen)
  hen = setTimeout(async () => {
    const so = ++lan
    try {
      const r = await api.post<Kiem>('/api/quan-tri-dia-ban/thon/kiem', thanGui(dong.value, them.value))
      if (so === lan) kq.value = r
    } catch (e) {
      if (so === lan) kq.value = { loi: [e instanceof LoiApi ? e.loi : 'Không kiểm được bảng.'], trung: [], canh_bao: [], ghi_chu: [] }
    }
  }, 250)
}, { deep: true })

const luaChon = computed(() => luaChonTo(toChon.value, dong.value))
const coChon = computed(() => dong.value.some(d => d.chon))

function themTo(d: DongThon, s: string) {
  const t = s.trim()
  if (t && !d.to_ban_do.includes(t)) d.to_ban_do = [...d.to_ban_do, t]
}
function batGoiY(t: string) {
  them.value = them.value.includes(t) ? them.value.filter(x => x !== t) : [...them.value, t]
}

const luu = useHanhDong(async () => {
  const r = await api.put<{ thon: string[]; ngu_canh: NguCanh }>('/api/quan-tri-dia-ban/thon', thanGui(dong.value, them.value))
  datNguCanh(r.ngu_canh, false)
  thongBao(`Đã lưu danh sách thôn (${r.thon.length} thôn).`, 'success')
  await nap()
  emit('doi')
})
const chonThon = useHanhDong(async (tdp: string) => {
  datNguCanh(await api.put<NguCanh>('/api/thon/dang-chon', { tdp }))
  trangThai.canhBaoDoi = ''
})
</script>

<template>
  <div class="flex flex-col gap-3 pt-3">
    <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH" /></p>
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <div v-if="daNap" class="gtdd-bang-thon">
      <table>
        <thead>
          <tr>
            <th class="w-8">
              <UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" aria-label="Bỏ các dòng đã tích"
                       title="Bỏ các dòng đã tích" :disabled="!coChon" @click="dong = boDongDaChon(dong)" />
            </th>
            <th class="w-[200px]">{{ chuThon(props.capXa) }}</th>
            <th>Tờ bản đồ</th>
            <th class="w-[28%]" title="Thôn cũ gộp vào thôn và tờ theo số của xã cũ — gõ: Triệu: 26, 27; Bưởi: 17">Thôn cũ gộp vào</th>
            <th class="so w-[70px]">Hồ sơ</th>
            <th class="w-[96px]" />
          </tr>
        </thead>
        <tbody>
          <tr :class="{ 'dang-lam': !nc?.tdp }">
            <td /><td class="text-[var(--gtdd-chu-phu)]">{{ CA_XA }}</td><td /><td /><td />
            <td class="text-right">
              <UBadge v-if="!nc?.tdp" label="Đang làm" color="neutral" variant="subtle" />
              <UButton v-else label="Chọn" color="neutral" variant="outline" size="xs" :disabled="dangChay" :loading="chonThon.dang.value"
                       aria-label="Chọn cả xã" @click="chonThon.chay('')" />
            </td>
          </tr>
          <tr v-for="d in dong" :key="d.khoa" :class="{ 'dang-lam': !!d.ten && d.ten === nc?.tdp }">
            <td><UCheckbox v-model="d.chon" :disabled="!d.ten.trim() && !d.to_ban_do.length" :aria-label="`Chọn dòng ${d.ten}`" /></td>
            <td><UInput v-model="d.ten" size="sm" class="w-full" :aria-label="`Tên thôn ${d.ten}`" /></td>
            <td>
              <UInputMenu v-model="d.to_ban_do" :items="luaChon" multiple create-item size="sm" class="w-full"
                          title="Các tờ bản đồ của thôn — chọn trong danh sách tờ đã đọc; tờ chưa có thì gõ số rồi Enter (dãy liền ghi 234-236)."
                          @create="(s: string) => themTo(d, s)" />
            </td>
            <td><UInput v-model="d.thon_cu" size="sm" class="w-full" placeholder="Triệu: 26, 27; Bưởi: 17" :aria-label="`Thôn cũ gộp vào ${d.ten}`" /></td>
            <td class="so" title="Số hồ sơ đã có trong thư mục của thôn">{{ d.so_ho_so || '' }}</td>
            <td class="text-right">
              <template v-if="tenDaLuu.includes(d.ten)">
                <UBadge v-if="d.ten === nc?.tdp" label="Đang làm" color="neutral" variant="subtle" />
                <UButton v-else label="Chọn" color="neutral" variant="outline" size="xs" :disabled="dangChay" :loading="chonThon.dang.value"
                         :aria-label="`Chọn thôn ${d.ten}`" @click="chonThon.chay(d.ten)" />
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="goiY.length" class="flex flex-col gap-1">
      <span class="text-xs font-medium text-[var(--gtdd-chu-phu)]">Gợi ý — bấm để thêm</span>
      <div class="flex flex-wrap gap-1">
        <UButton v-for="t in goiY" :key="t" :label="t" size="xs" :color="them.includes(t) ? 'primary' : 'neutral'"
                 :variant="them.includes(t) ? 'solid' : 'outline'" @click="batGoiY(t)" />
      </div>
    </div>
    <UAlert v-for="l in kq.loi" :key="l" color="error" variant="subtle" :description="l" />
    <UAlert v-for="c in kq.canh_bao" :key="c" color="warning" variant="subtle">
      <template #description><MarkdownNhe :cau="c" /></template>
    </UAlert>
    <p v-for="g in kq.ghi_chu" :key="g" class="text-sm text-[var(--gtdd-chu-phu)]">{{ g }}</p>
    <div v-if="daNap" class="flex items-center gap-2">
      <UButton label="Lưu danh sách thôn" color="primary" size="sm" :disabled="!daDoi || !!kq.loi.length || dangChay"
               :loading="luu.dang.value" @click="luu.chay()" />
      <UButton v-if="daDoi" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="nap" />
      <span v-if="daDoi" class="text-sm text-[var(--gtdd-chu-phu)]">Bảng đã sửa, chưa lưu.</span>
    </div>
  </div>
</template>

<style scoped>
.gtdd-bang-thon { border: 1px solid var(--gtdd-vien); border-radius: 12px; overflow: auto; max-height: 62vh; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th { position: sticky; top: 0; z-index: 1; background: var(--gtdd-nen-phu); text-align: left; font-weight: 500; padding: 4px 8px;
  font-size: 12.5px; color: var(--gtdd-chu-phu); }
td { padding: 3px 8px; border-top: 1px solid var(--gtdd-vien); vertical-align: middle; }
tr.dang-lam td { background: var(--gtdd-nen-phu); }
.so { text-align: right; font-variant-numeric: tabular-nums; }
</style>
