<script setup lang="ts">
// Trang Sổ theo dõi (05-ra-soat-so-theo-doi.md phần Sổ + "Bổ sung sau soát" D.2). Máy chủ: ui/api/routers/so_theo_doi.py; trong app Bá Nin
// đã đăng nhập thì chọn được Nơi làm = Máy chủ trung tâm (sổ trong CSDL chung, lưu theo từng dòng — components/so_theo_doi/nguon.ts;
// 16/11/2026: dòng người khác vừa sửa tự hiện; thửa của phiên Bước 1 vào sổ nhờ Bước 2 máy chủ tự chạy sau Bước 1 phân loại — không có nút;
// 17/11/2026: cột Mở hồ sơ ở đó là cột Xem hồ sơ — bấm ô Xem là mở hộp xem PDF của hồ sơ trong kho tệp máy chủ, XemHoSo.vue).
// Lọc / tìm / phân trang 500 dòng ở máy chủ; bảng sửa được theo Mã tờ-thửa (EditableGrid); đệm ô chưa lưu giữ ở trình duyệt theo SHEET
// (B15) — sống qua lọc, ô Tìm, đổi trang, sổ bị ghi ngoài; mất khi Lưu xong, ↻ Đọc lại hoặc đóng / tải lại tab. Lọc áp trên giá trị ĐÃ
// LƯU (ô đang sửa không làm dòng rời / vào bộ lọc). Kết quả lần lưu ở lại tới khi sửa tiếp. Nút Lưu nằm trong dải "Còn N thửa chưa
// lưu" phía TRÊN bảng (Ctrl+Enter / ⌘+Enter = Lưu); ↻ Đọc lại khi còn ô chưa lưu thì hỏi lại trước khi bỏ (12/11/2026).
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useHoiRoiTrang } from '../components/chung/hoi-roi-trang'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { TRUNG_TAM, useNoiLam } from '../api/noi-lam'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { useViec } from '../api/viec'
import { bieuTuong } from '../bieu-tuong'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import EditableGrid, { type CotSua } from '../components/chung/EditableGrid.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import ONoiLam from '../components/chung/ONoiLam.vue'
import Paginator from '../components/chung/Paginator.vue'
import { boTrungSo, datO, dongPhu, kiemQuyTac, thanGui, xongLuu, type DemSua } from '../components/chung/dem-sua'
import XemHoSo from '../components/so_theo_doi/XemHoSo.vue'
import { apSuKienDong, doiMaHoSo, nguonMay, taoNguonTrungTam, type Dong, type KetQua, type MoHoSo, type SuKienSo, type TrangSo } from '../components/so_theo_doi/nguon'

const KHOA = 'Mã tờ-thửa'
const MO = 'Mở hồ sơ'
const XEM = 'Xem hồ sơ'                         // tên cột đó khi làm trên máy chủ trung tâm (hồ sơ trong kho tệp: xem PDF, không mở thư mục)
const LOC_NOP = ['(tất cả)', 'Đã nộp', 'Chưa nộp']

const cong = ref<LoiApi | null>(null)
const loi = ref('')
const so = ref<TrangSo | null>(null)
const dangTai = ref(false)
const loc = reactive({ sheet: '', gcn: LOC_NOP[0]!, don: LOC_NOP[0]!, tim: '', canhBao: false })
const trang = ref(1)
const sapTheo = ref<{ cot: string; giam: boolean } | null>(null)      // cột đang sắp (bấm tiêu đề cột) — hàm sap() bên dưới
const demTheoSheet = reactive<Record<string, DemSua>>({})
const ketQua = ref<KetQua | null>(null)
const loiLuu = ref<LoiApi | null>(null)          // lỗi Lưu đứng tới lần sửa / lưu sau (bản cũ st.error đứng)

