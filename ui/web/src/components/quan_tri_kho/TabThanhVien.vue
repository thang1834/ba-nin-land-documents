<script setup lang="ts">
// Mục "Địa bàn & thành viên" của nhóm Kho Drive (07 mục 3, D.5–D.6, D.12–D.14, D.17, D.95). 13/11/2026: ba bảng UTable chỉ đọc, mỗi
// bảng một cột thao tác — yêu cầu địa bàn mới của thành viên (Tạo và chia sẻ chỉ khi xác thực được người gửi; Từ chối — đều có xác nhận),
// địa bàn trên kho (Quyền: xem ai có quyền với địa bàn đó ở bảng dưới; Mở Drive), quyền của địa bàn đang xem (Bỏ quyền → hộp xác nhận
// có ô bỏ cả thư mục chung). Nút Thêm người mở hộp gõ Gmail. Dữ liệu thành viên ghi trên kho (mã, tên, máy, Gmail khai) chỉ hiện dạng
// văn bản.
import { computed, ref, watch } from 'vue'
import type { TableColumn } from '@nuxt/ui'
import { api, LoiApi } from '../../api/client'
import { bieuTuong } from '../../bieu-tuong'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import { boc, type ThongBaoQT, type TomTatQT, type YeuCau } from './kieu'

type DiaBanKho = TomTatQT['dia_ban'][number]
interface DongQuyen { gmail: string; quyen: string; cho_nhan: string }

const props = defineProps<{ tom: TomTatQT; khoa: boolean; lanNap: number }>()
const emit = defineEmits<{ ketQua: [tb: ThongBaoQT[]] }>()
const bao = (tb: ThongBaoQT[]) => emit('ketQua', tb)

const diaBan = ref('')
const quyen = ref<{ dong: DongQuyen[]; bo_duoc: string[]; loi: string } | null>(null)

watch(() => props.tom, t => {
  if (!t.dia_ban.some(d => d.dia_ban === diaBan.value)) diaBan.value = t.dia_ban_mac_dinh
}, { immediate: true })

async function napQuyen() {
  if (!diaBan.value) return
  try {
    quyen.value = await api.get('/api/quan-tri-kho/quyen', { dia_ban: diaBan.value })
  } catch (e) {
    quyen.value = { dong: [], bo_duoc: [], loi: e instanceof LoiApi ? e.loi : '' }
  }
}
watch(() => [diaBan.value, props.lanNap], () => { void napQuyen() }, { immediate: true })

const COT_YEU_CAU: TableColumn<YeuCau>[] = [
  { accessorKey: 'ma', header: 'Địa bàn' }, { accessorKey: 'ten', header: 'Tên trên Drive' }, { id: 'nguoi', header: 'Người gửi' },
  { accessorKey: 'may', header: 'Máy' }, { accessorKey: 'luc', header: 'Lúc' }, { id: 'thao_tac', header: '' }]
const COT_DIA_BAN: TableColumn<DiaBanKho>[] = [
  { accessorKey: 'dia_ban', header: 'Địa bàn' }, { accessorKey: 'ten_drive', header: 'Tên trên Drive' }, { id: 'thao_tac', header: '' }]
const COT_QUYEN: TableColumn<DongQuyen>[] = [
  { accessorKey: 'gmail', header: 'Gmail' }, { accessorKey: 'quyen', header: 'Quyền' }, { accessorKey: 'cho_nhan', header: 'Chờ nhận sở hữu' },
  { id: 'thao_tac', header: '' }]
const META_DIA_BAN = { class: { tr: (row: { original: DiaBanKho }) => (row.original.dia_ban === diaBan.value ? 'gtdd-qt-dang-lam' : '') } }
const UI_BANG = { th: 'py-2 px-3 text-xs font-medium whitespace-nowrap', td: 'py-2 px-3 text-sm align-middle' }

// ---- thêm người (hộp gõ Gmail)
const moThem = ref(false)
const email = ref('')
const emailGon = computed(() => email.value.trim())
const dangThem = ref(false)
async function them() {
  if (dangThem.value) return
  dangThem.value = true
  try {
    await boc(async () => {
      const r = await api.post('/api/quan-tri-kho/them-nguoi', { dia_ban: diaBan.value, email: emailGon.value })
      await napQuyen()
      return r
    }, bao)()
    moThem.value = false
    email.value = ''
  } finally {
    dangThem.value = false
  }
}

