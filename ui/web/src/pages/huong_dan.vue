<script setup lang="ts">
// Trang Hướng dẫn & Hỏi đáp (url `huong_dan` giữ nguyên — 07 D.90). Máy chủ: ui/api/routers/huong_dan.py; nội dung: ui/core/huong_dan.py.
// Hai tab (11/11/2026, viết lại cho dễ đọc): **Hướng dẫn chi tiết** — mục lục bên trái (các mục của huong_dan.MUC), nội dung mục đang
// chọn bên phải, nút mục trước / mục sau ở cuối; mở thẳng một mục bằng `?muc=<khóa>` (ví dụ huong_dan?muc=buoc_5); tab và mục đang xem
// nhớ trong trình duyệt. **Hỏi đáp** — ô Tìm lọc ở máy chủ bằng đúng tim_hoi_dap (gõ tới đâu lọc tới đó, trễ ngắn, bỏ kết quả về muộn);
// mỗi câu một khối gập, đóng sẵn, đang tìm thì mở sẵn câu khớp; nút Mở hết / Thu hết. Nạp lại khi ngữ cảnh đổi (mục 3 chèn địa bàn
// đang chọn). Trang mở được khi chưa chọn địa bàn / chưa đăng nhập kho (07 D.55).
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, LoiApi } from '../api/client'
import { trangThai } from '../api/trang-thai'
import HopThongBao from '../components/chung/HopThongBao.vue'
import SafeMarkdown from '../components/chung/SafeMarkdown.vue'

interface Cau { cau_hoi: string; tra_loi: string }
interface CauHoi { tim: string; mo_dau: string; so_cau: number; nhom: { ten: string; cau: Cau[] }[] }
interface Muc { khoa: string; tieu_de: string; markdown: string }

const TABS = [
  { label: '📖 Hướng dẫn chi tiết', value: 'huong_dan', slot: 'huong_dan' as const },
  { label: '❓ Hỏi đáp', value: 'hoi_dap', slot: 'hoi_dap' as const },
]
const KHOA_TAB = 'gtdd.huong_dan.tab'
const KHOA_MUC = 'gtdd.huong_dan.muc'
const TOAN_BO = '__toan_bo__'

function nho(khoa: string): string {
  try { return localStorage.getItem(khoa) ?? '' } catch { return '' }
}
function ghiNho(khoa: string, gia_tri: string) {
  try { localStorage.setItem(khoa, gia_tri) } catch { /* trình duyệt chặn lưu: bỏ qua */ }
}

const route = useRoute()
const tab = ref(TABS.some(t => t.value === nho(KHOA_TAB)) ? nho(KHOA_TAB) : 'huong_dan')
watch(tab, v => ghiNho(KHOA_TAB, v))

// ---------------------------------------------------------------- Hướng dẫn chi tiết
const muc = ref<Muc[]>([])
const chon = ref(nho(KHOA_MUC) || TOAN_BO)
const loiHd = ref('')                                // lỗi nạp Hướng dẫn chi tiết (riêng: lỗi bên này không bị bên kia xóa)
const noiDungRef = ref<HTMLElement | null>(null)

