<script setup lang="ts">
// Tab Báo cáo ngày của trang Tiến độ (trang riêng đến 11/11/2026; pages/tien_do.vue chỉ dựng thành phần này khi tab được mở lần đầu) —
// TRANG MẪU cho các phiên trang (docs/chuyen-giao-dien/quy-uoc.md). Máy chủ: ui/api/routers/tien_do_bao_cao_ngay.py.
// Từ 12/11/2026 theo khung file "BÁO CÁO CÔNG VIỆC". Thứ tự: cổng (chế độ kho / thôn / tự tạo file) → hàng file + tải → khung việc
// (▶ Cập nhật hôm nay, đang chạy + ⏹ Dừng, kết quả) + lần cập nhật gần nhất → bảng TỔNG HỢP (kỳ theo dõi sửa tại chỗ) → bảng của một
// thôn (sáu dòng loại đất; ô Phân khai và Đã bàn giao VPĐK nhập tay, 💾 Lưu ghi vào file). Việc vừa xong / ngữ cảnh đổi → nạp lại.
// Từ 17/11/2026: cột Tổng phân khai 2026–2027 tự tính từ danh sách phân loại Bước 1 chia theo thôn dựa trên tờ bản đồ (ô Phân khai
// 2026 / 2027 còn để nhập tay, không bắt buộc, không cộng vào tổng); cuối tab hiện hai sheet tờ bản đồ thôn cũ / quy đổi tờ của file;
// thửa trên hồ sơ chưa khớp được với danh sách phân khai tách riêng (18/11/2026 đổi tên từ "Ngoài danh sách phân khai"): khối cột "Chưa khớp danh sách phân khai" ở bảng Tổng hợp, dòng cuối ở bảng
// của thôn.
// Bản web / app Bá Nin 0.7.0 (17/11/2026): cùng màn hình, gọi máy chủ trung tâm qua nguon.ts (trung_tam/routers/tien_do_bao_cao_ngay.py,
// cùng khuôn). Khác: ▶ Cập nhật hôm nay xong ngay trong lời gọi (không khung việc / log), câu kết quả hiện bằng toast; tài khoản chỉ có
// quyền xem địa bàn (`duoc_sua` false) đọc và tải được, các nút ghi khóa.
import { computed, reactive, ref, watch } from 'vue'
import { laCong, LoiApi } from '../../api/client'
import { useHanhDong } from '../../api/hanh-dong'
import { laWeb } from '../../api/la-web'
import { thongBao } from '../../api/thong-bao'
import { cauKhaiDiaBan, trangThai } from '../../api/trang-thai'
import { capNhatViec, useViec } from '../../api/viec'
import BlockedPageNotice from '../chung/BlockedPageNotice.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import KhungCho from '../chung/KhungCho.vue'
import JobPanel from '../chung/JobPanel.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import BangTinh from './BangTinh.vue'
import { type BaoCao, conLai, docSo, type Form, formTu, khacForm, MA_NGOAI, saiForm, so, thanNhapTay } from './bao-cao-ngay'
import { baoCaoNgay } from './nguon'

