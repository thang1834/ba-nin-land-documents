<script setup lang="ts">
// Trang Rà soát OCR (05-ra-soat-so-theo-doi.md phần Rà soát + "Bổ sung sau soát" D.1). Máy chủ: ui/api/routers/ra_soat_ocr.py (bảng, lưu,
// thêm dòng chép, xóa, đọc lại) và ra_soat_ocr_anh.py (trang ảnh). Dòng hiện tại nhớ theo ID (vị trí chỉ dự phòng); bản nháp form theo
// (phiên, bảng, ID) — chỉ mất khi chính mình Lưu / ＋ / 🗑 / ↻ hoặc đổi dòng; người khác / Excel sửa bảng không nạp lại form (D.52).
// Rời trang (chuyển trang trong SPA, F5, đóng tab) khi form còn ô khác dòng trong bảng → hỏi lại trước (như Sổ theo dõi; rà soát 11/11/2026).
// Ảnh: ImageViewer qua URL; hồ sơ kế được tải trước (D.131). Phím: Ctrl+Enter = Lưu, Ctrl+Shift+Enter = Lưu và sang dòng kế (ngoài khung ảnh).
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { api, laCong, LoiApi } from '../api/client'
import { useHanhDong } from '../api/hanh-dong'
import { thongBao } from '../api/thong-bao'
import { trangThai } from '../api/trang-thai'
import { bieuTuong } from '../bieu-tuong'
import BlockedPageNotice from '../components/chung/BlockedPageNotice.vue'
import HopThongBao from '../components/chung/HopThongBao.vue'
import ImageViewer, { type TrangAnh, type ViTriO } from '../components/chung/ImageViewer.vue'
import KhungCho from '../components/chung/KhungCho.vue'
import MarkdownNhe from '../components/chung/MarkdownNhe.vue'
import SplitPane from '../components/chung/SplitPane.vue'
import FormDong from '../components/ra_soat_ocr/FormDong.vue'
import { CHUA, chiSoDong, dongKeId, loc as locDong, nhanDong, nhanHoSo, nhapTuDong, sauThaoTac, soOChuaLuu, theoHoSo, thongKe, TRANG_THAI,
  type DongRs, type Loc, type NhapForm } from '../components/ra_soat_ocr/ra-soat'

interface Phien { ma: string; xong: boolean; bang: string[] }
interface DsPhien { che_do: string; phien: Phien[]; cau: string; chi_ra_soat: boolean; huong_dan: string }
interface DaLam { ten: string; canh_bao: string; ma: [string, number[]][]; to_thua: [string, string, string, number][] }
interface Bang {
  phien: string; bang: string; phien_ban: string; che_do: string; dong: DongRs[]; cau_trong: string
  thong_ke: { tong: number; da: number; loai: number; chua: number }
  goi_y: { loai_dat: string[]; dia_chi: string[]; co_dinh: Record<string, string[]> }; so_nen: string | null; da_lam: DaLam | null
  ten_cot: Record<string, string>; bo_cuc: { thuong: [string[], (number | string)[]][]; don: [string[], (number | string)[]][] }
}
interface XungDot { khoa: string; cot: string; ly_do: string; hien_tai?: string; moi?: string }
interface KetQuaLuu { khong_doi: boolean; thong_bao: string; xung_dot: XungDot[]; canh_bao: string[]; id_moi: string | null; so_nen: string | null }

const cong = ref<LoiApi | null>(null)
const loi = ref('')
const ds = ref<DsPhien | null>(null)
const phien = ref('')
const bangTen = ref('')
const bang = ref<Bang | null>(null)
const loiBang = ref('')
const dangTai = ref(false)
const boLoc = reactive<Loc>({ tt: [CHUA], ma: '(tất cả)', thieu: false })
const curId = ref<string | null>(null)
const viTriCu = ref(0)
const canhBao = ref<string[]>([])
const xungDot = reactive<Record<string, XungDot[]>>({})
const soNen = ref<string | null>(null)
const moChip = ref(false)
const anh = ref<{ trang: TrangAnh[]; vi_tri: Record<string, ViTriO>; loi: string }>({ trang: [], vi_tri: {}, loi: '' })
const xem = ref<InstanceType<typeof ImageViewer> | null>(null)
const chia = ref<InstanceType<typeof SplitPane> | null>(null)
const khungForm = ref<HTMLDivElement | null>(null)

