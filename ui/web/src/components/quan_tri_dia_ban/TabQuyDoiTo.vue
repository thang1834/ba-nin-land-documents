<script setup lang="ts">
// Tab Quy đổi tờ của trang Quản trị địa bàn (12/11/2026 — trước đó bảng nằm cứng trong scripts/config.py QUY_DOI_TO, thêm địa bàn phải
// sửa code): bảng đổi số tờ ghi trên GCN sang tờ bản đồ địa chính hiện hành (cột V của báo cáo; cũng dùng cho trang Bản đồ, Tiến độ, Nhập
// đơn). Ba kiểu: chưa có bảng (V để trống) · một bảng chung cho cả địa bàn (các khoảng tờ từ–đến cộng thêm) · theo xã cũ (mỗi xã cũ một
// khoảng + tờ đã đánh lại số thửa; thôn → xã cũ mặc định khi địa chỉ trên GCN không ghi xã cũ). Ô thử tính theo bảng ĐANG GÕ bằng đúng
// hàm của Bước 4 (POST /quy-doi-to/thu). Lưu (PUT /quy-doi-to) ghi dia_ban.json; "Bỏ khai báo trong file" về bảng có sẵn trong chương
// trình (nếu có). Logic đổi form ↔ bảng ở cau-hinh.ts; máy chủ kiểm lại (422 kèm câu nêu dòng).
import { computed, onMounted, ref } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { bangQuyDoi, formQuyDoi, khoangMoi, xaCuMoi, type BangQuyDoi, type FormQuyDoi, type KhoangTo, type KieuQuyDoi, type MucXaCu } from './cau-hinh'

interface PhanHoi { bang: BangQuyDoi; nguon: 'file' | 'code' | ''; thon: string[] }

const KIEU: { label: string; value: KieuQuyDoi }[] = [
  { label: 'Chưa có bảng', value: 'khong' },
  { label: 'Một bảng chung', value: 'chung' },
  { label: 'Theo xã cũ', value: 'xa_cu' },
]
const CAU_NGUON = {
  file: 'Đang dùng bảng khai trong dia_ban.json của địa bàn.',
  code: 'Đang dùng bảng có sẵn trong chương trình — bấm Lưu để ghi thành khai báo của địa bàn (từ đó sửa ở đây, đi kèm bản đóng gói).',
  '': 'Địa bàn chưa có bảng quy đổi tờ: cột V của báo cáo để trống cho người kiểm điền, ô tờ ở trang Nhập đơn giữ nguyên số.',
}
const KHONG_CHON = '__khong__'

const emit = defineEmits<{ doi: [] }>()
const v = useViec()
const dangChay = computed(() => !!(v.tt?.dang_chay ?? trangThai.nguCanh?.dang_chay))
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
  ketQua.value = null
}
async function nap() {
  loiNap.value = ''
  try {
    dat(await api.get<PhanHoi>('/api/quan-tri-dia-ban/quy-doi-to'))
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
    dat(await api.put<PhanHoi>('/api/quan-tri-dia-ban/quy-doi-to', { bang }))
    thongBao(bang === null ? 'Đã bỏ khai báo bảng quy đổi tờ trong file.' : 'Đã lưu bảng quy đổi tờ.', 'success')
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) loiLuu.value = e.loi
    else throw e
  }
}
const luu = useHanhDong(() => gui(bangQuyDoi(f.value!)))
const boFile = useHanhDong(() => gui(null))

// ---- bảng khoảng tờ: UTable chỉ đọc, cột thao tác Sửa / Bỏ; Thêm và Sửa mở cùng một hộp (13/11/2026 — không gõ thẳng trong bảng).
// Hộp chỉ đổi form trên trang; ghi vào file là nút Lưu bảng quy đổi tờ.
const so = { class: { th: 'text-right', td: 'text-right tabular-nums' } }
const COT_CHUNG: TableColumn<KhoangTo>[] = [
  { accessorKey: 'to_tu', header: 'Tờ từ', meta: so }, { accessorKey: 'to_den', header: 'Tờ đến', meta: so }, { id: 'cong', header: 'Cộng', meta: so },
  { id: 'thao_tac', header: '' }]