// 15/11/2026: nơi làm (máy này / máy chủ trung tâm) — ô chọn dùng chung với trang Rà soát OCR (api/noi-lam.ts)
const nl = useNoiLam()
const trenTt = computed(() => nl.tt.noiLam === TRUNG_TAM)
const nguonTt = taoNguonTrungTam(() => nl.tt.diaBanId)
const nguon = computed(() => (trenTt.value ? nguonTt : nguonMay))
const kho = computed(() => so.value?.che_do === 'drive')
const sheetHien = computed(() => so.value?.sheet ?? loc.sheet)
const dem = computed<DemSua>(() => (demTheoSheet[sheetHien.value] ??= {}))
const soChuaLuu = computed(() => Object.keys(dem.value).length)

// 16/11/2026 — máy chủ trung tâm: nghe luồng sự kiện từ con trỏ của lần đọc đầu. Dòng người khác vừa sửa thay tại chỗ (ô mình đang
// sửa dở vẫn nằm trong đệm, lúc lưu máy chủ tự gộp theo ô); sổ đổi cả loạt (Bước 2 / Bước 5 vừa chạy) thì đọc lại trang sau 300 ms.
// Luồng đứt thì hiện nhãn, tự nối lại.
const matTrucTiep = ref(false)
const xemHoSo = ref<number | null>(null)          // id dòng đang mở hộp Xem hồ sơ (máy chủ trung tâm)
let dungNghe: (() => void) | null = null
let henDocLai: ReturnType<typeof setTimeout> | undefined
function nhanSuKien(sk: SuKienSo) {
  if (sk.kieu === 'dong') {
    const s = so.value
    const cu = s?.dong.find(d => Number(d.id) === Number(sk.dong.id))
    if (!s || !apSuKienDong(s, sk)) return
    boTrungSo(demTheoSheet[s.sheet] ??= {}, s.dong, KHOA)
    if (!cu || !doiMaHoSo(cu, sk.dong, s.cot_mo)) return        // mã hồ sơ của dòng đổi: đọc lại trang để biết máy chủ có hồ sơ mới không
  }
  clearTimeout(henDocLai)
  henDocLai = setTimeout(() => void napLai(), 300)
}
function batNghe(d: TrangSo) {
  if (dungNghe || !nguon.value.nghe || d.su_kien_id === undefined) return
  dungNghe = nguon.value.nghe(d.su_kien_id, nhanSuKien, co => { matTrucTiep.value = !co })
}
function tatNghe() {
  dungNghe?.()
  dungNghe = null
  matTrucTiep.value = false
  clearTimeout(henDocLai)
  xemHoSo.value = null                               // đổi địa bàn / nơi làm / rời trang: đóng hộp Xem hồ sơ của sổ cũ
}

let lanGoi = 0
async function napLai() {
  const lan = ++lanGoi
  dangTai.value = true
  try {
    await nl.sanSang                                   // biết Nơi làm rồi mới đọc
    if (trenTt.value) await nl.napDiaBan()
    const d = await nguon.value.doc({ sheet: loc.sheet, gcn: loc.gcn, don: loc.don, tim: loc.tim, canhBao: loc.canhBao, trang: trang.value,
      sap: sapTheo.value?.cot, giam: sapTheo.value?.giam })
    if (lan !== lanGoi) return                         // đã có yêu cầu mới hơn (gõ Tìm nhanh)
    so.value = d
    batNghe(d)
    boTrungSo(demTheoSheet[d.sheet] ??= {}, d.dong, KHOA)        // ô sổ đã mang đúng giá trị đang gõ → rời đệm (D.161)
    trang.value = d.trang
    loc.sheet = d.sheet
    cong.value = null
    loi.value = ''
  } catch (e) {
    if (lan !== lanGoi) return
    so.value = null
    if (laCong(e)) cong.value = e
    else loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được sổ — tải lại trang (F5).'
  } finally {
    if (lan === lanGoi) dangTai.value = false
  }
}