// ---- bỏ quyền (hộp xác nhận)
const canBo = ref('')
const moBo = computed({ get: () => !!canBo.value, set: m => { if (!m) canBo.value = '' } })
const boChung = ref(false)
const dangBo = ref(false)
function hoiBo(gmail: string) {
  boChung.value = false
  canBo.value = gmail
}
async function boQuyen() {
  if (dangBo.value) return
  dangBo.value = true
  try {
    await boc(async () => {
      const r = await api.post('/api/quan-tri-kho/bo-quyen', { dia_ban: diaBan.value, email: canBo.value, ca_chung: boChung.value })
      await napQuyen()
      return r
    }, bao)()
    canBo.value = ''
  } finally {
    dangBo.value = false
  }
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div v-if="tom.yeu_cau.length" class="flex flex-col gap-2">
      <h2 class="font-semibold">{{ tom.yeu_cau.length }} yêu cầu địa bàn mới</h2>
      <p class="text-sm text-[var(--gtdd-chu-phu)]">Của thành viên (hộp Thêm xã / phường → <em>Gửi yêu cầu cho quản trị</em>; file trong
        <code>_he_thong/yeu_cau/</code>). <em>Tạo và chia sẻ</em> = tạo thư mục trên kho bằng tài khoản kho rồi cấp trọn gói cho người gửi.</p>
      <UTable :data="tom.yeu_cau" :columns="COT_YEU_CAU" class="gtdd-qt-bang" :ui="UI_BANG">
        <template #ma-cell="{ row }"><code>{{ row.original.ma }}</code></template>
        <template #nguoi-cell="{ row }">
          <span class="font-medium">{{ row.original.nguoi_gui || row.original.tu }}</span>
          <div v-if="!row.original.xac_thuc" class="text-xs text-[var(--ui-warning)]">
            Không xác thực được người gửi: chủ file yêu cầu trên Drive khác tên khai — chỉ từ chối được.</div>
        </template>
        <template #thao_tac-cell="{ row }">
          <div class="flex justify-end gap-1 whitespace-nowrap">
            <ConfirmPopover v-if="row.original.xac_thuc" nhan-nut="Tạo và chia sẻ" xac-nhan="Xác nhận" :khoa="khoa"
                            :mo-ta="`Tạo ${row.original.ma} (tên trên Drive &quot;${row.original.ten}&quot;; đã có thì chỉ chia sẻ) bằng tài khoản kho và cấp cho ${row.original.nguoi_gui} quyền sửa địa bàn và _he_thong, xem templates, chuan.`"
                            :hanh-dong="boc(() => api.post('/api/quan-tri-kho/yeu-cau-dia-ban/tao-chia-se', { id: row.original.id }), bao)" />
            <ConfirmPopover nhan-nut="Từ chối" xac-nhan="Xác nhận" :khoa="khoa"
                            :mo-ta="`Không tạo ${row.original.ma}; yêu cầu chuyển sang da_xu_ly/ với kết quả &quot;tu_choi&quot;.`"
                            :hanh-dong="boc(() => api.post('/api/quan-tri-kho/yeu-cau-dia-ban/tu-choi', { id: row.original.id }), bao)" />
          </div>
        </template>
      </UTable>
    </div>

    <UAlert v-if="!tom.dia_ban.length" color="warning" variant="subtle"
            description="Kho chưa có địa bàn nào — tạo bằng nút Thêm xã / phường ở mục Xã / phường." />
    <template v-else>
      <div class="flex flex-col gap-2">
        <h2 class="font-semibold">Địa bàn trên kho</h2>
        <UTable :data="tom.dia_ban" :columns="COT_DIA_BAN" :meta="META_DIA_BAN" class="gtdd-qt-bang" :ui="UI_BANG">
          <template #dia_ban-cell="{ row }">
            <code>{{ row.original.dia_ban }}</code>
            <UBadge v-if="row.original.dia_ban === diaBan" label="Đang xem quyền" color="neutral" variant="subtle" size="sm" class="ml-2" />
          </template>
          <template #thao_tac-cell="{ row }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton v-if="row.original.dia_ban !== diaBan" label="Quyền" :icon="bieuTuong('admin_panel_settings')" color="neutral" variant="outline" size="xs"
                       :aria-label="`Xem quyền của ${row.original.dia_ban}`" @click="diaBan = row.original.dia_ban" />
              <UButton label="Mở Drive" :icon="bieuTuong('open_in_new')" color="neutral" variant="ghost" size="xs" :to="row.original.drive"
                       target="_blank" rel="noopener noreferrer" :aria-label="`Mở thư mục ${row.original.dia_ban} trên Drive`" />
            </div>
          </template>
        </UTable>
      </div>

      <div class="flex flex-col gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <h2 class="min-w-0 flex-1 font-semibold">Ai có quyền với <code>{{ diaBan }}</code></h2>
          <UButton label="Thêm người" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="khoa" @click="moThem = true" />
        </div>
        <UAlert v-if="quyen?.loi" color="error" variant="subtle" :description="quyen.loi" />
        <UTable :data="quyen?.dong ?? []" :columns="COT_QUYEN" class="gtdd-qt-bang" :ui="UI_BANG">
          <template #thao_tac-cell="{ row }">
            <div class="flex justify-end">
              <UButton v-if="quyen?.bo_duoc.includes(row.original.gmail)" label="Bỏ quyền" :icon="bieuTuong('block')" color="neutral" variant="outline"
                       size="xs" :disabled="khoa" :aria-label="`Bỏ quyền của ${row.original.gmail}`" @click="hoiBo(row.original.gmail)" />
            </div>
          </template>
          <template #empty><UEmpty :icon="bieuTuong('inbox')" title="Chưa đọc được quyền của địa bàn này" variant="naked" size="sm" /></template>
        </UTable>
      </div>
    </template>

    <UModal v-model:open="moThem" title="Thêm người" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div class="flex flex-col gap-3">
          <UFormField label="Gmail người làm mới"
                      help="Cấp trọn gói như kho_chia_se.py --them-nguoi: sửa địa bàn này và _he_thong, xem templates và chuan.">
            <UInput v-model="email" placeholder="ten@gmail.com" class="w-full" />
          </UFormField>
          <p class="text-sm">Sẽ cấp cho <strong>{{ emailGon || '…' }}</strong>: quyền sửa <code>{{ diaBan }}</code> và <code>_he_thong</code>, quyền
            xem <code>templates</code> và <code>chuan</code>. Nhớ thêm Gmail này vào Test users của app Google.</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Xác nhận" color="primary" class="flex-1 justify-center" :disabled="!emailGon || khoa || dangThem" :loading="dangThem" @click="them" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="moThem = false" />
        </div>
      </template>
    </UModal>

    <UModal v-model:open="moBo" title="Bỏ quyền" :ui="{ content: 'max-w-md' }">
      <template #body>
        <div class="flex flex-col gap-3">
          <UAlert color="warning" variant="subtle"
                  description="Trước khi bỏ quyền người nghỉ: bấm Chạy ngay ở mục Việc nền để file người đó tạo đã về kho — file họ chưa đề nghị chuyển vẫn thuộc Gmail của họ sau khi bỏ quyền." />
          <UCheckbox v-model="boChung" label="Bỏ cả quyền ở thư mục chung _he_thong, templates, chuan (người này không còn địa bàn nào)" />
          <p class="text-sm">Sẽ bỏ quyền của <strong>{{ canBo }}</strong> với <code>{{ diaBan }}</code>{{ boChung ? ' và các thư mục chung.' : '.' }}</p>
        </div>
      </template>
      <template #footer>
        <div class="flex w-full gap-2">
          <UButton label="Xác nhận" color="primary" class="flex-1 justify-center" :disabled="khoa || dangBo" :loading="dangBo" @click="boQuyen" />
          <UButton label="Hủy" color="neutral" variant="outline" class="flex-1 justify-center" @click="canBo = ''" />
        </div>
      </template>
    </UModal>
  </div>
</template>
