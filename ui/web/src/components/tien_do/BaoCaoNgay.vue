<script setup lang="ts">
// Tab Báo cáo ngày của trang Tiến độ (trang riêng đến 11/11/2026; pages/tien_do.vue chỉ dựng thành phần này khi tab được mở lần đầu) —
// TRANG MẪU cho các phiên trang (docs/chuyen-giao-dien/quy-uoc.md). Máy chủ trung tâm: trung_tam/routers/tien_do_bao_cao_ngay.py (qua
// nguon.ts). Từ 12/11/2026 theo khung file "BÁO CÁO CÔNG VIỆC". Thứ tự: thôn / tự tạo file → hàng file + tải → ▶ Cập nhật hôm nay (xong
// ngay trong lời gọi, câu kết quả bằng toast) + lần cập nhật gần nhất → bảng TỔNG HỢP (kỳ theo dõi sửa tại chỗ) → bảng của một thôn (sáu
// dòng loại đất; ô Phân khai và Đã bàn giao VPĐK nhập tay, 💾 Lưu ghi vào file). Ngữ cảnh đổi → nạp lại.
// Từ 17/11/2026: cột Tổng phân khai 2026–2027 tự tính từ danh sách phân loại Bước 1 chia theo thôn dựa trên tờ bản đồ (ô Phân khai
// 2026 / 2027 còn để nhập tay, không bắt buộc, không cộng vào tổng); cuối tab hiện hai sheet tờ bản đồ thôn cũ / quy đổi tờ của file;
// thửa trên hồ sơ chưa khớp được với danh sách phân khai tách riêng (18/11/2026 đổi tên từ "Ngoài danh sách phân khai"): khối cột "Chưa khớp danh sách phân khai" ở bảng Tổng hợp, dòng cuối ở bảng
// của thôn.
// Tài khoản chỉ có quyền xem địa bàn (`duoc_sua` false) đọc và tải được, các nút ghi khóa.
// Bản Google Sheet cố định (18/11/2026, máy chủ nối Drive — `google_sheet`): nút Mở trên Google Sheets (máy chủ đưa bản mới
// nhất lên Sheet của địa bàn và cho Gmail người bấm quyền xem) và — người có quyền sửa — hộp Chia sẻ: link, danh sách Gmail xem được,
// thêm / bỏ một Gmail (trung_tam/bao_cao_drive.py).
import { computed, reactive, ref, watch } from 'vue'
import { bieuTuong } from '../../bieu-tuong'
import { chu } from '../../ngon-ngu'
import { DAI_KY_BAO_CAO_TOI_DA, DONG_CHO_3, DONG_CHO_6 } from '../../gioi-han'
import { LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { thongBao } from '../../api/thong-bao'
import { cauKhaiDiaBan, trangThai } from '../../api/trang-thai'
import { capXaDangChon } from '../../api/web'
import { chuThonNho } from '../chung/cap-don-vi'
import { nhanCauChiaSe } from '../chung/nhan-chia-se'
import HopThongBao from '../chung/HopThongBao.vue'
import KhungCho from '../chung/KhungCho.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import BangTinh from './BangTinh.vue'
import { type BaoCao, conLai, docSo, type Form, formTu, khacForm, MA_NGOAI, nhanBangPhu, nhanCauBaoCaoNgay, nhanChuThichBangPhu, nhanCotBangPhu, nhanDongBangPhu, nhanDongLoaiDat, nhanGhiChuPhanKhai, nhanLoiBaoCaoNgay, saiForm, so, thanNhapTay } from './bao-cao-ngay'
import { baoCaoNgay } from './nguon'

const COT_TRIEN_KHAI = ['thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don', 'giao_gcn', 'giao_don'] as const

interface TomTat {
  luc: string; ngay: string; may: string; email: string
  bo_qua: string[]; canh_bao: string[]; cong_thuc_loi: string[]; khong_tinh_thu: string[]
}
interface TrangThaiTrang {
  thon: string[]; loi_thon: string; co_file: boolean; tep: string; ten_file: string; sua_luc: string; tom_tat: TomTat | null
  loi_tom_tat: string; chu_thon: string
  /** Tài khoản có quyền sửa địa bàn (không có thì các nút ghi khóa). */
  duoc_sua?: boolean
  /** Máy chủ nối Google Drive — có bản Google Sheet cố định của file. */
  google_sheet?: boolean
}
interface ChiaSe { url: string; nguoi: { email: string; vai: string }[] }

/** Chữ thôn theo cấp địa bàn: 'thôn' / 'TDP' (27/11/2026). */
const thonNho = computed(() => chuThonNho(capXaDangChon()))
/** Mệnh đề chỉ cách khai thôn: người không phải quản trị viên nhờ khai ở trang Quản trị. */
const cauKhaiThon = () => !trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri')
  ? chu('bcn.khai_thon_quan_tri', { thon: thonNho.value }) : cauKhaiDiaBan('thon', thonNho.value)

const loiTt = ref('')
const tt = ref<TrangThaiTrang | null>(null)
/** Tiêu đề cột tên thôn / TDP theo chữ máy chủ trả (#1046 đợt 66): 'Thôn' / 'TDP' / 'Thôn / TDP' qua khóa bcn.ten_*,
 *  chữ lạ ghép như cũ. */
const tenCotThon = computed(() => {
  const c = tt.value?.chu_thon ?? ''
  return c === 'Thôn / TDP' ? chu('bcn.ten_thon_tdp') : c === 'Thôn' ? chu('bcn.ten_thon_only')
    : c === 'TDP' ? chu('bcn.ten_tdp_only') : chu('bcn.ten_thon', { thon: c })
})
const vuaTao = ref('')
const loiTao = ref('')
const loiTaoQuyen = ref(false)                           // người chỉ xem mở tab khi chưa có file — câu vàng, không đỏ
const bc = ref<BaoCao | null>(null)
const loiBc = ref('')
const thonChon = ref('')
const nhap = reactive<Record<string, Form>>({})          // form số nhập tay theo thôn — giữ khi đổi thôn, thôn đang sửa dở không bị nạp đè
const kyGo = ref('')

const thon = computed(() => bc.value?.thon.find(t => t.thon === thonChon.value) ?? null)
const form = computed(() => thon.value ? nhap[thon.value.thon] ?? null : null)
const dangSua = (ten: string) => { const t = bc.value?.thon.find(x => x.thon === ten); return !!t && !!nhap[ten] && khacForm(nhap[ten], t) }
const kyDoi = computed(() => !!bc.value && kyGo.value.trim() !== bc.value.ky)
const chiXem = computed(() => tt.value?.duoc_sua === false)

async function napTrangThai() {
  try {
    tt.value = await baoCaoNgay.get<TrangThaiTrang>('trang-thai')
    loiTt.value = ''
  } catch (e) {
    // khớp câu gốc tiếng Việt (loiGoc): e.loi đã dịch chung theo mã ở English (#1046 đợt 140)
    loiTt.value = e instanceof LoiApi ? (nhanLoiBaoCaoNgay(e.loiGoc) === e.loiGoc ? e.loi : nhanLoiBaoCaoNgay(e.loiGoc)) : chu('bcn.loi_doc')
    tt.value = null
  }
}

async function taoFileNeuCan() {
  const t = tt.value
  if (!t || t.co_file || t.loi_thon || !t.thon.length) return
  try {
    vuaTao.value = (await baoCaoNgay.post<{ cau: string }>('tao-file')).cau
  } catch (e) {
    if (e instanceof LoiApi && e.ma !== 'da_co') {                              // 409 da_co: tab khác vừa tạo — coi như xong (07 B.27)
      loiTao.value = nhanLoiBaoCaoNgay(e.loiGoc) === e.loiGoc ? e.loi : nhanLoiBaoCaoNgay(e.loiGoc)
      loiTaoQuyen.value = e.ma === 'khong_du_quyen'
    }
  }
  await napTrangThai()
}

async function napBaoCao() {
  try {
    const moi = await baoCaoNgay.get<BaoCao>('bao-cao')
    const cu = bc.value
    for (const t of moi.thon) {
      const truoc = cu?.thon.find(x => x.thon === t.thon)
      if (!nhap[t.thon] || !truoc || !khacForm(nhap[t.thon], truoc)) nhap[t.thon] = formTu(t)      // thôn đang sửa dở: giữ số đang gõ
    }
    if (!cu || kyGo.value.trim() === cu.ky) kyGo.value = moi.ky
    bc.value = moi
    if (!moi.thon.some(t => t.thon === thonChon.value)) thonChon.value = moi.thon[0]?.thon ?? ''
    loiBc.value = ''
  } catch (e) {
    bc.value = null
    loiBc.value = e instanceof LoiApi ? (nhanLoiBaoCaoNgay(e.loiGoc) === e.loiGoc ? e.loi : nhanLoiBaoCaoNgay(e.loiGoc)) : ''
  }
}

async function napLai() {
  await napTrangThai()
  await taoFileNeuCan()
  if (tt.value?.co_file) await napBaoCao()
}
watch(() => trangThai.lanDoiNguCanh, () => {
  vuaTao.value = ''; loiTao.value = ''; loiTaoQuyen.value = false; bc.value = null; thonChon.value = ''
  for (const k of Object.keys(nhap)) delete nhap[k]
  void napLai()
}, { immediate: true })

const capNhat = useHanhDong(async () => {
  const r = await baoCaoNgay.post<{ cau?: string }>('cap-nhat')
  thongBao(r.cau ? nhanCauBaoCaoNgay(r.cau) : chu('bcn.da_cap_nhat'), 'success')    // máy chủ cập nhật xong ngay trong lời gọi
  await napLai()
})
const taiFile = useHanhDong(() => baoCaoNgay.taiFile())
const luu = useHanhDong(async () => {
  const t = thon.value
  const than = t && form.value ? thanNhapTay(t.thon, form.value) : null
  if (!t || !than) return
  const { cau } = await baoCaoNgay.put<{ cau: string }>('nhap-tay', than)
  nhap[t.thon] = formTu({ ...t, phan_khai_2026: than.phan_khai_2026, phan_khai_2027: than.phan_khai_2027,
    dong: t.dong.map(d => {
      const b = than.ban_giao[d.ma]
      if (!b) return d
      // ô để trống mà đang tự đếm (sổ bàn giao) vẫn là tự đếm; gõ số là số tay
      const tu: [boolean, boolean] = [!!d.giao_tu?.[0] && b.giao_gcn === null, !!d.giao_tu?.[1] && b.giao_don === null]
      return { ...d, giao_gcn: tu[0] ? d.giao_gcn : b.giao_gcn, giao_don: tu[1] ? d.giao_don : b.giao_don, giao_tu: tu }
    }) })
  thongBao(nhanCauBaoCaoNgay(cau), 'success')
  await Promise.all([napBaoCao(), napTrangThai()])
})
const luuKy = useHanhDong(async () => {
  await baoCaoNgay.put('ky-theo-doi', { ky: kyGo.value.trim() })
  if (bc.value) bc.value.ky = kyGo.value.trim()
  thongBao(chu('bcn.da_luu_ky'), 'success')
  await napTrangThai()
})
function hoanTac() {
  if (thon.value) nhap[thon.value.thon] = formTu(thon.value)
}

// ---- bản Google Sheet (bản web)
const moSheet = useHanhDong(async () => {
  const tab = window.open('', '_blank')                  // mở thẻ ngay lúc bấm (sau await trình duyệt chặn cửa sổ bật lên)
  try {
    const { url } = await baoCaoNgay.post<{ url: string }>('google-sheet')
    if (tab) tab.location.href = url
    else window.open(url, '_blank', 'noopener')
  } catch (e) {
    tab?.close()
    throw e
  }
})
const hopChiaSe = ref(false)
const chiaSe = ref<ChiaSe | null>(null)
const emailGo = ref('')
const napChiaSe = useHanhDong(async () => { chiaSe.value = await baoCaoNgay.get<ChiaSe>('chia-se') })
function moChiaSe() {
  hopChiaSe.value = true
  chiaSe.value = null
  void napChiaSe.chay()
}
const themChiaSe = useHanhDong(async () => {
  const { cau } = await baoCaoNgay.post<{ cau: string }>('chia-se', { email: emailGo.value.trim() })
  thongBao(nhanCauChiaSe(cau), 'success')
  emailGo.value = ''
  await napChiaSe.chay()
})
const boChiaSe = useHanhDong(async (email: string) => {
  const { cau } = await baoCaoNgay.boChiaSe<{ cau: string }>(email)
  thongBao(nhanCauChiaSe(cau), 'success')
  await napChiaSe.chay()
})
async function chepLink() {
  if (!chiaSe.value) return
  try {
    await navigator.clipboard.writeText(chiaSe.value.url)
    thongBao(chu('bcn.da_chep_link'), 'success')
  } catch {
    thongBao(chu('bcn.khong_chep'), 'warning')
  }
}

/** Câu lỗi của một ô số nhập tay (undefined = hợp lệ). */
const saiO = (giaTri: string) => docSo(giaTri) === undefined ? chu('bcn.so_nguyen') : undefined
</script>

<template>
  <div class="flex flex-col gap-5">

    <HopThongBao v-if="loiTt" muc="error" :cau="loiTt" />
    <template v-else-if="tt">
      <HopThongBao v-if="tt.loi_thon" muc="error" :cau="nhanCauBaoCaoNgay(tt.loi_thon)" />
      <HopThongBao v-else-if="!tt.thon.length && !tt.co_file" muc="warning"
                   :cau="chu('bcn.chua_thon', { thon: thonNho, cau: cauKhaiThon() })" />
      <HopThongBao v-else-if="loiTao" :muc="loiTaoQuyen ? 'warning' : 'error'" :cau="loiTao" />

      <template v-if="tt.co_file">
        <HopThongBao v-if="vuaTao" muc="success" :cau="nhanCauBaoCaoNgay(vuaTao)" />

        <!-- hàng file -->
        <div class="flex flex-wrap items-center justify-end gap-3">
          <template v-if="tt.google_sheet">
            <UButton :label="chu('bcn.mo_sheets')" :icon="bieuTuong('open_in_new')" color="neutral" variant="outline"
                     :loading="moSheet.dang.value" @click="moSheet.chay()" />
            <UButton v-if="!chiXem" :label="chu('bcn.chia_se')" :icon="bieuTuong('share')" color="neutral" variant="outline" @click="moChiaSe" />
          </template>
          <UButton :label="chu('bcn.tai_file')" color="neutral" variant="outline" :loading="taiFile.dang.value" @click="taiFile.chay()" />
        </div>

        <UModal v-model:open="hopChiaSe" :title="chu('bcn.chia_se_tieu_de')" :ui="{ content: 'max-w-lg' }">
          <template #body>
            <div class="flex flex-col gap-4">
              <p class="text-sm text-[var(--gtdd-chu-phu)]">
                {{ chu('bcn.chia_se_mo_ta') }}
              </p>
              <KhungCho v-if="!chiaSe" :dong="DONG_CHO_3" :cau="chu('bcn.dang_doc_chia_se')" />
              <template v-else>
                <div class="flex gap-2">
                  <UInput :model-value="chiaSe.url" readonly class="flex-1" :aria-label="chu('bcn.link_sheet')" @focus="($event.target as HTMLInputElement).select()" />
                  <UButton :label="chu('bcn.chep_link')" :icon="bieuTuong('content_copy')" color="neutral" variant="outline" @click="chepLink" />
                </div>
                <ul class="flex flex-col divide-y divide-[var(--gtdd-vien)] rounded-xl border border-[var(--gtdd-vien)]">
                  <li v-for="n in chiaSe.nguoi" :key="n.email" class="flex items-center gap-3 px-3 py-2 text-sm">
                    <span class="flex-1 truncate">{{ n.email }}</span>
                    <span class="text-[var(--gtdd-chu-phu)]">{{ n.vai === 'owner' ? chu('bcn.chu_kho') : n.vai === 'reader' ? chu('bcn.xem') : chu('bcn.sua') }}</span>
                    <UButton v-if="n.vai !== 'owner'" :label="chu('bcn.bo')" color="neutral" variant="ghost" size="xs"
                             :loading="boChiaSe.dang.value" @click="boChiaSe.chay(n.email)" />
                  </li>
                </ul>
                <form class="flex gap-2" @submit.prevent="emailGo.trim() && themChiaSe.chay()">
                  <UInput v-model="emailGo" type="email" :placeholder="chu('bcn.gmail_placeholder')" class="flex-1" :aria-label="chu('bcn.gmail_aria')" />
                  <UButton type="submit" :label="chu('bcn.chia_se')" color="primary" :loading="themChiaSe.dang.value" :disabled="!emailGo.trim()" />
                </form>
              </template>
            </div>
          </template>
        </UModal>

        <!-- cập nhật: nút chạy / đang chạy / vừa xong -->
        <div class="flex flex-wrap items-center gap-4">
          <UButton :label="chu('bcn.cap_nhat_hom_nay')" color="primary" :loading="capNhat.dang.value" :disabled="chiXem"
                   @click="capNhat.chay()" />
          <span class="text-sm text-[var(--gtdd-chu-phu)]">
            <template v-if="tt.tom_tat">{{ chu('bcn.lan_gan_nhat', { luc: tt.tom_tat.luc, may: tt.tom_tat.may })
            }}<template v-if="tt.tom_tat.email"> ({{ tt.tom_tat.email }})</template>.</template>
            <template v-else-if="!tt.loi_tom_tat">{{ chu('bcn.chua_cap_nhat_lan') }}</template>
            <template v-if="chiXem">{{ chu('bcn.chi_xem') }}</template>
          </span>
        </div>

        <!-- ghi chú của lần cập nhật gần nhất -->
        <HopThongBao v-if="tt.loi_tom_tat" muc="warning" :cau="nhanCauBaoCaoNgay(tt.loi_tom_tat)" />
        <div v-else-if="tt.tom_tat && (tt.tom_tat.bo_qua.length || tt.tom_tat.canh_bao.length || tt.tom_tat.khong_tinh_thu.length
          || tt.tom_tat.cong_thuc_loi.length)" class="flex flex-col gap-2">
          <p v-if="tt.tom_tat.bo_qua.length" class="text-sm text-[var(--gtdd-chu-phu)]">{{ chu('bcn.giu_nguyen', { ds: tt.tom_tat.bo_qua.join(', ') }) }}</p>
          <UAlert v-for="(c, i) in tt.tom_tat.canh_bao" :key="`cb${i}`" color="warning" variant="subtle" :description="nhanCauBaoCaoNgay(c)" />
          <UAlert v-if="tt.tom_tat.khong_tinh_thu.length" color="warning" variant="subtle"
                  :description="chu('bcn.khong_tinh_thu', { ds: tt.tom_tat.khong_tinh_thu.join('; ') })" />
          <UAlert v-if="tt.tom_tat.cong_thuc_loi.length" color="error" variant="subtle"
                  :description="chu('bcn.cong_thuc_loi', { ds: tt.tom_tat.cong_thuc_loi.join('; ') })" />
        </div>

        <HopThongBao v-if="loiBc" muc="error" :cau="loiBc" />
        <template v-else-if="bc">
          <!-- TỔNG HỢP -->
          <section class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
            <div class="flex flex-wrap items-end justify-between gap-3">
              <h2 class="text-lg font-semibold">{{ chu('bcn.tong_hop_tieu_de') }}</h2>
              <div class="flex items-center gap-2">
                <UFormField :label="chu('bcn.ky_theo_doi')" orientation="horizontal" class="items-center gap-2">
                  <UInput v-model="kyGo" placeholder="05/11–30/11/2026" :maxlength="DAI_KY_BAO_CAO_TOI_DA" size="sm" class="w-56" @keyup.enter="kyDoi && !chiXem && luuKy.chay()" />
                </UFormField>
                <UButton v-if="kyDoi" :label="chu('bcn.luu_ky')" color="neutral" variant="outline" size="sm" :loading="luuKy.dang.value" :disabled="chiXem"
                         @click="luuKy.chay()" />
              </div>
            </div>
            <div class="bcn-khung">
              <table class="bcn">
                <thead>
                  <tr>
                    <th rowspan="3" class="w-10">{{ chu('bang.stt') }}</th>
                    <th rowspan="3" class="trai">{{ tenCotThon }}</th>
                    <th rowspan="3">{{ chu('bcn.phan_khai') }}<br>2026</th>
                    <th rowspan="3">{{ chu('bcn.phan_khai') }}<br>2027</th>
                    <th rowspan="3">{{ chu('bcn.tong_phan_khai') }}<br>2026–2027</th>
                    <th colspan="6">{{ chu('bcn.trien_khai_trong') }}</th>
                    <th rowspan="3">{{ chu('bcn.con_phai_lam') }}</th>
                    <th colspan="6">{{ chu('bcn.chua_khop') }}</th>
                  </tr>
                  <tr>
                    <template v-for="k in 2" :key="k">
                      <th colspan="2">{{ chu('bcn.da_cap_gcn') }}</th>
                      <th colspan="2">{{ chu('bcn.don_dk') }}</th>
                      <th colspan="2">{{ chu('bcn.da_ban_giao_vpdk') }}</th>
                    </template>
                  </tr>
                  <tr>
                    <template v-for="k in 2" :key="k">
                      <th>{{ chu('bcn.thu_thap_gcn') }}<br>{{ chu('bcn.gcn_cccd') }}</th>
                      <th>{{ chu('bcn.hoan_thien') }}<br>{{ chu('bcn.bieu_01') }}</th>
                      <th>{{ chu('bcn.thu_thap_don') }}<br>{{ chu('bcn.don_dk_nho') }}</th>
                      <th>{{ chu('bcn.hoan_thien_don') }}<br>{{ chu('bcn.don_dk_nho') }}</th>
                      <th>{{ chu('bcn.da_cap_gcn') }}</th>
                      <th>{{ chu('bcn.don_dk') }}</th>
                    </template>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in bc.tong_hop" :key="r.thon" :class="{ chon: r.thon === thonChon }" class="bam" @click="thonChon = r.thon ?? ''">
                    <td class="giua">{{ r.stt }}</td>
                    <td class="trai">{{ r.thon }}<span v-if="dangSua(r.thon ?? '')" :title="chu('bcn.co_so_chua_luu')"> •</span></td>
                    <td>{{ so(r.phan_khai_2026) }}</td>
                    <td>{{ so(r.phan_khai_2027) }}</td>
                    <td>{{ so(r.tong_phan_khai) }}</td>
                    <td>{{ so(r.thu_gcn) }}</td>
                    <td>{{ so(r.hoan_gcn) }}</td>
                    <td>{{ so(r.thu_don) }}</td>
                    <td>{{ so(r.hoan_don) }}</td>
                    <td>{{ so(r.giao_gcn) }}</td>
                    <td>{{ so(r.giao_don) }}</td>
                    <td>{{ so(r.con) }}</td>
                    <td v-for="k in COT_TRIEN_KHAI" :key="k">{{ so(r.ngoai[k]) }}</td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr>
                    <td></td>
                    <td class="trai">{{ chu('bcn.tong_cong') }}</td>
                    <td>{{ so(bc.tong_cong.phan_khai_2026) }}</td>
                    <td>{{ so(bc.tong_cong.phan_khai_2027) }}</td>
                    <td>{{ so(bc.tong_cong.tong_phan_khai) }}</td>
                    <td>{{ so(bc.tong_cong.thu_gcn) }}</td>
                    <td>{{ so(bc.tong_cong.hoan_gcn) }}</td>
                    <td>{{ so(bc.tong_cong.thu_don) }}</td>
                    <td>{{ so(bc.tong_cong.hoan_don) }}</td>
                    <td>{{ so(bc.tong_cong.giao_gcn) }}</td>
                    <td>{{ so(bc.tong_cong.giao_don) }}</td>
                    <td>{{ so(bc.tong_cong.con) }}</td>
                    <td v-for="k in COT_TRIEN_KHAI" :key="k">{{ so(bc.tong_cong.ngoai[k]) }}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
            <p v-if="bc.chua_cap_nhat" class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="chu('bcn.chua_so_lieu')" /></p>
            <p v-if="bc.ghi_chu" class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanGhiChuPhanKhai(bc.ghi_chu) }}</p>
          </section>

          <!-- một thôn -->
          <section v-if="thon && form" class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
            <div class="flex flex-wrap items-center gap-2">
              <h2 class="mr-2 text-lg font-semibold">{{ chu('bcn.theo_doi_tien_do') }}</h2>
              <UButton v-for="t in bc.thon" :key="t.thon" :label="dangSua(t.thon) ? `${t.thon} •` : t.thon" size="sm" color="neutral"
                       :variant="t.thon === thonChon ? 'solid' : 'outline'" class="rounded-full" @click="thonChon = t.thon" />
            </div>
            <div class="flex flex-wrap items-end gap-4">
              <UFormField :label="chu('bcn.phan_khai_2026_nam')" :error="saiO(form.pk26)">
                <UInput v-model="form.pk26" inputmode="numeric" size="sm" class="w-32" :aria-label="chu('bcn.phan_khai_2026')" />
              </UFormField>
              <UFormField :label="chu('bcn.phan_khai_2027_nam')" :error="saiO(form.pk27)">
                <UInput v-model="form.pk27" inputmode="numeric" size="sm" class="w-32" :aria-label="chu('bcn.phan_khai_2027')" />
              </UFormField>
              <div class="flex items-center gap-2 pb-px">
                <UButton :label="chu('bcn.luu_so')" color="primary" size="sm" :loading="luu.dang.value"
                         :disabled="!dangSua(thon.thon) || saiForm(form) || chiXem" @click="luu.chay()" />
                <UButton v-if="dangSua(thon.thon)" :label="chu('bcn.hoan_tac')" color="neutral" variant="ghost" size="sm" @click="hoanTac" />
              </div>
            </div>
            <div class="bcn-khung">
              <table class="bcn">
                <thead>
                  <tr>
                    <th rowspan="3" class="w-10">{{ chu('bang.stt') }}</th>
                    <th rowspan="3" class="trai">{{ chu('bcn.loai_dat') }}</th>
                    <th rowspan="3">{{ chu('bcn.tong_phai_lam') }}</th>
                    <th colspan="6">{{ chu('bcn.trien_khai') }}</th>
                    <th rowspan="3">{{ chu('bcn.con_lai') }}<br>{{ chu('bcn.phai_lam') }}</th>
                    <th rowspan="3">{{ chu('bcn.ngay_thuc_hien') }}</th>
                  </tr>
                  <tr>
                    <th colspan="2">{{ chu('bcn.da_cap_gcn') }}</th>
                    <th colspan="2">{{ chu('bcn.don_dk') }}</th>
                    <th colspan="2">{{ chu('bcn.da_ban_giao_vpdk') }} <span class="font-normal">{{ chu('bcn.tu_dem_nhap_tay') }}</span></th>
                  </tr>
                  <tr>
                    <th>{{ chu('bcn.thu_thap_gcn') }}<br>{{ chu('bcn.gcn_cccd') }}</th>
                    <th>{{ chu('bcn.hoan_thien') }}<br>{{ chu('bcn.bieu_01') }}</th>
                    <th>{{ chu('bcn.thu_thap_don') }}<br>{{ chu('bcn.don_dk_nho') }}</th>
                    <th>{{ chu('bcn.hoan_thien_don') }}<br>{{ chu('bcn.don_dk_nho') }}</th>
                    <th>{{ chu('bcn.da_cap_gcn') }}</th>
                    <th>{{ chu('bcn.don_dk') }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(d, i) in thon.dong" :key="d.ma">
                    <td class="giua">{{ i + 1 }}</td>
                    <td class="trai">{{ nhanDongLoaiDat(d.nhan) }}</td>
                    <td>{{ d.ma === MA_NGOAI ? '' : so(d.tong) }}</td>
                    <td>{{ so(d.thu_gcn) }}</td>
                    <td>{{ so(d.hoan_gcn) }}</td>
                    <td>{{ so(d.thu_don) }}</td>
                    <td>{{ so(d.hoan_don) }}</td>
                    <td v-for="j in [0, 1] as const" :key="j" class="o-nhap">
                      <!-- 14/11/2026: ô tự đếm từ sổ bàn giao để trống, số tự đếm là chữ mờ; gõ số = số tay (thắng), xóa = về tự đếm -->
                      <UInput v-model="form.giao[d.ma][j]" inputmode="numeric" size="xs" class="w-20" :color="saiO(form.giao[d.ma][j]) ? 'error' : undefined"
                              :placeholder="d.giao_tu?.[j] ? so(j ? d.giao_don : d.giao_gcn) : ''" :title="d.giao_tu?.[j] ? chu('bcn.tu_dem') : undefined"
                              :aria-label="chu('bcn.aria_ban_giao', { nhan: nhanDongLoaiDat(d.nhan), loai: j ? chu('bcn.don_dk_nho') : chu('bcn.da_cap_gcn_nho') })" :ui="{ base: 'text-right' }" />
                    </td>
                    <td>{{ so(conLai(d, form)) }}</td>
                    <td class="giua">{{ d.ngay }}</td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr>
                    <td></td>
                    <td class="trai">{{ chu('bcn.tong_cong') }}</td>
                    <td>{{ so(thon.tong.tong) }}</td>
                    <td>{{ so(thon.tong.thu_gcn) }}</td>
                    <td>{{ so(thon.tong.hoan_gcn) }}</td>
                    <td>{{ so(thon.tong.thu_don) }}</td>
                    <td>{{ so(thon.tong.hoan_don) }}</td>
                    <td>{{ so(thon.tong.giao_gcn) }}</td>
                    <td>{{ so(thon.tong.giao_don) }}</td>
                    <td>{{ so(thon.tong.con) }}</td>
                    <td></td>
                  </tr>
                </tfoot>
              </table>
            </div>
            <p class="text-sm text-[var(--gtdd-chu-phu)]">
              {{ chu('bcn.ghi_chu_ngoai_dau') }}<em>{{ chu('bcn.chua_khop') }}</em>{{ chu('bcn.ghi_chu_ngoai_cuoi') }}
            </p>
          </section>

          <!-- các sheet cuối file: tờ bản đồ thôn cũ, quy đổi tờ (17/11/2026), lưu ý (18/11/2026) -->
          <section v-for="b in bc.bang_phu" :key="b.ten" class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
            <h2 class="text-lg font-semibold">{{ nhanBangPhu(b.ten) }}</h2>
            <p v-if="b.chu_thich" class="text-sm text-[var(--gtdd-chu-phu)]">{{ nhanChuThichBangPhu(b.chu_thich) }}</p>
            <BangTinh :cot="nhanCotBangPhu(b.cot)" :dong="nhanDongBangPhu(b)" />
          </section>
        </template>
        <KhungCho v-else :dong="DONG_CHO_6" :cau="chu('bcn.dang_doc_bao_cao')" />
      </template>
    </template>
    <KhungCho v-else :dong="DONG_CHO_6" :cau="chu('bcn.dang_doc_bao_cao_ngay')" />
  </div>
</template>

<style scoped>
.bcn-khung { overflow: auto; border: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-radius: var(--gtdd-bo-goc-lon); }
.bcn { border-collapse: collapse; width: var(--gtdd-khoang-100-phan-tram); font-size: var(--gtdd-co-chu-14); }
.bcn th { background: var(--gtdd-nen-phu); font-weight: var(--gtdd-dam-500); padding: var(--gtdd-khoang-6) var(--gtdd-khoang-10); text-align: center; line-height: var(--gtdd-dong-1-3);
  border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-vien); border-right: var(--gtdd-khoang-1) solid var(--gtdd-vien); white-space: nowrap; }
.bcn th:last-child { border-right: var(--gtdd-khoang-0); }
.bcn td { padding: var(--gtdd-khoang-5) var(--gtdd-khoang-10); border-bottom: var(--gtdd-khoang-1) solid var(--gtdd-vien-nhat); text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.bcn .trai { text-align: left; }
.bcn .giua { text-align: center; }
.bcn .o-nhap { padding: var(--gtdd-khoang-3) var(--gtdd-khoang-6); }
.bcn .o-nhap > * { margin-left: auto; }
.bcn tbody tr.bam { cursor: pointer; }
.bcn tbody tr.bam:hover { background: var(--gtdd-nen-re-bang); }
.bcn tbody tr.chon { background: var(--gtdd-nen-phu); }
.bcn tfoot td { font-weight: var(--gtdd-dam-600); background: var(--gtdd-nen-phu); border-bottom: var(--gtdd-khoang-0); border-top: var(--gtdd-khoang-1) solid var(--gtdd-vien); }
</style>
