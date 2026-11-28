<script setup lang="ts">
// Tab Quy đổi tờ của trang Quản trị địa bàn (12/11/2026 — trước đó bảng nằm cứng trong scripts/config.py QUY_DOI_TO, thêm địa bàn phải
// sửa code): bảng đổi số tờ ghi trên GCN sang tờ bản đồ địa chính hiện hành (cột V của báo cáo; cũng dùng cho trang Bản đồ, Tiến độ, Nhập
// đơn). Ba kiểu: chưa có bảng (V để trống) · một bảng chung cho cả địa bàn (các khoảng tờ từ–đến cộng thêm) · theo xã cũ (mỗi xã cũ một
// khoảng + tờ đã đánh lại số thửa; thôn → xã cũ mặc định khi địa chỉ trên GCN không ghi xã cũ). Lưu (PUT /quy-doi-to) ghi dia_ban.json;
// "Bỏ khai báo trong file" về bảng có sẵn trong chương trình (nếu có). Logic đổi form ↔ bảng ở cau-hinh.ts; máy chủ kiểm lại (422 kèm câu
// nêu dòng). 13/11/2026, người dùng: bỏ ba câu giải thích (đầu tab kèm "Đang dùng bảng …", dưới ô Tên xã mới, dưới Xã cũ mặc định của
// từng thôn); khung thử "đưa sang phần tổng quan" → ThuQuyDoiTo.vue ở mục Tổng quan, tính theo bảng đã lưu.
import { computed, onMounted, ref } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capXaDangChon } from '../../api/web'
import { chuThonNho } from '../chung/cap-don-vi'
import { qt } from './nguon'
import { bieuTuong } from '../../bieu-tuong'
import { bangQuyDoi, formQuyDoi, khoangMoi, xaCuMoi, type BangQuyDoi, type FormQuyDoi, type KhoangTo, type KieuQuyDoi, type MucXaCu } from './cau-hinh'

interface PhanHoi { bang: BangQuyDoi; nguon: 'file' | 'code' | ''; thon: string[] }

const KIEU: { label: string; value: KieuQuyDoi }[] = [
  { label: 'Chưa có bảng', value: 'khong' },
  { label: 'Một bảng chung', value: 'chung' },
  { label: 'Theo xã cũ', value: 'xa_cu' },
]
const KHONG_CHON = '__khong__'

const emit = defineEmits<{ doi: [] }>()
const f = ref<FormQuyDoi | null>(null)
const nguon = ref<PhanHoi['nguon']>('')
const thon = ref<string[]>([])
const goc = ref('')
const loiNap = ref('')
const loiLuu = ref('')

function dat(p: PhanHoi) {
  nguon.value = p.nguon
  thon.value = p.thon
  f.value = formQuyDoi(p.bang, p.thon)
  goc.value = JSON.stringify(bangQuyDoi(f.value))
  loiLuu.value = ''
}
async function nap() {
  loiNap.value = ''
  try {
    dat(await qt.get<PhanHoi>('/quy-doi-to'))
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được bảng quy đổi tờ.'
  }
}
onMounted(nap)

const daDoi = computed(() => !!f.value && JSON.stringify(bangQuyDoi(f.value)) !== goc.value)
const tenXaCu = computed(() => (f.value?.xaCu ?? []).map(m => m.ten.trim()).filter(Boolean))
const luaChonXaCu = computed(() => [{ label: '— theo địa chỉ trên GCN —', value: KHONG_CHON }, ...tenXaCu.value.map(t => ({ label: t, value: t }))])

async function gui(bang: BangQuyDoi | null) {
  loiLuu.value = ''
  try {
    dat(await qt.put<PhanHoi>('/quy-doi-to', { bang }))
    thongBao(bang === null ? 'Đã bỏ khai báo bảng quy đổi tờ.' : 'Đã lưu bảng quy đổi tờ.', 'success')
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) loiLuu.value = e.loi
    else throw e
  }
}
const luu = useHanhDong(() => gui(bangQuyDoi(f.value!)))
const boFile = useHanhDong(() => gui(null))

