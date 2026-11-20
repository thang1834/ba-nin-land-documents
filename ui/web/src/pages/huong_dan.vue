<script setup lang="ts">
// Trang Hướng dẫn & Hỏi đáp (url `huong_dan` giữ nguyên — 07 D.90). Máy chủ: ui/api/routers/huong_dan.py; nội dung: ui/core/huong_dan.py.
// Bản web / app Bá Nin 0.7.0: nội dung lấy từ máy chủ trung tâm (api/hoi-dap.ts) — mục Bản web đứng đầu, không phần thư mục trên máy / kho Drive.
// Hai tab (11/11/2026, viết lại cho dễ đọc): **Hướng dẫn chi tiết** — mục lục bên trái (các mục của huong_dan.MUC), nội dung mục đang
// chọn bên phải, nút mục trước / mục sau ở cuối; mở thẳng một mục bằng `?muc=<khóa>` (ví dụ huong_dan?muc=buoc_5); tab và mục đang xem
// nhớ trong trình duyệt. **Hỏi đáp** — ô Tìm lọc ở máy chủ bằng đúng tim_hoi_dap (gõ tới đâu lọc tới đó, trễ ngắn, bỏ kết quả về muộn);
// mỗi nhóm một UAccordion (Nuxt UI), mỗi câu một mục gập, đóng sẵn, đang tìm thì mở sẵn câu khớp; nút Mở hết / Thu hết; không câu nào
// khớp → UEmpty + nút Xóa ô tìm. Đầu tab Hỏi đáp: nút Mở bảng phím tắt (hộp Phím tắt chung — api/phim-trang.moHopPhim, 19/11/2026). `?nhom=<tên nhóm>` mở tab Hỏi đáp, mở sẵn các câu của nhóm đó và cuộn tới. Đang nạp: khung chờ
// USkeleton. Nạp lại khi ngữ cảnh đổi (mục 3 chèn địa bàn đang chọn). Trang mở được khi chưa chọn địa bàn / chưa đăng nhập kho (07 D.55).
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { LoiApi } from '../api/client'
import { layHoiDap as lay } from '../api/hoi-dap'
import { moHopPhim } from '../api/phim-trang'
import { bieuTuong } from '../bieu-tuong'
import { trangThai } from '../api/trang-thai'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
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
    muc.value = (await lay<{ muc: Muc[] }>('huong-dan')).muc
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
const mo = ref<string[]>([])                         // các câu đang mở (giá trị mục của UAccordion = nguyên câu hỏi)
const loi = ref('')                                  // lỗi nạp câu hỏi
let lan = 0
let hen: ReturnType<typeof setTimeout> | undefined
// `?nhom=<tên nhóm>` (13/11/2026, nút ? trang Rà soát OCR dẫn tới): mở tab Hỏi đáp, mở sẵn mọi câu của nhóm đó và cuộn tới — một lần
let nhomTheoUrl = typeof route.query.nhom === 'string' ? route.query.nhom : ''
if (nhomTheoUrl) tab.value = 'hoi_dap'

async function napCauHoi() {
  const so = ++lan
  try {
    const d = await lay<CauHoi>('cau-hoi', { tim: tim.value.trim() })
    if (so !== lan) return                                   // kết quả của lần gõ cũ về muộn
    kq.value = d
    loi.value = ''
    mo.value = d.tim ? d.nhom.flatMap(n => n.cau.map(c => c.cau_hoi)) : []
    const n = nhomTheoUrl && !d.tim ? d.nhom.find(x => x.ten === nhomTheoUrl) : undefined
    nhomTheoUrl = ''
    if (n) {
      mo.value = n.cau.map(c => c.cau_hoi)
      await nextTick()
      document.getElementById(`nhom-${n.ten}`)?.scrollIntoView({ block: 'start' })
    }
  } catch (e) {
    if (so === lan) loi.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(tim, () => {
  clearTimeout(hen)
  hen = setTimeout(() => { void napCauHoi() }, 150)
})
function moHet(gia_tri: boolean) {
  mo.value = gia_tri ? (kq.value?.nhom ?? []).flatMap(n => n.cau.map(c => c.cau_hoi)) : []
}
const timGon = computed(() => kq.value?.tim ?? '')
const coCauDangDong = computed(() => mo.value.length < (kq.value?.so_cau ?? 0))
const nhomGap = computed(() => (kq.value?.nhom ?? []).map(n => ({ ten: n.ten,
  muc: n.cau.map(c => ({ label: c.cau_hoi, value: c.cau_hoi, tra_loi: c.tra_loi })) })))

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
            <KhungCho v-else-if="!muc.length" kieu="chu" :dong="10" cau="Đang nạp hướng dẫn…" />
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
          <!-- 19/11/2026: hộp Phím tắt mở từ đây (nút bàn phím ở hàng đầu trang đã bỏ); câu "Xem phím tắt ở đâu?" ở nhóm Chung -->
          <UButton label="Mở bảng phím tắt" :icon="bieuTuong('keyboard')" color="neutral" variant="outline" class="self-start"
                   @click="moHopPhim = true">
            <template #trailing><UKbd value="?" size="sm" /></template>
          </UButton>
          <label class="flex flex-col gap-1 text-sm">
            Tìm câu hỏi
            <UInput v-model="tim" placeholder="Gõ vài chữ, không cần dấu"
                    class="w-full" />
          </label>

          <template v-if="kq">
            <UEmpty v-if="timGon && !kq.so_cau" icon="material-symbols-light:search-off" variant="naked"
                    :title="`Không có câu nào khớp &quot;${timGon}&quot;`" description="Thử gõ ít chữ hơn.">
              <template #actions><UButton label="Xóa ô tìm" color="neutral" variant="outline" @click="tim = ''" /></template>
            </UEmpty>
            <div v-else class="flex flex-wrap items-center justify-between gap-2 text-sm text-[var(--gtdd-chu-phu)]">
              <div>
                <template v-if="!timGon"><SafeMarkdown :nguon="kq.mo_dau" class="gtdd-chu-thich" /></template>
                <template v-else>{{ kq.so_cau }} câu khớp "{{ timGon }}"</template>
              </div>
              <UButton v-if="kq.so_cau && coCauDangDong" label="Mở hết" color="neutral" variant="ghost" size="xs" @click="moHet(true)" />
              <UButton v-else-if="kq.so_cau" label="Thu hết" color="neutral" variant="ghost" size="xs" @click="moHet(false)" />
            </div>
            <section v-for="n in nhomGap" :id="`nhom-${n.ten}`" :key="n.ten" class="flex scroll-mt-4 flex-col">
              <h2 class="text-lg font-semibold">{{ n.ten }}</h2>
              <UAccordion v-model="mo" :items="n.muc" type="multiple" :ui="{ trigger: 'py-2.5', label: 'font-normal' }">
                <template #body="{ item }"><SafeMarkdown :nguon="item.tra_loi" /></template>
              </UAccordion>
            </section>
          </template>
          <KhungCho v-else-if="!loi" kieu="chu" :dong="10" cau="Đang nạp câu hỏi…" />
        </div>
      </template>
    </UTabs>
  </div>
</template>

<style scoped>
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
