<script setup lang="ts">
// Hộp "Báo cáo Bước 5" của trang Rà soát OCR trên máy chủ trung tâm (15/11/2026): xuất báo cáo của phiên + bảng đang mở (việc
// do máy chủ làm — bao-cao-tt.ts), tải về, đánh dấu / bỏ đánh dấu đã bàn giao. Nhãn dùng chung với form Bước 5 của trang Chạy bước OCR
// (chay_buoc/bao-cao.ts).
// 17/11/2026: ô "Xuất kèm hồ sơ GCN/GT" như Bước 5 trên máy (ở Phiên này và (cả xã)) — máy chủ xếp file GCN / GT theo quy tắc của Bước 5,
// trang báo cỡ ước lượng của gói theo Phạm vi; báo cáo có gói thì thêm nút Hồ sơ: xin vé tải rồi trình duyệt tải thẳng file ZIP xuống
// đĩa (dạng luồng, như Tải ZIP của Chia phiên). 24/11/2026: vé dùng được 12 giờ, đứt mạng thì trình duyệt tải tiếp từ chỗ đứt; gói lớn
// thì câu báo nhắc để máy không ngủ (cauDangTai).
// 17/11/2026: ô "Báo cáo của" — Phiên này (phiên + bảng đang mở, như trước) hay (cả xã): một báo cáo gom các thôn đã OCR xong + ô Kèm
// đơn ĐKĐĐ, cùng chữ và cùng cách chọn với Bước 5 trên máy khi ô Địa bàn ở "(cả xã)" (FormOcr5.vue); bảng Phiên đưa vào báo cáo; ba ô số
// Đã kiểm / Chưa kiểm / Loại bỏ ở cả hai chế độ.
// 16/11/2026: số hồ sơ đã bàn giao / chờ bàn giao của bảng, cảnh báo hồ sơ sửa sau bàn giao (như thẻ Tiến độ rà soát của Bước 5 trên
// máy) và bảng "Hồ sơ của bảng" — từng hồ sơ đang ở tình trạng nào, bàn giao trong báo cáo nào.
// 16/11/2026: phiên đơn ĐKĐĐ (ddk_<thôn>) → ô Kèm Thông báo kết quả đăng ký đất đai (+ số bắt đầu, ngày) như Bước 5 trên máy; báo cáo
// có thông báo thì thêm nút tải file Word đó.
// 24/11/2026: máy chủ chép mỗi báo cáo vừa xuất (kèm Thông báo, gói hồ sơ) lên Drive, thư mục "Bàn giao tự động — <xã>" — hàng báo
// cáo có nút Drive mở thư mục của báo cáo; còn đang chép thì nhãn "Đang lên Drive n/N", hộp hỏi lại mỗi 15 giây.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { CAO_BANG_360, CAO_BANG_GOM } from '../../kich-thuoc'
import { DAI_GHI_CHU_BAN_GIAO_TOI_DA } from '../../gioi-han'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { capXaDangChon } from '../../api/web'
import { bieuTuong } from '../../bieu-tuong'
import { chu, dinhDangSo, type KhoaChu } from '../../ngon-ngu'
import { CHE_DO_XUAT, HELP_CHE_DO_XUAT, HELP_PHAM_VI, ngayVn, NHAN_PHAM_VI, PHAM_VI, XUAT_HO_SO } from '../chay_buoc/bao-cao'
import type { Cot } from '../chung/bang'
import { chuCaXa, chuThon, chuThonNho } from '../chung/cap-don-vi'
import BangDuLieu from '../chung/bang/BangDuLieu.vue'
import Metric from '../chung/Metric.vue'
import OTruong from '../chung/OTruong.vue'
import { banGiaoDrive, banGiaoPhien, baoCaoGom, boDanhDau, cauConChuaKiem, cauDongHoSo, cauDriveCho, cauGoiThieu, cauSuaSauBanGiao,
  cauUocKem, cauViec, choViec, coHien, dangMo, danhDau, dsBaoCao, gioMay, HELP_XUAT_HO_SO, MAU_TINH_TRANG, ngayBanGiao, NHAN_TINH_TRANG, NHIP_DRIVE_MS,
  phienGom, soBanGiao, taiThongBao, taiVe, thonChuaXong, thonConChuaKiem, thonXong, tongCuaBang, tongGom, uocKem, veTaiHoSo, viecDangMo, xuat, xuatGom,
  GOI_Y_BAN_GIAO_KHI_XONG, ketThucXuat, NHAN_BAN_GIAO_KHI_XONG, nhanLoiGom,
  type BanGiaoDrive, type BanGiaoPhien, type BaoCaoGom, type BaoCaoTt, type DongGom, type HoSoBg, type SoBanGiao, type ViecTt } from './bao-cao-tt'
