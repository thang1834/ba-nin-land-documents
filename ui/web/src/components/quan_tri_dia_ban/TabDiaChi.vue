<script setup lang="ts">
// Tab Địa chỉ 2 cấp của trang Quản trị địa bàn (12/11/2026 — trước đó nằm cứng trong scripts/config.py DIA_CHI_2_CAP): tên xã / phường
// và tỉnh / thành phố MỚI kèm chữ cấp (nguồn của chữ cấp ở ô Địa bàn làm việc, dòng "Kính gửi" của đơn, địa chỉ "Thôn …, Xã …, Thành phố
// …"), các xã cũ đã sáp nhập vào (địa chỉ người sử dụng thuộc xã cũ → đổi sang 2 cấp ở cột Q của báo cáo) và bảng thôn cũ → thôn mới.
// Lưu (PUT /dia-chi-2-cap) ghi dia_ban.json và trả ngữ cảnh mới; "Bỏ khai báo trong file" về cấu hình có sẵn trong chương trình (nếu
// có). Địa bàn chưa khai: cột B / Q tra bảng 2 cấp Việt Yên như trước, chữ cấp ghi chung. Logic đổi form ↔ cấu hình ở cau-hinh.ts.
import { computed, onMounted, ref } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { datNguCanh, trangThai, type NguCanh } from '../../api/trang-thai'
import { useViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import { cauHinhDiaChi, formDiaChi, kinhGui, thonDoiMoi, type CauHinhDiaChi, type DongThonDoi, type FormDiaChi } from './cau-hinh'

interface PhanHoi { cau_hinh: CauHinhDiaChi; nguon: 'file' | 'code' | ''; thon: string[]; cap_xa: string[]; cap_tinh: string[]; ten: string[]; ngu_canh?: NguCanh }

const CAU_NGUON = {
  file: 'Đang dùng cấu hình khai trong dia_ban.json của địa bàn.',
  code: 'Đang dùng cấu hình có sẵn trong chương trình — bấm Lưu để ghi thành khai báo của địa bàn (từ đó sửa ở đây, đi kèm bản đóng gói).',
  '': 'Địa bàn chưa khai: mã xã và địa chỉ người sử dụng (cột B, Q của báo cáo) tra theo bảng 2 cấp Việt Yên; chữ cấp ở ô Địa bàn ghi chung.',
}

const emit = defineEmits<{ doi: [] }>()
const v = useViec()
const dangChay = computed(() => !!(v.tt?.dang_chay ?? trangThai.nguCanh?.dang_chay))
const f = ref<FormDiaChi | null>(null)
const p = ref<PhanHoi | null>(null)
const goc = ref('')
const loiNap = ref('')
const loiLuu = ref('')

function dat(r: PhanHoi) {
  p.value = r
  f.value = formDiaChi(r.cau_hinh, r.cap_xa, r.cap_tinh, r.ten)
  goc.value = JSON.stringify(cauHinhDiaChi(f.value))
  loiLuu.value = ''
}
async function nap() {
  loiNap.value = ''
  try {
    dat(await api.get<PhanHoi>('/api/quan-tri-dia-ban/dia-chi-2-cap'))
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được cấu hình địa chỉ 2 cấp.'
  }
}
onMounted(nap)

const daDoi = computed(() => !!f.value && JSON.stringify(cauHinhDiaChi(f.value)) !== goc.value)
const thieuCap = computed(() => !!f.value && (!f.value.capXa || !f.value.capTinh || !f.value.tenXa.trim() || !f.value.tenTinh.trim()))
const xemTruoc = computed(() => {
  if (!f.value || thieuCap.value) return ''
  const c = cauHinhDiaChi(f.value)
  return `Thôn ${p.value?.thon[0] ?? '…'}, ${c.xa_moi}, ${c.tinh_moi}`
})
const luaChonThon = computed(() => p.value?.thon ?? [])

function themXaCu(s: string) {
  const t = s.trim()
  if (t && f.value && !f.value.xaCu.includes(t)) f.value.xaCu = [...f.value.xaCu, t]
}

// ---- bảng thôn cũ → thôn mới: bảng dùng chung (BangDuLieu) chỉ đọc, kéo thả đổi thứ tự, cột thao tác Sửa / Bỏ; Thêm và Sửa mở cùng một hộp (13/11/2026 — không gõ thẳng trong
// bảng). Hộp chỉ đổi form trên trang; ghi vào file là nút Lưu địa chỉ 2 cấp.
// bảng dùng chung (13/11/2026): STT + kéo thả đổi thứ tự dòng (thứ tự lưu cùng form)
const COT_THON_DOI: Cot<DongThonDoi>[] = [{ khoa: 'cu', nhan: 'Thôn cũ' }, { khoa: 'moi', nhan: 'Thôn mới' }, { khoa: 'thao_tac', nhan: '', thaoTac: true }]
const hop = ref<{ vi_tri: number; cu: string; moi: string } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: m => { if (!m) hop.value = null } })
function suaThonDoi(viTri: number) {
  const d = f.value?.thonDoi[viTri]
  hop.value = { vi_tri: d ? viTri : -1, cu: d?.cu ?? '', moi: d?.moi ?? '' }
}
function luuThonDoi() {
  const h = hop.value
  if (!h || !f.value) return
  if (h.vi_tri >= 0) Object.assign(f.value.thonDoi[h.vi_tri]!, { cu: h.cu, moi: h.moi })
  else f.value.thonDoi.push(thonDoiMoi(h.cu, h.moi))
  hop.value = null
}