const NHAN = 'Báo cáo ngày'
const CHU_THICH = 'File **BÁO CÁO CÔNG VIỆC** của địa bàn tự tạo theo mẫu (sheet TỔNG HỢP + mỗi thôn / TDP một sheet sáu dòng loại đất, '
  + 'cuối file có sheet tờ bản đồ thôn cũ, sheet quy đổi tờ bản đồ và sheet lưu ý). Mỗi lần **▶ Cập nhật hôm nay** ghi đè số lũy kế của từng thôn: '
  + '*Tổng phân khai 2026–2027* (= *Tổng phải làm* của thôn) là số thửa của danh sách phân loại Bước 1 chia theo thôn dựa trên tờ bản đồ '
  + '— như Bước 1 chế độ *Tách theo thôn*, thửa ở tờ chung tính cho mọi thôn có tờ đó; '
  + '*Thu thập* theo thửa trên hồ sơ đã thu (bảng rà soát), tính cho thôn của phiên OCR đã thu hồ sơ; *Hoàn thiện* theo dòng rà soát đã đặt Đã kiểm — thửa có trong danh sách phân loại '
  + 'tính vào phần *trong danh sách phân khai*, thửa chưa khớp được (chưa có tờ / thửa bản đồ, hoặc số thửa không có trong danh sách) tính riêng ở phần *Chưa khớp danh sách phân khai* (không tính vào '
  + '*Còn phải làm*). *Đã bàn giao VPĐK* tự đếm theo sổ bàn giao '
  + '(thửa trên hồ sơ của các báo cáo Bước 5 đã bấm *Đánh dấu đã bàn giao* — ô chữ mờ); gõ số vào ô là số nhập tay, thắng số tự đếm, '
  + 'xóa đi thì về tự đếm. *Kỳ theo dõi* nhập tay ngay ở đây; *Phân khai 2026 / 2027* nhập tay nếu cần chia theo năm (không bắt buộc, '
  + 'không cộng vào tổng).'
const COT_TRIEN_KHAI = ['thu_gcn', 'hoan_gcn', 'thu_don', 'hoan_don', 'giao_gcn', 'giao_don'] as const
const CHU_TU_DEM = 'Tự đếm từ sổ bàn giao (báo cáo Bước 5 đã đánh dấu bàn giao) — gõ số để nhập tay thay'
const CANH_BAO_DUNG = 'Dừng giữa chừng: file báo cáo có thể chưa ghi số liệu hôm nay — bấm ▶ Cập nhật hôm nay lại sau.'

interface TomTat {
  luc: string; ngay: string; may: string; email: string
  bo_qua: string[]; canh_bao: string[]; cong_thuc_loi: string[]; khong_tinh_thu: string[]
}
interface TrangThaiTrang {
  thon: string[]; loi_thon: string; co_file: boolean; tep: string; ten_file: string; sua_luc: string; tom_tat: TomTat | null
  loi_tom_tat: string; chu_thon: string
  /** Chỉ bản web: tài khoản có quyền sửa địa bàn (không có thì các nút ghi khóa). */
  duoc_sua?: boolean
}

const coWeb = laWeb()
/** Mệnh đề chỉ cách khai thôn: bản web không có "bản cài" để gửi lại — người không phải quản trị viên nhờ khai ở trang Quản trị. */
const cauKhaiThon = () => coWeb && !trangThai.khoiDong?.trang.some(t => t.ma === 'quan_tri')
  ? 'nhờ quản trị viên khai danh sách thôn ở trang Quản trị' : cauKhaiDiaBan('thon')

const cong = ref<LoiApi | null>(null)
const tt = ref<TrangThaiTrang | null>(null)
const vuaTao = ref('')
const loiTao = ref('')
const loiTaoQuyen = ref(false)                           // bản web: người chỉ xem mở tab khi chưa có file — câu vàng, không đỏ
const bc = ref<BaoCao | null>(null)
const loiBc = ref('')
const thonChon = ref('')
const nhap = reactive<Record<string, Form>>({})          // form số nhập tay theo thôn — giữ khi đổi thôn, thôn đang sửa dở không bị nạp đè
const kyGo = ref('')

const v = useViec(() => { void napLai() })
const viecKhacDangChay = computed(() => !!v.tt?.dang_chay && v.tt.nhan !== NHAN)
const viecTrangDangChay = computed(() => !!v.tt?.dang_chay && v.tt.nhan === NHAN)

const thon = computed(() => bc.value?.thon.find(t => t.thon === thonChon.value) ?? null)
const form = computed(() => thon.value ? nhap[thon.value.thon] ?? null : null)
const dangSua = (ten: string) => { const t = bc.value?.thon.find(x => x.thon === ten); return !!t && !!nhap[ten] && khacForm(nhap[ten], t) }
const kyDoi = computed(() => !!bc.value && kyGo.value.trim() !== bc.value.ky)
const chiXem = computed(() => tt.value?.duoc_sua === false)

