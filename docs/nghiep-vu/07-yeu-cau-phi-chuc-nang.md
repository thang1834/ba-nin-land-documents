# 07 — Yêu cầu phi chức năng

| | |
|---|---|
| Mục đích | Ghi các yêu cầu về chất lượng của hệ: nhanh tới đâu, chịu bao nhiêu, mất dữ liệu tối đa bao nhiêu, bảo vệ dữ liệu cá nhân ra sao. Mỗi yêu cầu đo được và có cách kiểm. |
| Người đọc | Người dùng (chủ dự án), người quản trị máy chủ, người phát triển, đơn vị nhận bàn giao. |
| Ngày | 28/11/2026 |
| Trạng thái | **Bản nháp — chờ người dùng duyệt** |
| Đi cùng | [README của bộ tài liệu nghiệp vụ](README.md) · [08 — Từ điển dữ liệu](08-tu-dien-du-lieu.md) · [10 — Rủi ro, giả định](10-rui-ro-gia-dinh.md) |

Quy ước đọc:

- **Mức hiện tại** chỉ ghi số đã đo trong tài liệu hoặc test, kèm nguồn và ngày đo. Không có số thì ghi *chưa đo*.
- **Mục tiêu đề xuất** là đề xuất của tài liệu này, chưa phải cam kết. Mục tiêu nào chưa có cơ sở thì để *cần chốt* và đưa vào mục cuối.
- "Máy dev" là máy Windows của người phát triển. "Oracle" là máy chủ thật (ARM 2 nhân, 12 GB, đĩa 45 GB — [quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 1).
- Nhiều số đo trên máy dev hoặc với dữ liệu giả. Số trên máy thật có thể khác.

Mục lục

1. [Hiệu năng](#1-hiệu-năng)
2. [Dung lượng và quy mô](#2-dung-lượng-và-quy-mô)
3. [Sẵn sàng và khôi phục](#3-sẵn-sàng-và-khôi-phục)
4. [Bảo mật và dữ liệu cá nhân](#4-bảo-mật-và-dữ-liệu-cá-nhân)
5. [Khả năng dùng](#5-khả-năng-dùng)
6. [Tương thích](#6-tương-thích)
7. [Vận hành và giám sát](#7-vận-hành-và-giám-sát)
8. [Khả năng bảo trì](#8-khả-năng-bảo-trì)
9. [Cần người dùng xác nhận](#9-cần-người-dùng-xác-nhận)

---

## 1. Hiệu năng

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-01 | Trang Sổ theo dõi trả một trang 500 dòng của sổ một xã trong thời gian T, kể cả khi sắp theo một cột. | Oracle 16/11/2026, sổ thật 28.631 dòng: không sắp 0,19 s; sắp 0,55–0,86 s; trang thứ 40 khi đang sắp 0,58 s ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5h). | T ≤ 1 s cho mọi kiểu sắp / lọc với sổ tới 60.000 dòng. | Đo lại bằng cùng phép đo sau mỗi đợt đưa bản có đụng tuyến sổ. |
| NFR-02 | Lưu một ô / một dòng ở trang Rà soát OCR xong trong thời gian T phía máy chủ; mở bảng rà soát lớn nhất trong thời gian M. | Máy dev 15/11/2026: một lần lưu ≈ 9 ms; bảng 1.521 dòng đọc + dựng JSON 0,39 s ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5d). Trên Oracle: *chưa đo*. | T ≤ 200 ms; M ≤ 2 s với bảng 3.000 dòng. | Đo trên Oracle bằng dữ liệu giả; ca kiểm khóa lạc quan (8 lần lưu song song cùng dòng → 1 được, 7 nhận 409) giữ xanh. |
| NFR-03 | Máy chủ không trả lỗi 500 khi nhiều yêu cầu tới cùng lúc; quá tải thì trả 503 kèm `Retry-After`. | Máy dev 28/11/2026, `GET /dia-ban`: 60 / 200 / 400 yêu cầu cùng lúc đều trả 200, lâu nhất 0,77 / 2,4 / 3,7 s; yêu cầu lẻ p95 15–19 ms (trước cổng: 60 yêu cầu → 40 lỗi 500) ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 11). | 0 lỗi 500 do bể kết nối; p95 yêu cầu lẻ ≤ 50 ms; 400 yêu cầu cùng lúc xong ≤ 5 s. | `tests/may_chu_trung_tam/test_chan_can_be.py`; lặp lại phép đo trên Oracle (chưa làm). |
| NFR-04 | Thay đổi của người này hiện ở máy người khác trong thời gian T (luồng sự kiện). | Máy dev: 200 luồng mở trong 6,4–8,5 s; một sự kiện tới đủ 200 luồng ≤ 1,4–1,9 s ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 11). | T ≤ 3 s với 200 luồng đang mở. | Lặp phép đo 200 luồng; đo trên Oracle (chưa làm). |
| NFR-05 | Trang Bản đồ hiện đủ mọi tờ của một xã (Phạm vi *Cả xã*) trong thời gian T. | Trình duyệt, máy dev 15/11/2026, 198 tờ: 1,3 s khi máy chủ đã nhớ; 8,2 s lúc nhớ đệm nguội; một tờ đã nhớ 21 ms. Oracle 15/11/2026, gọi API qua Internet (không đo dựng hình trên trình duyệt), 198 tờ 2 cấp: 3,4 s lần đầu, 0,6 s khi đã nhớ; một tờ 66 ms ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5j). | T ≤ 3 s khi đã nhớ; ≤ 10 s lúc nguội. | Đo lại khi thêm bộ bản đồ mới hay đổi cách nạp. |
| NFR-06 | Xuất báo cáo Bước 5 (BIEU 01) của một phiên trên máy chủ xong trong thời gian T. | Oracle 16/11/2026 (dữ liệu giả): 27 s. Máy dev 15/11/2026, 5 phiên thật: Bước 5 chạy 16–37 s mỗi phiên; có sổ theo dõi thì một lượt khoảng 60 s ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5g, 5h). Báo cáo *cả xã* trên Oracle: *chưa đo*. | T ≤ 2 phút một phiên; báo cáo cả xã *cần chốt*. | Ghi thời gian việc `viec.bat_dau_luc` → `xong_luc`; xem 10 lượt gần nhất mỗi đợt. |
| NFR-07 | Sổ theo dõi phản ánh lần lưu ở Rà soát OCR trong thời gian T (ghi sổ nền). | Việc hẹn giờ giao 60 s sau lần lưu cuối, không quá 5 phút từ lúc tạo. **Đường hiện tại** (từ 22/11/2026 ghi thẳng trên CSDL): máy dev, sổ giả 30.000 dòng — lượt đầu 71,4 → 2,1 s, lượt không đổi gì 53,7 → 1,3 s; trên Oracle *chưa đo*. **Đường cũ** (vùng tạm + script Bước 5, nay chỉ còn là đường lùi `TRUNG_TAM_SO_NEN_CU=1`): Oracle 16/11/2026, sổ giả 29.000 dòng 27–33 s mỗi lượt; máy thật 261 lượt / 48 giờ, trung bình 48,7 s ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5h, *Đường lùi*). | T ≤ 6 phút kể từ lần lưu đầu. | Đọc `viec` loại ghi sổ nền: `xong_luc − tao_luc`. |
| NFR-08 | OCR bằng LLM đọc một trang trong thời gian T; một yêu cầu không treo quá H. | H = 75 s (`config.LLM_TIMEOUT`), hết giờ thử lại một lần với ảnh nhỏ ([cac-buoc.md](../cac-buoc.md) mục 5). T trung bình mỗi trang: *chưa đo có hệ thống* (số token và thời gian chờ mới bắt đầu ghi từ 28/11/2026). RapidOCR GPU (đọc mã GCN): 0,41 s/trang với 4 tiến trình trên RTX 3070 Laptop (bảng mốc 13/11/2026, [luu-tru/moc-quyet-dinh-2026-10-11.md](../luu-tru/moc-quyet-dinh-2026-10-11.md)). | T *cần chốt* sau khi có số đo `llm.giay` của một tháng. | Cộng khóa `llm` (`giay`, `goi`) trong `tong_ket.json` của các phiên. |

## 2. Dung lượng và quy mô

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-09 | Hệ chạy đủ một xã cỡ N thửa, H hồ sơ GCN, B tờ bản đồ mà vẫn đạt mục 1. | Cẩm Lý: sổ 28.631 dòng THEO DÕI + 513 dòng HỒ SƠ OCR; Biểu 1 8.151 dòng; 4 bộ / 208 tờ bản đồ ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5f, 5h, 5j); khoảng 2.500 hồ sơ GCN đã thu tới 12/11/2026 ([cac-buoc.md](../cac-buoc.md) mục 9). | N ≤ 60.000 thửa, H ≤ 10.000 hồ sơ, B ≤ 400 tờ mỗi xã (gấp đôi Cẩm Lý). | Thử với địa bàn giả cỡ đó trước khi nhận xã thứ hai. |
| NFR-10 | Số xã / phường dùng cùng lúc trên một máy chủ. | 1 xã chạy thật. Mô hình CSDL đã theo địa bàn; logic còn bảng viết cứng cho một phường ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) PC-9). | Thêm xã chỉ bằng cấu hình, không sửa mã; số xã tối đa *cần chốt*. | Bảng kiểm "thêm một xã mới" chạy với một địa bàn giả (PC-9). |
| NFR-11 | Số người dùng làm việc cùng lúc. | *Chưa đo* số người thật. Đã thử 200 luồng sự kiện và 400 yêu cầu cùng lúc trên máy dev (NFR-03, NFR-04). | *Cần chốt* (đề xuất ≥ 20 người cùng lúc, mỗi người vài tab). | Đếm thiết bị hoạt động trong ngày từ `thiet_bi.dung_cuoi_luc`. |
| NFR-12 | Kho tệp (PDF, ảnh) và đĩa máy chủ không đầy. | Kho 5.004 tệp / 7,5 GB (15/11/2026); 11 GB, trong đó việc còn dở 6,2 GB (18/11/2026). Đĩa 45 GB; bộ đệm trần 20 GB (`TRUNG_TAM_KHO_TEP_TRAN_GB`); Drive kho 5,5 TB ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 1, 3). | Đĩa dùng < 85 %; tự kiểm báo ở 85 % và 95 % (đã có). | `banin-kiem-tra` mỗi 5 phút. |
| NFR-13 | CSDL và bản sao lưu giữ cỡ vừa phải. | 32 bảng / 86.223 dòng (15/11/2026); bản dump ~25 MB (18/11/2026) ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 3). Nhật ký `nhat_ky`, `lich_su` giữ không hạn; tốc độ tăng *chưa đo*. | Dump ≤ 500 MB; theo dõi tốc độ tăng của hai bảng nhật ký mỗi tháng. | Ghi cỡ dump trong `sao_luu.json` mỗi lượt; so theo tháng. |