// Đổi ngữ cảnh: sổ khác — bỏ đệm (đệm của địa bàn cũ không bao giờ được gửi sang địa bàn mới; máy chủ cũng chặn bằng 409)
watch(() => trangThai.lanDoiNguCanh, (_m, cu) => {
  if (cu !== undefined) for (const k of Object.keys(demTheoSheet)) delete demTheoSheet[k]
  tatNghe()
  ketQua.value = null
  loiLuu.value = null
  loc.sheet = ''                                   // địa bàn mới có thể không có sheet HỒ SƠ OCR: về sheet đầu của sổ mới
  trang.value = 1
  void napLai()
}, { immediate: true })

// Đổi nơi làm / địa bàn trên máy chủ: sổ khác hẳn — bỏ đệm, kết quả, bộ lọc sheet, cách sắp
function sauDoiNoiLam() {
  tatNghe()
  for (const k of Object.keys(demTheoSheet)) delete demTheoSheet[k]
  ketQua.value = null
  loiLuu.value = null
  sapTheo.value = null
  loc.canhBao = false
  loc.sheet = ''
  trang.value = 1
  so.value = null
  void napLai()
}
async function thuLai() {
  await nl.hoiLaiApp()
  await napLai()
}

// Đổi sheet / lọc / Tìm / ô tích → về trang 1 (D.186). Ô Tìm chờ 300 ms sau phím cuối.
let hen: ReturnType<typeof setTimeout> | undefined
watch(() => [loc.sheet, loc.gcn, loc.don, loc.canhBao], (m, c) => {
  if (m[0] !== c[0] && so.value?.sheet === m[0]) return     // sheet do chính máy chủ trả về (lần nạp đầu)
  trang.value = 1
  void napLai()
})
watch(() => loc.tim, () => {
  clearTimeout(hen)
  hen = setTimeout(() => { trang.value = 1; void napLai() }, 300)
})
// 13/11/2026 (bảng dùng chung): bấm tiêu đề cột → sắp ở máy chủ trên cả sổ đã lọc (tăng → giảm → thứ tự trong sổ), về trang 1
function sap(cot: string) {
  const s = sapTheo.value
  sapTheo.value = s?.cot !== cot ? { cot, giam: false } : !s.giam ? { cot, giam: true } : null
  trang.value = 1
  void napLai()
}
function sangTrang(p: number) {
  trang.value = p
  void napLai()
}

useViec(() => { void napLai() })                    // Bước 2 / Bước 5 vừa xong: sổ đổi — đệm vẫn giữ

// ---------------------------------------------------------------- bảng
const cot = computed<CotSua[]>(() => {
  if (!so.value) return []
  const goiYMo = trenTt.value ? 'Bấm để xem bộ hồ sơ của dòng (theo mã ở Hồ sơ GCN/GT hoặc Đơn ĐKĐĐ): file PDF của hồ sơ trên máy chủ trung tâm'
    : 'Bấm để mở bộ hồ sơ của dòng (theo mã ở Hồ sơ GCN/GT hoặc Đơn ĐKĐĐ): '
      + (kho.value ? 'thư mục hồ sơ trên Drive' : 'thư mục dot/<phiên>/ho_so/<mã> trong Explorer')
  return [
    // máy chủ trung tâm: cùng cột, tên Xem hồ sơ (hồ sơ nằm trong kho tệp của máy chủ — xem PDF thay vì mở thư mục)
    { khoa: MO, nhan: trenTt.value ? XEM : MO, rieng: true, ghim: true, rong: trenTt.value ? 78 : 70, goiY: goiYMo },
    // cột STT của file sổ không hiện: bảng có cột STT riêng (số dòng đang hiện — 13/11/2026), file giữ nguyên
    ...so.value.cot.filter(c => c.ten !== 'STT').map(c => ({ khoa: c.ten, nhan: c.ten, sua: c.sua, luaChon: c.lua_chon, anSan: c.an_san })),
  ]
})

