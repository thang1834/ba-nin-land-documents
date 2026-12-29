// Biểu tượng của giao diện: khóa là tên Material Symbols như ui/app.py ICON (máy chủ trả khóa này trong danh sách trang),
// giá trị là tên Iconify của bộ material-symbols-light (nét mảnh, wght 300 — kiểu ChatGPT, 01-vo-ung-dung.md mục 9, đã xoá 17/12/2026).
// Mọi biểu tượng phải nằm ở đây: vite.config.ts đóng gói sẵn đúng danh sách này (icon.clientBundle) để chạy không mạng;
// tên ghép lúc chạy không được quét tự động. tests/api/test_he_thong.py kiểm mọi khóa máy chủ trả có ở đây.
export const BIEU_TUONG = {
  monitoring: 'material-symbols-light:monitoring',
  table_chart: 'material-symbols-light:table-chart-outline',
  menu_book: 'material-symbols-light:menu-book-outline',
  map: 'material-symbols-light:map-outline',
  bar_chart: 'material-symbols-light:bar-chart',
  edit_document: 'material-symbols-light:edit-document-outline',
  photo_camera: 'material-symbols-light:photo-camera-outline',
  drive_file_rename_outline: 'material-symbols-light:drive-file-rename-outline',
  document_scanner: 'material-symbols-light:document-scanner-outline',
  fact_check: 'material-symbols-light:fact-check-outline',
  admin_panel_settings: 'material-symbols-light:admin-panel-settings-outline',
  edit_location: 'material-symbols-light:edit-location-outline',
  help: 'material-symbols-light:help-outline',
  location_on: 'material-symbols-light:location-on-outline',
  add: 'material-symbols-light:add',
  edit: 'material-symbols-light:edit-outline',
  settings: 'material-symbols-light:settings-outline',
  logout: 'material-symbols-light:logout',
  login: 'material-symbols-light:login',
  add_location_alt: 'material-symbols-light:add-location-alt-outline',
  autorenew: 'material-symbols-light:autorenew',
  check_circle: 'material-symbols-light:check-circle-outline',
  cancel: 'material-symbols-light:cancel-outline',                 // Nhập đơn: dấu ✗ thửa ngoài phân loại, ảnh đơn chưa có (28/11/2026)
  error: 'material-symbols-light:error-outline',
  warning: 'material-symbols-light:warning-outline',
  info: 'material-symbols-light:info-outline',
  lock_open: 'material-symbols-light:lock-open-outline',
  // nút mở / thu thanh bên: biểu tượng khung có vạch dọc bên trái (port #131 — ui/app.py 10/11/2026 thay » « bằng biểu tượng thanh bên)
  mo_thanh_ben: 'material-symbols-light:left-panel-open-outline',
  thu_thanh_ben: 'material-symbols-light:left-panel-close-outline',
  menu: 'material-symbols-light:menu',                            // nút ☰ mở danh sách trang ở màn hẹp (AppShell — 29/11/2026)
  open_in_new: 'material-symbols-light:open-in-new',
  share: 'material-symbols-light:share-outline',
  delete: 'material-symbols-light:delete-outline',
  upload: 'material-symbols-light:upload',
  // Chia phiên / Gộp bảng trả về của trang Rà soát OCR (13/11/2026)
  call_split: 'material-symbols-light:call-split',
  call_merge: 'material-symbols-light:call-merge',
  compare_arrows: 'material-symbols-light:compare-arrows',
  dung: 'material-symbols-light:stop-outline',
  chay: 'material-symbols-light:play-arrow-outline',
  tai: 'material-symbols-light:download',
  doc_lai: 'material-symbols-light:refresh',
  dong: 'material-symbols-light:close',
  dang_cho: 'material-symbols-light:progress-activity',
  mo_rong: 'material-symbols-light:expand-more',
  // Sổ theo dõi / Rà soát OCR (phiên C3)
  chevron_left: 'material-symbols-light:chevron-left',
  chevron_right: 'material-symbols-light:chevron-right',
  view_column: 'material-symbols-light:view-column-outline',
  table_rows: 'material-symbols-light:table-rows-outline',
  visibility: 'material-symbols-light:visibility-outline',         // lưới Rà soát: hiện lại cột đã ẩn (19/11/2026)
  visibility_off: 'material-symbols-light:visibility-off-outline', // lưới Rà soát: ẩn cột
  restart_alt: 'material-symbols-light:restart-alt',               // lưới Rà soát: đặt lại cột như ban đầu       // Rà soát OCR chế độ Bảng: về kiểu Ngang (19/11/2026)
  // bảng dùng chung (components/chung/bang/BangDuLieu.vue): tiêu đề cột chưa sắp / sắp tăng / sắp giảm
  sap_xep: 'material-symbols-light:swap-vert',
  sap_tang: 'material-symbols-light:arrow-upward',
  sap_giam: 'material-symbols-light:arrow-downward',
  drag_indicator: 'material-symbols-light:drag-indicator',     // tay kéo đổi thứ tự dòng
  folder_open: 'material-symbols-light:folder-open-outline',
  save: 'material-symbols-light:save-outline',
  arrow_forward: 'material-symbols-light:arrow-forward',
  filter_alt: 'material-symbols-light:filter-alt-outline',
  swap_horiz: 'material-symbols-light:swap-horiz',
  schedule: 'material-symbols-light:schedule-outline',
  block: 'material-symbols-light:block',
  task_alt: 'material-symbols-light:task-alt',
  // trang Chạy bước (C2): trạng thái bước (tien_trinh.STAGE_STATUS_STYLES), nút 📎 / Tùy chọn / Sang bước kế, menu tải lên
  timelapse: 'material-symbols-light:timelapse-outline',
  radio_button_unchecked: 'material-symbols-light:radio-button-unchecked',
  checklist: 'material-symbols-light:checklist',
  attach_file: 'material-symbols-light:attach-file',
  tune: 'material-symbols-light:tune',
  draft: 'material-symbols-light:draft-outline',
  folder: 'material-symbols-light:folder-outline',
  touch_app: 'material-symbols-light:touch-app-outline',
  hourglass_top: 'material-symbols-light:hourglass-top',
  tai_len: 'material-symbols-light:upload',
  // trang Tiếp nhận hồ sơ (C5)
  qr_code_2: 'material-symbols-light:qr-code-2',
  calendar_month: 'material-symbols-light:calendar-month-outline',
  search: 'material-symbols-light:search',
  done_all: 'material-symbols-light:done-all',
  smartphone: 'material-symbols-light:smartphone-outline',
  send_to_mobile: 'material-symbols-light:send-to-mobile-outline',   // Tiếp nhận: Cho điện thoại khác chụp (19/11/2026)
  stop_circle: 'material-symbols-light:stop-circle-outline',
  drive_file_move: 'material-symbols-light:drive-file-move-outline',
  keyboard: 'material-symbols-light:keyboard-outline',
  keyboard_arrow_up: 'material-symbols-light:keyboard-arrow-up',
  keyboard_arrow_down: 'material-symbols-light:keyboard-arrow-down',
  description: 'material-symbols-light:description-outline',
  content_copy: 'material-symbols-light:content-copy-outline',
  // sửa hồ sơ ở trang Tiếp nhận / đơn đã lưu ở trang Nhập đơn (11/11/2026)
  undo: 'material-symbols-light:undo',
  add_a_photo: 'material-symbols-light:add-a-photo-outline',
  // trang Nhập đơn (port PR #158): nút In đơn / Xuất file / Đơn mới chỉ có biểu tượng, mục PDF của Xuất file
  print: 'material-symbols-light:print-outline',
  note_add: 'material-symbols-light:note-add-outline',
  picture_as_pdf: 'material-symbols-light:picture-as-pdf-outline',
  // vỏ ứng dụng và trạng thái trống / lỗi (UEmpty, UError): trang đầu, hộp trống, tìm không thấy, đường dẫn hỏng, hỏi đáp
  home: 'material-symbols-light:home-outline',
  inbox: 'material-symbols-light:inbox-outline',
  search_off: 'material-symbols-light:search-off',
  link_off: 'material-symbols-light:link-off',
  link: 'material-symbols-light:link',
  quiz: 'material-symbols-light:quiz-outline',
  // giao diện quản trị địa bàn (13/11/2026): các mục của thanh bên quản trị, nút Về chương trình
  dashboard: 'material-symbols-light:dashboard-outline',
  location_city: 'material-symbols-light:location-city',
  holiday_village: 'material-symbols-light:holiday-village-outline',
  grid_on: 'material-symbols-light:grid-on-outline',
  arrow_back: 'material-symbols-light:arrow-back',
  rotate_left: 'material-symbols-light:rotate-left',               // Tiếp nhận: xoay trang (13/11/2026)
  rotate_right: 'material-symbols-light:rotate-right',
  swap_vert: 'material-symbols-light:swap-vert',
  cleaning_services: 'material-symbols-light:cleaning-services-outline',   // Tiếp nhận: dọn ảnh đã chuyển
  more_horiz: 'material-symbols-light:more-horiz',                       // Tiếp nhận: menu ⋯ dòng đáy cột hồ sơ (Dọn ảnh cũ)
  crop_free: 'material-symbols-light:crop-free',                   // Tiếp nhận: khoanh vùng đọc mã (14/11/2026)
  crop: 'material-symbols-light:crop',                             // Tiếp nhận: chỉnh 4 góc trang
  reset_image: 'material-symbols-light:reset-image',               // Tiếp nhận: lấy lại ảnh gốc
  ky: 'material-symbols-light:signature',                           // trang Chụp CCCD, ký (18/11/2026)
  anh_chu_ky: 'material-symbols-light:add-photo-alternate-outline', // Nhập đơn: chọn ảnh chữ ký của đơn đã lưu chưa ký (20/11/2026)
  ky_bu: 'material-symbols-light:history-edu-outline',               // Nhập đơn: Ký bù (20/11/2026)
  id_card: 'material-symbols-light:id-card-outline',                // Nhập đơn: đơn thiếu CCCD ở dòng đáy cột (20/11/2026)
  wrong_location: 'material-symbols-light:wrong-location-outline',  // Nhập đơn: thửa ngoài danh sách phân khai ở dòng đáy cột (20/11/2026)
  lich_su: 'material-symbols-light:history',                       // khung Lịch sử (23/11/2026)
  // nút chuyển ngôn ngữ / sáng tối ở vỏ (NutNgonNguCheDo — #1046/#1047)
  ngon_ngu: 'material-symbols-light:language',
  che_do_he_thong: 'material-symbols-light:monitor-outline',
  che_do_sang: 'material-symbols-light:light-mode-outline',
  che_do_toi: 'material-symbols-light:dark-mode-outline',
  restore_page: 'material-symbols-light:restore-page-outline',     // Lịch sử: khôi phục cả lượt
  group: 'material-symbols-light:group-outline',                   // Rà soát OCR: người khác cũng đang mở hồ sơ (20/11/2026)
} as const

