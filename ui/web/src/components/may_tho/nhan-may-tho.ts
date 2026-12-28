// Câu chưa có máy thợ + lý do 9router máy chủ/máy thợ trả theo ngôn ngữ (#1046 đợt 79); lý do bỏ qua file trong ZIP hồ sơ quét (đợt 93);
// cảnh báo Bước 1 máy chủ dựng (đợt 94).
import { chu, type KhoaChu } from '../../ngon-ngu'

/** Câu bật máy thợ máy chủ kèm (START_WORKER_MESSAGE của trung_tam/may_tho.py) — khớp nguyên văn mới dịch phần còn lại. */
const BAT_MAY_THO = 'mở PowerShell ở thư mục dự án trên máy này, chạy python -X utf8 -m trung_tam.tho cai-tu-chay '
  + '--may-chu <địa chỉ máy chủ> (lần đầu chạy dang-ky trước — docs/may-chu-trung-tam.md mục Máy thợ)'

/** Câu vì sao chưa có máy thợ nhận việc (TinhTrangMayTho.cau — chon_may_tho của trung_tam/may_tho.py): bốn mẫu quen qua
 *  khóa vmt.chua_may_tho_*, tên máy giữ nguyên; câu lạ hiện nguyên văn. */
export function nhanCauChuaMayTho(v: string | null | undefined): string {
  if (!v) return ''
  let m = v.match(/^Máy thợ trên máy này \((.+)\) đăng ký bằng Gmail khác — việc này chỉ chạy bằng máy thợ của chính bạn: trên máy này chạy python -X utf8 -m trung_tam\.tho dang-ky --may-chu <địa chỉ máy chủ> \(lấy Gmail đang đăng nhập app\) rồi python -X utf8 -m trung_tam\.tho cai-tu-chay --may-chu <địa chỉ máy chủ> để máy thợ chạy bằng khóa mới\.$/)
  if (m) return chu('vmt.chua_may_tho_gmail', { ten: m[1]! })
  const bat = chu('vmt.bat_may_tho')
  m = v.match(/^Máy thợ trên máy này \((.+)\) không hỏi việc hơn (\d+) phút — bật lại: (.+)\.$/)
  if (m && m[3] === BAT_MAY_THO) return chu('vmt.chua_may_tho_im', { ten: m[1]!, phut: m[2]!, bat })
  m = v.match(/^Máy này \((.+)\) chưa chạy máy thợ — (.+)\.$/)
  if (m && m[2] === BAT_MAY_THO) return chu('vmt.chua_may_tho_may_nay', { ten: m[1]!, bat })
  m = v.match(/^Bạn chưa có máy thợ nào đang chạy — (.+)\.$/)
  if (m && m[1] === BAT_MAY_THO) return chu('vmt.chua_may_tho_chua_co', { bat })
  return v
}

/** Lý do 9router không sẵn sàng máy thợ báo (llm.ly_do — kiem_ket_noi của ocr/llm_ocr.py, kiem_9router của
 *  trung_tam/tho.py): từng mảnh nối '; ' qua khóa vmt.router_*, URL/tên khóa giữ nguyên; mảnh lạ hiện nguyên văn. */
export function nhanLyDoRouter(v: string | null | undefined): string {
  if (!v) return ''
  return v.split('; ').map(phan => {
    let m = phan.match(/^chưa có khóa (.+)$/)
    if (m) return chu('vmt.router_chua_khoa', { khoa: m[1]! })
    m = phan.match(/^không kết nối được (.+)$/)
    if (m) return chu('vmt.router_khong_noi', { url: m[1]! })
    m = phan.match(/^(.+) trả HTTP (\d+)( — khóa sai hoặc không có quyền)?$/)
    if (m) return chu('vmt.router_http', { url: m[1]!, ma: m[2]!, duoi: m[3] ? chu('vmt.router_khoa_sai') : '' })
    m = phan.match(/^không kiểm được \((.+)\)$/)
    if (m) return chu('vmt.router_khong_kiem', { loi: m[1]! })
    return phan
  }).join('; ')
}

/** Lý do bỏ qua một mục trong ZIP hồ sơ quét (bo_qua[].ly_do — giai_nen_zip của trung_tam/ho_so_quet.py, Rust parity):
 *  năm mẫu quen qua khóa dhq.bq_*; câu lạ hiện nguyên văn. */