async function napTrangThai() {
  try {
    tt.value = await baoCaoNgay.get<TrangThaiTrang>('trang-thai')
    cong.value = null
  } catch (e) {
    if (laCong(e) || e instanceof LoiApi) cong.value = e as LoiApi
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
      loiTao.value = e.loi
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
    loiBc.value = e instanceof LoiApi ? e.loi : ''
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
  if (!coWeb) return capNhatViec()                       // trên máy: một việc chạy nền — xong thì useViec nạp lại
  thongBao(r.cau ?? 'Đã cập nhật báo cáo.', 'success')    // bản web: máy chủ cập nhật xong ngay trong lời gọi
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
  thongBao(cau, 'success')
  await Promise.all([napBaoCao(), napTrangThai()])
})
const luuKy = useHanhDong(async () => {
  await baoCaoNgay.put('ky-theo-doi', { ky: kyGo.value.trim() })
  if (bc.value) bc.value.ky = kyGo.value.trim()
  thongBao('Đã lưu kỳ theo dõi.', 'success')
  await napTrangThai()
})
function hoanTac() {
  if (thon.value) nhap[thon.value.thon] = formTu(thon.value)
}
/** Câu lỗi của một ô số nhập tay (undefined = hợp lệ). */
const saiO = (chu: string) => docSo(chu) === undefined ? 'Số nguyên ≥ 0' : undefined
</script>