export type TenBieuTuong = keyof typeof BIEU_TUONG

/** Khóa (tên Material) → tên Iconify; khóa lạ → dấu hỏi (không bao giờ tải biểu tượng từ mạng). */
export function bieuTuong(ten: string): string {
  return (BIEU_TUONG as Record<string, string>)[ten] ?? BIEU_TUONG.help
}

// Biểu tượng riêng của Nuxt UI (bộ lucide) mà các thành phần dùng: đóng gói sẵn luôn.
export const BIEU_TUONG_NUXT_UI = [
  'lucide:x', 'lucide:chevron-down', 'lucide:chevron-up', 'lucide:chevron-left', 'lucide:chevron-right', 'lucide:check',
  'lucide:loader-circle', 'lucide:info', 'lucide:circle-alert', 'lucide:circle-check', 'lucide:circle-x', 'lucide:triangle-alert',
  'lucide:panel-left-close', 'lucide:panel-left-open', 'lucide:arrow-up-down', 'lucide:arrow-up', 'lucide:arrow-down',
  'lucide:arrow-up-narrow-wide', 'lucide:arrow-down-wide-narrow', 'lucide:search', 'lucide:minus', 'lucide:plus', 'lucide:ellipsis',
  'lucide:menu', 'lucide:chevrons-left', 'lucide:chevrons-right', 'lucide:eye', 'lucide:eye-off', 'lucide:copy', 'lucide:upload',
  'lucide:file', 'lucide:grip-vertical',
]