export function nhanLyDoBoQuaZip(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'ZIP nằm trong ZIP không được mở — giải nén ra rồi tải lại') return chu('dhq.bq_zip_long')
  if (v === 'không phải PDF / ảnh') return chu('dhq.bq_khong_pdf')
  const m = v.match(/^lớn hơn (\d+) MB$/)
  if (m) return chu('dhq.bq_qua_lon', { co: m[1]! })
  if (v === 'đường dẫn không hợp lệ') return chu('dhq.bq_duong_dan')
  if (v === 'tổng dung lượng giải nén của ZIP vượt trần') return chu('dhq.bq_tong_tran')
  return v
}

/** Cấp thôn máy chủ trả giữa câu cảnh báo tách Bước 1 → khóa chữ theo ngôn ngữ; cấp lạ giữ nguyên. */
const KHOA_CAP_TACH: Record<string, KhoaChu> = {
  'thôn': 'b1tt.cb_cap_thon', 'thôn cũ': 'b1tt.cb_cap_thon_cu',
  'TDP': 'b1tt.cb_cap_tdp', 'thôn / TDP': 'b1tt.cb_cap_thon_tdp',
}
const KHOA_CAP_DAU: Record<string, KhoaChu> = {
  'Thôn': 'cap.thon', 'TDP': 'cap.tdp', 'Thôn / TDP': 'cap.thon_tdp',
}

/** Câu cảnh báo Bước 1 máy chủ dựng (kiem.canh_bao + câu 409 ghi_de_buoc1 — canh_bao_buoc_1/xep_buoc_1 của
 *  trung_tam/may_tho.py, Rust parity): mẫu quen qua khóa b1tt.cb_*; tên thôn/tổ/file giữ nguyên; câu lạ hiện nguyên văn. */
export function nhanCanhBaoBuoc1(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Phân loại xong tự chạy Bước 2: thêm thửa mới vào sổ theo dõi — dữ liệu nhập tay trong sổ giữ nguyên')
    return chu('b1tt.cb_buoc2')
  if (v === 'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè') return chu('b1tt.cb_ghi_de')
  if (v === 'Danh sách phân loại đã có kết quả Bước 1 — sẽ bị ghi đè (người khác vừa chạy Bước 1) — chưa chạy; '
    + 'kiểm lại rồi bấm lần nữa nếu vẫn muốn ghi đè.') return chu('b1tt.cb_ghi_de_nguoi_khac')
  if (v === 'Chưa chọn File TDP cũ để gộp: chỉ dùng một file, bỏ bước gộp') return chu('b1tt.cb_chua_file_cu')
  if (v === 'Chưa chọn Tổng hợp thửa đã xử lý: KHÔNG lọc thửa đã xử lý') return chu('b1tt.cb_chua_da_xu_ly')
  let m = v.match(/^Tên File TDP mới \("(.+)"\) khác tổ dân phố của danh sách phân loại đang có \("(.+)"\) — kiểm lại đúng file trước khi chạy$/)
  if (m) return chu('b1tt.cb_tdp_khac', { moi: m[1]!, dang_co: m[2]! })
  m = v.match(/^(Thôn \/ TDP|Thôn|TDP) chưa khai tờ bản đồ \(không có file\): (.+)$/)
  if (m) return chu('b1tt.cb_chua_khai_to', { cap: chu(KHOA_CAP_DAU[m[1]!]!), ds: m[2]! })
  m = v.match(/^Đã có file tách theo (thôn \/ TDP|thôn cũ|thôn|TDP)( \(chỉ thửa (đã có chủ|cần quy chủ)\))? — chạy lại ghi đè file của từng (thôn \/ TDP|thôn cũ|thôn|TDP)$/)
  if (m && m[1] === m[4]) {
    const chi = m[3] === 'đã có chủ' ? chu('b1tt.cb_chi_co_chu') : m[3] ? chu('b1tt.cb_chi_can_quy') : ''
    return chu('b1tt.cb_da_co_tach', { cap: chu(KHOA_CAP_TACH[m[1]!]!), chi })
  }
  return v
}

/** Tên trường trong câu lỗi gạch đầu Bước 1 máy chủ trả → khóa chữ theo ngôn ngữ; tên lạ giữ nguyên. */
const KHOA_TEN_GACH: Record<string, KhoaChu> = {
  'Mã phiên': 'b1tt.loi_ten_ma_phien', 'Tên sheet đã xử lý': 'b1tt.loi_ten_sheet', 'Tên tổ dân phố': 'b1tt.loi_ten_tdp',
}

/** Câu lỗi kiểm lựa chọn Bước 1 (kiem.loi — tham_so_buoc_1 của trung_tam/may_tho.py, Rust parity) + lỗi ghi
 *  phân loại sau khi chạy (ket_qua.phan_loai.loi — ghi_phan_loai_sau_buoc_1) máy chủ dựng (#1046 đợt 118):
 *  mẫu quen qua khóa b1tt.loi_* (lỗi tên đơn vị dùng lại khóa qtth.loi_*), mã chế độ/lọc, đường dẫn file,
 *  tên tổ/mã phiên giữ nguyên; câu lạ hiện nguyên văn. */