import { cauDangTai, moLienKetTai } from './chia-gop-nguon'
import { nhanCanhBaoPhienRs } from './ra-soat'
import { TRE_THU_HOI_URL_MS } from '../../thoi-gian'

const props = defineProps<{ diaBanId: number; phienId: number; phien: string; bang: string; chuaKiem: number }>()
const mo = defineModel<boolean>('open', { required: true })

const tach = ref(false)
const phamVi = ref('chua-ban-giao')
const xuatHoSo = ref('khong')
// giá trị chọn là mã (dat-chuan/tach), không phải nhãn — nhãn đổi theo ngôn ngữ (#1046); gửi máy chủ vẫn là tach_chua_dat
const cheDoXuat = computed({ get: () => (tach.value ? 'tach' : 'dat-chuan'), set: (x: string) => { tach.value = x === 'tach' } })
const dsCheDoXuat = computed(() => CHE_DO_XUAT.map(c => ({ label: chu(c.label), value: c.value })))
const dsPhamVi = computed(() => PHAM_VI.map(c => ({ label: chu(c.label), value: c.value })))
const dsXuatHoSo = computed(() => XUAT_HO_SO.map(c => ({ label: chu(c.label), value: c.value })))
// ---- (cả xã): gom các thôn đã OCR xong vào một báo cáo (17/11/2026)
const caXaChu = computed(() => `(${chuCaXa(capXaDangChon())})`)       // "(cả xã)" / "(cả phường)" (28/11/2026)
const CUA = computed(() => [{ label: chu('rsbc.phien_nay'), value: 'phien' }, { label: caXaChu.value, value: 'ca_xa' }])
const cua = ref<'phien' | 'ca_xa'>('phien')
const caXa = computed(() => cua.value === 'ca_xa')
const gom = ref<BaoCaoGom | null>(null)
const xong = computed(() => thonXong(gom.value?.thon ?? []))
const chuaXong = computed(() => thonChuaXong(gom.value?.thon ?? []))
const thonChon = ref<string[] | null>(null)          // null: chưa chọn tay — mọi thôn gom được (đã OCR xong, có bảng ra_soat.xlsx)
const thon = computed({
  get: () => (thonChon.value ?? (gom.value?.thon ?? []).filter(t => t.ocr && !t.ocr.loi).map(t => t.ten)).filter(t => xong.value.includes(t)),
  set: (x: string[]) => { thonChon.value = x },
})
const kemDdk = ref(false)
const coThonDdk = computed(() => (gom.value?.thon ?? []).some(t => t.ocr && t.ddk))
const thonDdk = computed(() => (gom.value?.thon ?? []).filter(t => t.ddk && thon.value.includes(t.ten)).map(t => t.ten))
const dsGom = computed(() => phienGom(gom.value?.thon ?? [], thon.value, kemDdk.value))
const motPhien = computed(() => (caXa.value && dsGom.value.length === 1 ? dsGom.value[0]!.id : null))   // một thôn → báo cáo của riêng phiên đó
const dsMot = ref<BaoCaoTt[]>([])
const coDdk = computed(() => (caXa.value ? dsGom.value.some(p => p.don) : props.phien.startsWith('ddk_')))
const kemTb = ref(false)
const banGiaoKhiXong = ref(false)                    // CN-4: tắt sẵn; mỗi lần bấm Xuất xong thì tắt lại (không đánh dấu nhầm lần sau)
const soTb = ref<number | null>(null)
const ngayTb = ref('')
const ds = ref<BaoCaoTt[]>([])
const so = ref<SoBanGiao | null>(null)
const bg = ref<BanGiaoPhien | null>(null)            // hồ sơ của bảng đối chiếu với sổ bàn giao
const moHoSo = ref(false)
const dangTai = ref(false)
const loi = ref('')
const viec = ref<ViecTt | null>(null)
const loiViec = ref('')

