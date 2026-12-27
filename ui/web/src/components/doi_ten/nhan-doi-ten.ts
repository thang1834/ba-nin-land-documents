// Nhãn/câu máy chủ màn Đổi tên theo mã GCN hiện theo ngôn ngữ (#1046 đợt 76): tình trạng + ghi chú dòng kế
// hoạch, tóm tắt kế hoạch, chú thích, tóm tắt + kết quả nhật ký đọc mã, nguồn/kết quả nhật ký đổi tên, câu
// sau việc (thành công/lỗi/cảnh báo) và dòng cấu hình máy thợ — chuỗi lõi doi_ten_gcn.py máy thợ trả lên.
// Tiếng Việt nguyên văn, tên file/mã/số giữ nguyên cách ghi máy chủ, câu lạ hiện nguyên văn; giá trị gốc
// không đổi (chọn/sửa/gửi máy chủ vẫn theo khoa/khoa_tt), chỉ chữ hiện.
import { chu, ngonNgu, type KhoaChu } from '../../ngon-ngu'

const KHOA_TINH_TRANG: Record<string, KhoaChu> = {
  chua_doc: 'dtt.tt_chua_doc', da_dung: 'dtt.tt_da_dung', chac: 'dtt.tt_chac', can_kiem: 'dtt.tt_can_kiem',
  khong_ma: 'dtt.tt_khong_ma', sua_tay: 'dtt.tt_sua_tay', ma_sai: 'dtt.tt_ma_sai', trung: 'dtt.tt_trung',
  trung_chuyen: 'dtt.tt_trung_chuyen', da_tach: 'dtt.tt_da_tach',
}
/** Tình trạng dòng kế hoạch theo khóa `khoa_tt` máy chủ trả kèm nhãn gốc `tinh_trang`; khóa lạ giữ nhãn gốc. */
export const nhanTinhTrangDoiTen = (khoaTt: string, nhanGoc: string): string =>
  (KHOA_TINH_TRANG[khoaTt] ? chu(KHOA_TINH_TRANG[khoaTt]) : nhanGoc)

const KHOA_LY_DO: Record<string, KhoaChu> = {
  'Thấy bìa GCN nhưng không đọc được mã': 'dtt.ly_do_bia_khong_doc',
  'Đọc ra nhiều mã khác nhau': 'dtt.ly_do_nhieu_ung_vien',
  'Chỉ một lần đọc ra mã': 'dtt.ly_do_mot_phieu',
  'Chữ mờ, máy đọc không chắc': 'dtt.ly_do_diem_thap',
  'Mã có chữ bị đoán thành số (O→0…)': 'dtt.ly_do_sua_chu_so',
  'Mã chỉ có một chữ cái đầu — kiểm lại': 'dtt.ly_do_tien_to_1_chu',
  'Một phần ảnh không đọc được': 'dtt.ly_do_bien_the_loi',
  'Trùng mã với hồ sơ khác trong ngày': 'dtt.ly_do_trung_ngay',
  'Máy chủ không có RapidOCR': 'dtt.ly_do_khong_rapidocr',
  'Trang bìa GCN vừa được thay — mã đọc từ bìa cũ': 'dtt.ly_do_bia_doi',
  'Không thấy bìa GCN ở trang nào của file': 'dtt.ly_do_khong_thay_bia',
  'Không mở được file PDF': 'dtt.ly_do_pdf_loi',
  'GCN này chỉ thấy trang bìa, không thấy trang mặt trong liền sau — kiểm lại': 'dtt.ly_do_mot_trang',
  'GCN này có hơn 2 trang — kiểm lại các trang': 'dtt.ly_do_nhieu_trang',
  'Chữ đầu mã chỉ gặp một lần trong thư mục — kiểm lại': 'dtt.ly_do_tien_to_le',
  'Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241': 'dtt.ghi_chu_ma_sai_dang',
}
/** Lý do cần kiểm / không ra mã (TEN_LY_DO của lõi) + ghi chú dòng kế hoạch/chú thích. */
export function nhanGhiChuDoiTen(v: string): string {
  if (!v || KHOA_LY_DO[v]) return v ? chu(KHOA_LY_DO[v]!) : v
  let m = v.match(/^Model OCR đọc khác: (.+)$/)
  if (m) return chu('dtt.ghi_chu_llm_khac', { ma: m[1]! })
  m = v.match(/^Đã tách thành (.+)$/)
  if (m) return chu('dtt.ghi_chu_da_tach_thanh', { ten: m[1]! })
  m = v.match(/^Thư mục đã có file (.+)$/)
  if (m) return chu('dtt.ghi_chu_thu_muc_da_co', { ten: m[1]! })
  m = v.match(/^Cùng mã với (.+) — chuyển vào _trung$/)
  if (m) return chu('dtt.ghi_chu_cung_ma_chuyen', { ten: m[1]! })
  m = v.match(/^Cùng mã với (.+)$/)
  if (m) return chu('dtt.ghi_chu_cung_ma', { ds: m[1]! })
  return v
}

