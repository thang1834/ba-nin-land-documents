<script setup lang="ts">
// Trang Hỏi đáp (url `huong_dan` giữ nguyên — 07 D.90). Máy chủ: ui/api/routers/huong_dan.py; nội dung: ui/core/huong_dan.py.
// Ô Tìm câu hỏi lọc ở máy chủ bằng đúng tim_hoi_dap (gõ tới đâu lọc tới đó, trễ ngắn, bỏ kết quả về muộn); mỗi câu một khối gập, đóng
// sẵn, đang tìm thì mở sẵn câu khớp — đặt lại mỗi lần chuỗi tìm đổi (07 B.31). Hướng dẫn chi tiết: ô Mục (Toàn bộ + 9 mục), nạp lại
// khi ngữ cảnh đổi (mục 3 chèn địa bàn đang chọn). Trang mở được khi chưa chọn địa bàn / chưa đăng nhập kho (07 D.55).
import { computed, ref, watch } from 'vue'
import { api, LoiApi } from '../api/client'
import { trangThai } from '../api/trang-thai'
import HopThongBao from '../components/chung/HopThongBao.vue'
import SafeMarkdown from '../components/chung/SafeMarkdown.vue'

interface Cau { cau_hoi: string; tra_loi: string }
interface CauHoi { tim: string; mo_dau: string; so_cau: number; nhom: { ten: string; cau: Cau[] }[] }
interface Muc { khoa: string; tieu_de: string; markdown: string }

const TOAN_BO = 'Toàn bộ hướng dẫn'
const tim = ref('')
const kq = ref<CauHoi | null>(null)
const mo = ref<Record<string, boolean>>({})
const loi = ref('')                                  // lỗi nạp câu hỏi
const loiHd = ref('')                                // lỗi nạp Hướng dẫn chi tiết (riêng: lỗi bên này không bị bên kia xóa)
const muc = ref<Muc[]>([])
const chon = ref(TOAN_BO)
const moHuongDan = ref(false)
let lan = 0
let hen: ReturnType<typeof setTimeout> | undefined

async function napCauHoi() {
  const so = ++lan
  try {
    const d = await api.get<CauHoi>('/api/hoi-dap/cau-hoi', { tim: tim.value.trim() })
    if (so !== lan) return                                   // kết quả của lần gõ cũ về muộn
    kq.value = d
    loi.value = ''
    mo.value = Object.fromEntries(d.nhom.flatMap(n => n.cau.map(c => [c.cau_hoi, !!d.tim])))
  } catch (e) {
    if (so === lan) loi.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(tim, () => {
  clearTimeout(hen)
  hen = setTimeout(() => { void napCauHoi() }, 150)
})

async function napHuongDan() {
  try {
    muc.value = (await api.get<{ muc: Muc[] }>('/api/hoi-dap/huong-dan')).muc
    loiHd.value = ''
  } catch (e) {
    loiHd.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(() => trangThai.lanDoiNguCanh, () => { void napCauHoi(); void napHuongDan() }, { immediate: true })

const luaChonMuc = computed(() => [TOAN_BO, ...muc.value.map(m => m.tieu_de)])
const noiDung = computed(() => chon.value === TOAN_BO ? muc.value.map(m => m.markdown).join('\n\n')
  : muc.value.find(m => m.tieu_de === chon.value)?.markdown ?? '')
const timGon = computed(() => kq.value?.tim ?? '')
</script>

<template>
  <div class="flex flex-col gap-4">
    <HopThongBao v-if="loi" muc="error" :cau="loi" />

    <!-- gốc trang kín bề rộng như mọi trang; cột chữ (ô tìm, câu hỏi, hướng dẫn) giới hạn max-w-4xl để dòng chữ dễ đọc -->
    <div class="flex w-full max-w-4xl flex-col gap-4">
      <label class="flex flex-col gap-1 text-sm" title="Lọc theo chữ trong câu hỏi và câu trả lời; không phân biệt hoa thường, có dấu hay không">
        Tìm câu hỏi
        <UInput v-model="tim" placeholder="Gõ vài chữ của câu hỏi hoặc câu trả lời, không cần dấu — ví dụ: ep chay lai, khoa, ban do"
                class="w-full" />
      </label>

      <template v-if="kq">
        <div class="text-sm text-[var(--gtdd-chu-phu)]">
          <template v-if="!timGon"><SafeMarkdown :nguon="kq.mo_dau" class="gtdd-chu-thich" /></template>
          <template v-else-if="kq.so_cau">{{ kq.so_cau }} câu khớp "{{ timGon }}"</template>
          <template v-else>Không có câu nào khớp "{{ timGon }}" — thử ít chữ hơn.</template>
        </div>
        <section v-for="n in kq.nhom" :key="n.ten" class="flex flex-col gap-1">
          <h2 class="text-lg font-semibold">{{ n.ten }}</h2>
          <UCollapsible v-for="c in n.cau" :key="c.cau_hoi" v-model:open="mo[c.cau_hoi]" class="gtdd-cau">
            <UButton :label="c.cau_hoi" color="neutral" variant="ghost" block class="justify-between text-left whitespace-normal"
                     trailing-icon="material-symbols-light:expand-more" />
            <template #content>
              <div class="px-3 pb-3"><SafeMarkdown :nguon="c.tra_loi" /></div>
            </template>
          </UCollapsible>
        </section>
      </template>

      <USeparator class="my-2" />

      <UCollapsible v-model:open="moHuongDan">
        <UButton label="📖 Hướng dẫn chi tiết — nghiệp vụ Scan OCR và rà soát" color="neutral" variant="ghost" block
                 class="justify-between" trailing-icon="material-symbols-light:expand-more" />
        <template #content>
          <div class="flex flex-col gap-3 pt-2">
            <label class="flex w-full max-w-md flex-col gap-1 text-sm" title='Chọn một mục để xem riêng, hoặc "Toàn bộ hướng dẫn" để xem hết'>
              Mục
              <USelect v-model="chon" :items="luaChonMuc" class="w-full" />
            </label>
            <HopThongBao v-if="loiHd" muc="error" :cau="loiHd" />
            <SafeMarkdown :nguon="noiDung" />
          </div>
        </template>
      </UCollapsible>
    </div>
  </div>
</template>

<style scoped>
.gtdd-cau { border-bottom: 1px solid var(--gtdd-vien); }
.gtdd-chu-thich :deep(p) { margin: 0; }
</style>