const COT_XA_CU: TableColumn<MucXaCu>[] = [
  { accessorKey: 'ten', header: 'Xã cũ' }, { accessorKey: 'to_tu', header: 'Tờ từ', meta: so }, { accessorKey: 'to_den', header: 'Tờ đến', meta: so },
  { id: 'cong', header: 'Cộng', meta: so }, { accessorKey: 'to_doi_thua', header: 'Tờ đã đổi số thửa' }, { id: 'thao_tac', header: '' }]
const UI_BANG = { th: 'py-2 px-3 text-xs font-medium whitespace-nowrap', td: 'py-1.5 px-3 text-sm align-middle' }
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

// ---- thử
const toThu = ref('')
const xaThu = ref(KHONG_CHON)
const ketQua = ref<{ to: string; ly_do: string } | null>(null)
const loiThu = ref('')
const thu = useHanhDong(async () => {
  loiThu.value = ''
  ketQua.value = null
  try {
    ketQua.value = await api.post<{ to: string; ly_do: string }>('/api/quan-tri-dia-ban/quy-doi-to/thu',
      { bang: bangQuyDoi(f.value!), to: toThu.value, xa_cu: xaThu.value === KHONG_CHON ? '' : xaThu.value })
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) loiThu.value = e.loi
    else throw e
  }
})
</script>