// ---- bảng khoảng tờ: bảng dùng chung (BangDuLieu) chỉ đọc, kéo thả đổi thứ tự, cột thao tác Sửa / Bỏ; Thêm và Sửa mở cùng một hộp (13/11/2026 — không gõ thẳng trong bảng).
// Hộp chỉ đổi form trên trang; ghi vào file là nút Lưu bảng quy đổi tờ.
// bảng dùng chung (13/11/2026): STT + kéo thả đổi thứ tự dòng (thứ tự lưu cùng form)
const COT_CHUNG: Cot<KhoangTo>[] = [
  { khoa: 'to_tu', nhan: 'Tờ từ', so: true }, { khoa: 'to_den', nhan: 'Tờ đến', so: true }, { khoa: 'cong', nhan: 'Cộng', so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true }]
const COT_XA_CU: Cot<MucXaCu>[] = [
  { khoa: 'ten', nhan: 'Xã cũ' }, { khoa: 'to_tu', nhan: 'Tờ từ', so: true }, { khoa: 'to_den', nhan: 'Tờ đến', so: true },
  { khoa: 'cong', nhan: 'Cộng', so: true }, { khoa: 'to_doi_thua', nhan: 'Tờ đã đổi số thửa', lop: 'whitespace-normal' }, { khoa: 'thao_tac', nhan: '', thaoTac: true }]
const hop = ref<{ vi_tri: number; ten: string; to_tu: string; to_den: string; cong: string; to_doi_thua: string } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: m => { if (!m) hop.value = null } })
const laXaCu = computed(() => f.value?.kieu === 'xa_cu')
function suaKhoang(viTri: number) {
  const k = (laXaCu.value ? f.value?.xaCu[viTri] : f.value?.chung[viTri]) as Partial<MucXaCu> | undefined
  hop.value = { vi_tri: k ? viTri : -1, ten: k?.ten ?? '', to_tu: k?.to_tu ?? '', to_den: k?.to_den ?? '', cong: k?.cong ?? '', to_doi_thua: k?.to_doi_thua ?? '' }
}
const thieuHop = computed(() => !hop.value || !hop.value.to_tu.trim() || !hop.value.to_den.trim() || (laXaCu.value && !hop.value.ten.trim()))
function luuKhoang() {
  const h = hop.value
  if (!h || !f.value) return
  const { vi_tri: viTri, ...giaTri } = h
  if (laXaCu.value) {
    if (viTri >= 0) Object.assign(f.value.xaCu[viTri]!, giaTri)
    else f.value.xaCu.push({ ...xaCuMoi(), ...giaTri })
  } else {
    const khoang = { to_tu: giaTri.to_tu, to_den: giaTri.to_den, cong: giaTri.cong }
    if (viTri >= 0) Object.assign(f.value.chung[viTri]!, khoang)
    else f.value.chung.push({ ...khoangMoi(), ...khoang })
  }
  hop.value = null
}
</script>