// ---------------------------------------------------------------- nạp
async function napPhien() {
  try {
    ds.value = await api.get<DsPhien>('/api/ra-soat/phien')
    cong.value = null
    loi.value = ''
  } catch (e) {
    ds.value = null
    if (laCong(e)) cong.value = e
    else loi.value = e instanceof LoiApi ? e.loi : 'Không đọc được danh sách phiên — tải lại trang (F5).'
    return
  }
  const p = ds.value.phien
  if (!p.some(x => x.ma === phien.value)) phien.value = p[0]?.ma ?? ''          // nhớ theo MÃ phiên (D.77)
  const bs = p.find(x => x.ma === phien.value)?.bang ?? []
  if (!bs.includes(bangTen.value)) bangTen.value = bs[0] ?? ''
}

let lanBang = 0
async function napBang() {
  const lan = ++lanBang                                 // đổi phiên / bảng nhanh: phản hồi muộn của lần trước không đè lần sau
  if (!phien.value) { bang.value = null; return }
  dangTai.value = true
  try {
    const b = await api.get<Bang>('/api/ra-soat/bang', { phien: phien.value, bang: bangTen.value || undefined })
    if (lan !== lanBang) return
    bang.value = b
    soNen.value = b.so_nen
    loiBang.value = ''
  } catch (e) {
    if (lan !== lanBang) return
    bang.value = null
    loiBang.value = e instanceof LoiApi ? e.loi : 'Không đọc được bảng rà soát.'
    if (e instanceof LoiApi && e.ma === 'loi_kho') loi.value = e.loi
  } finally {
    if (lan === lanBang) dangTai.value = false
  }
}

async function napLai() {
  await napPhien()
  await napBang()
}
watch(() => trangThai.lanDoiNguCanh, () => {
  curId.value = null
  canhBao.value = []
  for (const k of Object.keys(xungDot)) delete xungDot[k]
  void napLai()
}, { immediate: true })

function doiPhien(m: string) {                         // đổi phiên → bảng mới nhất của phiên đó (D.78)
  phien.value = m
  bangTen.value = ds.value?.phien.find(x => x.ma === m)?.bang[0] ?? ''
  curId.value = null
  void napBang()
}
function doiBang(t: string) {
  bangTen.value = t
  void napBang()
}

// ---------------------------------------------------------------- lọc, chọn dòng
const view = computed(() => (bang.value ? locDong(bang.value.dong, boLoc) : []))
const idx = computed(() => chiSoDong(view.value, curId.value, viTriCu.value))
const dong = computed<DongRs | null>(() => view.value[idx.value] ?? null)
watch(dong, d => { if (d) { curId.value = d._id; viTriCu.value = idx.value } })
const hoSo = computed(() => theoHoSo(view.value))
const luaChonHoSo = computed(() => [...hoSo.value].map(([ma, ii]) => ({
  label: nhanHoSo(ma, ii.map(i => view.value[i]!), ma === dong.value?._ma_ho_so), value: ma })))
const luaChonDong = computed(() => (dong.value ? (hoSo.value.get(dong.value._ma_ho_so) ?? []) : []).map(i => ({
  label: nhanDong(view.value[i]!), value: view.value[i]!._id })))
function chonHoSo(ma: string) {                        // đổi hồ sơ → dòng đầu của hồ sơ đó (D.78)
  const i = hoSo.value.get(ma)?.[0]
  if (i !== undefined) curId.value = view.value[i]!._id
}
const maHoSoLoc = computed(() => ['(tất cả)', ...[...new Set((bang.value?.dong ?? []).map(r => r._ma_ho_so))].sort()])
const tk = computed(() => thongKe(bang.value?.dong ?? []))
// thanh trạng thái (UProgressGroup): hai đoạn Đã kiểm (xanh) + Loại bỏ (xám) trên tổng số dòng; phần còn lại của rãnh = chưa kiểm
const thanhTk = computed(() => [{ value: tk.value.da, color: 'success' as const }, { value: tk.value.loai, color: '#9ca3af' }])