function sua(khoa: string, c: string, moi: string, dong: Record<string, unknown>) {
  if (khoa === '') return                          // dòng không có Mã tờ-thửa: lưới đã khóa ô, không nhận sửa (11/11/2026)
  datO(dem.value, khoa, dong, c, moi)
  ketQua.value = null                              // kết quả lần lưu trước ở lại tới khi sửa tiếp (D.196)
  loiLuu.value = null
}

const moHoSo = useHanhDong(async (m: MoHoSo) => {
  const r = await api.post<{ cau: string }>('/api/so-theo-doi/mo-ho-so', { ma: m.ma, phien: m.phien })
  thongBao(r.cau, 'success')
}, { imLang: true })
watch(moHoSo.loi, l => { if (l && l.ma !== 'ngu_canh_doi' && l.ma !== 'dang_gui') thongBao(l.loi, 'error', 15) })   // A9: đủ lâu để đọc

// ---------------------------------------------------------------- lưu
const dsChuaLuu = computed(() => Object.keys(dem.value))
const canhBaoQuyTac = computed(() => Object.entries(dem.value).map(([k, d]) => [k, kiemQuyTac(dongPhu(d))] as const).filter(x => x[1]))
const loiGiaTri = computed(() => {
  const ds: string[] = []
  const theoTen = Object.fromEntries((so.value?.cot ?? []).map(c => [c.ten, c]))
  for (const [k, d] of Object.entries(dem.value)) {
    for (const [c, o] of Object.entries(d.o)) {
      const cm = theoTen[c]
      if (!cm?.sua) ds.push(`${k}: cột "${c}" không được sửa trên web`)
      else if (cm.lua_chon && o.moi && !cm.lua_chon.includes(o.moi)) ds.push(`${k}: "${c}" phải là một trong [${cm.lua_chon.map(x => `'${x}'`).join(', ')}]`)
    }
  }
  return ds
})

const luu = useHanhDong(async () => {
  const sheet = sheetHien.value
  // chụp lúc bấm: ô sửa tiếp trong lúc chờ (lưu sổ lớn 10–20 s) không bị bỏ
  const chup: DemSua = Object.fromEntries(Object.entries(dem.value).map(([k, d]) => [k, { dong: d.dong, o: { ...d.o } }]))
  const daGui = thanGui(chup)
  loiLuu.value = null
  try {
    const kq = await nguon.value.luu(sheet, chup)
    xongLuu(demTheoSheet[sheet] ??= {}, daGui, new Set(kq.ghi.map(([k, c]) => `${k}|${c}`)))
    ketQua.value = kq
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'ngu_canh_doi' && e.ma !== 'dang_gui') loiLuu.value = e
    throw e
  }
  await napLai()
}, { imLang: true })
// ô bị ghi ngoài (409 doi_ngoai) tô đỏ trên bảng
const oLoi = computed(() => new Set(((loiLuu.value?.than.doi_ngoai as [string, string][] | undefined) ?? []).map(([k, c]) => `${k}|${c}`)))

// 12/11/2026: sheet còn ô chưa lưu thì bấm ↻ chỉ mở hộp hỏi lại — trước đó đệm bị bỏ ngay, cảnh báo chỉ nằm trong tooltip
const moDocLai = ref(false)
function bamDocLai(mo: boolean) {
  if (mo && !soChuaLuu.value) void docLai.chay()   // không có gì để mất: đọc lại ngay như cũ
  else moDocLai.value = mo
}
const docLai = useHanhDong(async () => {
  moDocLai.value = false
  await nguon.value.docLai()
  demTheoSheet[sheetHien.value] = {}
  ketQua.value = null
  await napLai()
})

