<script setup lang="ts">
// Tab "⚙️ Việc nền" (07 mục 3, D.45–D.47, D.96–D.99): mô tả việc nền, dòng lịch Task Scheduler (chỉ hỏi schtasks khi mở tab / sau lệnh),
// lượt chạy theo lịch gần nhất + log, ba lệnh qua khung việc (▶ Chạy ngay, Cài lịch, Gỡ lịch — có xác nhận), dung lượng tài khoản kho,
// file app tạo chưa thuộc kho theo người + từng file.
import { ref, watch } from 'vue'
import { api, LoiApi } from '../../api/client'
import { capNhatViec } from '../../api/viec'
import { bieuTuong } from '../../bieu-tuong'
import BangChiDoc from '../chung/BangChiDoc.vue'
import ConfirmPopover from '../chung/ConfirmPopover.vue'
import HopThongBao from '../chung/HopThongBao.vue'
import MarkdownNhe from '../chung/MarkdownNhe.vue'
import { boc, type ThongBaoQT, type TomTatQT } from './kieu'

const MO_TA = '**Việc nền máy quản trị** — `scripts/kho_nhan_so_huu.py`, Task Scheduler gọi 10 phút/lần: nhận sở hữu file mọi người '
  + 'đã đề nghị, làm yêu cầu bỏ đầu ra cũ, siết khóa dòng tiêu đề Google Sheet về tài khoản kho, dọn khóa hết hạn của kho, ghi dung '
  + 'lượng kho cho mọi máy đọc. Chỉ chạy khi tài khoản Windows này đang đăng nhập máy.'

interface ViecNen {
  da_cai: boolean; mo_ta: string; ten_lich: string
  lan_chay_cuoi: { luc: string; loi: boolean; dong: string[]; cau: string } | null
}

const props = defineProps<{ tom: TomTatQT; khoa: boolean; lanNap: number }>()
const emit = defineEmits<{ ketQua: [tb: ThongBaoQT[]] }>()
const bao = (tb: ThongBaoQT[]) => emit('ketQua', tb)
const vn = ref<ViecNen | null>(null)
const loi = ref('')
const moLog = ref(false)
const moTungFile = ref(false)

async function nap() {
  try {
    vn.value = await api.get<ViecNen>('/api/quan-tri-kho/viec-nen')
    moLog.value = !!vn.value.lan_chay_cuoi?.loi
    loi.value = ''
  } catch (e) {
    loi.value = e instanceof LoiApi ? e.loi : ''
  }
}
watch(() => props.lanNap, () => { void nap() }, { immediate: true })

function lenh(duoi: string) {
  return boc(async () => {
    await api.post(`/api/quan-tri-kho/viec-nen/${duoi}`)
    await capNhatViec()
  }, bao)
}

const COT_NGUOI = [{ khoa: 'chu', nhan: 'Gmail' }, { khoa: 'so', nhan: 'Số file', so: true },
  { khoa: 'da_de_nghi', nhan: 'Đã đề nghị chuyển', so: true }, { khoa: 'chua_de_nghi', nhan: 'Chưa đề nghị', so: true }]
const COT_FILE = [{ khoa: 'ten', nhan: 'Tên' }, { khoa: 'chu', nhan: 'Chủ' }, { khoa: 'tao_luc', nhan: 'Tạo lúc' },
  { khoa: 'da_de_nghi', nhan: 'Đã đề nghị' }]
</script>

<template>
  <div class="flex flex-col gap-3 text-sm">
    <p><MarkdownNhe :cau="MO_TA" /></p>
    <UAlert v-if="loi" color="error" variant="subtle" :description="loi" />
    <template v-if="vn">
      <p><MarkdownNhe :cau="vn.mo_ta" /></p>
      <template v-if="vn.lan_chay_cuoi">
        <HopThongBao :muc="vn.lan_chay_cuoi.loi ? 'error' : 'success'" :cau="vn.lan_chay_cuoi.cau" />
        <UCollapsible v-model:open="moLog">
          <UButton label="Log lượt đó" color="neutral" variant="ghost" size="sm" :trailing-icon="bieuTuong('mo_rong')" />
          <template #content><pre class="gtdd-log mt-1">{{ vn.lan_chay_cuoi.dong.join('\n') || '(trống)' }}</pre></template>
        </UCollapsible>
      </template>
      <HopThongBao v-else muc="info"
                   cau="Chưa có log lịch trên máy này (`data/_he_thong/kho_nhan_so_huu/`) — lịch chưa chạy lần nào, hoặc chưa cài." />
    </template>
    <p class="text-xs text-[var(--gtdd-chu-phu)]">{{ tom.ghi_lan_cuoi }}</p>
    <div class="flex flex-wrap gap-2">
      <ConfirmPopover nhan-nut="▶ Chạy ngay" xac-nhan="Xác nhận" :khoa="khoa" :hanh-dong="lenh('chay-ngay')"
                      mo-ta="Chạy một lượt việc nền ngay bây giờ bằng tài khoản kho (vài chục giây tới vài phút); log hiện ở đầu trang." />
      <ConfirmPopover nhan-nut="Cài lịch" xac-nhan="Xác nhận" :khoa="khoa" :hanh-dong="lenh('cai-lich')"
                      mo-ta="Đăng ký Task Scheduler &quot;GTDD kho nhan so huu&quot; chạy 10 phút/lần dưới tài khoản Windows đang đăng nhập (--cai-lich); đã có thì ghi đè." />
      <ConfirmPopover nhan-nut="Gỡ lịch" xac-nhan="Xác nhận" :khoa="khoa || !vn?.da_cai" :hanh-dong="lenh('go-lich')"
                      mo-ta="Gỡ lịch &quot;GTDD kho nhan so huu&quot; (--go-lich): file mới của mọi người sẽ không về kho cho tới khi cài lại." />
    </div>
    <hr class="border-[var(--gtdd-vien)]">
    <p><strong>Dung lượng tài khoản kho</strong> (đo trực tiếp)</p>
    <span class="text-xs text-[var(--gtdd-chu-phu)]">{{ tom.dung_luong.chu }}</span>
    <UProgress v-if="tom.dung_luong.ty_le !== null" :model-value="Math.round(tom.dung_luong.ty_le * 100)" size="sm" class="max-w-xl" />
    <HopThongBao :muc="tom.dung_luong.muc" :cau="tom.dung_luong.cau" />
    <p><strong>{{ tom.cho_chuyen.so }} file app tạo chưa thuộc kho</strong> (của mọi người)</p>
    <template v-if="tom.cho_chuyen.so">
      <BangChiDoc :cot="COT_NGUOI" :dong="tom.cho_chuyen.theo_nguoi" />
      <p class="text-xs text-[var(--gtdd-chu-phu)]">Đã đề nghị → lượt việc nền tới nhận về kho. Chưa đề nghị (lần chạy bị ngắt): app của
        người đó tự đề nghị ở lần chạy bước sau; file tải thẳng trên web Drive thì người tạo phải chuyển sở hữu tay.</p>
      <UCollapsible v-model:open="moTungFile">
        <UButton label="Từng file" color="neutral" variant="ghost" size="sm" :trailing-icon="bieuTuong('mo_rong')" />
        <template #content><BangChiDoc :cot="COT_FILE" :dong="tom.cho_chuyen.tung_file" :cao="360" /></template>
      </UCollapsible>
    </template>
    <p v-else class="text-xs text-[var(--gtdd-chu-phu)]">Mọi file app tạo đã thuộc tài khoản kho.</p>
  </div>
</template>