// mỗi lần mở hộp / đổi phiên là một "lượt": phản hồi và việc đang theo dõi của lượt trước không ghi vào lượt sau
let luot = 0
// bàn giao tự động lên Drive: còn báo cáo đang chép thì hỏi lại theo nhịp, chỉ khi hộp đang mở
const drive = ref<BanGiaoDrive | null>(null)
const driveCua = (b: BaoCaoTt) => (drive.value?.bat ? drive.value.bao_cao[String(b.id)] : undefined)
let henDrive: ReturnType<typeof setTimeout> | undefined
async function napDrive() {
  const l = luot
  const d = await banGiaoDrive(props.diaBanId).catch(() => null)    // không hỏi được: coi như chưa bật bàn giao Drive, lần nạp sau hỏi lại
  if (l === luot) drive.value = d
}
watch(drive, d => {
  clearTimeout(henDrive)
  if (d?.bat && Object.values(d.bao_cao).some(x => x.trang_thai === 'cho')) henDrive = setTimeout(() => { if (mo.value) void napDrive() }, NHIP_DRIVE_MS)
})
onBeforeUnmount(() => clearTimeout(henDrive))
async function nap() {
  const l = luot
  void napDrive()
  dangTai.value = true
  try {
    if (caXa.value) {
      const [g, s] = await Promise.all([baoCaoGom(props.diaBanId), soBanGiao(props.diaBanId)])
      if (l !== luot) return
      gom.value = g
      so.value = s
      void napMot()
    } else {
      const [bc, s, b] = await Promise.all([dsBaoCao(props.phienId), soBanGiao(props.diaBanId), banGiaoPhien(props.phienId, props.bang)])
      if (l !== luot) return
      ds.value = bc
      so.value = s
      bg.value = b
    }
    loi.value = ''
  } catch (e) {
    if (l === luot) loi.value = e instanceof LoiApi ? e.loi : chu('rsbc.loi_doc_ds')
  } finally {
    if (l === luot) dangTai.value = false
  }
}
async function theoDoi(v: ViecTt) {
  const l = luot
  viec.value = v
  loiViec.value = ''
  try {
    const cuoi = await choViec(v, { capNhat: x => { if (l === luot) viec.value = x }, conTheoDoi: () => l === luot && mo.value })
    if (!cuoi || l !== luot) return
    viec.value = null
    const kt = ketThucXuat(cuoi)                      // câu báo nổi (xong / gói rỗng / đánh dấu bàn giao) và câu lỗi (lỗi / hủy)
    for (const b of kt.bao) thongBao(b.cau, b.muc, b.giay)
    loiViec.value = kt.loi
    await nap()
  } catch (e) {
    if (l !== luot) return
    viec.value = null
    loiViec.value = e instanceof LoiApi ? e.loi : chu('rsbc.loi_tien_do')
  }
}
// (cả xã) mà chỉ ra một phiên (một thôn, không kèm đơn): báo cáo là của riêng phiên đó — bảng Báo cáo đã xuất liệt kê báo cáo của nó
async function napMot() {
  const id = motPhien.value
  const bc = id === null ? [] : await dsBaoCao(id).catch(() => [])  // bảng phụ: lỗi thì để trống — lỗi mạng đã hiện ở loi (nap)
  if (id === motPhien.value) dsMot.value = bc
}
watch(motPhien, () => { void napMot() })
watch(mo, m => { if (!m) banGiaoKhiXong.value = false })   // đóng hộp mà chưa xuất: lần mở sau ô bàn giao lại tắt
watch(() => props.diaBanId, () => {
  gom.value = null
  thonChon.value = null
  cua.value = 'phien'
})
watch(() => [mo.value, props.phienId, props.bang, cua.value], async ([dang]) => {
  luot++
  viec.value = null
  loiViec.value = ''
  if (!dang) return
  const l = luot
  ds.value = []
  bg.value = null
  void nap()
  // người khác vừa bấm xuất, hay mình đóng hộp giữa chừng
  const v = await viecDangMo(props.diaBanId, caXa.value ? null : props.phienId).catch(() => null)   // không hỏi được: coi như không có việc đang xuất
  if (v && l === luot) void theoDoi(v)
}, { immediate: true })