// Tải lại / đóng tab khi còn ô chưa lưu: trình duyệt hỏi lại (đệm không nhớ qua lần tải lại)
const conDem = () => Object.values(demTheoSheet).reduce((n, d) => n + Object.keys(d).length, 0)
function canhBaoRoi(e: BeforeUnloadEvent) {
  if (conDem()) e.preventDefault()
}
// chuyển trang trong ứng dụng khi còn ô chưa lưu: hỏi lại (đệm không giữ khi rời trang)
useHoiRoiTrang(() => {
  const n = conDem()
  return n ? `Còn ${n} thửa chưa lưu ở Sổ theo dõi — rời trang thì các ô này mất.` : ''
})
// 12/11/2026: Ctrl+Enter (⌘+Enter) = Lưu vào sổ theo dõi như trang Rà soát OCR. Nhả ô đang gõ trước để giá trị của nó vào đệm
// (ô lưới chỉ ghi khi rời ô).
const GOI_Y_LUU = 'Ghi mọi thửa chưa lưu vào sổ, kể cả thửa đang bị lọc khuất — phím Ctrl+Enter (máy Mac: ⌘+Enter)'
function phim(e: KeyboardEvent) {
  if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return
  const o = document.activeElement
  if (o instanceof HTMLElement && o.closest('.gtdd-luoi')) o.blur()
  if (!soChuaLuu.value || loiGiaTri.value.length) return
  e.preventDefault()
  void luu.chay()
}
onMounted(() => { window.addEventListener('keydown', phim); window.addEventListener('beforeunload', canhBaoRoi) })
onBeforeUnmount(() => { window.removeEventListener('keydown', phim); window.removeEventListener('beforeunload', canhBaoRoi); clearTimeout(hen); tatNghe() })

const tooltipDocLai = computed(() => `Đọc lại sổ ${trenTt.value ? 'từ máy chủ trung tâm' : kho.value ? 'trên kho' : 'từ file'}; bỏ các ô chưa lưu`)
const cauCho = computed(() => trenTt.value ? 'Đang đọc sổ trên máy chủ trung tâm…'
  : trangThai.khoiDong?.che_do_kho === 'drive' ? 'Đang đọc sổ trên kho…' : 'Đang đọc sổ…')
// ô bị báo trùng: sổ đang nằm ở đâu (Google Sheet của kho / máy chủ trung tâm)
const noiSo = computed(() => (trenTt.value ? 'trên máy chủ' : 'trên Sheet'))
const luaChonSheet = computed(() => (so.value?.sheets ?? []).map(s => ({ label: s.nhan, value: s.ma })))
</script>