<template>
  <div class="flex flex-col gap-3 pt-3">
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <template v-if="f">
      <UFormField label="Kiểu bảng" class="max-w-md">
        <USelect v-model="f.kieu" :items="KIEU" class="w-full" aria-label="Kiểu bảng" />
      </UFormField>

      <template v-if="f.kieu === 'chung'">
        <BangDuLieu :cot="COT_CHUNG" :dong="f.chung" :khoa-dong="k => String(k.khoa)" :nhan-dong="k => `khoảng tờ ${k.to_tu}–${k.to_den}`" keo-tha class="max-w-2xl"
                    @sap-lai="a => { if (f) f.chung = a }">
          <template #o-cong="{ dong }">{{ dong.cong || 0 }}</template>
          <template #o-thao_tac="{ viTri }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :aria-label="`Sửa khoảng tờ dòng ${viTri + 1}`"
                       @click="suaKhoang(viTri)" />
              <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ dòng ${viTri + 1}`"
                       @click="f.chung.splice(viTri, 1)" />
            </div>
          </template>
          <template #trong><UEmpty :icon="bieuTuong('inbox')" title="Chưa có khoảng tờ nào" variant="naked" size="sm" /></template>
          <template #cong-cu>
            <UTooltip text="Thêm khoảng tờ">
              <UButton :icon="bieuTuong('add')" color="primary" size="sm" aria-label="Thêm khoảng tờ" @click="suaKhoang(-1)" />
            </UTooltip>
          </template>
        </BangDuLieu>
      </template>

      <template v-if="f.kieu === 'xa_cu'">
        <UFormField label="Tên xã mới (khi trùng tên một xã cũ)" class="max-w-md">
          <UInput v-model="f.xaMoi" class="w-full" />
        </UFormField>
        <BangDuLieu :cot="COT_XA_CU" :dong="f.xaCu" :khoa-dong="m => String(m.khoa)" :nhan-dong="m => m.ten" keo-tha @sap-lai="a => { if (f) f.xaCu = a }">
          <template #o-ten="{ dong }"><span class="font-medium">{{ dong.ten }}</span></template>
          <template #o-cong="{ dong }">{{ dong.cong || 0 }}</template>
          <template #o-thao_tac="{ dong, viTri }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :aria-label="`Sửa xã cũ ${dong.ten}`"
                       @click="suaKhoang(viTri)" />
              <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ xã cũ ${dong.ten}`"
                       @click="f.xaCu.splice(viTri, 1)" />
            </div>
          </template>
          <template #trong><UEmpty :icon="bieuTuong('inbox')" title="Chưa có xã cũ nào" variant="naked" size="sm" /></template>
          <template #cong-cu>
            <UTooltip text="Thêm xã cũ">
              <UButton :icon="bieuTuong('add')" color="primary" size="sm" aria-label="Thêm xã cũ" @click="suaKhoang(-1)" />
            </UTooltip>
          </template>
        </BangDuLieu>
        <div v-if="thon.length && tenXaCu.length" class="flex flex-col gap-2">
          <h4 class="text-sm font-semibold">Xã cũ mặc định của từng {{ chuThonNho(capXaDangChon()) }}</h4>
          <div class="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2 xl:grid-cols-3">
            <UFormField v-for="t in thon" :key="t" orientation="horizontal"
                        :ui="{ root: 'items-center justify-start', wrapper: 'w-32 shrink-0 min-w-0', label: 'truncate font-normal', container: 'min-w-0 flex-1' }">
              <template #label><UTooltip :text="t"><span>{{ t }}</span></UTooltip></template>
              <USelect :model-value="f.thonXaCu[t] || KHONG_CHON" :items="luaChonXaCu" size="sm" class="w-full" :aria-label="`Xã cũ mặc định của ${t}`"
                       @update:model-value="f.thonXaCu[t] = $event === KHONG_CHON ? '' : String($event)" />
            </UFormField>
          </div>
        </div>
      </template>

      <UAlert v-if="loiLuu" color="error" variant="subtle" :description="loiLuu" />
      <div class="flex flex-wrap items-center gap-2">
        <UButton label="Lưu bảng quy đổi tờ" color="primary" size="sm" :disabled="(!daDoi && nguon !== 'code')"
                 :loading="luu.dang.value" @click="luu.chay()" />
        <UButton v-if="daDoi" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="nap" />
        <UButton v-if="nguon === 'file'" label="Bỏ khai báo trong file" color="neutral" variant="ghost" size="sm"
                 :loading="boFile.dang.value" @click="boFile.chay()" />
        <span v-if="daDoi" class="text-sm text-[var(--gtdd-chu-phu)]">Bảng đã sửa, chưa lưu.</span>
      </div>

      <UModal v-model:open="moHop" :title="laXaCu ? (hop && hop.vi_tri >= 0 ? 'Sửa xã cũ' : 'Thêm xã cũ') : (hop && hop.vi_tri >= 0 ? 'Sửa khoảng tờ' : 'Thêm khoảng tờ')"
              :ui="{ content: 'max-w-md' }">
        <template #body>
          <div v-if="hop" class="flex flex-col gap-3">
            <UFormField v-if="laXaCu" label="Tên xã cũ"><UInput v-model="hop.ten" class="w-full" /></UFormField>
            <div class="grid grid-cols-3 gap-3">
              <UFormField label="Tờ từ"><UInput v-model="hop.to_tu" class="w-full" /></UFormField>
              <UFormField label="Tờ đến"><UInput v-model="hop.to_den" class="w-full" /></UFormField>
              <UFormField label="Cộng"><UInput v-model="hop.cong" placeholder="0" class="w-full" /></UFormField>
            </div>
            <p class="text-xs text-[var(--gtdd-chu-phu)]">Cộng: số cộng vào tờ trên GCN để ra tờ bản đồ địa chính; 0 = giữ nguyên.</p>
            <UFormField v-if="laXaCu" label="Tờ đã đổi số thửa">
              <UInput v-model="hop.to_doi_thua" placeholder="226-228, 230" class="w-full" />
            </UFormField>
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton label="Xong" color="primary" class="flex-1 justify-center" :disabled="thieuHop" @click="luuKhoang" />
            <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="hop = null" />
          </div>
        </template>
      </UModal>
    </template>
  </div>
</template>
