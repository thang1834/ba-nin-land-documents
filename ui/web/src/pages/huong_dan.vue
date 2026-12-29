<script setup lang="ts">
// Trang Hướng dẫn & Hỏi đáp (url `huong_dan` giữ nguyên — 07 D.90). Máy chủ trung tâm: trung_tam/routers/hoi_dap.py (api/hoi-dap.ts); nội dung: ui/core/huong_dan.py.
// Bản web / app Bá Nin 0.7.0: nội dung lấy từ máy chủ trung tâm (api/hoi-dap.ts) — mục Bản web đứng đầu, không phần thư mục trên máy.
// Hai tab, cùng bố cục cột trái dính + nội dung (28/11/2026 — người dùng: "cải thiện ui ux phần này"; dưới `lg` cột trái thành một hàng
// viên thuốc cuộn ngang, dính đầu trang):
// **Hướng dẫn chi tiết** — mục lục bên trái (các mục của huong_dan.SECTIONS), nội dung mục đang chọn bên phải, nút mục trước / mục sau ở
// cuối; mở thẳng một mục bằng `?muc=<khóa>` (ví dụ huong_dan?muc=buoc_5); tab và mục đang xem nhớ trong trình duyệt.
// **Hỏi đáp** — nạp mọi câu một lần rồi lọc ngay trên trang (components/huong_dan/hoi-dap.ts, cùng luật với tim_hoi_dap của máy chủ):
// ô tìm lớn ở đầu (phím `/` đưa con trỏ vào, Esc xóa), chữ khớp tô vàng ở câu hỏi và câu trả lời, câu đang đóng hiện đoạn trích có chữ
// khớp; cột trái là các nhóm kèm số câu (bấm = chỉ xem nhóm đó); mỗi nhóm một UAccordion (Nuxt UI), mỗi câu một mục gập, đóng sẵn — đang
// tìm mà còn không quá 3 câu thì mở sẵn; nút Mở hết / Thu hết; không câu nào khớp → UEmpty + nút Xóa ô tìm. Mỗi câu có liên kết riêng
// `huong_dan#<mã>` (nút Chép liên kết cuối câu trả lời; mở liên kết → mở đúng câu, cuộn tới). Nút Mở bảng phím tắt cạnh ô tìm (hộp Phím
// tắt chung — api/phim-trang.moHopPhim, 19/11/2026). `?nhom=<tên nhóm>` mở tab Hỏi đáp, chọn nhóm đó và mở sẵn các câu của nhóm. Đang
// nạp: khung chờ USkeleton. Nạp lại khi ngữ cảnh đổi (mục 3 chèn địa bàn đang chọn). Trang mở được khi chưa chọn địa bàn (07 D.55).
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { defineShortcuts } from '@nuxt/ui/composables'
import { LoiApi } from '../api/client'
import { layHoiDap as lay } from '../api/hoi-dap'
import { moHopPhim, usePhimTrang } from '../api/phim-trang'
import { PHIM_CHUNG_K, PHIM_HUONG_DAN } from '../api/bang-phim'
import { thongBao } from '../api/thong-bao'
import { chu } from '../ngon-ngu'
import { DONG_CHO_10 } from '../gioi-han'
import { bieuTuong } from '../bieu-tuong'
import { trangThai } from '../api/trang-thai'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import SafeMarkdown from '../components/chung/SafeMarkdown.vue'
import ChuTo from '../components/huong_dan/ChuTo.vue'
import { locNhom, neoCau, timTheoNeo, trichDoan, tuTim, type Nhom } from '../components/huong_dan/hoi-dap'
import { TRE_XOA_DAU_CHEP_NEO_MS } from '../thoi-gian'

interface CauHoi { mo_dau: string; nhom: Nhom[] }
interface Muc { khoa: string; tieu_de: string; markdown: string }

const TABS = computed(() => [
  { label: chu('hd.tab_huong_dan'), value: 'huong_dan', slot: 'huong_dan' as const },
  { label: chu('hd.tab_hoi_dap'), value: 'hoi_dap', slot: 'hoi_dap' as const },
])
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
const router = useRouter()
const tab = ref(TABS.value.some(t => t.value === nho(KHOA_TAB)) ? nho(KHOA_TAB) : 'huong_dan')
watch(tab, v => ghiNho(KHOA_TAB, v))

