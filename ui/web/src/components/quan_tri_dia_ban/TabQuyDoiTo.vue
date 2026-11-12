<script setup lang="ts">
// Tab Quy đổi tờ của trang Quản trị địa bàn (12/11/2026 — trước đó bảng nằm cứng trong scripts/config.py QUY_DOI_TO, thêm địa bàn phải
// sửa code): bảng đổi số tờ ghi trên GCN sang tờ bản đồ địa chính hiện hành (cột V của báo cáo; cũng dùng cho trang Bản đồ, Tiến độ, Nhập
// đơn). Ba kiểu: chưa có bảng (V để trống) · một bảng chung cho cả địa bàn (các khoảng tờ từ–đến cộng thêm) · theo xã cũ (mỗi xã cũ một
// khoảng + tờ đã đánh lại số thửa; thôn → xã cũ mặc định khi địa chỉ trên GCN không ghi xã cũ). Ô thử tính theo bảng ĐANG GÕ bằng đúng
// hàm của Bước 4 (POST /quy-doi-to/thu). Lưu (PUT /quy-doi-to) ghi dia_ban.json; "Bỏ khai báo trong file" về bảng có sẵn trong chương
// trình (nếu có). Logic đổi form ↔ bảng ở cau-hinh.ts; máy chủ kiểm lại (422 kèm câu nêu dòng).
import { computed, onMounted, ref } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { trangThai } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { bangQuyDoi, formQuyDoi, khoangMoi, xaCuMoi, type BangQuyDoi, type FormQuyDoi, type KieuQuyDoi } from './cau-hinh'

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
        <div class="gtdd-qt-bang-nho">
          <table>
            <thead><tr><th>Tờ từ</th><th>Tờ đến</th><th title="Số cộng thêm vào tờ trên GCN để ra tờ bản đồ địa chính; 0 = giữ nguyên">Cộng</th><th class="w-8" /></tr></thead>
            <tbody>
              <tr v-for="(k, i) in f.chung" :key="k.khoa">
                <td><UInput v-model="k.to_tu" size="sm" class="w-24" :aria-label="`Tờ từ, dòng ${i + 1}`" /></td>
                <td><UInput v-model="k.to_den" size="sm" class="w-24" :aria-label="`Tờ đến, dòng ${i + 1}`" /></td>
                <td><UInput v-model="k.cong" size="sm" class="w-24" placeholder="0" :aria-label="`Cộng, dòng ${i + 1}`" /></td>
                <td><UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ dòng ${i + 1}`" @click="f.chung.splice(i, 1)" /></td>
              </tr>
            </tbody>
          </table>
        </div>
        <UButton label="Thêm khoảng tờ" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm" class="self-start"
                 @click="f.chung.push(khoangMoi())" />
      </template>

      <template v-if="f.kieu === 'xa_cu'">
        <UFormField label="Tên xã mới (khi trùng tên một xã cũ)" class="max-w-md"
                    help="Địa chỉ trên GCN chỉ ghi tên này thì coi như chưa rõ xã cũ, dùng xã cũ mặc định của thôn.">
          <UInput v-model="f.xaMoi" class="w-full" />
        </UFormField>
        <div class="gtdd-qt-bang-nho">
          <table>
            <thead>
              <tr>
                <th>Xã cũ</th><th>Tờ từ</th><th>Tờ đến</th>
                <th title="Số cộng thêm vào tờ của xã cũ để ra tờ bản đồ địa chính; 0 = giữ nguyên">Cộng</th>
                <th title="Tờ (số mới) đã đánh lại số thửa sau sáp nhập — trang Bản đồ cảnh báo số thửa có thể lệch">Tờ đã đổi số thửa</th>
                <th class="w-8" />
              </tr>
            </thead>
            <tbody>
              <tr v-for="(m, i) in f.xaCu" :key="m.khoa">
                <td><UInput v-model="m.ten" size="sm" class="w-44" :aria-label="`Tên xã cũ, dòng ${i + 1}`" /></td>
                <td><UInput v-model="m.to_tu" size="sm" class="w-20" :aria-label="`Tờ từ, dòng ${i + 1}`" /></td>
                <td><UInput v-model="m.to_den" size="sm" class="w-20" :aria-label="`Tờ đến, dòng ${i + 1}`" /></td>
                <td><UInput v-model="m.cong" size="sm" class="w-20" placeholder="0" :aria-label="`Cộng, dòng ${i + 1}`" /></td>
                <td><UInput v-model="m.to_doi_thua" size="sm" class="w-56" placeholder="226-228, 230" :aria-label="`Tờ đã đổi số thửa, dòng ${i + 1}`" /></td>
                <td><UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ dòng ${i + 1}`" @click="f.xaCu.splice(i, 1)" /></td>
              </tr>
            </tbody>
          </table>
        </div>
        <UButton label="Thêm xã cũ" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm" class="self-start" @click="f.xaCu.push(xaCuMoi())" />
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
    </template>
  </div>
</template>