## 3. Sẵn sàng và khôi phục

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-14 | Mất dữ liệu CSDL tối đa (RPO) khi mất máy chủ. | Sao lưu `pg_dump` mỗi giờ (phút 05) lên Drive kho → mất tối đa khoảng 1 giờ; giữ 48 bản gần nhất + bản cuối mỗi ngày trong 30 ngày ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 3). | RPO ≤ 1 giờ (giữ như hiện tại; xuống vài phút chỉ khi người dùng muốn — PC-3). | Tự kiểm báo khi bản mới nhất cũ quá 3 giờ (đã có). |
| NFR-15 | Mất tệp kho tối đa khi mất máy chủ. | Timer `banin-kho-drive` đưa tệp lên Drive trong vài phút; tự kiểm báo tệp nằm trên đĩa quá 1 giờ chưa lên ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 3). | ≤ 15 phút cho mọi tệp mới. | Tự kiểm (đã có). |
| NFR-16 | Thời gian dựng lại dịch vụ (RTO). | Khởi động lại máy: API trả lời lại sau chưa tới 1 phút (đo 15/11/2026, [so-tay-su-co.md](../so-tay-su-co.md) mục 1). Dựng máy mới từ bản sao lưu: *chưa đo* — bảng diễn tập quý còn trống ([so-tay-su-co.md](../so-tay-su-co.md), *Diễn tập mỗi quý*). | Khởi động lại ≤ 5 phút; dựng máy mới ≤ 4 giờ (*cần chốt*). | Diễn tập mỗi quý, ghi thời gian thật vào bảng của sổ tay. |
| NFR-17 | Bản sao lưu được chứng minh dùng được mỗi tuần. | `banin-thu-khoi-phuc` 03:30 Chủ nhật: tải bản mới nhất vào CSDL tạm, so số dòng từng bảng, kiểm sha256 tệp mẫu. Đo 15/11/2026: 35 s, 32 bảng / 86.223 dòng khớp, 50 tệp mẫu đúng ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 3). | 100 % lượt tuần đạt; lượt không đạt báo ntfy ngay. | `/var/lib/banin-van-hanh/thu_khoi_phuc.json`. |
| NFR-18 | Đưa bản mới hỏng thì máy chủ tự về bản cũ, không nằm chết. | Từ 28/11/2026 `cap_nhat.sh` kiểm khói (API + CSDL, cấu trúc đúng head, trang `/lam-viec/`, `banin-tho`) và tự lùi — mã thoát 41; không lùi được — mã 42 ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 6). | Mọi lần đưa bản hỏng kết thúc ở mã 0 hoặc 41; mã 42 = sự cố phải ghi bảng mốc. | Đọc dòng `cap_nhat: …` cuối của mỗi lần đưa bản. |
| NFR-19 | Việc chạy lâu (OCR, Bước 5, đọc DGN) không mất khi máy làm việc chết giữa chừng. | Việc có hạn thuê; hết hạn thì máy khác nhận lại; số lần nhận chặn ghi đè kết quả ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 5e). Chưa có lượt quét việc quá hạn; dừng dịch vụ thì việc treo tới hết thuê, tới 30 phút ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) KT-4). | Việc bị bỏ dở được nhận lại ≤ 1 phút (KT-4). | Dừng dịch vụ giữa một việc trên máy thử, đo thời gian tới lúc việc được nhận lại. |
| NFR-20 | Tỉ lệ thời gian máy chủ phục vụ được (uptime). | *Chưa đo.* Đã có Healthchecks (period 5 phút, grace 10 phút) và tự khởi động lại lúc 03:30 khi có nhân mới ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 4, 5). | ≥ 99 % mỗi tháng trong giờ làm việc (*cần chốt*). | Lấy lịch sử của check Healthchecks mỗi tháng. |

