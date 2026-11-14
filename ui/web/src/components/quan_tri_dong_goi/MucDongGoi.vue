<script setup lang="ts">
// Mục Đóng gói của trang Quản trị (14/11/2026, người dùng: "cái việc đóng gói ấy, cho vào giao diện admin luôn được chứ"): chạy
// dong_goi/dong_goi.py từ giao diện thay gõ lệnh. Chốt với người dùng: đóng gói chạy riêng, không chặn việc khác (chỉ chặn bấm đóng gói
// lần hai); hiện đủ tùy chọn của script; gói dựng xong hiện ở bảng, có nút tải về và mở thư mục dist.
//   Dựng gói mới: loại gói, chế độ của gói (Máy — mặc định / Kho Drive; 14/11/2026, ẩn với hai bản một trang — luôn chế độ máy), địa bàn kèm cấu hình (mọi / chọn / không — bản Chỉ Đổi tên không kèm), số lần biên dịch cùng lúc, cho dựng khi
//     còn sửa chưa commit; dòng commit đang dựng.
//   Lần đóng gói: bước đang làm (script in [1]…[8]), thời gian, Dừng (tắt cả Nuitka / pytest con), lỗi, nhật ký bám đuôi.
//   Gói đã dựng: ZIP trong dist/ (mới nhất trước) — Tải về (liên kết thẳng, không đọc cả ZIP vào trình duyệt), Mở thư mục dist.
// Mọi lệnh qua /api/quan-tri-dong-goi/… (router chỉ có ở bản chạy mã nguồn, không vào gói).
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { bieuTuong } from '../../bieu-tuong'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import type { Cot } from '../chung/bang'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import OTruong from '../chung/OTruong.vue'

const API = '/api/quan-tri-dong-goi'
interface Loai { ma: string; nhan: string; mo_ta: string; co_che_do: boolean }
interface CheDo { ma: string; nhan: string; mo_ta: string }
interface Goi { ten: string; loai: string; commit: string; luc: string; dung_luong_mb: number }
interface Viec {
  id: number; nhan: string; trang_thai: 'dang_chay' | 'xong' | 'loi' | 'dung'; dang_chay: boolean; dang_dung: boolean
  tien_do: { i: number; n: number; cau: string }; ket_qua: { goi?: string }; loi: string; da_chay_giay: number; luc: string; nhat_ky: string[]
}
interface TongQuan { loai: Loai[]; che_do: CheDo[]; dia_ban: string[]; commit: string; nhanh: string; chua_commit: boolean; goi: Goi[]; viec: Viec | null }

const tq = ref<TongQuan | null>(null)
const viec = ref<Viec | null>(null)
const loiNap = ref('')
async function nap() {
  try {
    tq.value = await api.get<TongQuan>(API)
    viec.value = tq.value.viec
    loiNap.value = ''
  } catch (e) {
    loiNap.value = e instanceof LoiApi ? e.loi : 'Không đọc được thông tin đóng gói.'
  }
}
void nap()

// ---- tùy chọn
const loai = ref('day_du')
const cheDo = ref('may')
const cachDiaBan = ref<'tat_ca' | 'chon' | 'khong'>('tat_ca')
const chon = ref<string[]>([])
const songSong = ref(4)
const chuaCommit = ref(false)
watch(tq, t => { if (t && !t.loai.some(l => l.ma === loai.value)) loai.value = t.loai[0]?.ma ?? '' })
const coCheDo = computed(() => !!tq.value?.loai.find(l => l.ma === loai.value)?.co_che_do)
const kemDiaBan = computed(() => loai.value !== 'chi_doi_ten')
const LUA_DIA_BAN = [{ label: 'Mọi địa bàn trong data', value: 'tat_ca' }, { label: 'Chọn địa bàn', value: 'chon' },
  { label: 'Không kèm', value: 'khong' }]
const dangChay = computed(() => !!viec.value?.dang_chay)
const chan = computed(() => {
  if (dangChay.value) return 'Đang đóng gói.'
  if (tq.value?.chua_commit && !chuaCommit.value) return 'Thư mục còn sửa chưa commit — commit trước, hoặc bật "Cho dựng khi còn sửa chưa commit".'
  if (kemDiaBan.value && cachDiaBan.value === 'chon' && !chon.value.length) return 'Chọn ít nhất một địa bàn.'
  return ''
})