async function napHuongDan() {
  try {
    muc.value = (await api.get<{ muc: Muc[] }>('/api/hoi-dap/huong-dan')).muc
    loiHd.value = ''
    const theoUrl = typeof route.query.muc === 'string' ? route.query.muc : ''
    if (theoUrl && muc.value.some(m => m.khoa === theoUrl)) { chon.value = theoUrl; tab.value = 'huong_dan' }
    else if (chon.value !== TOAN_BO && !muc.value.some(m => m.khoa === chon.value)) chon.value = TOAN_BO
  } catch (e) {
    loiHd.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(chon, v => {
  ghiNho(KHOA_MUC, v)
  noiDungRef.value?.scrollIntoView({ block: 'start', behavior: 'smooth' })
})

const viTri = computed(() => muc.value.findIndex(m => m.khoa === chon.value))
const mucTruoc = computed(() => viTri.value > 0 ? muc.value[viTri.value - 1] : null)
const mucSau = computed(() => viTri.value >= 0 && viTri.value < muc.value.length - 1 ? muc.value[viTri.value + 1] : null)
const noiDung = computed(() => chon.value === TOAN_BO ? muc.value.map(m => m.markdown).join('\n\n')
  : muc.value.find(m => m.khoa === chon.value)?.markdown ?? '')
/** Tên mục không số ('4. Chạy Bước 4' → 'Chạy Bước 4') cho nút mục trước / sau; mục lục giữ số. */
function tenNgan(m: Muc) { return m.tieu_de.replace(/^\d+[a-z]?\.\s*/, '') }

// ---------------------------------------------------------------- Hỏi đáp
const tim = ref('')
const kq = ref<CauHoi | null>(null)
const mo = ref<Record<string, boolean>>({})
const loi = ref('')                                  // lỗi nạp câu hỏi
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
function moHet(gia_tri: boolean) {
  mo.value = Object.fromEntries(Object.keys(mo.value).map(k => [k, gia_tri]))
}
const timGon = computed(() => kq.value?.tim ?? '')
const coCauDangDong = computed(() => Object.values(mo.value).some(v => !v))

watch(() => trangThai.lanDoiNguCanh, () => { void napCauHoi(); void napHuongDan() }, { immediate: true })
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- gốc trang kín bề rộng như mọi trang (PR #178); mục lục + nội dung giới hạn max-w-6xl, cột Hỏi đáp max-w-4xl để dòng chữ dễ đọc -->
    <UTabs v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full">
      <!-- ===================== Hướng dẫn chi tiết -->
      <template #huong_dan>
        <div class="grid w-full max-w-6xl grid-cols-1 gap-5 pt-3 lg:grid-cols-[240px_minmax(0,1fr)]">
          <nav class="flex flex-col gap-0.5 lg:sticky lg:top-4 lg:self-start" aria-label="Mục lục hướng dẫn">
            <div class="mb-1 text-xs font-medium uppercase tracking-wide text-[var(--gtdd-chu-phu)]">Mục lục</div>
            <button type="button" class="gtdd-muc" :class="{ 'gtdd-muc-chon': chon === TOAN_BO }" @click="chon = TOAN_BO">
              Toàn bộ hướng dẫn
            </button>
            <button v-for="m in muc" :key="m.khoa" type="button" class="gtdd-muc" :class="{ 'gtdd-muc-chon': chon === m.khoa }"
                    :title="m.tieu_de" @click="chon = m.khoa">
              {{ m.tieu_de }}
            </button>
          </nav>
          <div ref="noiDungRef" class="flex min-w-0 flex-col gap-3 scroll-mt-4">
            <HopThongBao v-if="loiHd" muc="error" :cau="loiHd" />
            <p v-else-if="!muc.length" class="text-sm text-[var(--gtdd-chu-phu)]">Đang nạp hướng dẫn…</p>
            <SafeMarkdown :nguon="noiDung" />
            <div v-if="chon !== TOAN_BO && muc.length" class="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--gtdd-vien)] pt-3">
              <UButton v-if="mucTruoc" :label="'← ' + tenNgan(mucTruoc)" color="neutral" variant="ghost" @click="chon = mucTruoc.khoa" />
              <span v-else />
              <UButton v-if="mucSau" :label="tenNgan(mucSau) + ' →'" color="neutral" variant="ghost" @click="chon = mucSau.khoa" />
              <UButton v-else label="Toàn bộ hướng dẫn" color="neutral" variant="ghost" @click="chon = TOAN_BO" />
            </div>
          </div>
        </div>
      </template>

      <!-- ===================== Hỏi đáp -->
      <template #hoi_dap>
        <div class="flex max-w-4xl flex-col gap-4 pt-3">
          <HopThongBao v-if="loi" muc="error" :cau="loi" />
          <label class="flex flex-col gap-1 text-sm" title="Lọc theo chữ trong câu hỏi và câu trả lời; không phân biệt hoa thường, có dấu hay không">
            Tìm câu hỏi
            <UInput v-model="tim" placeholder="Gõ vài chữ của câu hỏi hoặc câu trả lời, không cần dấu — ví dụ: ep chay lai, khoa, ban do"
                    class="w-full" />
          </label>

          <template v-if="kq">
            <div class="flex flex-wrap items-center justify-between gap-2 text-sm text-[var(--gtdd-chu-phu)]">
              <div>
                <template v-if="!timGon"><SafeMarkdown :nguon="kq.mo_dau" class="gtdd-chu-thich" /></template>
                <template v-else-if="kq.so_cau">{{ kq.so_cau }} câu khớp "{{ timGon }}"</template>
                <template v-else>Không có câu nào khớp "{{ timGon }}" — thử ít chữ hơn.</template>
              </div>
              <UButton v-if="kq.so_cau && coCauDangDong" label="Mở hết" color="neutral" variant="ghost" size="xs" @click="moHet(true)" />
              <UButton v-else-if="kq.so_cau" label="Thu hết" color="neutral" variant="ghost" size="xs" @click="moHet(false)" />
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
        </div>
      </template>
    </UTabs>
  </div>
</template>

<style scoped>
.gtdd-cau { border-bottom: 1px solid var(--gtdd-vien); }
.gtdd-chu-thich :deep(p) { margin: 0; }
.gtdd-muc {
  text-align: left; font-size: 14px; padding: 6px 10px; border-radius: 9999px; color: var(--gtdd-chu-phu);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.gtdd-muc:hover { background: var(--gtdd-nen-phu); color: inherit; }
.gtdd-muc-chon { background: var(--gtdd-nen-phu); color: inherit; font-weight: 500; }
@media (max-width: 1023px) {
  nav[aria-label] { flex-direction: row; flex-wrap: wrap; }
  nav[aria-label] > div { width: 100%; }
}
</style>