## 4. Bảo mật và dữ liệu cá nhân

Dữ liệu cá nhân của hệ: họ tên, số CCCD / CMND, ngày sinh, giới tính, địa chỉ thường trú, số điện thoại và email ghi trong đơn, số phát hành GCN, ảnh hai mặt căn cước, ảnh / PDF GCN, chữ ký, đơn đăng ký đã ký; về người dùng hệ: Gmail đăng nhập và IP của lần đăng nhập hỏng (`nhat_ky`). Danh sách trường ở [08 — Từ điển dữ liệu](08-tu-dien-du-lieu.md) (cột *DLCN*).

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-21 | Chỉ Gmail đã được quản trị thêm mới đăng nhập được; phiên bị thu hồi / người bị khóa bị từ chối ngay ở yêu cầu kế tiếp. | Không tự đăng ký; CSDL chỉ giữ sha256 của phiên và mã ghép; phiên app 30 ngày (`TRUNG_TAM_HAN_PHIEN_NGAY`), phiên web 168 giờ tính từ lần dùng cuối (`TRUNG_TAM_HAN_PHIEN_WEB_GIO`); mã ghép điện thoại một lần, hạn 10 phút ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 6, 8; `trung_tam/cau_hinh.py`). | Giữ; thêm trần tuyệt đối 30 ngày cho phiên web và xoay chuỗi phiên (BM-8). | Ca kiểm nhóm A của [ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 8.3. |
| NFR-22 | Người không có quyền ở địa bàn không đọc / sửa được dữ liệu của địa bàn đó. | Quyền theo địa bàn `sua` / `xem`, admin mọi địa bàn (`quyen_dia_ban`). 31 tuyến lấy mẫu đều kiểm quyền theo địa bàn của đối tượng; chưa có ma trận kiểm tự động cho mọi tuyến ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) BM-2). | 100 % tuyến có tham số id nằm trong ma trận kiểm; người địa bàn khác nhận 403 / 404. | Bộ ca ma trận phân quyền chạy trên cả bản Python và cửa Rust (BM-2). |
| NFR-23 | Mọi lần ghi dữ liệu nghiệp vụ và mọi lượt tải file có dữ liệu cá nhân để lại dấu: ai, máy nào, lúc nào, trước / sau. | Bảng `nhat_ky` và `lich_su` chỉ thêm, trigger CSDL từ chối sửa / xóa (23/11/2026); đăng nhập hỏng ghi `dang_nhap_hong` kèm IP ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 8). Lượt **xem** ảnh CCCD / PDF chưa ghi ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) BM-7). | Thêm ghi lượt xem ảnh giấy tờ, gộp theo người + hồ sơ + giờ (BM-7). | Thử sửa / xóa dòng nhật ký bằng SQL → bị từ chối; mở một ảnh → có dòng nhật ký. |
| NFR-24 | Dữ liệu cá nhân không vào kho mã, không nằm lại ở máy người dùng quá hạn. | `.gitignore` chặn `data/`, `.secrets/`; test và ví dụ dùng dữ liệu giả (từ 12/11/2026). Ảnh nhận bỏ EXIF. Bộ đệm trình duyệt (nháp đơn, ô chưa lưu, ảnh chưa gửi) gắn Gmail, xóa khi đăng xuất / sau 24 giờ; bộ đệm bản đồ của app xóa khi đăng xuất, 401 hay 30 ngày không mở ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 1, 6). | Giữ; 0 dòng dữ liệu thật trong kho mã. | Soát `git diff --stat` trước mỗi PR (quy tắc Git mục 5); quét chuỗi dạng CCCD trong `tests/`, `docs/` theo đợt (*chưa có*). |
| NFR-25 | Ảnh giấy tờ chỉ ra ngoài theo đường đã được đơn vị cho phép. | OCR bằng LLM: ảnh từng trang GCN / CCCD qua 9router tới nhà cung cấp mô hình (người dùng duyệt 22/10/2026). Cũng qua đường đó: ảnh Phiếu kê thửa ở ô RapidOCR đọc không chắc ([cac-buoc.md](../cac-buoc.md) mục 5, *Số token model OCR*; [giao-dien.md](../giao-dien.md) mục 3c, *Phiếu kê thửa*), và ảnh cắt dòng mã khi bật **Đối chiếu bằng model OCR** ở Đổi tên theo mã GCN (tắt sẵn — [giao-dien.md](../giao-dien.md) mục 3d, *Hàng đọc mã*). Bảng văn bản cho phép của đơn vị còn trống ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 2, 7). Mã bìa đọc bằng RapidOCR trên máy chủ, không gửi ra ngoài. | Có văn bản cho phép ghi ở bảng mục 7 trước khi mở rộng địa bàn; giảm ảnh gửi đi (chỉ vùng cắt) khi đo thấy chất lượng không giảm (BM-10). | Người quản trị điền bảng; số ảnh gửi đi đọc từ khóa `llm.anh` của phiên. |
| NFR-26 | Dữ liệu đi trên mạng được mã hóa; bản sao lưu ngoài máy được bảo vệ. | Chỉ HTTPS (Caddy, Let's Encrypt, HSTS 1 năm); chỉ mở cổng 22 / 80 / 443; SSH chỉ bằng khóa ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 5). Bản dump trên Drive **chưa mã hóa** ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) PC-2). Dữ liệu nằm trên máy thuê ở Singapore ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 4). | Bản dump mã hóa trước khi lên Drive (PC-2); lượt thử khôi phục tuần vẫn đạt. | Lượt thử khôi phục Chủ nhật đạt với bản đã mã hóa. |
| NFR-27 | Máy chủ chặn đoán mò và tải lên quá cỡ. | Đăng nhập ≤ 10 lần / phút mỗi IP (429); thân yêu cầu ≤ 1 MB khi chưa đăng nhập, ≤ 300 MB khi đã đăng nhập (413); Caddy chặn > 320 MiB; chuỗi phiên 256 bit; lỗi không lộ chi tiết nội bộ ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 8). Đã thử trên máy thật 16/11/2026. | Giữ; thử lại sau mỗi đổi lớn ở lớp bảo mật. | Lượt kiểm thụ động header / TLS trên máy thật; lượt đủ trên máy thử ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 8.3). |
| NFR-28 | Ô Excel / Google Sheet nhận chữ tự do không bao giờ thành công thức. | Từ 28/11/2026 ghi thành ô kiểu chữ ở báo cáo Bước 5, bảng rà soát, sổ theo dõi, danh sách phân loại, báo cáo ngày, Sheet sổ theo thôn — cả bản Python và Rust ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 9). File ghi trước ngày đó không sửa lại. | 100 % nơi ghi ô chữ đi qua hàm chữ an toàn. | Bộ so hai bản so cả kiểu ô (`tests/test_bao_cao_5_rust.py`, `tests/test_so_sach_rust.py`…). |
| NFR-29 | Bản cũ và dữ liệu hết hạn được dọn theo một hạn lưu đã chốt. | Hạn đã chốt 29/11/2026 (BM-13): bản cũ (`_cu_<giờ>/`, `_xoa/`, thu hồi) 90 ngày, ảnh Tiếp nhận đã chuyển / hủy 30 ngày, `tn_lich_su` 90 ngày, `nhat_ky` 24 tháng; tự dọn có chạy thử, **mặc định tắt**; Drive giữ tất cả ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 5, *Hạn lưu đã chốt*). | Hạn lưu theo quy định của đơn vị (*cần chốt*); có lệnh liệt kê / xóa theo hồ sơ (BM-13). | Chạy lệnh liệt kê mỗi tháng; ghi kết quả vào bảng mốc. |

