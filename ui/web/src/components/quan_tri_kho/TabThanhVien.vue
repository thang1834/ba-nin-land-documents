<script setup lang="ts">
// Tab "👥 Địa bàn & thành viên" (07 mục 3, D.5–D.6, D.12–D.14, D.17, D.95): yêu cầu địa bàn mới của thành viên (Tạo và chia sẻ chỉ khi
// xác thực được người gửi; Từ chối), bảng địa bàn trên kho, quyền của địa bàn đang chọn, Thêm người / Bỏ quyền (có xác nhận). Dữ liệu
// thành viên ghi trên kho (mã, tên, máy, Gmail khai) chỉ hiện dạng văn bản.
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import BangChiDoc from '../chung/BangChiDoc.vue'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import { boc, type ThongBaoQT, type TomTatQT } from './kieu'

const props = defineProps<{ tom: TomTatQT; khoa: boolean; lanNap: number }>()
const emit = defineEmits<{ ketQua: [tb: ThongBaoQT[]] }>()
const bao = (tb: ThongBaoQT[]) => emit('ketQua', tb)

const diaBan = ref('')
const quyen = ref<{ dong: Record<string, unknown>[]; bo_duoc: string[]; loi: string } | null>(null)
const email = ref('')
const bo = ref('')
const boChung = ref(false)
const moBo = ref(false)
const dangBo = ref(false)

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
  if (!quyen.value!.bo_duoc.includes(bo.value)) bo.value = quyen.value!.bo_duoc[0] ?? ''
}
watch(() => [diaBan.value, props.lanNap], () => { void napQuyen() }, { immediate: true })

const dsDiaBan = computed(() => props.tom.dia_ban.map(d => d.dia_ban))
const emailGon = computed(() => email.value.trim())

const them = boc(async () => {
  const r = await api.post('/api/quan-tri-kho/them-nguoi', { dia_ban: diaBan.value, email: emailGon.value })
  await napQuyen()
  return r
}, bao)

async function boQuyen() {
  if (dangBo.value) return
  dangBo.value = true
  try {
    await boc(async () => {
      const r = await api.post('/api/quan-tri-kho/bo-quyen', { dia_ban: diaBan.value, email: bo.value, ca_chung: boChung.value })
      await napQuyen()
      return r
    }, bao)()
    moBo.value = false
  } finally {
    dangBo.value = false
  }
}

const COT_QUYEN = [{ khoa: 'gmail', nhan: 'Gmail' }, { khoa: 'quyen', nhan: 'Quyền' }, { khoa: 'cho_nhan', nhan: 'Chờ nhận sở hữu' }]
</script>