/** Tên dòng chú thích máy chủ ghép: tên file, GCN trong file gộp kèm "(trang 3–4)". */
export function nhanTenDongDoiTen(v: string): string {
  const m = v.match(/^(.+) \(trang (.+)\)$/)
  return m ? `${m[1]} (${chu('dtt.trang', { n: m[2]! })})` : v
}

const KHOA_TOM_TAT_KH: [RegExp, KhoaChu][] = [
  [/^Sẽ đổi tên \*\*(\d+)\*\* file$/, 'dtt.kh_se_doi'],
  [/^tách \*\*(\d+)\*\* GCN ra file riêng \(file gốc tách đủ mọi GCN thì chuyển vào thư mục _goc\)$/, 'dtt.kh_tach'],
  [/^chuyển \*\*(\d+)\*\* file trùng mã vào thư mục _trung$/, 'dtt.kh_chuyen_trung'],
  [/^(\d+) dòng Cần kiểm chưa tick$/, 'dtt.kh_can_kiem_chua_tick'],
  [/^(\d+) chưa có mã$/, 'dtt.kh_khong_ma'],
  [/^(\d+) mã gõ sai dạng$/, 'dtt.kh_ma_sai'],
  [/^(\d+) trùng tên mới$/, 'dtt.kh_trung'],
  [/^(\d+) đã đúng tên$/, 'dtt.kh_da_dung'],
  [/^(\d+) GCN đã tách$/, 'dtt.kh_da_tach'],
  [/^(\d+) chưa đọc$/, 'dtt.kh_chua_doc'],
]
/** Tóm tắt kế hoạch đổi tên (tom_tat_ke_hoach): các vế ngăn " · ", vế lạ giữ nguyên. */
export const nhanTomTatKeHoachDoiTen = (v: string): string => v.split(' · ').map(phan => {
  for (const [re, khoa] of KHOA_TOM_TAT_KH) {
    const m = phan.match(re)
    if (m) return chu(khoa, { n: m[1]! })
  }
  return phan
}).join(' · ')