## 5. Khả năng dùng

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-30 | Mọi chữ hiện cho người dùng là tiếng Việt có dấu; thông báo lỗi không lộ mã nguồn. | Giao diện tiếng Việt, trang khai `lang="vi"`; lỗi máy chủ trả câu tiếng Việt + mã lỗi 6 ký tự, traceback chỉ ở nhật ký dịch vụ ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 8). Còn nhãn tiếng Anh "Log" ở 3 chỗ; nút hủy có 4 nhãn khác nhau ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) UX-2). | 0 nhãn tiếng Anh; một nhãn cho một việc (UX-2). | Ca Vitest quét nhãn (UX-2); `tests/test_tai_lieu_khop_ma.py` giữ tài liệu khớp nhãn thật. |
| NFR-31 | Chữ đủ tương phản và đủ cỡ để đọc lâu. | Chữ phụ `#8f8f8f` tương phản ~3,3 : 1 trên nền trắng, dưới mức 4,5 : 1 của WCAG AA; 10 chỗ chữ 10–11 px ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) UX-3). Người dùng chốt đổi đậm hơn (28/11/2026). | Mọi chữ ≥ 4,5 : 1; chữ ≥ 12 px; tôn trọng `prefers-reduced-motion`. | Đo tương phản bằng công cụ trình duyệt trên các trang chính. |
| NFR-32 | Thao tác lặp lại làm được bằng phím; mọi phím tắt tra được trong trang. | Có hộp trợ giúp mở bằng `?`; trang Bản đồ có bộ phím tắt kiểm khớp tài liệu ([giao-dien.md](../giao-dien.md), [HUONG_DAN_SU_DUNG.md](../HUONG_DAN_SU_DUNG.md) mục 2b). Một số trang lớn tự gắn phím ngoài sổ đăng ký nên hộp trợ giúp không liệt kê đủ ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) UX-4). | 100 % phím tắt qua sổ đăng ký; không trùng phím trình duyệt. | Ca kiểm trùng phím tự động (UX-4). |
| NFR-33 | Mọi bảng dữ liệu có cột STT, sắp, lọc, phân trang. | Quy ước chốt 13/11/2026; còn 8 bảng tắt phân trang chờ rà ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) UX-9). | 100 % bảng theo quy ước, ngoại lệ ghi trong quy ước. | Rà theo danh sách UX-9. |
| NFR-34 | Người chụp trên điện thoại không mất ảnh khi mất mạng hay tải lại trang. | Từ 28/11/2026 ảnh đã cắt giữ trong IndexedDB tới khi máy chủ nhận xong, tối đa 24 giờ, chỉ của người đang đăng nhập ([bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 6). Ký toàn màn hình khi xoay ngang. Chưa có vùng an toàn, ô nhập dưới 16 px làm iOS phóng to ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) UX-7). | 0 ảnh mất khi mạng chập chờn; trang chụp dùng được trên máy có tai thỏ. | Thử tắt mạng giữa buổi chụp trên máy ảo Android và một iPhone. |