async function gui(cauHinh: CauHinhDiaChi | null) {
  loiLuu.value = ''
  try {
    const r = await api.put<PhanHoi>('/api/quan-tri-dia-ban/dia-chi-2-cap', { cau_hinh: cauHinh })
    if (r.ngu_canh) datNguCanh(r.ngu_canh, false)
    dat(r)
    thongBao(cauHinh === null ? 'Đã bỏ khai báo địa chỉ 2 cấp trong file.' : 'Đã lưu địa chỉ 2 cấp.', 'success')
    emit('doi')
  } catch (e) {
    if (e instanceof LoiApi && e.status === 422) loiLuu.value = e.loi
    else throw e
  }
}
const luu = useHanhDong(() => gui(cauHinhDiaChi(f.value!)))
const boFile = useHanhDong(() => gui(null))
</script>

<template>
  <div class="flex flex-col gap-3 pt-3">
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />
    <template v-if="f && p">
      <p class="text-sm text-[var(--gtdd-chu-phu)]">
        Đơn vị hành chính 2 cấp của địa bàn sau sáp nhập — dùng cho chữ cấp ở ô Địa bàn làm việc, dòng Kính gửi của đơn, địa chỉ theo thôn ở
        trang Rà soát và Nhập đơn, cột Q của báo cáo. {{ CAU_NGUON[p.nguon] }}
      </p>
      <div class="grid grid-cols-1 gap-3 lg:grid-cols-2">
        <div class="flex items-end gap-2">
          <UFormField label="Cấp xã" class="w-36"><USelect v-model="f.capXa" :items="p.cap_xa" placeholder="chọn" class="w-full" aria-label="Cấp xã" /></UFormField>
          <UFormField label="Tên xã / phường mới" class="min-w-0 flex-1"><UInput v-model="f.tenXa" class="w-full" /></UFormField>
        </div>
        <div class="flex items-end gap-2">
          <UFormField label="Cấp tỉnh" class="w-36"><USelect v-model="f.capTinh" :items="p.cap_tinh" placeholder="chọn" class="w-full" aria-label="Cấp tỉnh" /></UFormField>
          <UFormField label="Tên tỉnh / thành phố mới" class="min-w-0 flex-1"><UInput v-model="f.tenTinh" class="w-full" /></UFormField>
        </div>
      </div>
      <UFormField label="Các xã cũ đã sáp nhập vào" help="Địa chỉ người sử dụng ghi một trong các xã này thì đổi sang 2 cấp mới. Gõ tên rồi Enter để thêm." class="max-w-2xl">
        <UInputMenu v-model="f.xaCu" :items="f.xaCu" multiple create-item class="w-full" aria-label="Các xã cũ đã sáp nhập vào" @create="themXaCu" />
      </UFormField>

      <div class="flex flex-col gap-2">
        <h4 class="text-sm font-semibold">Thôn cũ đổi tên / gộp</h4>
        <p class="text-sm text-[var(--gtdd-chu-phu)]">Địa chỉ ghi thôn cũ ở cột trái thì ra thôn mới ở cột phải; thôn trùng tên danh sách thôn của địa bàn không cần khai.
          Thôn cũ tách về nhiều thôn mới thì khai mỗi thôn mới một dòng, cùng tên thôn cũ.</p>
        <BangDuLieu v-if="f.thonDoi.length" :cot="COT_THON_DOI" :dong="f.thonDoi" :khoa-dong="d => String(d.khoa)" :nhan-dong="d => d.cu" keo-tha
                    class="max-w-2xl" @sap-lai="a => { if (f) f.thonDoi = a }">
          <template #o-thao_tac="{ dong, viTri }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton label="Sửa" :icon="bieuTuong('edit')" color="neutral" variant="outline" size="xs" :aria-label="`Sửa thôn cũ ${dong.cu}`"
                       @click="suaThonDoi(viTri)" />
              <UButton label="Bỏ" :icon="bieuTuong('delete')" color="neutral" variant="ghost" size="xs" :aria-label="`Bỏ thôn cũ ${dong.cu}`"
                       @click="f.thonDoi.splice(viTri, 1)" />
            </div>
          </template>
        </BangDuLieu>
        <UButton label="Thêm thôn cũ" :icon="bieuTuong('add')" color="neutral" variant="outline" size="sm" class="self-start" @click="suaThonDoi(-1)" />
      </div>

      <div v-if="xemTruoc" class="gtdd-qt-khung text-sm">
        <div><span class="text-[var(--gtdd-chu-phu)]">Địa chỉ theo thôn:</span> {{ xemTruoc }}</div>
        <div><span class="text-[var(--gtdd-chu-phu)]">Kính gửi:</span> {{ kinhGui(f) }}</div>
      </div>
      <UAlert v-if="loiLuu" color="error" variant="subtle" :description="loiLuu" />
      <div class="flex flex-wrap items-center gap-2">
        <UButton label="Lưu địa chỉ 2 cấp" color="primary" size="sm" :disabled="dangChay || thieuCap || (!daDoi && p.nguon !== 'code')"
                 :loading="luu.dang.value" @click="luu.chay()" />
        <UButton v-if="daDoi" label="Hoàn tác" color="neutral" variant="outline" size="sm" @click="nap" />
        <UButton v-if="p.nguon === 'file'" label="Bỏ khai báo trong file" color="neutral" variant="ghost" size="sm" :disabled="dangChay"
                 :loading="boFile.dang.value" @click="boFile.chay()" />
        <span v-if="thieuCap" class="text-sm text-[var(--gtdd-chu-phu)]">Chọn cấp và gõ tên của cả xã lẫn tỉnh để lưu.</span>
        <span v-else-if="daDoi" class="text-sm text-[var(--gtdd-chu-phu)]">Đã sửa, chưa lưu.</span>
      </div>

      <UModal v-model:open="moHop" :title="hop && hop.vi_tri >= 0 ? 'Sửa thôn cũ' : 'Thêm thôn cũ'" :ui="{ content: 'max-w-md' }">
        <template #body>
          <div v-if="hop" class="flex flex-col gap-3">
            <UFormField label="Thôn cũ" help="Tên thôn ghi trong địa chỉ cũ."><UInput v-model="hop.cu" class="w-full" /></UFormField>
            <UFormField label="Thôn mới" help="Chọn trong danh sách thôn của địa bàn, hoặc gõ tên rồi Enter.">
              <UInputMenu v-model="hop.moi" :items="luaChonThon" create-item class="w-full" @create="(s: string) => { hop!.moi = s.trim() }" />
            </UFormField>
          </div>
        </template>
        <template #footer>
          <div class="flex w-full gap-2">
            <UButton label="Xong" color="primary" class="flex-1 justify-center" :disabled="!hop?.cu.trim() || !hop?.moi.trim()" @click="luuThonDoi" />
            <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="hop = null" />
          </div>
        </template>
      </UModal>
    </template>
  </div>
</template>