// ---------------------------------------------------------------- bản nháp form
const khoaNhap = computed(() => (dong.value && bang.value ? `${bang.value.phien}|${bang.value.bang}|${dong.value._id}` : ''))
const nhap = ref<NhapForm>({ o: {}, tt: CHUA, gc: '' })
let khoaDangNhap = ''
const cotForm = (d: DongRs) => (d.la_dong_don ? bang.value!.bo_cuc.don : bang.value!.bo_cuc.thuong).flatMap(([c]) => c)
function datNhap(d: DongRs) {
  nhap.value = nhapTuDong(d, cotForm(d))
}
// số ô trên form khác dòng trong bảng (chưa Lưu): rời trang / F5 thì hỏi lại
const conChuaLuu = computed(() => (dong.value && bang.value ? soOChuaLuu(nhap.value, nhapTuDong(dong.value, cotForm(dong.value))) : 0))
// dòng khác / bảng khác (cùng ID ở bảng khác → giá trị bảng mới — D.8) → nạp form; cùng khóa thì giữ ô đang gõ
watch(khoaNhap, (k, cu) => {
  if (!k || !dong.value) return
  if (k !== khoaDangNhap) {
    datNhap(dong.value)
    khoaDangNhap = k
    if (k !== cu) void nextTick(() => khungForm.value?.scrollTo({ top: 0 }))            // đổi dòng → cuộn về ô đầu (D.83)
  }
}, { immediate: true })
function napLaiNhap(daGui?: NhapForm, khoaGui?: string) {   // sau Lưu / ＋ / 🗑 / ↻ của chính mình: form nạp lại từ bảng (giữ chỗ cuộn)
  const truoc = nhap.value
  khoaDangNhap = ''
  if (!dong.value) return
  datNhap(dong.value)
  khoaDangNhap = khoaNhap.value
  // vẫn dòng vừa gửi: ô gõ thêm TRONG LÚC chờ lưu (khác bản đã gửi) giữ lại trên form, không bị bảng vừa đọc đè (soát PR #141)
  if (daGui && khoaGui === khoaNhap.value) {
    for (const [c, v] of Object.entries(truoc.o)) if (v !== daGui.o[c]) nhap.value.o[c] = v
    if (truoc.tt !== daGui.tt) nhap.value.tt = truoc.tt
    if (truoc.gc !== daGui.gc) nhap.value.gc = truoc.gc
  }
}

// ---------------------------------------------------------------- ảnh
let lanAnh = 0
async function napAnh() {
  const d = dong.value, b = bang.value
  if (!d || !b) { anh.value = { trang: [], vi_tri: {}, loi: '' }; return }
  const lan = ++lanAnh
  try {
    const r = await api.get<{ trang: TrangAnh[]; vi_tri: Record<string, ViTriO> }>('/api/ra-soat/trang-anh', { phien: b.phien, bang: b.bang, id: d._id })
    if (lan === lanAnh) anh.value = { ...r, loi: '' }
  } catch (e) {
    if (lan === lanAnh) anh.value = { trang: [], vi_tri: {}, loi: e instanceof LoiApi ? e.loi : 'Không đọc được ảnh trang.' }   // Q13: form vẫn dùng
  }
  void taiTruoc()
}
watch(() => [dong.value?._id, bang.value?.phien_ban], napAnh)
const daTaiTruoc = new Set<string>()
async function taiTruoc() {                            // ảnh hồ sơ KẾ trong danh sách: lần "Lưu và sang dòng kế" có ảnh ngay (D.131)
  const d = dong.value, b = bang.value
  if (!d || !b) return
  const ma = [...hoSo.value.keys()]
  const ke = ma[ma.indexOf(d._ma_ho_so) + 1]
  const i = ke !== undefined ? hoSo.value.get(ke)?.[0] : undefined
  if (i === undefined) return
  const id = view.value[i]!._id, khoa = `${b.phien}|${b.bang}|${b.phien_ban}|${id}`
  if (daTaiTruoc.has(khoa)) return
  daTaiTruoc.add(khoa)
  try {
    const r = await api.get<{ trang: TrangAnh[] }>('/api/ra-soat/trang-anh', { phien: b.phien, bang: b.bang, id })
    for (const t of r.trang) { const im = new Image(); im.src = t.url }
  } catch { /* tải trước hỏng: lượt xem thật sẽ báo */ }
}
function toiO(cot: string) {
  xem.value?.toiO(cot)
}