## 6. Tương thích

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-35 | Bản web chạy đúng trên các trình duyệt được hỗ trợ. | Danh sách trình duyệt hỗ trợ **chưa công bố**. Giao diện là SPA Vue phục vụ ở `https://banin.id.vn/lam-viec/`. Chưa có kiểm đầu-cuối bằng trình duyệt ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) PC-6). | *Cần chốt*; đề xuất hai bản mới nhất của Chrome, Edge, Safari iOS. | 6–8 kịch bản khói Playwright (PC-6). |
| NFR-36 | App máy tính chạy trên Windows của người dùng. | App Bá Nin (Tauri 2) dùng WebView2; Windows 11 có sẵn, bộ cài tự tải nếu thiếu ([app-windows.md](../app-windows.md)). Bộ cài không ký số — SmartScreen cảnh báo (chốt giữ như cũ 28/11/2026). Windows 10: *chưa thử*. | Windows 10 (22H2) và 11 (*cần chốt* Windows 10). | Cài thử trên máy ảo mỗi lần phát bản lớn. |
| NFR-37 | App điện thoại Bá Nin Quét chạy trên máy của người chụp. | Android `minSdk 26` (Android 8.0), `targetSdk 36`; iPhone từ iOS 18.0 (`IPHONEOS_DEPLOYMENT_TARGET` của project app `ba-nin-quet/App/SmartDocPhone.xcodeproj`; Android: `ba-nin-quet/App/Android/app/build.gradle.kts`). | Giữ; ghi rõ máy tối thiểu trong hướng dẫn. | Thử trên máy ảo Android API 36 và một máy Android 8. |
| NFR-38 | Máy thợ đủ điều kiện chạy các bước nặng. | Windows; đọc bản đồ cần MicroStation V8i qua COM (chỉ Windows); RapidOCR dùng GPU NVIDIA khi có, không thì CPU; OCR cần 9router trên máy ([cac-buoc.md](../cac-buoc.md) mục 5, 10). | Ghi cấu hình tối thiểu của máy thợ (*cần chốt*). | Bước 0 kiểm trước khi chạy; máy thợ tự báo loại việc nhận (`thiet_bi.thong_tin`). |
| NFR-39 | Máy chủ chạy trên nền đã chốt. | Ubuntu 24.04 ARM, PostgreSQL một máy, Caddy; cập nhật bảo mật tự động hằng ngày ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 1, 5). | Giữ; không nâng PostgreSQL bản lớn ngay khi mới ra (VH-5). | Lượt cập nhật nền theo đợt (VH-5). |