function nhanThoiGianDoc(v: string): string {
  let m = v.match(/^(\d+) giây$/)
  if (m) return chu('dtt.thoi_gian_giay', { n: m[1]! })
  m = v.match(/^(\d+) phút (\d+) giây$/)
  if (m) return chu('dtt.thoi_gian_phut', { p: m[1]!, g: m[2]! })
  m = v.match(/^(\d+) giờ (\d+) phút$/)
  if (m) return chu('dtt.thoi_gian_gio', { h: m[1]!, p: m[2]! })
  return v
}
/** Tóm tắt nhật ký đọc mã (tom_tat_nhat_ky_doc). */
export function nhanTomTatDocDoiTen(v: string): string {
  const dau = '**Nhật ký đọc mã** — '
  if (!v.startsWith(dau)) return v
  return chu('dtt.doc_tom_tat_dau') + v.slice(dau.length).split(' · ').map(phan => {
    let m = phan.match(/^đã đọc \*\*(\d+)\/(\d+)\*\* file$/)
    if (m) return chu('dtt.doc_da_doc', { da: m[1]!, tong: m[2]! })
    m = phan.match(/^ra mã \*\*(\d+)\*\* \(Chắc (\d+), Cần kiểm (\d+)\)$/)
    if (m) return chu('dtt.doc_ra_ma', { n: m[1]!, chac: m[2]!, can_kiem: m[3]! })
    m = phan.match(/^không ra mã \*\*(\d+)\*\*$/)
    if (m) return chu('dtt.doc_khong_ra_ma', { n: m[1]! })
    if (phan === 'thời gian: các file này đọc trước khi có số đo') return chu('dtt.doc_chua_co_so_do')
    m = phan.match(/^tổng \*\*(.+)\*\*, trung bình (.+?)(?: \((\d+) file đọc trước đó chưa đo thời gian\))?$/)
    if (m) {
      const tbGoc = m[2]!
      const mt = tbGoc.match(/^([\d.,]+) giây\/trang \(([\d.]+) trang\)$/)
      const mf = tbGoc.match(/^([\d.,]+) giây\/file$/)
      const tb = mt ? chu('dtt.tb_giay_trang', { so: mt[1]!, n: mt[2]! })
        : mf ? chu('dtt.tb_giay_file', { so: mf[1]! }) : tbGoc
      return chu('dtt.doc_tong_tb', { tg: nhanThoiGianDoc(m[1]!), tb })
        + (m[3] ? chu('dtt.doc_chua_do', { n: m[3] }) : '')
    }
    return phan
  }).join(' · ')
}

/** Kết quả một dòng nhật ký đọc mã (dong_doc/nhat_ky_doc) + hai ô "N GCN" / "N trang". */
export function nhanKetQuaDocDoiTen(v: string): string {
  let m = v.match(/^File gộp (\d+) GCN — đọc ra mã (\d+) \(chắc (\d+)\); mỗi GCN một dòng ở bảng dưới$/)
  if (m) return chu('dtt.kq_file_gop', { n: m[1]!, ra_ma: m[2]!, chac: m[3]! })
  m = v.match(/^Đã đổi tên theo mã (.+)$/)
  if (m) return chu('dtt.kq_da_doi_theo_ma', { ma: m[1]! })
  if (v === 'Chắc') return chu('dtt.tt_chac')
  if (v === 'Chưa có mã') return chu('dtt.tt_khong_ma')
  m = v.match(/^Cần kiểm: (.+)$/)
  if (m) return chu('dtt.kq_can_kiem', { ly_do: nhanGhiChuDoiTen(m[1]!) })
  m = v.match(/^Chưa có mã: (.+)$/)
  if (m) return chu('dtt.kq_chua_co_ma_ly_do', { ly_do: nhanGhiChuDoiTen(m[1]!) })
  return nhanGhiChuDoiTen(v)
}
export function nhanODocDoiTen(v: unknown): unknown {
  if (typeof v !== 'string') return v
  const m = v.match(/^(\d+) GCN$/)
  if (m) return chu('dtt.ma_may_doc_gcn', { n: m[1]! })
  const t = v.match(/^(\d+) trang$/)
  return t ? chu('dtt.trang_so', { n: t[1]! }) : v
}

const KHOA_LOI_DOI: Record<string, KhoaChu> = {
  'không còn file này trong thư mục': 'dtt.loi_khong_con_file',
  'thư mục _trung đã có file cùng tên': 'dtt.loi_trung_da_co',
  'thư mục đã có file cùng tên': 'dtt.loi_thu_muc_da_co',
  'file đang mở ở chương trình khác': 'dtt.loi_file_dang_mo',
  'không cắt được các trang này ra file mới': 'dtt.loi_khong_cat',
  'máy không cho đổi tên file': 'dtt.loi_khong_cho_doi',
  'máy không cho chuyển file': 'dtt.loi_khong_cho_chuyen',
}
/** Lý do một file không đổi/tách/chuyển được (doi_ten của lõi). */
export function nhanLoiDoiTen(v: string): string {
  if (KHOA_LOI_DOI[v]) return chu(KHOA_LOI_DOI[v])
  const m = v.match(/^chưa có file (.+) giữ mã này nên chưa chuyển$/)
  return m ? chu('dtt.loi_chua_co_file_giu', { ten: m[1]! }) : v
}

