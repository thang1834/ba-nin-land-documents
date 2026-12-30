# Kế hoạch tích hợp VBDLIS — phần còn lại

> **VBDLIS để sau, hỏi sau** (Walter chốt 28/12/2026): không hỏi tiếp
> auth/xã/file ký/`ly_do_tam_hoan`/`can_xem`/lưu Cẩm Lý tới khi Walter mở lại.
> Rà 30/12/2026 (#1674): phần đã xong (Giai đoạn 0/1, exporter, máy chủ tiến
> độ #1182 + CSV #1198 + Rust tien-do #1365, extension đa địa bàn #1080) đã
> xoá khỏi file này — lịch sử ở git + issue/PR/comment. Dưới đây chỉ còn
> nguyên tắc, câu hỏi treo và checklist chưa xong.

## 1. Mục tiêu và nguyên tắc

### Mục tiêu

Dùng **một bộ công cụ duy nhất** cho mọi xã/phường/địa bàn, thay vì fork một bộ cho mỗi xã như hiện tại (bản Cẩm Lý vốn fork từ bản Việt Yên/Nghĩa Phương):

1. **A — Dữ liệu:** hệ thống Bá Nin xuất trực tiếp file nạp cho extension (CSV chuẩn, kèm XLSX), từ dữ liệu hồ sơ đã có trong PostgreSQL; skill Claude chỉ còn là đường dự phòng cho đợt chưa có trong hệ thống.
2. **B — Theo dõi:** tiến độ VBDLIS (○/◐/✓/⏸, giờ từng bước, TB lỗi) đồng bộ lên máy chủ để xem trên web, thay vì chỉ nằm trong trình duyệt máy thợ.
3. **C — Tổng quát hóa:** mọi thứ riêng theo xã (mã ĐVHC, mã VBDLIS, quy trình, điều kiện, nguồn gốc, thời hạn, mẫu số biên nhận, kiểu chủ) thành **cấu hình theo địa bàn**, extension + skill + exporter đều đọc cùng một cấu hình đó.
4. **Đóng gói:** đưa extension + skill vào repo, có version, có release/package để máy thợ tải về cài đặt, không còn chuyền tay file zip.

### Nguyên tắc (không đổi)

- **VBDLIS không chạy trên server.** Extension vẫn là “tay bấm” trên Chrome của máy thợ đã đăng nhập tài khoản xã; server chỉ làm nguồn dữ liệu + nơi theo dõi. Không headless, không lưu tài khoản VBDLIS trên server, không để extension gọi thẳng PostgreSQL.
- **Dữ liệu cá nhân không lên git, không lên server thừa:** CCCD, tên, ngày sinh, địa chỉ chỉ nằm trong file dữ liệu trên máy thợ và trong `chrome.storage.local`. Lên server chỉ có: mã địa bàn, số TB, số biên nhận, giờ, trạng thái, lý do tạm hoãn đã lọc — đúng như file sao lưu tiến độ hiện tại (không tên, không số giấy tờ).
- **Một nguồn cấu hình:** cấu hình địa bàn sống trong repo/CSDL; extension, skill, exporter không hard-code riêng từng xã nữa.
- **Tương thích ngược:** Cẩm Lý đang chạy phải chạy tiếp được trong suốt quá trình làm; mỗi giai đoạn đều có đường lùi (bản extension cũ + file CSV cũ vẫn nạp được).
- **Deploy server theo quy trình hiện có:** PR → review → merge → `cap_nhat.sh`/`dua_len.py` → kiểm tra `suc-khoe` + đếm tuyến; không deploy lén, không chạy batch CI/deploy khi chưa báo Walter.


### Câu hỏi còn treo (quyết định Giai đoạn 0)

1. Dữ liệu Cẩm Lý đã có trong PostgreSQL chưa, hay hiện chỉ có PDF TBXN/DDK trên máy thợ? — Quyết định exporter (A) lấy dữ liệu từ DB hay vẫn phải qua skill đọc PDF.
2. File TBXN/DDK đã ký số đang nằm ở đâu (kho tệp/Drive/thư mục máy thợ)? — Quyết định exporter có đính kèm được thư mục `TB <số>/` không.
3. Ngoài Cẩm Lý, xã/phường nào làm tiếp theo, và có khác flow không (mã, quy trình, kiểu chủ, mẫu số biên nhận)? — Quyết định bộ cấu hình mẫu ở (C). Biết trước: Việt Yên `07777` (số biên nhận nối mọi thửa, ONT → ODT), Nghĩa Phương (flow gốc của bản Cẩm Lý).

## Checklist chưa xong

- [ ] Trả lời 3 câu hỏi ở mục 2 (dữ liệu Cẩm Lý trong DB chưa? file ký số ở đâu? xã tiếp theo + khác flow gì?).
- [ ] Kiểm tra sâu VPS (cần phê duyệt Tailscale/SSH): `systemctl status banin-api banin-lam-viec banin-tho`, `alembic current`/`head`, dung lượng `/opt/banin`, phiên bản đang chạy, log lỗi gần nhất. Đối chiếu `ban_csdl` (`dcb436a69fc2` lúc kiểm tra public) với main `72708ee9`.
- [ ] Chuẩn xong: bộ trong repo cài load-unpacked chạy được đúng như bộ zip gốc trên 1 TB thử Cẩm Lý (không sửa logic).
- [~] Mapping 19 cột Excel (TB, Dòng, Họ tên, Ngày sinh, Năm sinh, Giới tính, Loại giấy tờ, Số giấy tờ, Số tờ, Số thửa, Diện tích, MĐSD, Nguồn gốc, Thời hạn, Địa chỉ, Số biên nhận, Địa chỉ tài sản, Giấy tờ, Ghi chú) ← dữ liệu hồ sơ trong DB: bảng/field nào cho mỗi cột, ghi thành tài liệu + test (xong phần tài liệu/test ở [vbdlis-xuat-du-lieu.md](vbdlis-xuat-du-lieu.md) mục 2, PR #994; ánh xạ từng cột ← bảng/field trong DB chưa viết được vì chưa chốt dữ liệu Cẩm Lý có ở PostgreSQL hay chỉ có PDF — mục 5 của tài liệu đó, để sau 28/12/2026). Cột chưa có trong DB (ví dụ ngày sinh từ MRZ) thì để trống theo đúng quy tắc tool tự điền, và ghi vào “Cần xem”.
- [~] Chia phần: tham số N phần, cân theo số thửa, giữ thứ tự TB; xuất kèm `danh-sach-<đợt>.csv` (xong, PR #994) và (khi file ký số lấy được từ kho tệp/Drive) thư mục `TB <số>/` chứa TBXN + DDK (chưa — nơi lưu file đã ký để sau 28/12/2026).
- [~] Giao diện: CLI `scripts/vbdlis_xuat_du_lieu.py --tu-json <ds.json> --cau-hinh <cau-hinh.json> --dot <tên> --phan N --ra <thư-mục>` (chạy trên máy quản trị, đã có — nhận JSON danh sách TB + file cấu hình, chưa nối CSDL) **và** API `GET /api/v1/vbdlis/du-lieu?dia_ban=…&dot=…&phan=k` trả file CSV/XLSX để tải về (chỉ quản trị viên, chưa làm). **Chuẩn chính là CSV** (theo extension 1.21.18, “file luôn đúng”, tránh Excel đổi số 0 đầu/diện tích); XLSX giữ lại cho ai quen dùng.
- [ ] Test so sánh (parity): cùng một đợt Cẩm Lý, file exporter xuất ra phải khớp file skill đã xuất (trừ thứ tự không đáng kể): số TB, số thửa, số biên nhận, CCCD, diện tích. Chênh lệch nào cũng phải giải thích được bằng dữ liệu (không được lặng lẽ khác).
- [ ] Skill Claude giữ lại làm đường dự phòng, nhưng tham số hóa theo cấu hình địa bàn (mã xã, mẫu số biên nhận, nguồn gốc/thời hạn mặc định lấy từ cấu hình, không hard-code 07519 trong SKILL.md nữa).
- [ ] Tiêu chí xong: lấy đợt Cẩm Lý đã chạy rồi, exporter xuất lại → nạp vào extension → phiếu đối chiếu không lệch thêm so với file skill cũ; chạy thử 1–2 TB ở chế độ Chạy thử.
- [~] Thay `XA_DEF` hard-code trong `panel.js` bằng cấu hình nạp theo địa bàn (15/12/2026, issue #1080, bản 1.1.0): `extension/cau-hinh-dia-ban.js` cùng lược đồ máy chủ, mặc định Cẩm Lý + Việt Yên, chọn địa bàn ở đầu bảng, ghi đè offline qua khóa `diaBan` trong `cau-hinh.local.json` / khóa lưu trữ `tbCauHinhDiaBan`; `isNP()` luôn-`true` đã xóa. Kiểm tra phía extension khớp lược đồ máy chủ (trường lạ/ngày thật/kiểu) từ 21/12/2026. **Còn gate:** extension tự gọi `GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh` (chốt cách xác thực máy thợ trước). Tài khoản chuyên viên/lãnh đạo vẫn nằm trong `cau-hinh.local.json` trên máy, **không** đưa lên server, **không** đưa lên git.
- [ ] Kiểm thử: chạy thử trên VBDLIS thật với 2 địa bàn (Cẩm Lý + Việt Yên) ở chế độ Chạy thử, kiểm lại checklist DOC-TRUOC §4 cho từng xã (ô Phường/Xã, quy trình, điều kiện, nguồn gốc, thời hạn). VBDLIS đổi giao diện thì dùng nút “Kiểm tra trang” + ghi thao tác để sửa mẫu, như hiện tại.
- [ ] Tiêu chí xong: cùng một bản extension, đổi địa bàn ở đầu bảng → số biên nhận, quy trình, nguồn gốc, thời hạn đổi theo đúng cấu hình; Cẩm Lý chạy lại không lệch.
- [~] Bảng mới (migration sqlx `0011_vbdlis_tien_do.sql`, 20/12/2026 — Alembic đã bỏ từ 12/12/2026 nên chỉ còn sqlx): `vbdlis_tien_do` — `dia_ban_id`, `dot`, `tb` (số TB), `so_bien_nhan`, `trang_thai` (chua/tn/xong/hoan), `gio_tiep_nhan`, `gio_nhap_don`, `gio_chuyen_ld`, `gio_tra`, `cap_nhat_luc`, `nguon` (extension). **Không** cột tên, CCCD, địa chỉ — và lát cắt server đầu tiên (20/12/2026) cũng không lấy `ly_do_tam_hoan` / `can_xem` (chữ tự do có thể lẫn dữ liệu cá nhân; muốn đưa lên phải chốt cách lọc trước). Khóa: `(dia_ban_id, dot, tb)`; quy tắc ghi: chỉ nhận bản ghi mới hơn (`cap_nhat_luc` lớn hơn mới đè — khớp quy tắc “tiến độ mới hơn thì giữ” của extension).
- [~] Tuyến Python trước (20/12/2026; bản Rust 24/12/2026 ở `tuyen_ghi/vbdlis_tien_do.rs`, parity test_cua_rust_vbdlis_tien_do, chỉ bật bằng dòng đích danh `CHI_DICH_DANH` — chưa bật route Rust production): `POST /api/v1/dia-ban/{id}/vbdlis/tien-do` (JSON đã chuẩn hóa {dot, ban_ghi:[{tb, so_bien_nhan?, trang_thai, gio_*?, cap_nhat_luc}]}, quyền sửa ở địa bàn bằng phiên đăng nhập hiện có, tối đa 500 TB/lần, trường lạ → 422; lượt có TB được ghi thì ghi nhật ký kiểm toán `day_len`/`vbdlis_tien_do` cùng giao dịch — chỉ mã đợt + số TB ghi/bỏ qua), `GET /api/v1/dia-ban/{id}/vbdlis/tien-do?dot=…&trang_thai=…` (quyền xem, kèm đếm ○/◐/✓/⏸), `GET /api/v1/dia-ban/{id}/vbdlis/tien-do/xuat?dot=…&trang_thai=…` (CSV đối chiếu #1080, quyền xem: đúng cột trắng `dia_ban_id,dot,tb,so_bien_nhan,trang_thai,gio_tiep_nhan,gio_nhap_don,gio_chuyen_ld,gio_tra,cap_nhat_luc,nguon` — tiêu đề là tên trường API, xếp theo số TB như GET JSON, UTF-8 BOM + CRLF qua `viet_csv` dùng chung, ô nguy hiểm công thức được trung hòa, tên file `vbdlis-tien-do-<đợt>[-<trạng thái>]_<yyyy-mm-dd>_<HHmm>.csv` (ngày ISO cuối tên #1041); mã đợt/trạng thái lạ → 422, đợt trống → file chỉ có tiêu đề). Địa bàn nằm trên đường dẫn như tuyến cấu hình VBDLIS để dùng đúng `kiem_quyen` + ma trận phân quyền. Còn: nhận thẳng file sao lưu/CSV của extension và xác thực riêng cho extension trên máy thợ (gate Giai đoạn 3 — Walter chốt cách xác thực trước khi extension tự gọi).
- [ ] Phía extension: thêm nút “Đồng bộ tiến độ lên máy chủ” trong ☰ Tiến độ (gọi API bằng `fetch` có token; thêm host permission cho domain máy chủ — `banin.id.vn` — vào `manifest.json`); sau đó thêm tự động đẩy khi hết một lượt tìm/kiểm TB ◐ + kiểm TB ✓ (cùng thời điểm extension đã tự xuất file TB lỗi — tái dùng nhịp đó, cách lần trước ít nhất 10 phút). Mất mạng thì giữ lại trong `chrome.storage.local` và đẩy lại lần sau; không chặn luồng điền.
- [ ] Trang theo dõi (mở rộng `routers/tien_do.py` / `theo_doi.py` + giao diện web): bảng theo đợt/địa bàn (số TB ○/◐/✓/⏸, TB lỗi + lý do, TB nào chưa kiểm), lọc theo thôn/trạng thái, xem giờ từng bước. Đồng bộ 2 chiều: nút tải file tiến độ (.json/.csv) từ server để nạp lại vào extension bằng cơ chế Nạp tiến độ đã có.
- [ ] Test: đẩy file sao lưu Cẩm Lý thật lên → số liệu trên web khớp bảng Tiến độ trong extension; đẩy file cũ hơn sau file mới hơn → không bị kéo lùi; đẩy 2 lần cùng file → không trùng lặp.
- [ ] Tiêu chí xong: Walter mở web là thấy được đợt Cẩm Lý đang ở đâu, TB nào lỗi vì sao, mà không cần hỏi máy thợ.
- [~] Package/release extension (mục 6): `tools/vbdlis-dien-nhanh/scripts/dong_goi.py` kiểm tra manifest/PANEL_VERSION/host duy nhất VBDLIS + quét file dữ liệu thật/CCCD/số biên nhận, đóng gói tất định `vbdlis-dien-nhanh-<version>.zip` + `du-lieu-tool-cam-ly-<version>.zip` kèm `.sha256`; CI `vbdlis.yml` chạy test node + python, đẩy tag `vbdlis-v<version>` (khớp manifest) tạo GitHub Release. Còn: đẩy tag đầu tiên + máy thợ cài từ release kiểm chứng (sau khi gộp, Walter chốt version/tag).
- [~] Deploy server (phần B + cấu hình địa bàn): phần máy chủ tiến độ Giai đoạn 4 (#1182) + xuất CSV (#1198) + bản Rust tien-do (#1365) đã gộp và deploy cùng `be39821` (28/12/2026; Alembic đã bỏ từ 12/12/2026, migration chỉ còn sqlx) nhưng tuyến Rust VBDLIS/TDP đích danh chưa bật; trang theo dõi trên web + nút đồng bộ phía extension chưa làm (Giai đoạn 4), VBDLIS để sau theo chốt 28/12/2026.
- [ ] Kiểm tra sâu VPS sau deploy (cần truy cập VPS): service `banin-api` chạy bản mới, không lỗi migration, log không có lỗi vbdlis mới, dung lượng đĩa đủ cho bảng tiến độ.
- [ ] Tài liệu bàn giao: cập nhật `docs/` — hướng dẫn vận hành theo địa bàn (mỗi xã một checklist kiểm lại lần đầu), cách xuất dữ liệu, cách đồng bộ tiến độ, cách xử lý khi VBDLIS đổi giao diện; ghi ở issue/PR/comment.
- [ ] Dọn dẹp: các file zip/skill rời rạc ngoài repo (bản `Bo-cong-cu-Cam-Ly.zip` gốc, `du-lieu-tool-cam-ly.zip`) được thay bằng release trong repo; ghi rõ nguồn duy nhất là repo + release.

## 6. Đưa extension vào repo + release/package

- **Vị trí:** `tools/vbdlis-dien-nhanh/` (xem GĐ0). Không đặt trong `trung_tam/` hay `rust/` vì đây không phải code server — nó là công cụ máy thợ.
- **Version:** một nguồn duy nhất — `extension/manifest.json` (`version`) và `panel.js` (`PANEL_VERSION`) tăng cùng nhau mỗi release; ghi version + ngày + thay đổi vào `tools/vbdlis-dien-nhanh/CHANGELOG.md`. Quy tắc: sửa logic điền/bấm → tăng minor; sửa cấu hình/xã → tăng patch; đổi luồng lớn → tăng major.
- **CI (`.github/workflows/vbdlis.yml` mới):** mỗi lần đổi `tools/vbdlis-dien-nhanh/extension/**` thì: kiểm tra `manifest.json` hợp lệ, version đã tăng so với release gần nhất, không có file dữ liệu thật / `cau-hinh.local.json` / CCCD trong diff (quét chuỗi `KH2959.` + số CCCD mẫu), zip extension thành `vbdlis-dien-nhanh-<version>.zip` + file `.sha256`.
- **Release:** GitHub Release từ tag `vbdlis-v<version>` (ví dụ `vbdlis-v1.1.0`), đính kèm: `vbdlis-dien-nhanh-<version>.zip`, `.sha256`, `mau-du-lieu-<version>.xlsx` (nếu đổi mẫu), và skill zip `du-lieu-tool-<version>.zip` (khi skill đổi). Máy thợ tải zip ở release, giải nén, Load unpacked — đúng cách cài hiện tại, không cần Chrome Web Store ngay.
- **Về sau (tùy chọn, không làm ngay):** đăng Chrome Web Store để máy thợ cài bằng 1 bấm + tự cập nhật; cần tài khoản nhà phát triển + phí đăng ký + review của Google, và extension phải qua kiểm duyệt — để sau khi bản cấu hình (GĐ3) chạy ổn.
- **Không đóng gói dữ liệu:** release chỉ có code + mẫu trống; dữ liệu đợt làm việc lấy từ exporter (A) hoặc skill, không bao giờ đi kèm release.

## 7. Rủi ro và cách xử lý

| Rủi ro | Xử lý |
|---|---|
| VBDLIS đổi giao diện → filler không tìm thấy ô/nút | Đã có tab “Trường” + “Kiểm tra trang” + ghi thao tác; mỗi xã kiểm lại sau khi VBDLIS đổi; mẫu trường tách theo địa bàn (GĐ3) để sửa một xã không hỏng xã khác |
| Cấu hình xã sai (mã, quy trình, thời hạn) → nhập sai hàng loạt | Checklist kiểm lại lần đầu cho từng xã (DOC-TRUOC §4); chạy thử 1–2 TB ở chế độ Chạy thử trước mỗi xã mới; exporter ghi “Cần xem” cho các ô chưa chắc |
| Dữ liệu cá nhân lọt lên git/server | `.gitignore` + CI quét diff (GĐ0, mục 6); API tiến độ chỉ nhận trường đã lọc; review PR kiểm tra schema bảng mới không có cột tên/CCCD |
| Đồng bộ tiến độ đè mất tiến độ mới hơn | Quy tắc “mới hơn mới đè” cả hai chiều (server + extension đã có); test đẩy file cũ sau file mới (GĐ4) |
| Máy thợ tắt/mất mạng giữa đợt | Tiến độ đã nằm trong `chrome.storage.local` + sao lưu cuối ngày; đồng bộ lại khi mở máy (GĐ4); không mất việc đã làm trên VBDLIS |
| 2 tab cùng làm 1 TB / 2 máy cùng làm 1 đợt | Chia phần theo tab như hiện tại; đồng bộ tiến độ giúp thấy TB nào máy khác đã làm (GĐ4) — nhưng vẫn cần quy ước: một đợt, một máy thợ chính |
| Windows 260 ký tự đường dẫn file quét | Giữ quy tắc hiện tại: thư mục hồ sơ quét ngắn, sát Downloads; exporter cảnh báo khi tên file vượt ngưỡng |
| Tuyến Rust cho (B) chưa tới lượt trong kế hoạch Rust | Làm tuyến Python trước, ghi rõ trong PR là sẽ chuyển Rust sau (như các tuyến khác đã làm); không chặn (B) vì chuyện này |

## 8. Tiêu chí nghiệm thu toàn bộ

1. Một bản extension duy nhất chạy được **Cẩm Lý + Việt Yên + Nghĩa Phương** chỉ bằng đổi địa bàn ở đầu bảng (GĐ3 test).
2. Exporter xuất đợt Cẩm Lý khớp file skill cũ (parity test GĐ2), nạp vào extension chạy thử không lệch thêm.
3. Mở web Bá Nin thấy được tiến độ đợt Cẩm Lý: số TB theo trạng thái, TB lỗi + lý do, giờ từng bước (GĐ4 test).
4. Release `vbdlis-v1.1.0` (hoặc version tương ứng) có zip + sha256; máy thợ cài từ release chạy được (GĐ5).
5. Không có dữ liệu người dân, tài khoản, CCCD nào trong git history của `tools/vbdlis-dien-nhanh/`; `cau-hinh.local.json` không có trong repo.
6. Tài liệu vận hành theo địa bàn + ghi ở issue/PR/comment đã cập nhật.

## 9. Cần Walter quyết trước khi bắt đầu

> Rà 29/12/2026: Walter đã chốt 28/12/2026 **VBDLIS để sau, hỏi sau** —
> các câu dưới đây giữ làm lịch sử kế hoạch, không hỏi tiếp (xác thực
> extension, xã/phường tiếp theo, nơi lưu file đã ký, dữ liệu Cẩm Lý ở
> PostgreSQL hay chỉ PDF) cho tới khi Walter mở lại chủ đề.

1. **Đồng ý plan này?** (đặc biệt thứ tự 0→1→2→3→4→5 và chuẩn CSV làm chuẩn chính cho exporter)
2. **Trả lời 3 câu hỏi ở mục 2** (dữ liệu Cẩm Lý trong DB chưa? file ký số ở đâu? xã tiếp theo là xã nào?)
3. **Phê duyệt truy cập VPS để kiểm tra sâu** (Tailscale — Lapis sẽ gửi link phê duyệt — hoặc cho cách SSH hiện tại), hay chỉ kiểm tra qua public API là đủ?
4. **Bắt đầu từ Giai đoạn 0 luôn, hay làm gấp exporter Cẩm Lý (GĐ2 tạm) trước?** — Đã chốt 07/12/2026: làm Giai đoạn 0 rồi Giai đoạn 1 theo thứ tự (PR #988, PR #991).