const bamXuat = useHanhDong(async () => {
  loiViec.value = ''
  const tb = coDdk.value && kemTb.value ? { thong_bao: true, tb_so_dau: soTb.value || null, tb_ngay: ngayTb.value || null } : {}
  const chung = { tach_chua_dat: tach.value, pham_vi: phamVi.value, ...(xuatHoSo.value !== 'khong' ? { xuat_ho_so: xuatHoSo.value } : {}), ...tb,
    ...(banGiaoKhiXong.value ? { ban_giao: {} } : {}) }
  banGiaoKhiXong.value = false
  void theoDoi(caXa.value ? await xuatGom(props.diaBanId, { thon: thon.value, kem_ddk: kemDdk.value, ...chung })
    : await xuat(props.phienId, { bang: props.bang, ...chung }))
})
const dangXuat = computed(() => bamXuat.dang.value || dangMo(viec.value))
const dsHien = computed(() => (!caXa.value ? ds.value : motPhien.value !== null ? dsMot.value : gom.value?.bao_cao ?? []))
// số của các bảng sẽ xuất: bảng đang mở, hoặc ra_soat.xlsx của từng phiên được gom
const tong = computed(() => (caXa.value ? (dsGom.value.length ? tongGom(dsGom.value) : null) : bg.value ? tongCuaBang(bg.value) : null))
const conChuaKiem = computed(() => (caXa.value ? tong.value?.chua ?? 0 : props.chuaKiem))
// cỡ ước lượng của gói hồ sơ GCN / GT theo Phạm vi đang chọn (máy chủ tính sẵn cho từng bảng)
const uoc = computed(() => (xuatHoSo.value === 'khong' ? null
  : uocKem(caXa.value ? dsGom.value.map(p => p.ho_so_kem) : [bg.value?.ho_so_kem], phamVi.value)))

const dangTaiVe = ref<string | null>(null)
const tai = useHanhDong(async (bc: BaoCaoTt, tb = false) => {
  dangTaiVe.value = `${bc.id}${tb ? 'tb' : ''}`
  try {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await (tb ? taiThongBao(bc.id) : taiVe(bc.id)))
    a.download = tb ? bc.thong_bao?.ten || 'ThongBao_KetQua.docx' : bc.ten
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), TRE_THU_HOI_URL_MS)
  } finally {
    dangTaiVe.value = null
  }
})

// gói hồ sơ GCN / GT: xin vé tải rồi cho trình duyệt tải thẳng file ZIP xuống đĩa (dạng luồng — gói nhiều GB cũng được)
const taiHoSo = useHanhDong(async (bc: BaoCaoTt) => {
  dangTaiVe.value = `${bc.id}hs`
  try {
    const v = await veTaiHoSo(bc.id)
    moLienKetTai(v.url, v.ten)
    const [cau, giay] = cauDangTai(v.ten, v.co, chu('rsbc.nut_ho_so'))
    thongBao(cau, 'success', giay)
  } finally {
    dangTaiVe.value = null
  }
})

const COT = computed<Cot<BaoCaoTt>[]>(() => [
  { khoa: 'ten', nhan: chu('rsbc.cot_bao_cao'), lop: 'whitespace-normal' },
  { khoa: 'tao_luc', nhan: chu('rsbc.cot_xuat_luc'), giaTri: b => gioMay(b.tao_luc) },
  { khoa: 'so_ho_so', nhan: chu('rsbc.cot_ho_so'), so: true },
  { khoa: 'ban_giao', nhan: chu('rsbc.cot_ban_giao'), giaTri: b => b.ban_giao?.ngay ?? '' },
  { khoa: 'thao_tac', nhan: '', thaoTac: true },
])

const COT_HS = computed<Cot<HoSoBg>[]>(() => [
  { khoa: 'ma', nhan: chu('rsbc.cot_ma_ho_so') },
  { khoa: 'so_dong', nhan: chu('rsbc.cot_dong'), giaTri: cauDongHoSo },
  { khoa: 'tinh_trang', nhan: chu('rsbc.cot_ban_giao'), loc: 'chon', giaTri: h => chu(NHAN_TINH_TRANG[h.tinh_trang]) },
  { khoa: 'ngay', nhan: chu('rsbc.cot_ngay_ban_giao'), giaTri: ngayBanGiao },
  { khoa: 'bao_cao', nhan: chu('rsbc.cot_bao_cao'), lop: 'whitespace-normal' },
  { khoa: 'ghi_chu', nhan: chu('rsbc.cot_ghi_chu'), lop: 'whitespace-normal' },
])
// chữ thôn theo cấp địa bàn: 'Thôn' / 'TDP' (27/11/2026)
const chuT = computed(() => chuThon(capXaDangChon()))
const chuTn = computed(() => chuThonNho(capXaDangChon()))
const COT_GOM = computed<Cot<DongGom>[]>(() => [
  { khoa: 'thon', nhan: chuT.value },
  { khoa: 'ma', nhan: chu('rsbc.cot_phien') },
  { khoa: 'da_kiem', nhan: chu('rsbc.cot_da_kiem'), so: true },
  { khoa: 'chua_kiem', nhan: chu('rsbc.cot_chua_kiem'), so: true },
  { khoa: 'loai_bo', nhan: chu('rsbc.cot_loai_bo'), so: true },
  { khoa: 'ghi_chu', nhan: chu('rsbc.cot_ghi_chu'), lop: 'whitespace-normal', giaTri: p => (p.loi ? nhanLoiGom(p.loi) : nhanCanhBaoPhienRs(p.canh_bao)) },
])
const nghin = (n: number) => dinhDangSo(n)