## 7. Vận hành và giám sát

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-40 | Sự cố của máy chủ được báo về điện thoại quản trị trong thời gian T. | Tự kiểm mỗi 5 phút (dịch vụ, CSDL, API trong máy và qua Internet, chứng thư ≥ 14 ngày, đĩa, sao lưu, kho tệp, token Drive) → ntfy; máy chết hẳn → Healthchecks (period 5 phút, grace 10 phút) ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 4). | T ≤ 15 phút (giữ). | `sudo banin-van-hanh bao-thu`; tắt thử một dịch vụ trên máy thử. |
| NFR-41 | Cấu hình sai bị phát hiện trước khi khởi động lại dịch vụ. | Lệnh soát cấu hình (28/11/2026): mã 0 hợp lệ, 1 sai (máy chủ không khởi động), 2 đáng ngờ ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 6). | 100 % lần đưa bản chạy lệnh soát trước. | Ghi mã thoát vào nhật ký đưa bản. |
| NFR-42 | Một dịch vụ dùng quá bộ nhớ không kéo sập cả máy. | Trần bộ nhớ (28/11/2026, chưa thử trên máy thật): `banin-api` 30 % / 40 % RAM, `banin-tho` 40 % / 50 %, `banin-cua` 10 % / 15 %, lượt theo lịch 25 %; nhật ký systemd trần 1 GB ([quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 4). | Giữ; đo đỉnh bộ nhớ thật một tháng rồi chỉnh. | `systemctl show … -p MemoryCurrent`; `journalctl -k` tìm dòng `oom`. |
| NFR-43 | Có số đo để tìm chỗ chậm và việc tồn. | Nhật ký dạng chữ; chưa có mã yêu cầu, truy vấn chậm, số đo theo tuyến; tự kiểm chưa xem việc tồn ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) PC-1). | Mã yêu cầu ở mọi dòng nhật ký; ghi truy vấn > 500 ms; báo khi việc chờ quá ngưỡng (PC-1). | Tạo một việc chờ quá ngưỡng trên máy thử → có tin báo. |

