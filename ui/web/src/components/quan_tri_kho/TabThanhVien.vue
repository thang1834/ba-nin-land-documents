<script setup lang="ts">
// Mục "Địa bàn & thành viên" của nhóm Kho Drive (07 mục 3, D.5–D.6, D.12–D.14, D.17, D.95). 13/11/2026: ba bảng UTable chỉ đọc, mỗi
// bảng một cột thao tác — yêu cầu địa bàn mới của thành viên (Tạo và chia sẻ chỉ khi xác thực được người gửi; Từ chối — đều có xác nhận),
// địa bàn trên kho (Quyền: xem ai có quyền với địa bàn đó ở bảng dưới; Mở Drive), quyền của địa bàn đang xem (Bỏ quyền → hộp xác nhận
// có ô bỏ cả thư mục chung). Nút Thêm người mở hộp gõ Gmail. Dữ liệu thành viên ghi trên kho (mã, tên, máy, Gmail khai) chỉ hiện dạng
// văn bản.
import { computed, ref, watch } from 'vue'
import type { Cot } from '../chung/bang'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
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

// bảng dùng chung (13/11/2026): STT, sắp xếp, tìm; bảng địa bàn: bấm vào dòng = xem quyền của địa bàn đó
const COT_YEU_CAU: Cot<YeuCau>[] = [
  { khoa: 'ma', nhan: 'Địa bàn' }, { khoa: 'ten', nhan: 'Tên trên Drive' }, { khoa: 'nguoi', nhan: 'Người gửi', giaTri: y => y.nguoi_gui || y.tu, lop: 'whitespace-normal' },
  { khoa: 'may', nhan: 'Máy' }, { khoa: 'luc', nhan: 'Lúc' }, { khoa: 'thao_tac', nhan: '', thaoTac: true }]
const COT_DIA_BAN: Cot<DiaBanKho>[] = [
  { khoa: 'dia_ban', nhan: 'Địa bàn' }, { khoa: 'ten_drive', nhan: 'Tên trên Drive' }, { khoa: 'thao_tac', nhan: '', thaoTac: true }]
const COT_QUYEN: Cot<DongQuyen>[] = [
  { khoa: 'gmail', nhan: 'Gmail' }, { khoa: 'quyen', nhan: 'Quyền' }, { khoa: 'cho_nhan', nhan: 'Chờ nhận sở hữu' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true }]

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
      <BangDuLieu :cot="COT_YEU_CAU" :dong="tom.yeu_cau" khoa-dong="id" :nhan-dong="y => y.ma">
        <template #o-ma="{ dong }"><code>{{ dong.ma }}</code></template>
        <template #o-nguoi="{ dong }">
          <span class="font-medium">{{ dong.nguoi_gui || dong.tu }}</span>
          <div v-if="!dong.xac_thuc" class="text-xs text-[var(--ui-warning)]">
            Không xác thực được người gửi: chủ file yêu cầu trên Drive khác tên khai — chỉ từ chối được.</div>
        </template>
        <template #o-thao_tac="{ dong }">
          <div class="flex justify-end gap-1 whitespace-nowrap">
            <ConfirmPopover v-if="dong.xac_thuc" nhan-nut="Tạo và chia sẻ" xac-nhan="Xác nhận" :khoa="khoa"
                            :mo-ta="`Tạo ${dong.ma} (tên trên Drive &quot;${dong.ten}&quot;; đã có thì chỉ chia sẻ) bằng tài khoản kho và cấp cho ${dong.nguoi_gui} quyền sửa địa bàn và _he_thong, xem templates, chuan.`"
                            :hanh-dong="boc(() => api.post('/api/quan-tri-kho/yeu-cau-dia-ban/tao-chia-se', { id: dong.id }), bao)" />
            <ConfirmPopover nhan-nut="Từ chối" xac-nhan="Xác nhận" :khoa="khoa"
                            :mo-ta="`Không tạo ${dong.ma}; yêu cầu chuyển sang da_xu_ly/ với kết quả &quot;tu_choi&quot;.`"
                            :hanh-dong="boc(() => api.post('/api/quan-tri-kho/yeu-cau-dia-ban/tu-choi', { id: dong.id }), bao)" />
          </div>
        </template>
      </BangDuLieu>
    </div>

    <UAlert v-if="!tom.dia_ban.length" color="warning" variant="subtle"
            description="Kho chưa có địa bàn nào — tạo bằng nút Thêm xã / phường ở mục Xã / phường." />
    <template v-else>
      <div class="flex flex-col gap-2">
        <h2 class="font-semibold">Địa bàn trên kho</h2>
        <BangDuLieu :cot="COT_DIA_BAN" :dong="tom.dia_ban" khoa-dong="dia_ban" :nhan-dong="d => d.dia_ban"
                    :lop-dong="d => (d.dia_ban === diaBan ? 'gtdd-qt-dang-lam' : '')" @bam="d => { diaBan = d.dia_ban }">
          <template #o-dia_ban="{ dong }">
            <code>{{ dong.dia_ban }}</code>
            <UBadge v-if="dong.dia_ban === diaBan" label="Đang xem quyền" color="neutral" variant="subtle" size="sm" class="ml-2" />
          </template>
          <template #o-thao_tac="{ dong }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton v-if="dong.dia_ban !== diaBan" label="Quyền" :icon="bieuTuong('admin_panel_settings')" color="neutral" variant="outline" size="xs"
                       :aria-label="`Xem quyền của ${dong.dia_ban}`" @click="diaBan = dong.dia_ban" />
              <UButton label="Mở Drive" :icon="bieuTuong('open_in_new')" color="neutral" variant="ghost" size="xs" :to="dong.drive"
                       target="_blank" rel="noopener noreferrer" :aria-label="`Mở thư mục ${dong.dia_ban} trên Drive`" />
            </div>
          </template>
        </BangDuLieu>
      </div>

      <div class="flex flex-col gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <h2 class="min-w-0 flex-1 font-semibold">Ai có quyền với <code>{{ diaBan }}</code></h2>
          <UButton label="Thêm người" :icon="bieuTuong('add')" color="primary" size="sm" :disabled="khoa" @click="moThem = true" />
        </div>
        <UAlert v-if="quyen?.loi" color="error" variant="subtle" :description="quyen.loi" />
        <BangDuLieu :cot="COT_QUYEN" :dong="quyen?.dong ?? []" khoa-dong="gmail" :nhan-dong="q => q.gmail">
          <template #o-thao_tac="{ dong }">
            <div class="flex justify-end">
              <UButton v-if="quyen?.bo_duoc.includes(dong.gmail)" label="Bỏ quyền" :icon="bieuTuong('block')" color="neutral" variant="outline"
                       size="xs" :disabled="khoa" :aria-label="`Bỏ quyền của ${dong.gmail}`" @click="hoiBo(dong.gmail)" />
            </div>
          </template>
          <template #trong><UEmpty :icon="bieuTuong('inbox')" title="Chưa đọc được quyền của địa bàn này" variant="naked" size="sm" /></template>
        </BangDuLieu>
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