<template>
  <div class="flex flex-col gap-3 pt-3">
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <template v-if="f">
      <p class="text-sm text-[var(--gtdd-chu-phu)]">
        Bảng đổi số tờ ghi trên GCN sang tờ bản đồ địa chính hiện hành — Bước 4 điền cột V theo bảng này; trang Bản đồ, Tiến độ, Nhập đơn dùng
        chung. {{ CAU_NGUON[nguon] }}
      </p>
      <UFormField label="Kiểu bảng" class="max-w-md">
        <USelect v-model="f.kieu" :items="KIEU" class="w-full" aria-label="Kiểu bảng" />
      </UFormField>

      <template v-if="f.kieu === 'chung'">
        <UTable :data="f.chung" :columns="COT_CHUNG" :get-row-id="(k: KhoangTo) => String(k.khoa)" class="gtdd-qt-bang max-w-2xl" :ui="UI_BANG">
          <template #cong-cell="{ row }">{{ row.original.cong || 0 }}</template>
          <template #thao_tac-cell="{ row }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :aria-label="`Sửa khoảng tờ dòng ${row.index + 1}`"
                       @click="suaKhoang(row.index)" />
              <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ dòng ${row.index + 1}`"
                       @click="f.chung.splice(row.index, 1)" />
            </div>
          </template>
          <template #empty><UEmpty :icon="bieuTuong('inbox')" title="Chưa có khoảng tờ nào" variant="naked" size="sm" /></template>
        </UTable>
        <UButton label="Thêm khoảng tờ" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm" class="self-start" @click="suaKhoang(-1)" />
      </template>

      <template v-if="f.kieu === 'xa_cu'">
        <UFormField label="Tên xã mới (khi trùng tên một xã cũ)" class="max-w-md"
                    help="Địa chỉ trên GCN chỉ ghi tên này thì coi như chưa rõ xã cũ, dùng xã cũ mặc định của thôn.">
          <UInput v-model="f.xaMoi" class="w-full" />
        </UFormField>
        <UTable :data="f.xaCu" :columns="COT_XA_CU" :get-row-id="(m: MucXaCu) => String(m.khoa)" class="gtdd-qt-bang" :ui="UI_BANG">
          <template #ten-cell="{ row }"><span class="font-medium">{{ row.original.ten }}</span></template>
          <template #cong-cell="{ row }">{{ row.original.cong || 0 }}</template>
          <template #thao_tac-cell="{ row }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :aria-label="`Sửa xã cũ ${row.original.ten}`"
                       @click="suaKhoang(row.index)" />
              <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ xã cũ ${row.original.ten}`"
                       @click="f.xaCu.splice(row.index, 1)" />
            </div>
          </template>
          <template #empty><UEmpty :icon="bieuTuong('inbox')" title="Chưa có xã cũ nào" variant="naked" size="sm" /></template>
        </UTable>
        <UButton label="Thêm xã cũ" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm" class="self-start" @click="suaKhoang(-1)" />
        <div v-if="thon.length && tenXaCu.length" class="flex flex-col gap-2">
          <h4 class="text-sm font-semibold">Xã cũ mặc định của từng thôn</h4>
          <p class="text-sm text-[var(--gtdd-chu-phu)]">Hồ sơ của thôn mà địa chỉ thửa trên GCN không ghi xã cũ (hoặc chỉ ghi xã mới) thì quy đổi theo xã cũ chọn ở đây.</p>
          <div class="grid grid-cols-1 gap-x-6 gap-y-2 sm:grid-cols-2 xl:grid-cols-3">
            <label v-for="t in thon" :key="t" class="flex items-center gap-2 text-sm">
              <span class="w-32 shrink-0 truncate" :title="t">{{ t }}</span>
              <USelect :model-value="f.thonXaCu[t] || KHONG_CHON" :items="luaChonXaCu" size="sm" class="min-w-0 flex-1" :aria-label="`Xã cũ mặc định của ${t}`"
                       @update:model-value="f.thonXaCu[t] = $event === KHONG_CHON ? '' : String($event)" />
            </label>
          </div>
        </div>
      </template>

      <UAlert v-if="loiLuu" color="error" variant="subtle" :description="loiLuu" />
      <div class="flex flex-wrap items-center gap-2">
        <UButton label="Lưu bảng quy đổi tờ" color="primary" size="sm" :disabled="dangChay || (!daDoi && nguon !== 'code')"
                 :loading="luu.dang.value" @click="luu.chay()" />
        <UButton v-if="daDoi" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="nap" />
        <UButton v-if="nguon === 'file'" label="Bỏ khai báo trong file" color="neutral" variant="ghost" size="sm" :disabled="dangChay"
                 :loading="boFile.dang.value" @click="boFile.chay()" />
        <span v-if="daDoi" class="text-sm text-[var(--gtdd-chu-phu)]">Bảng đã sửa, chưa lưu.</span>
      </div>

      <section v-if="f.kieu !== 'khong'" class="gtdd-qt-khung">
        <h3 class="font-semibold">Thử theo bảng đang gõ</h3>
        <div class="flex flex-wrap items-end gap-3">
          <UFormField label="Tờ ghi trên GCN"><UInput v-model="toThu" class="w-32" @keyup.enter="thu.chay()" /></UFormField>
          <UFormField v-if="f.kieu === 'xa_cu'" label="Xã cũ trong địa chỉ thửa">
            <USelect v-model="xaThu" :items="luaChonXaCu" class="w-64" aria-label="Xã cũ trong địa chỉ thửa" />
          </UFormField>
          <UButton label="Tính thử" color="neutral" variant="outline" :disabled="!toThu.trim()" :loading="thu.dang.value" @click="thu.chay()" />
        </div>
        <UAlert v-if="loiThu" color="error" variant="subtle" :description="loiThu" />
        <p v-else-if="ketQua?.to" class="text-sm">Tờ bản đồ địa chính: <strong>{{ ketQua.to }}</strong></p>
        <p v-else-if="ketQua" class="text-sm text-[var(--gtdd-chu-phu)]">Để trống — {{ ketQua.ly_do || 'tờ không phải số' }}</p>
      </section>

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
            <p class="text-xs text-[var(--gtdd-chu-phu)]">Cộng: số cộng thêm vào tờ ghi trên GCN (trong khoảng tờ từ – tờ đến{{ laXaCu ? ' của xã cũ' : '' }}) để ra tờ
              bản đồ địa chính; 0 = giữ nguyên số.</p>
            <UFormField v-if="laXaCu" label="Tờ đã đổi số thửa" help="Tờ (số mới) đã đánh lại số thửa sau sáp nhập — trang Bản đồ cảnh báo số thửa có thể lệch.">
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