/** Nguồn mã + kết quả một dòng nhật ký đổi tên. */
export const nhanNguonMaDoiTen = (v: string): string =>
  (v === 'Máy đọc' ? chu('dtt.nguon_may_doc') : v === 'Sửa tay' ? chu('dtt.nguon_sua_tay') : v)
export function nhanKetQuaDoiTen(v: string): string {
  if (v === 'Đã đổi') return chu('dtt.kq_da_doi')
  if (v === 'Đã tách ra file riêng') return chu('dtt.kq_da_tach_rieng')
  let m = v.match(/^Trùng mã với (.+) — đã chuyển vào _trung$/)
  if (m) return chu('dtt.kq_trung_da_chuyen', { ten: m[1]! })
  m = v.match(/^Không đổi: (.+)$/)
  if (m) return chu('dtt.kq_khong_doi', { loi: nhanLoiDoiTen(m[1]!) })
  m = v.match(/^Không tách: (.+)$/)
  if (m) return chu('dtt.kq_khong_tach', { loi: nhanLoiDoiTen(m[1]!) })
  m = v.match(/^Đã tách đủ (\d+) GCN — file gốc chuyển vào _goc$/)
  if (m) return chu('dtt.kq_tach_du_goc', { n: m[1]! })
  m = v.match(/^Đã tách đủ (\d+) GCN nhưng không chuyển được file gốc: (.+)$/)
  if (m) return chu('dtt.kq_tach_du_khong_chuyen', { n: m[1]!, loi: nhanLoiDoiTen(m[2]!) })
  return v
}

/** Câu thành công sau việc đổi tên (cau_ket_qua_doi.thanh_cong). */
export function nhanThanhCongDoiTen(v: string): string {
  const mNk = v.match(/^(.*) — nhật ký của lần này: (.+)\.$/)
  const than = mNk ? mNk[1]! : v.replace(/\.$/, '')
  const phan = than.split(', ').map(p => {
    let m = p.match(/^Đã đổi tên (\d+) file$/)
    if (m) return chu('dtt.xong_da_doi', { n: m[1]! })
    m = p.match(/^(Đã tách|tách) (\d+) GCN ra file riêng(?: \(chuyển (\d+) file gốc đã tách đủ vào thư mục _goc\))?$/)
    if (m) return chu(m[1] === 'Đã tách' ? 'dtt.xong_da_tach' : 'dtt.xong_tach', { n: m[2]! })
      + (m[3] ? chu('dtt.xong_tach_goc', { n: m[3] }) : '')
    m = p.match(/^chuyển (\d+) file trùng mã vào thư mục _trung$/)
    if (m) return chu('dtt.xong_chuyen_trung', { n: m[1]! })
    return p
  })
  if (phan.join(', ') === than && !mNk) return v
  return phan.join(', ') + (mNk ? chu('dtt.xong_nhat_ky', { ten: mNk[2]! }) : '') + '.'
}

/** Câu lỗi từng file sau việc đổi tên (cau_ket_qua_doi.loi). */
export function nhanLoiSauViecDoiTen(v: string): string {
  const m = v.match(/^Không (đổi|tách|chuyển) được (.+) → (.+): (.+)\.$/)
  if (!m) return v
  const khoa: KhoaChu = m[1] === 'tách' ? 'dtt.loi_khong_tach_duoc'
    : m[1] === 'chuyển' ? 'dtt.loi_khong_chuyen_duoc' : 'dtt.loi_khong_doi_duoc'
  return chu(khoa, { cu: m[2]!, moi: m[3]!, loi: nhanLoiDoiTen(m[4]!) })
}