<template>
  <div class="flex flex-col gap-4">

    <ONoiLam :nl="nl" :co-loi="!!(loi || cong)" @doi="sauDoiNoiLam" @thu-lai="thuLai">
      <UBadge v-if="trenTt && nl.tt.diaBanId !== null && matTrucTiep" label="Mất kết nối trực tiếp — đang nối lại" :icon="bieuTuong('doc_lai')"
              color="warning" variant="subtle" />
    </ONoiLam>
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <HopThongBao v-else-if="loi" :muc="loi.startsWith('Chưa có sổ') || loi.startsWith('Sổ theo dõi trên kho còn') ? 'warning' : 'error'" :cau="loi" />
    <KhungCho v-else-if="!so && dangTai" loc :dong="12" :cau="cauCho" />

    <template v-if="so">
      <UAlert v-if="so.canh_bao_cau_truc" color="warning" variant="subtle" :icon="bieuTuong('warning')" :description="so.canh_bao_cau_truc" />

      <!-- kết quả lần lưu trước: ở lại tới khi sửa tiếp -->
      <div v-if="ketQua" class="flex flex-col gap-2">
        <UAlert v-if="ketQua.cau" color="success" variant="subtle" :icon="bieuTuong('check_circle')" :description="ketQua.cau" />
        <UAlert v-for="(x, i) in ketQua.xung_dot" :key="`xd${i}`" color="warning" variant="subtle"
                :description="`${x.khoa} — &quot;${x.cot}&quot;: ${x.ly_do}${x.hien_tai !== undefined ? ` (${noiSo} giờ là &quot;${x.hien_tai}&quot;)` : ''} — không ghi đè, xem lại rồi sửa nếu cần.`" />
        <UAlert v-if="ketQua.khong_co.length" color="error" variant="subtle"
                :description="`Không còn trong sổ (ai đó đã xóa dòng?): ${ketQua.khong_co.join(', ')}`" />
        <UAlert v-for="(c, i) in ketQua.canh_bao" :key="`cb${i}`" color="warning" variant="subtle" :description="c" />
      </div>

      <!-- hàng lọc -->
      <div class="flex flex-wrap items-end gap-3">
        <label v-if="so.sheets.length > 1" class="flex w-56 flex-col gap-1 text-sm">
          <UTooltip text="Thửa phân loại = sheet THEO DÕI (bảng phân loại Bước 1); Hồ sơ OCR = sheet HỒ SƠ OCR (thửa có hồ sơ GCN/GT mà bảng phân loại không có — Bước 5 thêm, Ghi chú ghi khác biệt)">
            <span>Sheet</span>
          </UTooltip>
          <USelect v-model="loc.sheet" :items="luaChonSheet" class="w-full" />
        </label>
        <label class="flex w-56 flex-col gap-1 text-sm">
          <UTooltip text="Đã nộp = có mã ở cột Hồ sơ GCN/GT hoặc Đã thu GCN = &quot;Đã thu GCN&quot;"><span>Hồ sơ GCN/GT</span></UTooltip>
          <USelect v-model="loc.gcn" :items="LOC_NOP" class="w-full" />
        </label>
        <label class="flex w-56 flex-col gap-1 text-sm">
          <UTooltip text="Đã nộp = có mã ở cột Đơn ĐKĐĐ hoặc Đã thu CCCD = &quot;Đã thu CCCD&quot;"><span>Đơn ĐKĐĐ</span></UTooltip>
          <USelect v-model="loc.don" :items="LOC_NOP" class="w-full" />
        </label>
        <label class="flex min-w-[18rem] flex-1 flex-col gap-1 text-sm">
          <UTooltip text="Mã tờ-thửa, Thông tin chủ, Chủ sử dụng xác minh, mã Hồ sơ GCN/GT hoặc Đơn ĐKĐĐ. Không cần gõ dấu; dấu gộp hay dấu rời đều khớp">
            <span>Tìm Mã tờ-thửa / chủ / mã hồ sơ</span>
          </UTooltip>
          <UInput v-model="loc.tim" class="w-full" />
        </label>
        <UCheckbox v-model="loc.canhBao" label="Chỉ dòng có cảnh báo" class="pb-2" />
        <div class="ml-auto flex items-center gap-1">
          <UTooltip v-if="so.link_sheet" :text="`Mở Google Sheet ${so.link_sheet.duong_dan} trên kho (lịch sử: tab _NHAT_KY và Lịch sử phiên bản của Sheet)`">
            <UButton :icon="bieuTuong('open_in_new')" color="neutral" variant="ghost" :to="so.link_sheet.url" target="_blank"
                     aria-label="Mở Google Sheet" />
          </UTooltip>
          <UPopover :open="moDocLai" @update:open="bamDocLai">
            <UTooltip :text="tooltipDocLai">
              <UButton :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" :loading="docLai.dang.value" aria-label="Đọc lại sổ" />
            </UTooltip>
            <template #content>
              <div class="flex max-w-sm flex-col gap-3 p-4">
                <p class="text-sm text-[var(--gtdd-chu-phu)]">Sheet này còn {{ soChuaLuu }} thửa chưa lưu — đọc lại thì các ô đó mất.</p>
                <UButton :label="`Bỏ ${soChuaLuu} thửa chưa lưu và đọc lại`" color="primary" :loading="docLai.dang.value" @click="docLai.chay()" />
              </div>
            </template>
          </UPopover>
        </div>
      </div>

      <!-- khối lưu, chỉ khi còn ô chưa lưu: dải báo + nút Lưu ngay trên bảng (12/11/2026 — trước đó nút nằm dưới bảng và thanh phân
           trang, thường ngoài khung nhìn, và cùng một ý "còn N thửa chưa lưu" hiện hai lần), rồi cảnh báo quy tắc, lỗi giá trị -->
      <template v-if="soChuaLuu">
        <UAlert color="warning" variant="subtle" orientation="horizontal"
                :description="`Còn ${soChuaLuu} thửa chưa lưu: ${dsChuaLuu.slice(0, 10).join(', ')}${dsChuaLuu.length > 10 ? ' …' : ''} — đổi lọc, ô Tìm hay trang vẫn giữ; &quot;↻ Đọc lại&quot; để bỏ.`">
          <template #actions>
            <UTooltip :text="GOI_Y_LUU">
              <UButton label="Lưu vào sổ theo dõi" color="primary" :loading="luu.dang.value" :disabled="!!loiGiaTri.length" @click="luu.chay()" />
            </UTooltip>
          </template>
        </UAlert>
        <UAlert v-for="[k, c] in canhBaoQuyTac" :key="`qt${k}`" color="warning" variant="subtle" :description="`${k}: ${c}`" />
        <UAlert v-for="(e, i) in loiGiaTri" :key="`lg${i}`" color="error" variant="subtle" :description="e" />
      </template>

      <UAlert v-if="loiLuu" :color="loiLuu.status === 423 ? 'warning' : 'error'" variant="subtle" :icon="bieuTuong('error')" :description="loiLuu.loi" />
      <EditableGrid :cot="cot" :dong="so.dong" :khoa-dong="KHOA" :dem="dem" :o-loi="oLoi" nho-cot="gtdd_so_cot" :dang-tai="dangTai"
                    :stt-dau="(so.trang - 1) * so.moi_trang" :sap-theo="sapTheo" trong="Không có dòng nào khớp bộ lọc." @sua="sua" @sap="sap">
        <template #[`o-${MO}`]="{ dong }">
          <template v-if="(dong as Dong)._mo && trenTt">
            <button v-if="(dong as Dong)._mo!.co" type="button" class="gtdd-o-mo" @click="xemHoSo = Number((dong as Dong).id)">Xem</button>
            <span v-else class="gtdd-o-mo khong" :title="`Chưa có hồ sơ ${(dong as Dong)._mo!.ma} trên máy chủ trung tâm (hồ sơ chưa OCR, hoặc mã gõ tay trong sổ sai)`">Xem</span>
          </template>
          <template v-else-if="(dong as Dong)._mo">
            <a v-if="(dong as Dong)._mo!.url" :href="(dong as Dong)._mo!.url" target="_blank" rel="noopener noreferrer"
               class="gtdd-o-mo">Mở</a>
            <button v-else type="button" class="gtdd-o-mo" :disabled="moHoSo.dang.value" @click="moHoSo.chay((dong as Dong)._mo!)">Mở</button>
          </template>
        </template>
      </EditableGrid>
      <Paginator :trang="so.trang" :so-trang="so.so_trang" :cau="so.cau_dong" @update:trang="sangTrang" />
      <XemHoSo v-if="trenTt" :dong-id="xemHoSo" @dong="xemHoSo = null" />
    </template>
  </div>
</template>

<style scoped>
.gtdd-o-mo { display: block; padding: 0 10px; line-height: 33px; text-decoration: underline; color: var(--gtdd-chinh); cursor: pointer; }
.gtdd-o-mo:disabled { opacity: .5; cursor: wait; }
.gtdd-o-mo.khong { opacity: .4; cursor: not-allowed; }
</style>