## 8. Khả năng bảo trì

| Mã | Phát biểu đo được | Mức hiện tại (nguồn) | Mục tiêu đề xuất | Cách kiểm |
|---|---|---|---|---|
| NFR-44 | Bộ kiểm tự động bao phủ phần Python và chỉ dùng dữ liệu giả. Bộ pytest chỉ dùng dữ liệu giả, không cần MicroStation hay token Google thật; số test xem ở [README.md](../../README.md) (dòng `<N> test, chỉ dữ liệu giả`); cả bộ khoảng 13 phút (đo 12/11/2026: 12 phút 58 giây — [bao-tri.md](../bao-tri.md) mục 3b). Vitest khoảng 614 ca; Rust 433 `#[test]` + 89 `#[tokio::test]` ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 2). Chưa có kiểm đầu-cuối bằng trình duyệt. | Lượt nhanh < 3 phút cho mỗi PR, lượt đủ theo đợt (PC-5). | Số test trong README khớp `pytest --collect-only` (`tests/test_tai_lieu_khop_ma.py`). |
| NFR-45 | CI chạy đủ mọi ca trước khi đưa bản lên. | Từ 25/11/2026 CI chạy tay theo đợt trên `main` (tạm, tới khi hạn mức GitHub Actions sang kỳ mới). Máy chạy CI chưa có CSDL thử nên các ca dùng CSDL tự bỏ qua ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) PC-4). | 0 ca bỏ qua vì thiếu CSDL / nhị phân; một lượt CI đủ xanh trước mỗi lần đưa bản (PC-4). | Lượt CI in số ca bị bỏ qua, đỏ khi vượt số cho phép. |
| NFR-46 | Bản Rust và bản Python trả cùng kết quả cho cùng đầu vào trong lúc chuyển dần. | 54 file kiểm so hai bản + bộ ca `rust/crates/loi/ca`; 190 / 268 tuyến đã có bản Rust nhưng cửa Rust **chưa bật** ở máy nào ([ke-hoach-cai-thien.md](../ke-hoach-cai-thien.md) mục 2, KT-1). | Mỗi nấc bật cửa: 7 ngày chế độ `so` không lệch, p95 không chậm hơn Python (KT-1). | Nhật ký lệch dạng băm của cửa Rust. |
| NFR-47 | Đổi cấu trúc CSDL không làm hỏng bản đang chạy. | 7 migration sqlx (0001–0007; 40 revision Alembic trước đó đã cắt ngày 12/12/2026); quy tắc migration chỉ thêm; `cap_nhat.sh` đòi số migration dạng `sqlx-NNNN` khớp `ban_csdl` ([may-chu-trung-tam.md](../may-chu-trung-tam.md) mục 6; [quan-tri-may-chu.md](../quan-tri-may-chu.md) mục 6). | 100 % migration chỉ thêm; có ca kiểm "bản trước chạy được trên cấu trúc mới" (VH-2). | Soát PR có migration; ca kiểm VH-2. |
| NFR-48 | Tài liệu khớp với mã. | Quy ước "tài liệu đi cùng code" ([CLAUDE.md](../../CLAUDE.md)); `tests/test_tai_lieu_khop_ma.py` kiểm cờ dòng lệnh, nhãn nút, số test, bảng biến máy chủ khớp mã. | Giữ; mỗi PR đổi hành vi có sửa tài liệu cùng lần. | Test chạy trước mỗi lần gộp. |