// hộp Đánh dấu đã bàn giao / Bỏ đánh dấu (như form Bước 5 trên máy)
const hop = ref<{ kieu: 'danh' | 'bo'; bc: BaoCaoTt } | null>(null)
const moHop = computed({ get: () => !!hop.value, set: (x: boolean) => { if (!x) hop.value = null } })
const ngayBg = ref('')
const ghiChuBg = ref('')
const loiHop = ref('')
function moDanhDau(bc: BaoCaoTt) {
  hop.value = { kieu: 'danh', bc }
  ngayBg.value = bc.ban_giao?.ngay || new Date().toLocaleDateString('sv')    // YYYY-MM-DD theo giờ máy
  ghiChuBg.value = bc.ban_giao?.ghi_chu ?? ''
  loiHop.value = ''
}
function moBo(bc: BaoCaoTt) {
  hop.value = { kieu: 'bo', bc }
  loiHop.value = ''
}
const ghiHop = useHanhDong(async () => {
  const h = hop.value
  if (!h) return
  try {
    if (h.kieu === 'danh') {
      const r = await danhDau(h.bc.id, ngayBg.value || null, ghiChuBg.value)
      thongBao(chu('rsbc.da_danh_dau', { so: r.so_ho_so }), 'success')
    } else {
      const r = await boDanhDau(h.bc.id)
      thongBao(chu('rsbc.da_bo_danh_dau', { so: r.so_ho_so }))
    }
    hop.value = null
  } catch (e) {
    if (e instanceof LoiApi) {
      loiHop.value = e.loi
      return
    }
    throw e
  }
  await nap()
})
</script>

