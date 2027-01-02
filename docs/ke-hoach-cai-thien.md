# Kế hoạch cải thiện — phần còn lại

> Kế hoạch gốc duyệt 28/11/2026 (65 mục KT/CN/PC/UX/BM/VH). Rà 30/12/2026
> (#1674, Walter chốt bỏ docs trùng): mục đã xong đã xoá khỏi file này —
> lịch sử ở git + issue/PR/comment (Project #8). Dưới đây chỉ còn mục chưa
> xong/một phần và điều kiện kích hoạt của chúng. Mã mục giữ nguyên để tra
> comment/code cũ.

## Việc tay / nghiệm thu trên máy thật

- **CN-6** — nghiệm thu các phần "chưa thử / thí điểm": Chia/Gộp với phiên
  thật, trang chụp trên iPhone thật, Phiếu kê thửa với chữ viết tay thật (cả
  phiếu nhiều trang, #861), Đổi tên theo mã GCN, cắt giấy/làm rõ PDF. Mỗi mục
  kết thúc bằng đạt / sửa / gỡ.
- Đọc bản đồ trên máy có MicroStation thật (#1115: dry-run
  `day_len --kiem-nham-so-thua`, đọc lại `.dgn` theo
  [kiem-nham-so-thua-1115.md](kiem-nham-so-thua-1115.md), đẩy lại bằng
  `day_len`, không sửa tay CSDL).
- Máy quản trị: `git pull` rồi `cai-tu-chay` (#841); KT-7: BitLocker, lượt
  kéo bản sao đầu, đăng ký lịch 01:30 (#843).
- **VH-8** — sinh khóa ký máy thợ
  (`python trung_tam/trien_khai/phat_hanh_tho.py --sinh-khoa-ky`), sao khóa bí
  mật cất ngoại tuyến, PR thêm khóa công khai vào
  `rust/crates/tho/khoa_ky.txt`, phát bộ đầu có chữ ký, xem một máy thợ lên
  được bộ đó và lần phát sau vẫn nhận (#912).
- Cập nhật các máy thợ sau lần đưa lên tới; máy thợ mới cài bằng *Mã cài máy
  thợ* (#859). Chạy `banin-tho cai-tu-chay` thay Task Scheduler + thử tự cập
  nhật nhị phân trên máy thợ thật.
- Dọn rác máy chính: CSDL thử thừa, thư mục dựng/worktree cũ, thư mục tạm
  `sb_*`; gỡ `playwright`/`greenlet` + Chromium headless shell khỏi Python
  chung nếu không còn chạy kiểm đầu-cuối trình duyệt (PC-6) trên máy.
- **Kho Drive dấu chết (#1078):** mã + quy trình đã có; còn chờ Walter duyệt
  lượt xoá thật trên máy chủ (timer vẫn tắt), rồi `dong-bo` tải lại + kiểm +
  mới bật timer. Cổng khô `scripts/kiem_cong_van_hanh.py --chi 1078`.

## Một phần — phần còn lại

- **KT-1 / i18n / tên tiếng Anh:** xem [ke-hoach-rust.md](ke-hoach-rust.md)
  (KT-1) và issue #1046 (i18n: còn nhãn/câu máy chủ các màn khác + rà soát
  cuối) / #1045 (tên tiếng Anh: còn biến cục bộ/tham số và một số module).
- **PC-1** — còn việc vận hành: bật `pg_stat_statements` trên máy chủ thật
  (khởi động lại PostgreSQL lúc deploy) và chạy migration mới trên CSDL thật;
  cổng khô `scripts/kiem_cong_van_hanh.py` (#1076).
- **PC-2** — mã hoá bản dump đã xong phần mã; còn sinh khóa trên Oracle khi
  deploy (`cai_van_hanh.sh`), cất bản sao khóa ở máy quản trị, ghi
  `SAO_LUU_VAN_TAY` vào `van_hanh.env`, `sao-luu` + `khoi-phuc --thu` đạt với
  bản mã hoá.
- **BM-3** — phần mã (b)(c)(e) xong (cổng khô còn kiểm mọi lệnh cài gói
  trong workflow — `npm install/i/add -g`, `pip/pip3 install`,
  `pipx install/run` (phải `==`, kể cả qua `--spec`),
  `cargo install` (phải `--version`), `npx` — phải ghim đúng bản hoặc qua
  constraints, 31/12/2026 #1076); còn (a) Walter chạy
  `scripts/ci/cach_ly_may_chay.ps1` quyền quản trị (xem trước `-WhatIf`) rồi
  chạy lại một lượt CI; (d) chặn đẩy bí mật kiểm/bật ở Settings của kho.
- **PC-8 / CN-8** — cờ chi phí LLM và độ tin cậy theo trường đang tắt sẵn;
  còn chạy số đo thật, chốt ngưỡng rồi mới bật (cổng khô #1077 báo lỗi nếu
  bật trước số đo + ngưỡng). CN-8 sau PC-8 bước hai.
- **BM-10** — còn việc tay: điền số/ngày văn bản cho phép ở
  [bao-mat-luu-tru.md](bao-mat-luu-tru.md) mục 7 và bớt loại ảnh văn bản
  không gồm khỏi `config.LLM_SEND_ALLOWED`.
- **BM-13** — hạn lưu mặc định tắt; còn chuyển `thu`, kiểm lượt chạy thử,
  rồi mới `bat` trên máy chủ + máy quản trị (Drive giữ tất cả, #1076).
- **KT-5** — ba timer lịch nền + `TRUNG_TAM_NEN_HANG_VIEC=1` còn bật trên
  máy chủ thật; lịch 23:00 Rust (`KT-5-LICH`) bật riêng sau một đêm timer
  Báo cáo ngày chạy ổn bằng bản Python (#1076).
- **VH-9** — sổ tay sự cố đã có (gồm diễn tập kho tệp từ bản sao thứ hai,
  không đụng Drive thật); còn diễn tập khôi phục lên máy mới mỗi quý
  (cổng khô nhắc khi quá một quý, #1076).
- **Bảo mật #1029** — trần ZIP ingest đã hạ 1 GiB/20× và trần thân theo
  tuyến 64 MB (hai tuyến thân thô giữ 300 MB) ngày 30/12/2026 (#1836);
  còn tồn duy nhất: trần gói máy thợ/phát hành 50.000 mục/2 GiB chờ đo
  gói `python/` thật trên máy Windows rồi mới hạ. 01/01/2027: cửa Rust
  đọc `chia.json` + danh sách gói hồ sơ trong kho có trần 16 MiB
  (`tep/kho.rs::TRAN_JSON_KHO`), vượt trần nhường Python như tệp hỏng;
  `goc.xlsx` chưa đặt trần (bảng thật, chờ đo cỡ trước). 02/01/2027: bản
  Python của máy thợ (`tho.Server.call`, thân lỗi của `download`) và đẩy lên
  (`day_len.create_send`) đọc thân trả lời JSON theo khúc có trần 16 MiB như
  bản Rust (#1930), đếm byte thực không xét Content-Length, vượt trần lỗi
  ngay không thử lại; bản Python của `llm_ocr` (kiểm kết nối / thử model /
  gọi OCR Gemini+OpenAI) cũng trần thân trả lời 16 MiB như Rust, vượt trần
  báo ChunkedEncodingError như thân đứt để chuyển nhà cung cấp.
  Cùng ngày: bản Rust vận hành (`van_hanh::http::gui`, ntfy / Healthchecks /
  JSON kiểm tra / kiểm sức khỏe qua curl) trần thân giữ trong bộ nhớ 16 MiB
  (`max-filesize của curl` đếm byte thực + đọc lại có trần), vượt trần lỗi
  ConnectionError vẫn mang mã + header; tải về lớn qua `ra_tep` không qua
  trần này. Bản Python vận hành tương ứng chưa có trần.
  #1033/#1034 phần mã
  đã xong, chờ deploy + in thử PDF + kiểm CORS trên production.
- **Trạng thái đơn trên bản đồ** — mã đã gộp; còn deploy + nghiệm thu.
- **VH-1** — chuyển app OAuth Google sang In production: Walter chốt để lại
  28/11/2026 (token Drive hết hạn 7 ngày, tự kiểm nhắc từ ngày thứ 5).
- **PaddleOCR-VL-1.8** — hoãn; chỉ thử Bước 4/phiếu viết tay khi Walter đưa
  lên, không thay RapidOCR.

## Chờ điều kiện kích hoạt (#1081) — chưa làm sớm

- **KT-11** — tách file quá lớn chỉ khi sửa đúng file đó
  (`tuyen_ghi/quan_tri_dia_ban.rs`, `tuyen/ban_do.rs`, `tuyen/tien_do.rs`)
  hoặc viết tuyến mới cần kho SQL dùng chung.
- **PC-3** — khôi phục tới từng phút (WAL): khi có nhu cầu thật giảm mất dữ
  liệu xuống vài phút và có nơi chứa WAL kiểu S3.
- **PC-9** — xã/phường thứ hai: khi Walter chốt thời điểm/xã thứ hai.
- **PC-10** — ngân sách cỡ gói/nâng Nuxt UI/đo bảng lớn: khi nâng Nuxt UI
  hoặc có số đo bảng lớn chậm thật.