// ---------------------------------------------------------------- lưu / thêm dòng chép
const luu = useHanhDong(async (kieu: 'luu' | 'ke' | 'them') => {
  const d = dong.value, b = bang.value
  if (!d || !b) return
  const keId = dongKeId(view.value, idx.value)            // tính TRƯỚC khi lưu: lưu xong dòng có thể rời bộ lọc (D.74)
  const khoaXd = `${b.phien}|${b.bang}|${d._id}`
  const daGui: NhapForm = { o: { ...nhap.value.o }, tt: nhap.value.tt, gc: nhap.value.gc }
  const khoaGui = khoaNhap.value
  const r = await api.post<KetQuaLuu>(kieu === 'them' ? '/api/ra-soat/them-dong-chep' : '/api/ra-soat/luu', {
    phien: b.phien, bang: b.bang, phien_ban: b.phien_ban, id: d._id, form: daGui.o, trang_thai: daGui.tt, ghi_chu: daGui.gc,
  })
  if (r.khong_doi) {
    // 12/11/2026: "Lưu và sang dòng kế" ở dòng không sửa gì vẫn sang dòng kế (trước đó đứng yên, phải chọn tay ở ô Dòng); dòng cuối
    // hoặc đã tự sang dòng khác trong lúc chờ → chỉ báo
    const ke = kieu === 'ke' ? sauThaoTac({ kieu, idGui: d._id, idHien: curId.value, keId }).curId : undefined
    if (ke) curId.value = ke
    else thongBao(r.thong_bao, 'info')
    return
  }
  const sau = sauThaoTac({ kieu, idGui: d._id, idHien: curId.value, keId, idMoi: r.id_moi, coXungDot: !!r.xung_dot.length })
  canhBao.value = r.canh_bao
  soNen.value = r.so_nen
  if (r.xung_dot.length) xungDot[khoaXd] = r.xung_dot
  else delete xungDot[khoaXd]
  thongBao(r.thong_bao, r.xung_dot.length ? 'warning' : 'success', r.xung_dot.length ? 8 : 5)
  await napBang()
  if (kieu === 'them' && sau.curId) {
    if (boLoc.tt.length && !boLoc.tt.includes(CHUA)) {    // dòng mới là Chưa kiểm: bộ lọc đang ẩn nó → mở thêm, báo rõ (B8)
      boLoc.tt = [...boLoc.tt, CHUA]
      thongBao('Đã thêm "Chưa kiểm" vào bộ lọc trạng thái để mở dòng mới.', 'info')
    }
    if (boLoc.ma !== '(tất cả)' && boLoc.ma !== d._ma_ho_so) boLoc.ma = d._ma_ho_so
  }
  if (sau.curId !== undefined) curId.value = sau.curId      // có ô trùng thì ở lại dòng (D.65); đã tự sang dòng khác thì giữ
  if (sau.napForm) napLaiNhap(daGui, khoaGui)
})
function bamLuu(kieu: 'luu' | 'ke' | 'them') {
  void luu.chay(kieu)
}