const batDau = useHanhDong(async () => {
  const d = await api.post<{ viec: Viec }>(`${API}/bat-dau`, {
    loai: loai.value, che_do: cheDo.value, dia_ban: cachDiaBan.value, chon: chon.value, song_song: songSong.value, chua_commit: chuaCommit.value,
  })
  viec.value = d.viec
})
const dung = useHanhDong(() => api.post(`${API}/dung`))
const moThuMuc = useHanhDong(async () => { thongBao((await api.post<{ cau: string }>(`${API}/mo-thu-muc`)).cau, 'success') })

// ---- theo dõi việc: hỏi lại mỗi giây khi đang chạy; xong thì đọc lại danh sách gói
let hen: ReturnType<typeof setTimeout> | undefined
async function theoDoi() {
  hen = undefined
  try {
    viec.value = (await api.get<{ viec: Viec | null }>(`${API}/viec`)).viec
  } catch { /* mạng chập chờn: hỏi lại lần sau */ }
  if (viec.value?.dang_chay) hen = setTimeout(theoDoi, 1000)
}
watch(() => viec.value?.dang_chay, (chay, truoc) => {
  if (chay && !hen) hen = setTimeout(theoDoi, 1000)
  if (truoc && !chay && viec.value) {
    const v = viec.value
    if (v.trang_thai === 'xong') thongBao(`Đóng gói xong: ${v.ket_qua.goi || 'xem bảng Gói đã dựng'}.`, 'success', 10)
    else if (v.trang_thai === 'loi') thongBao('Đóng gói không xong — xem lỗi và nhật ký.', 'error', 10)
    void nap()
  }
})
onBeforeUnmount(() => { if (hen) clearTimeout(hen) })

const khungLog = ref<HTMLElement | null>(null)
watch(() => viec.value?.nhat_ky.length, async () => {
  const k = khungLog.value
  const cuoi = !k || k.scrollHeight - k.scrollTop - k.clientHeight < 40
  await nextTick()
  if (cuoi && khungLog.value) khungLog.value.scrollTop = khungLog.value.scrollHeight
})

function thoiGian(giay: number) {
  const p = Math.floor(giay / 60)
  return p ? `${p} phút ${Math.round(giay % 60)} giây` : `${Math.round(giay)} giây`
}
const MAU: Record<Viec['trang_thai'], 'info' | 'success' | 'error' | 'neutral'> = { dang_chay: 'info', xong: 'success', loi: 'error', dung: 'neutral' }
const CHU: Record<Viec['trang_thai'], string> = { dang_chay: 'Đang chạy', xong: 'Xong', loi: 'Lỗi', dung: 'Đã dừng' }

const COT_GOI: Cot<Goi>[] = [
  { khoa: 'ten', nhan: 'File' },
  { khoa: 'loai', nhan: 'Loại', loc: 'chon' },
  { khoa: 'commit', nhan: 'Commit' },
  { khoa: 'luc', nhan: 'Dựng lúc', khongSap: true },
  { khoa: 'dung_luong_mb', nhan: 'MB', so: true },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
]
</script>