---

## 9. Cần người dùng xác nhận

1. **Mục tiêu thời gian OCR mỗi trang (NFR-08).** Chưa có số đo có hệ thống. Đề xuất chốt sau một tháng ghi `llm.giay`.
2. **Quy mô cần chịu (NFR-09, NFR-10, NFR-11).** Số thửa, số hồ sơ, số xã và số người làm cùng lúc mà hệ phải chịu trong 12 tháng tới. Tài liệu đang đề xuất gấp đôi Cẩm Lý và ≥ 20 người cùng lúc.
3. **Thời gian dựng lại máy chủ chấp nhận được (NFR-16).** Đề xuất ≤ 4 giờ. Cần một lượt diễn tập để có số thật.
4. **Mức sẵn sàng (NFR-20).** Đề xuất ≥ 99 % mỗi tháng trong giờ làm việc. Giờ làm việc là mấy giờ đến mấy giờ, có làm thứ Bảy không?
5. **Hạn lưu dữ liệu cá nhân (NFR-29).** Theo quy định của đơn vị nào, bao lâu; nhật ký có cần hạn không.
6. **Văn bản cho phép đưa ảnh giấy tờ ra LLM và Drive, và dữ liệu nằm ở máy chủ Singapore (NFR-25, NFR-26).** Ai điền bảng ở [bao-mat-luu-tru.md](../bao-mat-luu-tru.md) mục 7.
7. **Trình duyệt và Windows được hỗ trợ (NFR-35, NFR-36).** Có cần chạy trên Windows 10 không; điện thoại / trình duyệt nào người chụp đang dùng.
8. **Cấu hình tối thiểu của máy thợ (NFR-38).** Có bắt buộc GPU NVIDIA và MicroStation V8i trên mọi máy thợ không.