export function nhanLoiBuoc1(v: string | null | undefined): string {
  if (!v) return ''
  if (v === 'Thiếu mã phiên.') return chu('b1tt.loi_thieu_ma_phien')
  if (v === 'Mã phiên trống — gõ mã, ví dụ phien_2026-10-29') return chu('b1tt.loi_ma_phien_trong')
  if (v === 'Lọc theo chủ phải là tat_ca, co_chu hoặc can_quy_chu.') return chu('b1tt.loi_loc_chu')
  if (v === 'Chọn một trong hai: danh sách đã làm của địa bàn hoặc một file Tổng hợp thửa đã xử lý.')
    return chu('b1tt.loi_chon_mot_da_lam')
  if (v === 'Chọn File TDP mới.') return chu('b1tt.chon_file_moi')
  if (v === 'Chưa có tổ dân phố — chọn thôn / TDP ở ô Địa bàn làm việc đầu trang') return chu('b1tt.loi_chua_tdp')
  if (v === 'Địa bàn chưa có danh sách đã làm trên máy chủ — chọn một file, hoặc nhờ quản trị viên đưa danh sách đã làm của địa bàn lên.')
    return chu('b1tt.loi_chua_da_lam')
  if (v === 'Địa bàn chưa có danh sách phân loại trên máy chủ — chạy Bước 1 chế độ Phân loại trước.')
    return chu('b1tt.loi_chua_phan_loai')
  if (v === 'Máy chủ không có danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.')
    return chu('b1tt.loi_pl_chua_co')
  if (v === 'Không đọc được danh sách phân loại vừa chạy — số Bước 1 ở trang Tiến độ và Bản đồ chưa đổi.')
    return chu('b1tt.loi_pl_khong_doc')
  let m = v.match(/^Chế độ phải là một trong (.+)\.$/)
  if (m) return chu('b1tt.loi_che_do', { ds: m[1]! })
  m = v.match(/^Mã phiên "(.+)" không dùng được: mã là tên một thư mục trong dot\/ của địa bàn — không được là "\." \/ "\.\.", không có ký tự (.+), không kết thúc bằng dấu chấm\. Dùng chữ, số, gạch dưới, gạch ngang \(ngày gõ 29-10 thay cho 29\/10\), ví dụ phien_2026-10-29$/)
  if (m) return chu('b1tt.loi_ma_phien', { ma: m[1]!, ky_tu: m[2]! })
  m = v.match(/^(Mã phiên|Tên sheet đã xử lý|Tên tổ dân phố) không được bắt đầu bằng dấu "-" \(dòng lệnh hiểu nhầm thành tham số\) — bỏ dấu "-" ở đầu\.$/)
  if (m) return chu('b1tt.loi_gach_dau', { ten: chu(KHOA_TEN_GACH[m[1]!]!) })
  m = v.match(/^Lọc theo chủ chỉ dùng khi tách theo (thôn \/ TDP|thôn|TDP)\.$/)
  if (m) return chu('b1tt.loi_loc_chu_tach', { cap: chu(KHOA_CAP_TACH[m[1]!]!) })
  m = v.match(/^Đường dẫn file không hợp lệ: (.+)$/)
  if (m) return chu('b1tt.loi_duong_dan', { duong: m[1]! })
  m = v.match(/^Máy chủ chưa có file (.+) của địa bàn — đưa file lên trước\.$/)
  if (m) return chu('b1tt.loi_chua_co_file', { duong: m[1]! })
  m = v.match(/^Tên đơn vị "(.+)" không dùng được: tên là một thư mục trong dau_vao\/ho_so_quet\/ — không được là "\." \/ "\.\.", không có ký tự (.+), không kết thúc bằng dấu chấm, không trùng tên thiết bị Windows \(CON, NUL, COM1…\)$/)
  if (m) return chu('qtth.loi_ten_don_vi', { ten: m[1]!, ky_tu: m[2]! })
  m = v.match(/^Tên đơn vị "(.+)" không được bắt đầu bằng dấu "-" \(dòng lệnh hiểu nhầm thành tham số\) — bỏ dấu "-" ở đầu$/)
  if (m) return chu('qtth.loi_ten_gach', { ten: m[1]! })
  m = v.match(/^Tên đơn vị "(.+)" không có chữ \/ số nào để đặt mã phiên ocr_<…>$/)
  if (m) return chu('qtth.loi_ten_khong_chu_so', { ten: m[1]! })
  return v
}