<template>
  <section class="gtdd-qt-the">
    <UAlert v-if="loiNap" color="error" variant="subtle" :description="loiNap" />

    <template v-if="tq">
      <!-- dựng gói mới -->
      <h2 class="text-base font-semibold">Dựng gói mới</h2>
      <p class="text-sm">Mã nguồn: nhánh <strong>{{ tq.nhanh || '?' }}</strong>, commit <code>{{ tq.commit || '?' }}</code>
        <UBadge v-if="tq.chua_commit" label="còn sửa chưa commit" color="warning" variant="subtle" size="sm" class="ml-2" /></p>
      <div class="flex flex-col gap-4">
        <OTruong nhan="Loại gói">
          <URadioGroup v-model="loai" :items="tq.loai" value-key="ma" label-key="nhan" description-key="mo_ta" :disabled="dangChay" />
        </OTruong>
        <OTruong v-if="coCheDo" nhan="Chế độ của gói">
          <URadioGroup v-model="cheDo" :items="tq.che_do" value-key="ma" label-key="nhan" description-key="mo_ta" :disabled="dangChay" />
        </OTruong>
        <OTruong v-if="kemDiaBan" nhan="Địa bàn kèm cấu hình" goi-y="Danh sách thôn, mã xã, quy đổi tờ… của địa bàn đi theo gói (bản đóng gói không sửa được). Đổi cấu hình thì dựng lại gói.">
          <URadioGroup v-model="cachDiaBan" :items="LUA_DIA_BAN" orientation="horizontal" :disabled="dangChay" />
          <UCheckboxGroup v-if="cachDiaBan === 'chon'" v-model="chon" :items="tq.dia_ban" :disabled="dangChay" class="mt-1" />
          <span v-if="cachDiaBan === 'chon' && !tq.dia_ban.length" class="text-xs text-[var(--gtdd-chu-phu)]">Chưa có địa bàn nào trong data.</span>
        </OTruong>
        <div class="flex flex-wrap items-end gap-6">
          <OTruong nhan="Số lần biên dịch cùng lúc" goi-y="Nhiều hơn thì nhanh hơn nhưng ăn CPU / bộ nhớ hơn; mặc định 4.">
            <UInputNumber v-model="songSong" :min="1" :max="32" class="w-28" :disabled="dangChay" />
          </OTruong>
          <USwitch v-model="chuaCommit" label="Cho dựng khi còn sửa chưa commit" :disabled="dangChay" />
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <UButton label="Đóng gói" :icon="bieuTuong('chay')" :loading="batDau.dang.value" :disabled="!!chan" @click="batDau.chay()" />
          <span v-if="chan && !dangChay" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chan }}</span>
          <span v-else class="text-sm text-[var(--gtdd-chu-phu)]">Mất khoảng 10–50 phút; các việc khác vẫn chạy được nhưng chậm hơn.</span>
        </div>
      </div>

      <!-- lần đóng gói (đang chạy hoặc gần nhất) -->
      <template v-if="viec">
        <USeparator />
        <div class="flex flex-wrap items-center gap-3">
          <h2 class="text-base font-semibold">{{ viec.nhan }}</h2>
          <UBadge :label="viec.dang_dung ? 'Đang dừng…' : CHU[viec.trang_thai]" :color="MAU[viec.trang_thai]" variant="subtle" />
          <span class="text-sm text-[var(--gtdd-chu-phu)]">bắt đầu {{ viec.luc }} · {{ thoiGian(viec.da_chay_giay) }}</span>
          <ConfirmPopover v-if="viec.dang_chay" nhan-nut="Dừng" xac-nhan="Xác nhận dừng" :khoa="viec.dang_dung || dung.dang.value"
                          :hanh-dong="() => dung.chay()" mo-ta="Tắt đóng gói và mọi tiến trình con (biên dịch, test). Không ra file ZIP." />
        </div>
        <template v-if="viec.tien_do.n">
          <p class="text-sm">Bước {{ viec.tien_do.i }}/{{ viec.tien_do.n }}: {{ viec.tien_do.cau }}</p>
          <UProgress :model-value="viec.tien_do.i" :max="viec.tien_do.n" size="sm" class="max-w-xl" />
        </template>
        <UAlert v-if="viec.trang_thai === 'loi'" color="error" variant="subtle" :description="viec.loi" />
        <pre ref="khungLog" class="gtdd-log gtdd-dg-log">{{ viec.nhat_ky.join('\n') || '(chưa có nhật ký)' }}</pre>
      </template>

      <!-- gói đã dựng -->
      <USeparator />
      <div class="flex flex-wrap items-center gap-3">
        <h2 class="text-base font-semibold">Gói đã dựng</h2>
        <UButton label="Mở thư mục dist" :icon="bieuTuong('folder_open')" color="neutral" variant="outline" size="sm"
                 :loading="moThuMuc.dang.value" @click="moThuMuc.chay()" />
      </div>
      <BangDuLieu :cot="COT_GOI" :dong="tq.goi" khoa-dong="ten" :nhan-dong="g => g.ten" trong="Chưa có gói nào trong dist">
        <template #o-thao_tac="{ dong }">
          <UButton label="Tải về" :icon="bieuTuong('tai')" color="neutral" variant="ghost" size="sm"
                   :href="`${API}/tai/${encodeURIComponent(dong.ten)}`" :download="dong.ten" />
        </template>
      </BangDuLieu>
    </template>
  </section>
</template>

<style scoped>
.gtdd-dg-log { max-height: 420px; overflow: auto; margin: 0; white-space: pre-wrap; }
</style>