<template>
  <div class="flex flex-col gap-3">
    <div v-if="tom.yeu_cau.length" class="flex flex-col gap-2">
      <p class="text-sm"><strong>{{ tom.yeu_cau.length }} yêu cầu địa bàn mới</strong> của thành viên (hộp Thêm địa bàn → <em>Gửi yêu cầu
        cho quản trị</em>; file trong <code>_he_thong/yeu_cau/</code>). <em>Tạo và chia sẻ</em> = tạo thư mục trên kho bằng tài khoản kho
        rồi cấp trọn gói cho người gửi.</p>
      <div v-for="y in tom.yeu_cau" :key="y.id" class="flex flex-wrap items-center gap-2 border-b border-[var(--gtdd-vien)] pb-2 text-sm">
        <span class="min-w-0 flex-1">
          <code>{{ y.ma }}</code> — "{{ y.ten }}" cho <strong>{{ y.nguoi_gui || y.tu }}</strong> (máy {{ y.may }}, lúc {{ y.luc }})
          <span v-if="!y.xac_thuc"> — ⚠ không xác thực được người gửi: chủ file yêu cầu trên Drive khác tên khai, chỉ từ chối được</span>
        </span>
        <ConfirmPopover v-if="y.xac_thuc" nhan-nut="Tạo và chia sẻ" xac-nhan="Xác nhận" :khoa="khoa"
                        :mo-ta="`Tạo ${y.ma} (tên trên Drive &quot;${y.ten}&quot;; đã có thì chỉ chia sẻ) bằng tài khoản kho và cấp cho ${y.nguoi_gui} quyền sửa địa bàn và _he_thong, xem templates, chuan.`"
                        :hanh-dong="boc(() => api.post('/api/quan-tri-kho/yeu-cau-dia-ban/tao-chia-se', { id: y.id }), bao)" />
        <ConfirmPopover nhan-nut="Từ chối" xac-nhan="Xác nhận" :khoa="khoa"
                        :mo-ta="`Không tạo ${y.ma}; yêu cầu chuyển sang da_xu_ly/ với kết quả &quot;tu_choi&quot;.`"
                        :hanh-dong="boc(() => api.post('/api/quan-tri-kho/yeu-cau-dia-ban/tu-choi', { id: y.id }), bao)" />
      </div>
    </div>

    <UAlert v-if="!tom.dia_ban.length" color="warning" variant="subtle"
            description="Kho chưa có địa bàn nào — tạo bằng nút ＋ (Thêm địa bàn) ở trang Địa bàn làm việc." />
    <template v-else>
      <div class="gtdd-bang-db">
        <table>
          <thead><tr><th>Địa bàn</th><th>Tên trên Drive</th><th>Drive</th></tr></thead>
          <tbody>
            <tr v-for="d in tom.dia_ban" :key="d.dia_ban">
              <td>{{ d.dia_ban }}</td><td>{{ d.ten_drive }}</td>
              <td><a :href="d.drive" target="_blank" rel="noopener noreferrer" class="underline">Mở</a></td>
            </tr>
          </tbody>
        </table>
      </div>
      <UFormField label="Địa bàn" help="Xem ai có quyền với thư mục địa bàn này trên kho; thêm / bỏ người ở dưới." class="max-w-sm">
        <USelect v-model="diaBan" :items="dsDiaBan" class="w-full" />
      </UFormField>
      <p class="text-sm font-semibold">Ai có quyền với <code>{{ diaBan }}</code></p>
      <UAlert v-if="quyen?.loi" color="error" variant="subtle" :description="quyen.loi" />
      <BangChiDoc :cot="COT_QUYEN" :dong="quyen?.dong ?? []" />
      <!-- hai cột rộng bằng ô Địa bàn ở trên (max-w-sm = 24rem) để mép ô thẳng nhau trên màn hình rộng -->
      <div class="grid gap-4 md:grid-cols-[repeat(2,minmax(0,24rem))]">
        <div class="flex flex-col gap-2">
          <UFormField label="Gmail người làm mới"
                      help="Cấp trọn gói như kho_chia_se.py --them-nguoi: sửa địa bàn này và _he_thong, xem templates và chuan.">
            <UInput v-model="email" placeholder="ten@gmail.com" class="w-full" />
          </UFormField>
          <div>
            <ConfirmPopover nhan-nut="Thêm người" xac-nhan="Xác nhận" :khoa="!emailGon || khoa"
                            :mo-ta="`Sẽ cấp cho ${emailGon || '…'}: quyền sửa ${diaBan} và _he_thong, quyền xem templates và chuan. Nhớ thêm Gmail này vào Test users của app Google.`"
                            :hanh-dong="them" />
          </div>
        </div>
        <div class="flex flex-col gap-2">
          <UFormField v-if="quyen?.bo_duoc.length" label="Người cần bỏ quyền"
                      help="Chỉ bỏ quyền trên địa bàn đang chọn; tích ô trong hộp xác nhận để bỏ cả ở thư mục chung.">
            <USelect v-model="bo" :items="quyen.bo_duoc" class="w-full" />
          </UFormField>
          <div>
            <UPopover v-model:open="moBo">
              <UButton label="Bỏ quyền" color="neutral" variant="outline" :disabled="!bo || khoa" />
              <template #content>
                <div class="flex max-w-sm flex-col gap-3 p-3">
                  <UAlert color="warning" variant="subtle"
                          description="Trước khi bỏ quyền người nghỉ: bấm Chạy ngay ở tab Việc nền để file người đó tạo đã về kho — file họ chưa đề nghị chuyển vẫn thuộc Gmail của họ sau khi bỏ quyền." />
                  <UCheckbox v-model="boChung" label="Bỏ cả quyền ở thư mục chung _he_thong, templates, chuan (người này không còn địa bàn nào)" />
                  <p class="text-sm">Sẽ bỏ quyền của <strong>{{ bo }}</strong> với <code>{{ diaBan }}</code>{{ boChung ? ' và các thư mục chung.' : '.' }}</p>
                  <UButton label="Xác nhận" color="primary" :loading="dangBo" :disabled="dangBo" @click="boQuyen" />
                </div>
              </template>
            </UPopover>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.gtdd-bang-db { overflow: auto; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th { background: var(--gtdd-nen-phu); text-align: left; font-weight: 500; padding: 6px 10px; }
td { padding: 5px 10px; border-top: 1px solid #f0f0f0; }
</style>