// ---------------------------------------------------------------- xóa, đọc lại
const moXoa = ref(false)
const xoa = useHanhDong(async () => {
  const d = dong.value, b = bang.value
  if (!d || !b) return
  const keId = dongKeId(view.value, idx.value) ?? (idx.value > 0 ? view.value[idx.value - 1]!._id : null)     // tính trước khi xóa (D.76)
  const r = await api.post<{ thong_bao: string; canh_bao: string[] }>('/api/ra-soat/xoa-dong', { phien: b.phien, bang: b.bang, id: d._id })
  const sau = sauThaoTac({ kieu: 'xoa', idGui: d._id, idHien: curId.value, keId })
  canhBao.value = r.canh_bao
  thongBao(r.thong_bao, 'success')
  moXoa.value = false
  if (sau.curId !== undefined) curId.value = sau.curId
  await napBang()
  if (sau.napForm) napLaiNhap()
})
// 📂 thư mục hồ sơ đang xem (chế độ máy): dot/<phiên>/ho_so/<Mã>/ mở trên máy chạy máy chủ
const moHoSo = useHanhDong(async () => {
  if (!dong.value || !bang.value) return
  const r = await api.post<{ cau: string }>('/api/ra-soat/mo-ho-so', { phien: bang.value.phien, ma: dong.value._ma_ho_so })
  thongBao(r.cau, 'success')
})
const docLai = useHanhDong(async () => {
  await api.post('/api/ra-soat/doc-lai', { phien: phien.value, bang: bangTen.value })
  canhBao.value = []
  await napLai()
  napLaiNhap()
})
const tooltipDocLai = computed(() => ds.value?.che_do === 'drive' ? 'Đọc lại bảng trên kho; bỏ các ô đang gõ chưa lưu'
  : 'Đọc lại bảng từ file sau khi sửa bằng Excel; bỏ các ô đang gõ chưa lưu')
const chuThichXoa = computed(() => 'Chỉ cho dòng thừa (trùng): dòng đã xóa không còn trong bảng và không vào báo cáo Bước 5 — muốn giữ dấu vết trong báo cáo thì đặt Loại bỏ. '
  + (ds.value?.che_do === 'drive' ? 'Nội dung dòng ghi vào tab _NHAT_KY của Sheet.' : 'Bảng được sao lưu vào log/sao_luu_ra_soat/ trước khi xóa.'))

// ---------------------------------------------------------------- phím tắt (ngoài khung ảnh)
function phim(e: KeyboardEvent) {
  if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey) || !dong.value) return
  if ((e.target as HTMLElement | null)?.closest?.('.gtdd-anh')) return
  e.preventDefault()
  bamLuu(e.shiftKey ? 'ke' : 'luu')
}
// Rời trang / tải lại khi form còn ô chưa lưu: trình duyệt hỏi lại (bản nháp không nhớ qua lần tải lại)
function canhBaoRoi(e: BeforeUnloadEvent) {
  if (conChuaLuu.value) e.preventDefault()
}
// chuyển trang trong ứng dụng khi form còn ô chưa lưu: hỏi lại (bản nháp không giữ khi rời trang)
onBeforeRouteLeave(() => {
  const n = conChuaLuu.value
  return !n || window.confirm(`Còn ${n} ô chưa lưu ở dòng ${dong.value?._id ?? ''} — rời trang thì các ô này mất. Rời trang?`)
})
onMounted(() => { window.addEventListener('keydown', phim); window.addEventListener('beforeunload', canhBaoRoi) })
onBeforeUnmount(() => { window.removeEventListener('keydown', phim); window.removeEventListener('beforeunload', canhBaoRoi) })