/** Cảnh báo sau lượt Đọc mã (canh_bao_doc) và sau việc đổi tên ghi chưa đủ (DaDoiChuaGhiDu). */
export function nhanCanhBaoDoiTen(v: string): string {
  if (v === 'Không ghi được file nhật ký đọc mã vào thư mục này (thư mục / ổ đĩa không ghi được) — kết quả đọc vẫn được nhớ.')
    return chu('dtt.cb_khong_ghi_nhat_ky')
  let m = v.match(/^Model OCR không trả lời nên (\d+) file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi model OCR gọi lại được thì bấm Đọc mã để hỏi tiếp\.$/)
  if (m) return chu('dtt.cb_llm_khong_tra_loi', { n: m[1]! })
  if (v === 'Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.')
    return chu('dtt.cb_song_song_hong')
  m = v.match(/^Đã đổi tên (\d+) file nhưng chưa ghi được (.+) — thư mục \/ ổ đĩa không ghi được \(đầy, chỉ đọc, file đang mở\)$/)
  if (m) {
    const thieu = m[2]!.split(' và ').map(t =>
      t === 'bộ nhớ mã đã duyệt (lần đọc sau máy sẽ đề xuất lại mã máy đọc cho các file vừa đổi)'
        ? chu('dtt.cb_thieu_bo_nho')
        : t === 'file nhật ký của lần này' ? chu('dtt.cb_thieu_nhat_ky') : t)
    return chu('dtt.cb_chua_ghi_du', { n: m[1]!, thieu: thieu.join(ngonNgu.value === 'en' ? ' and ' : ' và ') })
  }
  return v
}

/** Dòng cấu hình máy thợ + gợi ý số luồng + số đo tốc độ (cau_may, bản "Máy thợ"). */
export function nhanCauMayDoiTen(v: string): string {
  const m = v.match(/^Máy thợ: (.+?) · (?:(\d+) nhân \/ )?(\d+) luồng CPU(?: · RAM ([\d.,]+) GB \(đang trống ([\d.,]+) GB\))?(?: · (?:có gói GPU \((.+?)\) nhưng đang đọc bằng \*\*CPU\*\* — thiếu thư viện CUDA \/ cuDNN hay card không hỗ trợ \(docs\/cai-dat\.md\)|đọc mã bằng \*\*card màn hình \(GPU, (.+?)\)\*\*, CPU nhẹ))?\. Gợi ý đọc \*\*(\d+)\*\* luồng song song, tối đa \*\*(\d+)\*\* \(mỗi luồng đọc chiếm khoảng một nhân CPU và ([\d.,]+) GB RAM — máy cần làm việc khác thì giảm xuống, đọc chậm hơn\)\.(.*)$/)
  if (!m) return v
  let ra = chu('dtt.may_dau', { cpu: m[1]! })
    + (m[2] ? chu('dtt.may_nhan_luong', { nhan: m[2], luong: m[3]! }) : chu('dtt.may_luong', { luong: m[3]! }))
    + (m[4] ? chu('dtt.may_ram', { ram: m[4], trong: m[5]! }) : '')
    + (m[6] ? chu('dtt.may_gpu_cpu', { gpu: m[6] }) : m[7] ? chu('dtt.may_gpu', { gpu: m[7] }) : '')
    + chu('dtt.may_goi_y', { goi_y: m[8]!, toi_da: m[9]!, ram: m[10]! })
  const duoi = m[11]!
  const mDo = duoi.match(/^ Đã đo trên máy thợ: (.+)\.( Gợi ý lấy mức nhanh nhất đã đo\.| Muốn biết mức nào nhanh nhất thì đọc lại với số luồng khác\.)$/)
  if (mDo) {
    const ds = mDo[1]!.split(' · ').map(muc => {
      const mm = muc.match(/^(\d+) luồng ([\d.,]+) giây\/(trang|file) \(([\d.]+) (?:trang|file)\)$/)
      return mm ? chu('dtt.may_do_muc', {
        k: mm[1]!, so: mm[2]!, n: mm[4]!,
        don_vi: chu(mm[3] === 'trang' ? 'dtt.don_vi_trang' : 'dtt.don_vi_file'),
      }) : muc
    }).join(' · ')
    ra += chu('dtt.may_da_do', { ds })
      + chu(mDo[2]!.includes('nhanh nhất đã đo') ? 'dtt.may_do_nhanh_nhat' : 'dtt.may_do_muon_biet')
  } else {
    const mChua = duoi.match(/^ Máy thợ chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU một luồng đọc; đọc xong một lượt từ (\d+) file trở lên trang sẽ ghi tốc độ thật của máy\.$/)
    ra += mChua ? chu('dtt.may_chua_do', { n: mChua[1]! }) : duoi
  }
  return ra
}