<template>
  <UModal v-model:open="mo" :title="chu('rsbc.tieu_de', { noi: caXa ? caXaChu : phien })" :description="caXa ? chu('rsbc.mo_ta_ca_xa', { thon: chuTn }) : bang"
          :ui="{ content: 'max-w-5xl' }">
    <template #body>
      <div class="flex flex-col gap-3">
        <div class="grid items-end gap-3 md:grid-cols-[var(--gtdd-phan-1)_var(--gtdd-phan-1-4)_var(--gtdd-phan-1-4)_auto]">
          <OTruong :nhan="chu('rsbc.bao_cao_cua')" :goi-y="chu('rsbc.goi_y_bao_cao_cua', { ca_xa: caXaChu, thon: chuTn })">
            <USelect v-model="cua" :items="CUA" class="w-full" />
          </OTruong>
          <OTruong :nhan="chu('rsbc.che_do_xuat')" :goi-y="chu(HELP_CHE_DO_XUAT)">
            <USelect v-model="cheDoXuat" :items="dsCheDoXuat" class="w-full" />
          </OTruong>
          <OTruong :nhan="chu('rsbc.pham_vi')" :goi-y="chu(HELP_PHAM_VI)">
            <USelect v-model="phamVi" :items="dsPhamVi" class="w-full" />
          </OTruong>
          <UButton :label="chu('rsbc.xuat_bao_cao')" :icon="bieuTuong('description')" color="primary" :loading="dangXuat" :disabled="caXa && !dsGom.length"
                   @click="bamXuat.chay()" />
        </div>
        <div class="grid items-end gap-3 md:grid-cols-[var(--gtdd-phan-1)_var(--gtdd-phan-2-8)]">
          <OTruong :nhan="chu('rsbc.xuat_kem')" :goi-y="chu(HELP_XUAT_HO_SO)">
            <USelect v-model="xuatHoSo" :items="dsXuatHoSo" class="w-full" />
          </OTruong>
          <p v-if="uoc" class="pb-1.5 text-sm text-[var(--gtdd-chu-phu)]">{{ cauUocKem(uoc) }}</p>
        </div>
        <template v-if="caXa && gom">
          <UAlert v-if="!xong.length" color="warning" variant="subtle"
                  :description="chu('rsbc.chua_thon_ocr', { thon: chuTn })" />
          <OTruong v-else :nhan="chu('rsbc.thon_dua_vao', { thon: chuT })"
                   :goi-y="chu('rsbc.goi_y_thon_dua_vao', { thon: chuTn })">
            <USelectMenu v-model="thon" :items="xong" multiple class="w-full" />
          </OTruong>
          <p v-if="chuaXong.length" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('rsbc.thon_chua_ocr', { thon: chuT }) }} {{ chuaXong.join(', ') }}</p>
          <div v-if="coThonDdk" class="flex items-center gap-1">
            <UCheckbox v-model="kemDdk" :label="chu('rsbc.kem_don', { thon: chuTn })" />
            <span class="text-sm text-[var(--gtdd-chu-phu)]">— {{ thonDdk.length ? thonDdk.join(', ') : chu('rsbc.thon_chua_co_phien_don', { thon: chuTn }) }}</span>
          </div>
          <template v-if="dsGom.length">
            <p class="text-sm font-medium">{{ chu('rsbc.phien_dua_vao') }}</p>
            <!-- không chia trang có chủ đích: mỗi thôn chọn một, hai dòng (kèm đơn) — vài chục dòng là nhiều nhất, cuộn trong khung -->
            <BangDuLieu :cot="COT_GOM" :dong="dsGom" khoa-dong="ma" :nhan-dong="p => p.ma" :co-trang="0" :cao="CAO_BANG_GOM" khong-tim />
            <UAlert v-for="p in dsGom.filter(x => x.loi)" :key="`loi-${p.ma}`" color="error" variant="subtle"
                    :description="chu('rsbc.loi_bang_gom', { thon: p.thon, don: p.don ? chu('rsbc.don_suffix') : '', loi: nhanLoiGom(p.loi), thon_nho: chuTn })" />
            <UAlert v-for="p in dsGom.filter(x => x.canh_bao)" :key="`cb-${p.ma}`" color="warning" variant="subtle"
                    :description="chu('rsbc.canh_bao_gom', { thon: p.thon, don: p.don ? chu('rsbc.don_suffix') : '', canh_bao: nhanCanhBaoPhienRs(p.canh_bao) })" />
          </template>
        </template>
        <template v-if="coDdk">
          <UCheckbox v-model="kemTb" :label="chu('rsbc.kem_thong_bao')"
                     :description="chu('rsbc.kem_thong_bao_mo_ta')" />
          <div v-if="kemTb" class="grid gap-3 md:grid-cols-2">
            <OTruong :nhan="chu('rsbc.so_thong_bao')" :goi-y="chu('rsbc.goi_y_so_thong_bao')">
              <UInputNumber v-model="soTb" :min="1" :placeholder="chu('rsbc.tu_dong')" class="w-full" />
            </OTruong>
            <OTruong :nhan="chu('rsbc.ngay_thong_bao')" :goi-y="chu('rsbc.goi_y_ngay_thong_bao')"><UInput v-model="ngayTb" type="date" class="w-full" /></OTruong>
          </div>
        </template>
        <UCheckbox v-model="banGiaoKhiXong" :label="chu(NHAN_BAN_GIAO_KHI_XONG)" :description="chu(GOI_Y_BAN_GIAO_KHI_XONG)" />
        <UAlert v-if="conChuaKiem && !tach" color="warning" variant="subtle"
                :description="cauConChuaKiem(conChuaKiem, caXa ? thonConChuaKiem(dsGom) : [])" />
        <div v-if="tong" class="flex flex-wrap gap-2">
          <Metric :nhan="chu('rsbc.cot_da_kiem')" :gia-tri="nghin(tong.da)" />
          <Metric :nhan="chu('rsbc.cot_chua_kiem')" :gia-tri="nghin(tong.chua)" :goi-y="chu('rsbc.metric_chua_kiem_goi_y')" />
          <Metric :nhan="chu('rsbc.cot_loai_bo')" :gia-tri="nghin(tong.loai)" :goi-y="chu('rsbc.metric_loai_bo_goi_y')" />
          <Metric :nhan="chu('rsbc.ho_so_chua_kiem_het')" :gia-tri="`${nghin(tong.hsChua)} / ${nghin(tong.hs)}`" />
          <Metric :nhan="chu('rsbc.da_ban_giao')" :gia-tri="nghin(tong.daBg)" :goi-y="chu('rsbc.da_ban_giao_goi_y')" />
          <Metric :nhan="chu('rsbc.cho_ban_giao')" :gia-tri="nghin(tong.choBg)" :goi-y="chu('rsbc.cho_ban_giao_goi_y')" />
        </div>
        <UAlert v-if="tong?.sua && phamVi !== 'sua-sau-ban-giao'" color="warning" variant="subtle"
                :description="cauSuaSauBanGiao({ sua_sau_ban_giao: tong.sua, ma_sua: tong.maSua })" />
        <UAlert v-if="viec && dangMo(viec)" color="info" variant="subtle" :icon="bieuTuong('hourglass_top')" :description="cauViec(viec)" />
        <UAlert v-if="loiViec" color="error" variant="subtle" :description="loiViec" class="whitespace-pre-line" />
        <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />

        <p class="text-sm font-medium">{{ caXa && motPhien === null ? chu('rsbc.bao_cao_da_xuat_gom', { thon: chuTn }) : chu('rsbc.bao_cao_da_xuat') }}</p>
        <BangDuLieu :cot="COT" :dong="dsHien" khoa-dong="id" :nhan-dong="b => b.ten" :dang-tai="dangTai" khong-tim
                    :trong="chu(caXa && motPhien === null ? 'rsbc.trong_gom' : 'rsbc.trong_phien')">
          <template #o-ten="{ dong }">
            <span>{{ dong.ten }}</span>
            <UBadge v-if="NHAN_PHAM_VI[dong.pham_vi ?? '']" :label="chu(NHAN_PHAM_VI[dong.pham_vi ?? ''] as KhoaChu)" color="neutral" variant="subtle" size="sm" class="ml-1.5" />
            <UBadge v-if="dong.dat_kiem_cong_thuc === false" :label="chu('rsbc.chua_dat_kiem_cong_thuc')" color="warning" variant="subtle" size="sm" class="ml-1.5" />
            <UBadge v-if="dong.ho_so_kem && cauGoiThieu(dong.ho_so_kem)" :label="chu('rsbc.goi_ho_so', { cau: cauGoiThieu(dong.ho_so_kem) })" color="warning" variant="subtle"
                    size="sm" class="ml-1.5" />
            <UBadge v-if="driveCua(dong)?.so_thieu" :label="chu('rsbc.drive_thieu', { so: driveCua(dong)!.so_thieu })" color="warning" variant="subtle" size="sm"
                    class="ml-1.5" />
          </template>
          <template #o-ban_giao="{ dong }">
            <span v-if="dong.ban_giao" class="text-[var(--ui-success)]">
              {{ chu('rsbc.da_ban_giao_luc', { ngay: ngayVn(dong.ban_giao.ngay) }) }}<span v-if="dong.ban_giao.ghi_chu" class="text-[var(--gtdd-chu-phu)]"> · {{ dong.ban_giao.ghi_chu }}</span>
            </span>
            <span v-else class="text-[var(--gtdd-chu-phu)]">{{ chu('rsbc.chua_ban_giao') }}</span>
          </template>
          <template #o-thao_tac="{ dong }">
            <div class="flex justify-end gap-1 whitespace-nowrap">
              <UButton :label="chu('rsbc.tai_ve')" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs" :loading="dangTaiVe === `${dong.id}`"
                       :aria-label="chu('rsbc.aria_tai_ve', { ten: dong.ten })" @click="tai.chay(dong)" />
              <UButton v-if="dong.ho_so_kem" :label="dong.ho_so_kem.co ? chu('rsbc.ho_so_co', { co: coHien(dong.ho_so_kem.co) }) : chu('rsbc.ho_so')" :icon="bieuTuong('tai')"
                       color="neutral" variant="outline" size="xs" :loading="dangTaiVe === `${dong.id}hs`"
                       :aria-label="chu('rsbc.aria_tai_goi', { ten: dong.ten })" @click="taiHoSo.chay(dong)" />
              <UButton v-if="dong.thong_bao" :label="chu('rsbc.thong_bao')" :icon="bieuTuong('tai')" color="neutral" variant="outline" size="xs"
                       :loading="dangTaiVe === `${dong.id}tb`" :aria-label="chu('rsbc.aria_tai_thong_bao', { ten: dong.ten })" @click="tai.chay(dong, true)" />
              <UButton v-if="driveCua(dong)?.trang_thai === 'xong' && driveCua(dong)!.url" :label="chu('rsbc.drive')" :icon="bieuTuong('open_in_new')" color="neutral"
                       variant="outline" size="xs" :to="driveCua(dong)!.url!" target="_blank" :aria-label="chu('rsbc.aria_drive', { ten: dong.ten })" />
              <UTooltip v-else-if="driveCua(dong)" :text="driveCua(dong)!.loi" :disabled="!driveCua(dong)!.loi">
                <UBadge :label="cauDriveCho(driveCua(dong)!)" color="neutral" variant="subtle" size="sm" class="self-center" />
              </UTooltip>
              <UButton v-if="!dong.ban_giao" :label="chu('rsbc.danh_dau_da_ban_giao')" :icon="bieuTuong('check_circle')" color="neutral" variant="outline" size="xs"
                       :disabled="!dong.so_ho_so" :aria-label="chu('rsbc.aria_danh_dau', { ten: dong.ten })" @click="moDanhDau(dong)" />
              <template v-else>
                <UButton :label="chu('rsbc.sua')" :icon="bieuTuong('edit')" color="neutral" variant="ghost" size="xs" :aria-label="chu('rsbc.aria_sua_ngay', { ten: dong.ten })"
                         @click="moDanhDau(dong)" />
                <UButton :label="chu('rsbc.bo_danh_dau')" color="neutral" variant="ghost" size="xs" :aria-label="chu('rsbc.aria_bo_danh_dau', { ten: dong.ten })" @click="moBo(dong)" />
              </template>
            </div>
          </template>
        </BangDuLieu>
        <p v-if="so" class="text-sm text-[var(--gtdd-chu-phu)]">
          {{ chu('rsbc.so_ban_giao', { so: dinhDangSo(so.so_ho_so), bao_cao: so.bao_cao.length }) }}
        </p>

        <template v-if="!caXa && bg && bg.ho_so.length">
          <div class="flex items-center justify-between gap-2">
            <p class="text-sm font-medium">{{ chu('rsbc.ho_so_cua_bang') }}</p>
            <UButton :label="moHoSo ? chu('rsbc.an_danh_sach') : chu('rsbc.xem_ho_so', { so: nghin(bg.ho_so.length) })" :icon="bieuTuong('mo_rong')" :ui="{ leadingIcon: moHoSo ? 'rotate-[var(--gtdd-xoay-180)]' : '' }"
                     color="neutral" variant="ghost" size="xs" @click="moHoSo = !moHoSo" />
          </div>
          <BangDuLieu v-if="moHoSo" :cot="COT_HS" :dong="bg.ho_so" khoa-dong="ma" :nhan-dong="h => h.ma" :cao="CAO_BANG_360"
                      ten-csv="ho_so_ban_giao" :trong="chu('rsbc.trong_ho_so')">
            <template #o-tinh_trang="{ dong }">
              <UBadge :label="chu(NHAN_TINH_TRANG[dong.tinh_trang])" :color="MAU_TINH_TRANG[dong.tinh_trang]" variant="subtle" size="sm" />
            </template>
          </BangDuLieu>
        </template>

        <UModal v-model:open="moHop" :title="chu(hop?.kieu === 'bo' ? 'rsbc.hoi_bo_danh_dau' : 'rsbc.danh_dau_da_ban_giao')" :ui="{ content: 'max-w-md' }">
          <template #body>
            <div v-if="hop" class="flex flex-col gap-3">
              <p class="text-sm">
                <strong>{{ hop.bc.ten }}</strong>{{ chu('rsbc.hop_so_ho_so', { so: hop.bc.so_ho_so }) }}
                <template v-if="hop.kieu === 'danh'">{{ chu('rsbc.hop_danh_mo_ta') }}</template>
                <template v-else>{{ chu('rsbc.hop_bo_mo_ta') }}</template>
              </p>
              <template v-if="hop.kieu === 'danh'">
                <UFormField :label="chu('rsbc.cot_ngay_ban_giao')"><UInput v-model="ngayBg" type="date" class="w-full" /></UFormField>
                <UFormField :label="chu('rsbc.cot_ghi_chu')" :help="chu('rsbc.ghi_chu_goi_y')">
                  <UInput v-model="ghiChuBg" :maxlength="DAI_GHI_CHU_BAN_GIAO_TOI_DA" placeholder="VPĐK" class="w-full" />
                </UFormField>
              </template>
              <UAlert v-if="loiHop" color="error" variant="subtle" :description="loiHop" />
            </div>
          </template>
          <template #footer>
            <div class="flex w-full gap-2">
              <UButton :label="chu(hop?.kieu === 'bo' ? 'rsbc.bo_danh_dau' : 'rsbc.danh_dau_da_ban_giao')" :color="hop?.kieu === 'bo' ? 'error' : 'primary'"
                       class="flex-1 justify-center" :loading="ghiHop.dang.value" @click="ghiHop.chay()" />
              <UButton :label="chu('chung.huy')" color="neutral" variant="outline" class="flex-1 justify-center" @click="moHop = false" />
            </div>
          </template>
        </UModal>
      </div>
    </template>
  </UModal>
</template>