/** Kiểu một mục của cột trái (mục lục / nhóm câu hỏi): viên thuốc, mục đang chọn nền xám. */
function kieuMuc(dangChon: boolean) {
  return { color: 'neutral' as const, variant: dangChon ? 'soft' as const : 'ghost' as const, class: 'gtdd-muc',
    'aria-current': dangChon ? 'true' as const : undefined, ui: { label: 'lg:whitespace-normal' } }
}
/** Hàng viên thuốc cuộn ngang (màn hẹp): đưa mục đang chọn vào tầm nhìn. */
function hienMucChon(nav: HTMLElement | null) {
  const el = nav?.querySelector<HTMLElement>('[aria-current]')
  // chỉ cuộn ngang trong hàng (không scrollIntoView: nó cuộn cả trang, giẫm lên lần cuộn tới đầu nội dung)
  if (nav && el && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = el.offsetLeft - (nav.clientWidth - el.offsetWidth) / 2
}
/** Đổi mục / nhóm khi đã cuộn quá đầu nội dung: đưa đầu nội dung về lại tầm nhìn. */
function veDau(el: HTMLElement | null) {
  if (el && el.getBoundingClientRect().top < 0) el.scrollIntoView({ block: 'start', behavior: 'smooth' })
}

// ---------------------------------------------------------------- Hướng dẫn chi tiết
const muc = ref<Muc[]>([])
const chon = ref(nho(KHOA_MUC) || TOAN_BO)
const loiHd = ref('')                                // lỗi nạp Hướng dẫn chi tiết (riêng: lỗi bên này không bị bên kia xóa)
const noiDungRef = ref<HTMLElement | null>(null)
const navMucRef = ref<HTMLElement | null>(null)

async function napHuongDan() {
  try {
    muc.value = (await lay<{ muc: Muc[] }>('huong-dan')).muc
    loiHd.value = ''
    const theoUrl = typeof route.query.muc === 'string' ? route.query.muc : ''
    if (theoUrl && muc.value.some(m => m.khoa === theoUrl)) { chon.value = theoUrl; tab.value = 'huong_dan' }
    else if (chon.value !== TOAN_BO && !muc.value.some(m => m.khoa === chon.value)) chon.value = TOAN_BO
    void nextTick(() => hienMucChon(navMucRef.value))
  } catch (e) {
    loiHd.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(chon, v => {
  ghiNho(KHOA_MUC, v)
  noiDungRef.value?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  void nextTick(() => hienMucChon(navMucRef.value))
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
const tatCa = ref<CauHoi | null>(null)               // mọi câu (nạp một lần, lọc trên trang)
const nhomChon = ref('')                             // tên nhóm đang xem; '' = mọi nhóm
const mo = ref<string[]>([])                         // các câu đang mở (giá trị mục của UAccordion = nguyên câu hỏi)
const loi = ref('')                                  // lỗi nạp câu hỏi
const oTim = ref<{ inputRef: HTMLInputElement | null } | null>(null)
const dsRef = ref<HTMLElement | null>(null)
const navNhomRef = ref<HTMLElement | null>(null)
const neoDen = ref('')                               // câu vừa mở bằng liên kết #… (nháy nền một lần)
const neoVuaChep = ref('')                           // câu vừa chép liên kết (nút ghi Đã chép liên kết trong chốc lát)
// `?nhom=<tên nhóm>` (13/11/2026, nút ? trang Rà soát OCR dẫn tới): mở tab Hỏi đáp, chọn nhóm đó và mở sẵn mọi câu của nhóm — một lần
let nhomTheoUrl = typeof route.query.nhom === 'string' ? route.query.nhom : ''
if (nhomTheoUrl) tab.value = 'hoi_dap'
let lanDau = true

const dem = (ds: Nhom[]) => ds.reduce((s, n) => s + n.cau.length, 0)
const tu = computed(() => tuTim(tim.value))
const khop = computed(() => locNhom(tatCa.value?.nhom ?? [], tu.value))              // nhóm còn câu khớp ô tìm
const hien = computed(() => nhomChon.value ? khop.value.filter(n => n.ten === nhomChon.value) : khop.value)
const soKhop = computed(() => dem(khop.value))
const soHien = computed(() => dem(hien.value))
const cauHien = computed(() => hien.value.flatMap(n => n.cau.map(c => c.cau_hoi)))
const coCauDangDong = computed(() => cauHien.value.some(c => !mo.value.includes(c)))
const nhomNav = computed(() => [{ ten: '', nhan: chu('qtto.loc_tat_ca'), so: soKhop.value },
  ...(tatCa.value?.nhom ?? []).map(n => ({ ten: n.ten, nhan: n.ten, so: khop.value.find(k => k.ten === n.ten)?.cau.length ?? 0 }))])
const nhomGap = computed(() => hien.value.map(n => ({ ten: n.ten,
  muc: n.cau.map(c => ({ label: c.cau_hoi, value: c.cau_hoi, tra_loi: c.tra_loi, neo: neoCau(c.cau_hoi), trich: trichDoan(c.tra_loi, tu.value) })) })))

async function napCauHoi() {
  try {
    tatCa.value = await lay<CauHoi>('cau-hoi', { tim: '' })
    loi.value = ''
    if (!lanDau) return
    lanDau = false
    const n = tatCa.value.nhom.find(x => x.ten === nhomTheoUrl)
    nhomTheoUrl = ''
    if (n) {
      nhomChon.value = n.ten
      mo.value = n.cau.map(c => c.cau_hoi)
    }
    void moTheoNeo()
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : ''
  }
}
// gõ tìm: còn ít câu (≤ 3) thì mở sẵn, nhiều hơn thì để đóng — mỗi câu hiện đoạn trích có chữ khớp cho dễ lướt
watch(() => tu.value.join(' '), () => { mo.value = tu.value.length && soHien.value <= 3 ? cauHien.value : [] })
function moHet(gia_tri: boolean) {
  mo.value = gia_tri ? cauHien.value : []
}
function xoaTim() {
  tim.value = ''
  oTim.value?.inputRef?.focus()
}
function chonNhom(ten: string) {
  nhomChon.value = ten
  void nextTick(() => veDau(dsRef.value))
}
watch(nhomChon, () => { void nextTick(() => hienMucChon(navNhomRef.value)) })

/** Liên kết `huong_dan#<mã câu>`: sang tab Hỏi đáp, bỏ lọc, mở đúng câu đó và cuộn tới. */
async function moTheoNeo() {
  const cau = tatCa.value ? timTheoNeo(tatCa.value.nhom, route.hash) : null
  if (!cau) return
  tab.value = 'hoi_dap'
  tim.value = ''
  nhomChon.value = ''
  await nextTick()                                     // sau khi ô tìm đổi (đóng các câu đang mở vì tìm)
  if (!mo.value.includes(cau.cau_hoi)) mo.value = [...mo.value, cau.cau_hoi]
  neoDen.value = neoCau(cau.cau_hoi)
  await nextTick()
  document.getElementById(neoDen.value)?.scrollIntoView({ block: 'start' })
}
watch(() => route.hash, () => { void moTheoNeo() })

function chepLienKet(neo: string) {
  const url = new URL(router.resolve({ path: '/huong_dan', hash: `#${neo}` }).href, location.origin).href
  // chép được thì chỉ đổi chữ nút trong chốc lát, không báo nổi (19/11/2026: "tắt bớt toast không cần thiết"); không chép được mới báo
  const bao = (ok: boolean) => {
    if (ok) { neoVuaChep.value = neo; setTimeout(() => { if (neoVuaChep.value === neo) neoVuaChep.value = '' }, TRE_XOA_DAU_CHEP_NEO_MS) }
    else thongBao(chu('hd.khong_chep_duoc', { url }), 'warning', 8)
  }
  if (!navigator.clipboard?.writeText) { bao(false); return }
  navigator.clipboard.writeText(url).then(() => bao(true), () => bao(false))
}

async function vaoOTim() {
  tab.value = 'hoi_dap'
  for (let i = 0; i < 5; i++) {                        // vừa đổi tab: ô còn ẩn thêm một hai nhịp vẽ, chưa nhận con trỏ
    await nextTick()
    const o = oTim.value?.inputRef
    if (o?.offsetParent) { o.focus(); o.select(); return }
  }
}
defineShortcuts({ [PHIM_HUONG_DAN.tim.join('_')]: () => { if (!document.querySelector('[role="dialog"]')) void vaoOTim() } })       // đang mở hộp (Phím tắt, Tìm trang): bỏ qua
usePhimTrang(() => [{ nhan: chu('hd.tim_cau_hoi'), kbds: PHIM_HUONG_DAN.tim }])

watch(() => trangThai.lanDoiNguCanh, () => { void napCauHoi(); void napHuongDan() }, { immediate: true })
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- gốc trang kín bề rộng như mọi trang (PR #178); cột trái + nội dung giới hạn max-w-6xl (cột chữ ~ max-w-4xl) để dòng chữ dễ đọc -->
    <UTabs v-model="tab" :items="TABS" variant="link" :unmount-on-hide="false" class="w-full" :ui="{ trigger: 'max-sm:px-1.5' }">
      <!-- ===================== Hướng dẫn chi tiết -->
      <template #huong_dan>
        <div class="grid w-full max-w-6xl grid-cols-1 gap-x-5 gap-y-3 pt-3 lg:grid-cols-[var(--gtdd-khoang-240)_var(--gtdd-luoi-1)]">
          <nav ref="navMucRef" class="gtdd-nav" :aria-label="chu('hd.muc_luc_aria')">
            <div class="gtdd-nav__ten">{{ chu('hd.muc_luc') }}</div>
            <UButton :label="chu('hd.toan_bo')" v-bind="kieuMuc(chon === TOAN_BO)" @click="chon = TOAN_BO" />
            <UButton v-for="m in muc" :key="m.khoa" :label="m.tieu_de" v-bind="kieuMuc(chon === m.khoa)" @click="chon = m.khoa" />
          </nav>
          <div ref="noiDungRef" class="gtdd-doc flex min-w-0 scroll-mt-16 flex-col gap-3 lg:scroll-mt-4">
            <HopThongBao v-if="loiHd" muc="error" :cau="loiHd" />
            <KhungCho v-else-if="!muc.length" kieu="chu" :dong="DONG_CHO_10" :cau="chu('hd.dang_nap_huong_dan')" />
            <SafeMarkdown :nguon="noiDung" />
            <div v-if="chon !== TOAN_BO && muc.length" class="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--gtdd-vien)] pt-3">
              <UButton v-if="mucTruoc" :label="'← ' + tenNgan(mucTruoc)" color="neutral" variant="ghost" @click="chon = mucTruoc.khoa" />
              <span v-else />
              <UButton v-if="mucSau" :label="tenNgan(mucSau) + ' →'" color="neutral" variant="ghost" @click="chon = mucSau.khoa" />
              <UButton v-else :label="chu('hd.toan_bo')" color="neutral" variant="ghost" @click="chon = TOAN_BO" />
            </div>
          </div>
        </div>
      </template>

      <!-- ===================== Hỏi đáp -->
      <template #hoi_dap>
        <!-- thứ tự trong mã = thứ tự trên màn hẹp (ô tìm → nhóm → câu hỏi); từ `lg` nhóm sang cột trái -->
        <div class="grid w-full max-w-6xl grid-cols-1 gap-x-5 gap-y-3 pt-3 lg:grid-cols-[var(--gtdd-khoang-240)_var(--gtdd-luoi-1)]">
          <div class="flex min-w-0 flex-wrap items-center gap-2 lg:col-start-2 lg:row-start-1">
            <UInput ref="oTim" v-model="tim" size="xl" :icon="bieuTuong('search')" :placeholder="chu('hd.tim_placeholder')"
                    :aria-label="chu('hd.tim_cau_hoi')" autocomplete="off" class="min-w-0 flex-1 basis-72" :ui="{ base: 'rounded-full' }"
                    @keydown.esc="tim = ''">
              <template #trailing>
                <UButton v-if="tim" :icon="bieuTuong('dong')" :aria-label="chu('hd.xoa_o_tim')" :title="chu('hd.xoa_o_tim')" color="neutral" variant="ghost" size="sm"
                         @click="xoaTim" />
                <UKbd v-else :value="PHIM_HUONG_DAN.tim[0]" size="sm" class="pointer-coarse:hidden" />
              </template>
            </UInput>
            <!-- 19/11/2026: hộp Phím tắt mở từ đây (nút bàn phím ở hàng đầu trang đã bỏ); câu "Xem phím tắt ở đâu?" ở nhóm Chung.
                 Màn cảm ứng (điện thoại) không có bàn phím: ẩn nút và gợi ý phím / -->
            <UButton :label="chu('hd.mo_bang_phim')" :icon="bieuTuong('keyboard')" color="neutral" variant="outline" size="lg" class="pointer-coarse:hidden"
                     @click="moHopPhim = true">
              <template #trailing><UKbd :value="PHIM_CHUNG_K.hoi[0]" size="sm" /></template>
            </UButton>
          </div>

          <nav v-if="tatCa" ref="navNhomRef" class="gtdd-nav lg:col-start-1 lg:row-span-2 lg:row-start-1" :aria-label="chu('hd.nhom_aria')">
            <div class="gtdd-nav__ten">{{ chu('hd.nhom') }}</div>
            <UButton v-for="n in nhomNav" :key="n.ten" :label="n.nhan" v-bind="kieuMuc(nhomChon === n.ten)"
                     :disabled="!n.so && nhomChon !== n.ten" @click="chonNhom(n.ten)">
              <template #trailing><span class="ms-auto ps-1 text-xs tabular-nums text-[var(--gtdd-chu-phu)]">{{ n.so }}</span></template>
            </UButton>
          </nav>

          <div ref="dsRef" class="flex min-w-0 scroll-mt-16 flex-col gap-4 lg:col-start-2 lg:row-start-2 lg:scroll-mt-4">
            <HopThongBao v-if="loi" muc="error" :cau="loi" />
            <template v-if="tatCa">
              <UEmpty v-if="tu.length && !soKhop" :icon="bieuTuong('search_off')" variant="naked"
                      :title="chu('hd.khong_khop', { tu: tim.trim() })" :description="chu('hd.thu_it_chu')">
                <template #actions><UButton :label="chu('hd.xoa_o_tim')" color="neutral" variant="outline" @click="xoaTim" /></template>
              </UEmpty>
              <UEmpty v-else-if="tu.length && !soHien" :icon="bieuTuong('search_off')" variant="naked"
                      :title="chu('hd.nhom_khong_khop', { tu: tim.trim() })">
                <template #actions>
                  <UButton :label="chu('hd.xem_nhom_khac', { so: soKhop })" color="neutral" variant="outline" @click="chonNhom('')" />
                </template>
              </UEmpty>
              <template v-else>
                <div class="flex items-start justify-between gap-3 text-sm text-[var(--gtdd-chu-phu)]">
                  <div class="min-w-0 flex-1" aria-live="polite">
                    <SafeMarkdown v-if="!tu.length" :nguon="tatCa.mo_dau" class="gtdd-chu-thich" />
                    <template v-else><b class="font-semibold text-[var(--gtdd-chu)]">{{ soHien }}</b> {{ chu('hd.cau_khop') }}</template>
                  </div>
                  <UButton v-if="coCauDangDong" :label="chu('hd.mo_het')" color="neutral" variant="ghost" size="xs" class="shrink-0" @click="moHet(true)" />
                  <UButton v-else :label="chu('hd.thu_het')" color="neutral" variant="ghost" size="xs" class="shrink-0" @click="moHet(false)" />
                </div>
                <section v-for="n in nhomGap" :key="n.ten" class="flex flex-col">
                  <h2 class="flex items-baseline gap-2 text-lg font-semibold">
                    {{ n.ten }} <span class="text-sm font-normal tabular-nums text-[var(--gtdd-chu-phu)]">{{ n.muc.length }}</span>
                  </h2>
                  <UAccordion v-model="mo" :items="n.muc" type="multiple"
                              :ui="{ trigger: 'gap-3 py-3 text-[length:var(--gtdd-co-chu-15)] font-normal data-[state=open]:font-semibold', label: 'flex-1', body: 'pb-5' }">
                    <template #default="{ item, open }">
                      <span :id="item.neo" class="block scroll-mt-16 lg:scroll-mt-4" :class="{ 'gtdd-cau-den': neoDen === item.neo }">
                        <ChuTo :chu="item.label" :tu="tu" />
                      </span>
                      <span v-if="!open && item.trich" class="mt-0.5 line-clamp-[var(--gtdd-cat-dong-2)] block text-sm font-normal text-[var(--gtdd-chu-phu)]">
                        <ChuTo :chu="item.trich" :tu="tu" />
                      </span>
                    </template>
                    <template #body="{ item }">
                      <div class="gtdd-doc gtdd-tra-loi"><SafeMarkdown :nguon="item.tra_loi" :to="tu" /></div>
                      <UButton :label="chu(neoVuaChep === item.neo ? 'hd.da_chep' : 'hd.chep_lien_ket')"
                               :icon="bieuTuong(neoVuaChep === item.neo ? 'check_circle' : 'link')" color="neutral" variant="ghost" size="xs"
                               class="-ms-2 mt-2" @click="chepLienKet(item.neo)" />
                    </template>
                  </UAccordion>
                </section>
              </template>
            </template>
            <KhungCho v-else-if="!loi" kieu="chu" :dong="DONG_CHO_10" :cau="chu('hd.dang_nap_cau_hoi')" />
          </div>
        </div>
      </template>
    </UTabs>
  </div>
</template>

<style scoped>
.gtdd-chu-thich :deep(p) { margin: var(--gtdd-khoang-0); }

/* Cột trái (mục lục / nhóm câu hỏi): từ lg là cột dính; hẹp hơn là một hàng viên thuốc cuộn ngang, dính đầu trang */
.gtdd-nav { display: flex; flex-direction: column; gap: var(--gtdd-khoang-2); position: sticky; top: var(--gtdd-khoang-1-rem); align-self: start; min-width: var(--gtdd-khoang-0); }
.gtdd-nav__ten { margin-bottom: var(--gtdd-khoang-4); padding: var(--gtdd-khoang-0) var(--gtdd-khoang-12); font-size: var(--gtdd-co-chu-12); font-weight: var(--gtdd-dam-500); letter-spacing: var(--gtdd-khoang-0-04-em); text-transform: uppercase;
  color: var(--gtdd-chu-phu); }
.gtdd-muc { justify-content: flex-start; width: var(--gtdd-khoang-100-phan-tram); padding: var(--gtdd-khoang-6) var(--gtdd-khoang-12); border-radius: var(--gtdd-bo-goc-16); text-align: left; font-weight: var(--gtdd-dam-400);
  color: var(--gtdd-bieu-tuong); }
.gtdd-muc[aria-current] { color: var(--gtdd-chu); font-weight: var(--gtdd-dam-500); }
@media (max-width: 1023px) {
  .gtdd-nav { flex-direction: row; gap: var(--gtdd-khoang-6); top: var(--gtdd-khoang-0); z-index: var(--gtdd-tang-huong-dan-nav); margin: var(--gtdd-khoang-0) var(--gtdd-khoang-am-4); padding: var(--gtdd-khoang-6) var(--gtdd-khoang-4); overflow-x: auto; scrollbar-width: thin;
    background: var(--gtdd-nen); }
  .gtdd-nav__ten { display: none; }
  .gtdd-muc { flex: var(--gtdd-khong-gian); width: auto; border-radius: var(--gtdd-bo-goc-vien-rong); box-shadow: inset var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-0) var(--gtdd-khoang-1) var(--gtdd-vien); }
}

/* Chữ hướng dẫn / câu trả lời: thoáng dòng hơn mặc định của SafeMarkdown; bảng không bóp cột đầu còn một chữ mỗi dòng */
.gtdd-doc :deep(.gtdd-markdown) { line-height: var(--gtdd-dong-1-7); }
.gtdd-doc :deep(.gtdd-markdown > :first-child) { margin-top: var(--gtdd-khoang-0); }
.gtdd-doc :deep(p) { margin: var(--gtdd-khoang-0-7-em) var(--gtdd-khoang-0); }
.gtdd-doc :deep(li) { margin: var(--gtdd-khoang-0-35-em) var(--gtdd-khoang-0); }
.gtdd-doc :deep(ol > li::marker) { font-weight: var(--gtdd-dam-600); font-variant-numeric: tabular-nums; }
.gtdd-doc :deep(h2) { font-size: var(--gtdd-co-chu-1-4-rem); line-height: var(--gtdd-dong-1-3); }
.gtdd-doc :deep(h2:not(:first-child)) { margin-top: var(--gtdd-khoang-2-em); padding-top: var(--gtdd-khoang-1-4-em); border-top: var(--gtdd-khoang-1) solid var(--gtdd-vien); }
.gtdd-doc :deep(th), .gtdd-doc :deep(td) { min-width: var(--gtdd-o-bang-huong-dan-rong-toi-thieu); padding: var(--gtdd-khoang-6) var(--gtdd-khoang-10); }
.gtdd-tra-loi { font-size: var(--gtdd-co-chu-15); }

/* câu vừa mở bằng liên kết #…: nháy nền một lần rồi tắt */
.gtdd-cau-den { animation: gtdd-cau-den var(--gtdd-thoi-luong-nhan) var(--gtdd-di-ra) var(--gtdd-lap-1); border-radius: var(--gtdd-bo-goc-nho); }
@keyframes gtdd-cau-den { from { background: var(--gtdd-nen-danh-dau); } to { background: transparent; } }
</style>