const DS_TT: string[] = [...TRANG_THAI]
const luaChonPhien = computed(() => (ds.value?.phien ?? []).map(p => ({ label: p.ma + (p.xong ? '' : ' (đang chạy / dở dang)'), value: p.ma })))
const luaChonBang = computed(() => (ds.value?.phien.find(p => p.ma === phien.value)?.bang ?? []).map(t => ({ label: t, value: t })))
const xdHien = computed(() => xungDot[khoaNhap.value] ?? [])
const daLamNhan = computed(() => {
  const d = bang.value?.da_lam
  if (!d || (!d.ma.length && !d.to_thua.length)) return ''
  return `${d.ma.length} hồ sơ của phiên đã có trong ${d.ten} (đã làm) — Bước 5 không xuất, không đánh dấu sổ`
    + (d.to_thua.length ? `; ${d.to_thua.length} dòng có tờ/thửa trùng dưới mã khác` : '')
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <BlockedPageNotice v-if="cong" :loi="cong" />
    <HopThongBao v-else-if="loi" muc="error" :cau="loi" />
    <HopThongBao v-else-if="ds && !ds.phien.length" muc="warning" :cau="ds.cau" />
    <template v-else-if="ds">
      <UAlert v-for="(c, i) in canhBao" :key="`cb${i}`" color="warning" variant="subtle" :description="c" />

      <!-- hàng ô chọn: Phiên · Bảng rà soát · Hồ sơ · Dòng (2 : 2 : 3 : 4) -->
      <div class="grid grid-cols-[2fr_2fr_3fr_4fr] items-end gap-3">
        <label class="flex min-w-0 flex-col gap-1 text-sm">Phiên
          <USelect :model-value="phien" :items="luaChonPhien" class="w-full" @update:model-value="(v: string) => doiPhien(v)" />
        </label>
        <label class="flex min-w-0 flex-col gap-1 text-sm">Bảng rà soát
          <USelect :model-value="bangTen" :items="luaChonBang" class="w-full" @update:model-value="(v: string) => doiBang(v)" />
        </label>
        <label class="flex min-w-0 flex-col gap-1 text-sm">Hồ sơ
          <USelectMenu :model-value="dong?._ma_ho_so" :items="luaChonHoSo" value-key="value" :disabled="!dong" class="w-full"
                       @update:model-value="(v: string) => chonHoSo(v)" />
        </label>
        <label class="flex min-w-0 flex-col gap-1 text-sm">Dòng người–thửa trong hồ sơ
          <USelect :model-value="dong?._id" :items="luaChonDong" :disabled="!dong" class="w-full" @update:model-value="(v: string) => (curId = v)" />
        </label>
      </div>

      <HopThongBao v-if="loiBang" :muc="loiBang.startsWith('Phiên này chưa có bảng') ? 'warning' : 'error'" :cau="loiBang" />
      <template v-else-if="bang">
        <HopThongBao v-if="bang.cau_trong" muc="info" :cau="bang.cau_trong" />
        <template v-else>
          <!-- hồ sơ đã làm (máy) -->
          <p v-if="bang.da_lam?.canh_bao" class="text-sm text-[var(--gtdd-chu-phu)]">⚠ {{ bang.da_lam.canh_bao }}</p>
          <UCollapsible v-else-if="daLamNhan">
            <UButton :label="daLamNhan" :icon="bieuTuong('task_alt')" color="neutral" variant="ghost" size="sm" />
            <template #content>
              <ul class="list-disc pl-6 text-sm">
                <li v-for="[m, d] in bang.da_lam!.ma" :key="m"><code>{{ m }}</code> — dòng {{ d.slice(0, 5).join(', ') }}{{ d.length > 5 ? ' …' : '' }} của {{ bang.da_lam!.ten }}</li>
              </ul>
              <template v-if="bang.da_lam!.to_thua.length">
                <p class="text-sm">Tờ/thửa V/W trùng một dòng của danh sách dưới <strong>mã khác</strong> (GCN cấp đổi? quy đổi tờ sai?) — vẫn xuất, chỉ báo:</p>
                <ul class="list-disc pl-6 text-sm">
                  <li v-for="[i, k, m, d] in bang.da_lam!.to_thua" :key="i"><code>{{ i }}</code>: thửa {{ k }} — <code>{{ m }}</code> (dòng {{ d }})</li>
                </ul>
              </template>
            </template>
          </UCollapsible>

          <!-- thanh trạng thái + nút biểu tượng -->
          <div class="flex items-center gap-2">
            <div class="rs-tt min-w-0 flex-1">
              <UProgressGroup :items="thanhTk" :max="tk.n || 1" size="md" class="w-[140px] flex-none"
                              :title="`Đã kiểm ${tk.da} · Loại bỏ ${tk.loai} · Chưa kiểm ${tk.chua}`" />
              <b :class="{ 'rs-tt-xong': tk.n && !tk.chua }">Đã xong {{ tk.xong }}/{{ tk.n }}</b><span class="rs-tt-pt">{{ tk.pt }} %</span>
              <UBadge :label="`${tk.da} đã kiểm`" :icon="bieuTuong('check_circle')" color="success" variant="subtle" class="flex-none rounded-full" />
              <UBadge :label="`${tk.loai} loại bỏ`" :icon="bieuTuong('block')" color="neutral" variant="subtle" class="flex-none rounded-full" />
              <UBadge :label="`${tk.chua} chưa kiểm`" :icon="bieuTuong('radio_button_unchecked')" :color="tk.chua ? 'warning' : 'neutral'"
                      variant="subtle" class="flex-none rounded-full" />
              <span v-if="soNen && view.length" class="rs-tt-so rs-tt-so-nen" :title="soNen">· {{ soNen }}</span>
            </div>
            <UPopover>
              <UTooltip text="Bộ lọc"><UButton :icon="bieuTuong('filter_alt')" color="neutral" variant="ghost" aria-label="Bộ lọc" /></UTooltip>
              <template #content>
                <div class="flex w-72 flex-col gap-3 p-3">
                  <label class="flex flex-col gap-1 text-sm">Trạng thái
                    <USelectMenu v-model="boLoc.tt" :items="DS_TT" multiple placeholder="Chọn trạng thái" class="w-full" />
                  </label>
                  <label class="flex flex-col gap-1 text-sm">Mã hồ sơ
                    <USelectMenu v-model="boLoc.ma" :items="maHoSoLoc" class="w-full" />
                  </label>
                  <UCheckbox v-model="boLoc.thieu" label="Chỉ dòng thiếu C/D/I/J" />
                </div>
              </template>
            </UPopover>
            <UPopover v-model:open="moXoa" :disabled="!dong">
              <UTooltip text="Xóa hẳn dòng người–thửa đang xem khỏi bảng (dòng thừa, trùng)">
                <UButton :icon="bieuTuong('delete')" color="neutral" variant="ghost" :disabled="!dong" aria-label="Xóa dòng" />
              </UTooltip>
              <template #content>
                <div v-if="dong" class="flex w-80 flex-col gap-2 p-3 text-sm">
                  <p>Xóa hẳn dòng <strong>{{ dong._id || '(không ID)' }}</strong> — {{ (dong.H as string) || '(chưa có tên)' }} khỏi bảng rà soát?</p>
                  <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ chuThichXoa }}</p>
                  <UAlert v-if="dong.ly_do_khong_xoa" color="warning" variant="subtle" :description="dong.ly_do_khong_xoa" />
                  <UButton label="Xóa dòng này" color="primary" block :disabled="!!dong.ly_do_khong_xoa" :loading="xoa.dang.value" @click="xoa.chay()" />
                </div>
              </template>
            </UPopover>
            <UTooltip v-if="bang.che_do !== 'drive'" text="Mở thư mục hồ sơ đang xem trong Explorer (PDF GCN / GT và file máy đọc của phiên)">
              <UButton :icon="bieuTuong('folder_open')" color="neutral" variant="ghost" :disabled="!dong" :loading="moHoSo.dang.value"
                       aria-label="Mở thư mục hồ sơ" @click="moHoSo.chay()" />
            </UTooltip>
            <UTooltip :text="tooltipDocLai">
              <UButton :icon="bieuTuong('doc_lai')" color="neutral" variant="ghost" :loading="docLai.dang.value" aria-label="Đọc lại bảng"
                       @click="docLai.chay()" />
            </UTooltip>
            <UTooltip text="Đổi bên form ↔ khung ảnh (trình duyệt nhớ)">
              <UButton :icon="bieuTuong('swap_horiz')" color="neutral" variant="ghost" aria-label="Đổi bên" @click="chia?.doiBen()" />
            </UTooltip>
            <UPopover>
              <UTooltip text="Hướng dẫn và phím tắt"><UButton :icon="bieuTuong('help')" color="neutral" variant="ghost" aria-label="Hướng dẫn" /></UTooltip>
              <template #content>
                <div class="flex max-h-[70vh] w-[34rem] flex-col gap-3 overflow-auto p-3 text-sm">
                  <div class="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-b border-[var(--gtdd-vien)] pb-3">
                    <span class="flex items-center gap-1"><UKbd value="meta" /><UKbd value="enter" /> Lưu</span>
                    <span class="flex items-center gap-1"><UKbd value="meta" /><UKbd value="shift" /><UKbd value="enter" /> Lưu và sang dòng kế</span>
                    <span class="flex items-center gap-1"><UKbd value="Tab" /> Sang ô kế</span>
                  </div>
                  <MarkdownNhe :cau="ds.huong_dan" />
                </div>
              </template>
            </UPopover>
          </div>

          <UEmpty v-if="!view.length" :icon="bieuTuong('filter_alt')" variant="naked" title="Không có dòng khớp bộ lọc"
                  description="Đổi điều kiện ở nút Bộ lọc phía trên để thấy lại các dòng." />
          <template v-else-if="dong">
            <!-- chip vấn đề -->
            <div v-if="dong._issues.length" class="vd-chips" :class="{ mo: moChip }">
              <UBadge as="button" type="button" :label="`${dong._issues.length} vấn đề`" color="warning" variant="solid" class="cursor-pointer"
                      :trailing-icon="bieuTuong(moChip ? 'keyboard_arrow_up' : 'keyboard_arrow_down')" title="Bấm để xem hết / thu gọn"
                      @click="moChip = !moChip" />
              <UBadge v-for="(v, i) in dong._issues" :key="i" :label="v" color="warning" variant="subtle"
                      :ui="{ label: moChip ? 'whitespace-normal' : '' }" />
            </div>
            <SplitPane ref="chia" nho-trai="gtdd_rs_trai" nho-doi="gtdd_rs_doi">
              <template #trai>
                <div ref="khungForm" class="h-full overflow-auto rounded-xl border border-[var(--gtdd-vien)]">
                  <FormDong v-model:nhap="nhap" :dong="dong" :bo-cuc="dong.la_dong_don ? bang.bo_cuc.don : bang.bo_cuc.thuong" :ten-cot="bang.ten_cot"
                            :goi-y="bang.goi_y" :dang="luu.dang.value" :xung-dot="xdHien" @tieu-diem="toiO" @luu="bamLuu" />
                </div>
              </template>
              <template #phai>
                <ImageViewer ref="xem" :trang="anh.trang" :vi-tri="anh.vi_tri" :id-dong="dong._id" :loi="anh.loi"
                             :khoa-nho="`gtdd_viewer:${bang.phien}/${bang.bang}`" />
              </template>
            </SplitPane>
          </template>
        </template>
      </template>
      <KhungCho v-else-if="dangTai" kieu="chia" cau="Đang đọc bảng rà soát…" />
    </template>
    <KhungCho v-else kieu="chia" cau="Đang đọc danh sách phiên…" />
  </div>
</template>

<style scoped>
.rs-tt { display: flex; align-items: center; gap: 10px; min-height: 40px; padding: 4px 12px; border: 1px solid #dbe3ef; border-radius: 12px;
  background: #f3f6fb; font-size: 14px; white-space: nowrap; overflow: hidden; }
.rs-tt-xong { color: #15803d; }
.rs-tt-pt { color: #1d4ed8; font-weight: 600; }
.rs-tt-so { color: #4b5563; font-size: 13px; }
.rs-tt-so-nen { min-width: 0; overflow: hidden; text-overflow: ellipsis; color: #6b7280; }
.vd-chips { display: flex; flex-wrap: nowrap; gap: 4px 6px; overflow: hidden;
  -webkit-mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent); }
.vd-chips.mo { flex-wrap: wrap; -webkit-mask-image: none; mask-image: none; }
.vd-chips > * { flex: none; }
.vd-chips.mo > * { flex: 0 1 auto; text-align: left; }
</style>