<template>
  <div class="flex flex-col gap-5">
    <p class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe :cau="CHU_THICH" /></p>

    <BlockedPageNotice v-if="cong" :loi="cong" />
    <template v-else-if="tt">
      <HopThongBao v-if="tt.loi_thon" muc="error" :cau="tt.loi_thon" />
      <HopThongBao v-else-if="!tt.thon.length && !tt.co_file" muc="warning"
                   :cau="`Chưa có thôn / TDP nào${coWeb ? '' : ' trong thon.json'} của địa bàn — ${cauKhaiThon()} rồi mở lại trang: file báo cáo sẽ tự tạo theo mẫu.`" />
      <HopThongBao v-else-if="loiTao" :muc="loiTaoQuyen ? 'warning' : 'error'" :cau="loiTao" />

      <template v-if="tt.co_file">
        <HopThongBao v-if="vuaTao" muc="success" :cau="vuaTao" />

        <!-- hàng file -->
        <div class="flex flex-wrap items-center justify-between gap-3">
          <span class="min-w-0 text-sm text-[var(--gtdd-chu-phu)]">File báo cáo: <code class="break-all">{{ tt.tep }}</code> — sửa {{ tt.sua_luc }}</span>
          <UButton label="⬇ Tải file báo cáo" color="neutral" variant="outline" :loading="taiFile.dang.value" @click="taiFile.chay()" />
        </div>

        <!-- cập nhật: nút chạy / đang chạy / vừa xong -->
        <div v-if="!viecTrangDangChay" class="flex flex-wrap items-center gap-4">
          <UButton label="▶ Cập nhật hôm nay" color="primary" :loading="capNhat.dang.value" :disabled="!!v.tt?.dang_chay || chiXem"
                   @click="capNhat.chay()" />
          <span class="text-sm text-[var(--gtdd-chu-phu)]">
            <template v-if="viecKhacDangChay">Đang có việc khác chạy — chờ xong rồi cập nhật.</template>
            <template v-else-if="tt.tom_tat">Lần cập nhật gần nhất: {{ tt.tom_tat.luc }} — máy {{ tt.tom_tat.may
            }}<template v-if="tt.tom_tat.email"> ({{ tt.tom_tat.email }})</template>.</template>
            <template v-else-if="!tt.loi_tom_tat">Chưa cập nhật lần nào.</template>
            <template v-if="chiXem"> Tài khoản chỉ có quyền xem địa bàn này — không cập nhật, không lưu số nhập tay được.</template>
          </span>
        </div>
        <JobPanel :nhan="NHAN" :canh-bao-dung="CANH_BAO_DUNG" tieu-de-log="Log lần cập nhật" :so-dong-chay="30" :so-dong-xong="60"
                  :cau-dang-chay="t => `Đang cập nhật báo cáo… (${t.da_chay})`"
                  :cau-ket-qua="t => `Cập nhật ${t.ket_qua === 'xong' ? 'xong' : 'dừng / có lỗi'} sau ${t.da_chay}.`" />

        <!-- ghi chú của lần cập nhật gần nhất -->
        <HopThongBao v-if="tt.loi_tom_tat" muc="warning" :cau="tt.loi_tom_tat" />
        <div v-else-if="tt.tom_tat && (tt.tom_tat.bo_qua.length || tt.tom_tat.canh_bao.length || tt.tom_tat.khong_tinh_thu.length
          || tt.tom_tat.cong_thuc_loi.length)" class="flex flex-col gap-2">
          <p v-if="tt.tom_tat.bo_qua.length" class="text-sm text-[var(--gtdd-chu-phu)]">Chưa có thửa Bước 1 lẫn hồ sơ, giữ nguyên: {{ tt.tom_tat.bo_qua.join(', ') }}</p>
          <UAlert v-for="(c, i) in tt.tom_tat.canh_bao" :key="`cb${i}`" color="warning" variant="subtle" :description="c" />
          <UAlert v-if="tt.tom_tat.khong_tinh_thu.length" color="warning" variant="subtle"
                  :description="`Không tính thử được công thức sau khi điền: ${tt.tom_tat.khong_tinh_thu.join('; ')}`" />
          <UAlert v-if="tt.tom_tat.cong_thuc_loi.length" color="error" variant="subtle"
                  :description="`Công thức lỗi sau khi điền: ${tt.tom_tat.cong_thuc_loi.join('; ')}`" />
        </div>

        <HopThongBao v-if="loiBc" muc="error" :cau="loiBc" />
        <template v-else-if="bc">
          <!-- TỔNG HỢP -->
          <section class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
            <div class="flex flex-wrap items-end justify-between gap-3">
              <h2 class="text-lg font-semibold">Tổng hợp tiến độ CSDL đất đai</h2>
              <div class="flex items-center gap-2">
                <UFormField label="Kỳ theo dõi" orientation="horizontal" class="items-center gap-2">
                  <UInput v-model="kyGo" placeholder="05/11–30/11/2026" maxlength="80" size="sm" class="w-56" @keyup.enter="kyDoi && !chiXem && luuKy.chay()" />
                </UFormField>
                <UButton v-if="kyDoi" label="Lưu kỳ" color="neutral" variant="outline" size="sm" :loading="luuKy.dang.value" :disabled="chiXem"
                         @click="luuKy.chay()" />
              </div>
            </div>
            <div class="bcn-khung">
              <table class="bcn">
                <thead>
                  <tr>
                    <th rowspan="3" class="w-10">STT</th>
                    <th rowspan="3" class="trai">{{ tt.chu_thon === 'Thôn / TDP' ? 'Tên thôn / TDP' : `Tên ${tt.chu_thon === 'Thôn' ? 'thôn' : tt.chu_thon}` }}</th>
                    <th rowspan="3">Phân khai<br>2026</th>
                    <th rowspan="3">Phân khai<br>2027</th>
                    <th rowspan="3">Tổng phân khai<br>2026–2027</th>
                    <th colspan="6">Triển khai thực hiện — trong danh sách phân khai</th>
                    <th rowspan="3">Còn phải làm</th>
                    <th colspan="6">Chưa khớp danh sách phân khai</th>
                  </tr>
                  <tr>
                    <template v-for="k in 2" :key="k">
                      <th colspan="2">Đã cấp GCN</th>
                      <th colspan="2">Đơn đăng ký</th>
                      <th colspan="2">Đã bàn giao VPĐK</th>
                    </template>
                  </tr>
                  <tr>
                    <template v-for="k in 2" :key="k">
                      <th>Thu thập<br>(GCN, CCCD)</th>
                      <th>Hoàn thiện<br>(Biểu 01)</th>
                      <th>Thu thập<br>đơn đăng ký</th>
                      <th>Hoàn thiện<br>đơn đăng ký</th>
                      <th>Đã cấp GCN</th>
                      <th>Đơn đăng ký</th>
                    </template>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="r in bc.tong_hop" :key="r.thon" :class="{ chon: r.thon === thonChon }" class="bam" @click="thonChon = r.thon ?? ''">
                    <td class="giua">{{ r.stt }}</td>
                    <td class="trai">{{ r.thon }}<span v-if="dangSua(r.thon ?? '')" title="Có số nhập tay chưa lưu"> •</span></td>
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
                    <td class="trai">TỔNG CỘNG</td>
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
            <p v-if="bc.chua_cap_nhat" class="text-sm text-[var(--gtdd-chu-phu)]"><MarkdownNhe cau="File chưa có số liệu — bấm **▶ Cập nhật hôm nay**." /></p>
            <p v-if="bc.ghi_chu" class="text-sm text-[var(--gtdd-chu-phu)]">{{ bc.ghi_chu }}</p>
          </section>

          <!-- một thôn -->
          <section v-if="thon && form" class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
            <div class="flex flex-wrap items-center gap-2">
              <h2 class="mr-2 text-lg font-semibold">Theo dõi tiến độ</h2>
              <UButton v-for="t in bc.thon" :key="t.thon" :label="dangSua(t.thon) ? `${t.thon} •` : t.thon" size="sm" color="neutral"
                       :variant="t.thon === thonChon ? 'solid' : 'outline'" class="rounded-full" @click="thonChon = t.thon" />
            </div>
            <div class="flex flex-wrap items-end gap-4">
              <UFormField label="Phân khai 2026 (nếu chia theo năm)" :error="saiO(form.pk26)">
                <UInput v-model="form.pk26" inputmode="numeric" size="sm" class="w-32" aria-label="Phân khai 2026" />
              </UFormField>
              <UFormField label="Phân khai 2027 (nếu chia theo năm)" :error="saiO(form.pk27)">
                <UInput v-model="form.pk27" inputmode="numeric" size="sm" class="w-32" aria-label="Phân khai 2027" />
              </UFormField>
              <div class="flex items-center gap-2 pb-px">
                <UButton label="💾 Lưu số nhập tay" color="primary" size="sm" :loading="luu.dang.value"
                         :disabled="!dangSua(thon.thon) || saiForm(form) || viecTrangDangChay || chiXem" @click="luu.chay()" />
                <UButton v-if="dangSua(thon.thon)" label="Hoàn tác" color="neutral" variant="ghost" size="sm" @click="hoanTac" />
              </div>
            </div>
            <div class="bcn-khung">
              <table class="bcn">
                <thead>
                  <tr>
                    <th rowspan="3" class="w-10">STT</th>
                    <th rowspan="3" class="trai">Loại đất</th>
                    <th rowspan="3">Tổng phải làm</th>
                    <th colspan="6">Triển khai thực hiện</th>
                    <th rowspan="3">Còn lại<br>phải làm</th>
                    <th rowspan="3">Ngày thực hiện</th>
                  </tr>
                  <tr>
                    <th colspan="2">Đã cấp GCN</th>
                    <th colspan="2">Đơn đăng ký</th>
                    <th colspan="2">Đã bàn giao VPĐK <span class="font-normal">(tự đếm / nhập tay)</span></th>
                  </tr>
                  <tr>
                    <th>Thu thập<br>(GCN, CCCD)</th>
                    <th>Hoàn thiện<br>(Biểu 01)</th>
                    <th>Thu thập<br>đơn đăng ký</th>
                    <th>Hoàn thiện<br>đơn đăng ký</th>
                    <th>Đã cấp GCN</th>
                    <th>Đơn đăng ký</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(d, i) in thon.dong" :key="d.ma">
                    <td class="giua">{{ i + 1 }}</td>
                    <td class="trai">{{ d.nhan }}</td>
                    <td>{{ d.ma === MA_NGOAI ? '' : so(d.tong) }}</td>
                    <td>{{ so(d.thu_gcn) }}</td>
                    <td>{{ so(d.hoan_gcn) }}</td>
                    <td>{{ so(d.thu_don) }}</td>
                    <td>{{ so(d.hoan_don) }}</td>
                    <td v-for="j in [0, 1] as const" :key="j" class="o-nhap">
                      <!-- 14/11/2026: ô tự đếm từ sổ bàn giao để trống, số tự đếm là chữ mờ; gõ số = số tay (thắng), xóa = về tự đếm -->
                      <UInput v-model="form.giao[d.ma][j]" inputmode="numeric" size="xs" class="w-20" :color="saiO(form.giao[d.ma][j]) ? 'error' : undefined"
                              :placeholder="d.giao_tu?.[j] ? so(j ? d.giao_don : d.giao_gcn) : ''" :title="d.giao_tu?.[j] ? CHU_TU_DEM : undefined"
                              :aria-label="`${d.nhan} — bàn giao VPĐK: ${j ? 'đơn đăng ký' : 'đã cấp GCN'}`" :ui="{ base: 'text-right' }" />
                    </td>
                    <td>{{ so(conLai(d, form)) }}</td>
                    <td class="giua">{{ d.ngay }}</td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr>
                    <td></td>
                    <td class="trai">TỔNG CỘNG</td>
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
              <em>Tổng phải làm</em> là số thửa của danh sách phân loại thuộc thôn theo tờ bản đồ; dòng TỔNG CỘNG của cột này là
              <em>Tổng phân khai 2026–2027</em> của thôn ở bảng trên. Dòng <em>Chưa khớp danh sách phân khai</em> là thửa trên hồ sơ đã thu
              chưa khớp được với danh sách phân loại (chưa chắc nằm ngoài phân khai — lý do xem bảng Lưu ý bên dưới) — không có Tổng phải làm, không tính vào Còn lại phải làm. Dòng TỔNG CỘNG tính theo số
              đã lưu trong file. Ô để trống = chưa nhập.
            </p>
          </section>

          <!-- các sheet cuối file: tờ bản đồ thôn cũ, quy đổi tờ (17/11/2026), lưu ý (18/11/2026) -->
          <section v-for="b in bc.bang_phu" :key="b.ten" class="flex flex-col gap-3 rounded-xl border border-[var(--gtdd-vien)] p-4">
            <h2 class="text-lg font-semibold">{{ b.ten }}</h2>
            <p v-if="b.chu_thich" class="text-sm text-[var(--gtdd-chu-phu)]">{{ b.chu_thich }}</p>
            <BangTinh :cot="b.cot" :dong="b.dong" />
          </section>
        </template>
        <KhungCho v-else :dong="6" cau="Đang đọc file báo cáo…" />
      </template>
    </template>
    <KhungCho v-else :dong="6" cau="Đang đọc báo cáo ngày…" />
  </div>
</template>

<style scoped>
.bcn-khung { overflow: auto; border: 1px solid var(--gtdd-vien); border-radius: 12px; }
.bcn { border-collapse: collapse; width: 100%; font-size: 14px; }
.bcn th { background: var(--gtdd-nen-phu); font-weight: 500; padding: 6px 10px; text-align: center; line-height: 1.3;
  border-bottom: 1px solid var(--gtdd-vien); border-right: 1px solid var(--gtdd-vien); white-space: nowrap; }
.bcn th:last-child { border-right: 0; }
.bcn td { padding: 5px 10px; border-bottom: 1px solid #f0f0f0; text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.bcn .trai { text-align: left; }
.bcn .giua { text-align: center; }
.bcn .o-nhap { padding: 3px 6px; }
.bcn .o-nhap > * { margin-left: auto; }
.bcn tbody tr.bam { cursor: pointer; }
.bcn tbody tr.bam:hover { background: #fafafa; }
.bcn tbody tr.chon { background: var(--gtdd-nen-phu); }
.bcn tfoot td { font-weight: 600; background: var(--gtdd-nen-phu); border-bottom: 0; border-top: 1px solid var(--gtdd-vien); }
</style>
