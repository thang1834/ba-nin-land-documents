<script setup lang="ts">
// Hộp "Danh sách thôn / TDP" (01 mục 4.2, D.12–D.16, D.72–D.73, D.110–D.112): bảng ba cột (Thôn / TDP bắt buộc; Tờ bản đồ chọn
// nhiều + gõ số mới, "234-236" là dãy; Hồ sơ chỉ đọc), dòng trống cuối để thêm, tích ô đầu dòng + thùng rác để bỏ; gợi ý — bấm để
// thêm. Mỗi lần bảng đổi máy chủ kiểm (POST /api/quan-tri-dia-ban/thon/kiem): lỗi đỏ từng dòng → Lưu khóa; trùng tên, bỏ / đổi tên thôn đã có hồ sơ →
// cảnh báo vàng, Lưu không khóa. Lưu (PUT /api/quan-tri-dia-ban/thon) qua cổng ngữ cảnh — tab khác đổi địa bàn → 409, không ghi. Bảng đã khác
// lúc mở thì Esc / bấm ra nền mờ không đóng hộp (mở lại là nạp lại từ máy chủ — mất bảng đang sửa); Hủy và ✕ vẫn đóng ngay (12/11/2026).
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { banChup, boDongDaChon, dongMoi, giuDongTrongCuoi, luaChonTo, thanGui, type DongThon } from './bang-thon'
import MarkdownNhe from '../chung/MarkdownNhe.vue'

const CHU_THICH = 'Mỗi thôn là một đơn vị OCR: hồ sơ quét để ở `dau_vao/ho_so_quet/<thôn>/`, mỗi thôn một phiên OCR. Thêm ở dòng cuối '
  + 'bảng, bấm đúp để đổi tên, tích ô đầu dòng rồi bấm thùng rác để bỏ. Cột Tờ bản đồ: bấm ô rồi chọn các tờ BĐĐC của thôn trong danh '
  + 'sách tờ đã đọc ở trang Bản đồ (tờ chưa có: gõ số rồi Enter, dãy ghi `234-236`) — trang Tiến độ thống kê còn quy chủ / thu hồ sơ '
  + 'theo thôn và tờ.'

interface Bang { dong: { ten: string; to_ban_do: string[]; so_ho_so: number }[]; to_chon: string[]; goi_y: string[] }
interface Kiem { loi: string[]; trung: string[]; canh_bao: string[] }

const mo = defineModel<boolean>('open', { default: false })
const emit = defineEmits<{ luu: [] }>()
const v = useViec()
const dong = ref<DongThon[]>([])
const toChon = ref<string[]>([])
const goiY = ref<string[]>([])
const them = ref<string[]>([])
const kq = ref<Kiem>({ loi: [], trung: [], canh_bao: [] })
const loiNap = ref('')
const daNap = ref(false)
// 12/11/2026: bản chụp bảng lúc nạp — bảng khác bản chụp là đang có thay đổi chưa lưu, đóng nhầm (Esc, bấm ra ngoài) bị chặn
const chup = ref('')
const daDoi = computed(() => daNap.value && banChup(dong.value, them.value) !== chup.value)
const nhacDong = ref(false)

watch(mo, async m => {
  if (!m) return
  daNap.value = false
  nhacDong.value = false
  loiNap.value = ''
  them.value = []
  kq.value = { loi: [], trung: [], canh_bao: [] }
  try {
    const b = await api.get<Bang>('/api/quan-tri-dia-ban/thon')
    dong.value = giuDongTrongCuoi(b.dong.map(d => dongMoi(d.ten, d.to_ban_do, d.so_ho_so)))
    toChon.value = b.to_chon
    goiY.value = b.goi_y
    chup.value = banChup(dong.value, them.value)
    daNap.value = true
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách thôn.'
  }
})
watch(() => trangThai.lanDoiNguCanh, () => { mo.value = false })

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
      if (so === lan) kq.value = { loi: [e instanceof LoiApi ? e.loi : 'Không kiểm được bảng.'], trung: [], canh_bao: [] }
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
  emit('luu')
  mo.value = false
})
</script>

<template>
  <UModal v-model:open="mo" title="Danh sách thôn / TDP" :ui="{ content: 'max-w-2xl' }" :dismissible="!daDoi" @close:prevent="nhacDong = true">
    <template #body>
      <div class="flex flex-col gap-3">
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
                <th>Thôn / TDP</th>
                <th>Tờ bản đồ</th>
                <th class="so">Hồ sơ</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="d in dong" :key="d.khoa">
                <td><UCheckbox v-model="d.chon" :disabled="!d.ten.trim() && !d.to_ban_do.length" :aria-label="`Chọn dòng ${d.ten}`" /></td>
                <td class="w-[180px]"><UInput v-model="d.ten" size="sm" class="w-full" /></td>
                <td class="w-[220px]">
                  <UInputMenu v-model="d.to_ban_do" :items="luaChon" multiple create-item size="sm" class="w-full"
                              title="Các tờ bản đồ của thôn — chọn trong danh sách tờ đã đọc; tờ chưa có thì gõ số rồi Enter (dãy liền ghi 234-236)."
                              @create="(s: string) => themTo(d, s)" />
                </td>
                <td class="so w-[70px]" title="Số hồ sơ đã có trong thư mục của thôn">{{ d.so_ho_so }}</td>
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
      </div>
    </template>
    <template #footer>
      <div class="flex w-full flex-col gap-2">
        <!-- vừa bấm Esc / ra nền mờ lúc bảng đã đổi: nói vì sao hộp không đóng -->
        <p v-if="nhacDong && daDoi" class="text-sm text-[var(--gtdd-chu-phu)]">Bảng có thay đổi chưa lưu — bấm Lưu để ghi, hoặc Hủy để bỏ thay đổi và đóng.</p>
        <div class="flex w-full gap-2">
          <UButton label="Lưu" color="primary" class="flex-1 justify-center" :disabled="!daNap || !!kq.loi.length || !!v.tt?.dang_chay"
                   :loading="luu.dang.value" @click="luu.chay()" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="mo = false" />
        </div>
      </div>
    </template>
  </UModal>
</template>

<style scoped>
.gtdd-bang-thon { border: 1px solid var(--gtdd-vien); border-radius: 12px; overflow: auto; max-height: 50vh; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th { position: sticky; top: 0; z-index: 1; background: var(--gtdd-nen-phu); text-align: left; font-weight: 500; padding: 4px 8px; }
td { padding: 3px 8px; border-top: 1px solid #f0f0f0; vertical-align: middle; }
.so { text-align: right; font-variant-numeric: tabular-nums; }
</style>
