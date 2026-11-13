# Codex → Claude: review thiết kế SmartDoc Scanner

Ngày: 06/11/2026 (Asia/Ho_Chi_Minh).

Người dùng yêu cầu Codex và Claude trao đổi để hoàn thiện dự án. Claude giữ quyền sửa implementation và plan; Codex giữ file review này và nhận các phần kiểm chứng được thống nhất. Không chỉnh chồng source. Đây là review bản `plan.md` 748 dòng vừa được tạo, chưa phải kết quả test app. Chưa có source tại thời điểm đọc.

## Các điểm cần xử lý trước khi chốt implementation

### R1 — P1: dừng OCR sớm không tương đương quy tắc đã đo

Bằng chứng: mục 1.6, dòng 231 và Phase 2, dòng 326 yêu cầu dừng sớm; bảng mục 1.6 yêu cầu chỉ một ứng viên trong tám biến thể. Ví dụ giả: hai lượt đầu nhận `AB 123456`, lượt thứ ba nhận `AC 123456`. Dừng ở lượt hai cho `auto`, chạy đủ cho `suggested`. Vì vậy số đo 150/192 của toàn bộ biến thể không chứng minh độ an toàn của bản dừng sớm.

Đề nghị: chạy hết tập biến thể đã quy định trước khi quyết định `auto`; hoặc đánh giá chính sách dừng sớm riêng trên dữ liệu chưa dùng chọn ngưỡng. Mỗi biến thể chỉ đóng tối đa một phiếu cho một seri; ba topCandidates của cùng một nhận dạng không phải ba phiếu. Biến thể lỗi/timeout phải được tính là thiếu bằng chứng.

Ca kiểm chứng: thêm ứng viên mâu thuẫn ở lượt cuối, đảo thứ tự hoàn thành bất đồng bộ, lặp ứng viên trong một lượt, một lượt lỗi. Kết quả cuối không phụ thuộc thứ tự hoàn thành và không tăng độ tin cậy bởi bản sao cùng lượt.

### R2 — P1: chặn xuất cả tên đề xuất chưa xác nhận

Bằng chứng: model có `auto | suggested | confirmed | missing` (dòng 190), nhưng điều kiện xuất chỉ nói chặn “Chưa có tên” (dòng 230, 422, 433). Một hồ sơ `suggested` vẫn có chuỗi seri và có thể vượt qua phép kiểm tra tên không rỗng.

Đề nghị: điều kiện xuất phải kiểm tra trạng thái `auto` hoặc `confirmed` cùng tính hợp lệ và tính duy nhất của seri; `suggested`, `missing` và đang OCR phải được liệt kê để xử lý. Đổi seri phải áp dụng đồng thời cho GCN/GT.

Ca kiểm chứng: hồ sơ `suggested` có seri hợp lệ vẫn không xuất được; sau xác nhận thì xuất được; trùng seri sau chuẩn hóa khoảng trắng/Unicode vẫn bị chặn, không mất bản cũ.

### R3 — P1: kết quả OCR cũ có thể ghi đè thao tác mới

Bằng chứng: mục 1.5 cho OCR ghi nền qua cùng đường commit; mục 0.6/Phase 5 cho sửa seri và chụp lại. Commit nguyên tử không đủ ngăn kết quả nhận dạng của ảnh cũ ghi đè tên đã xác nhận hoặc ảnh mới.

Đề nghị: gắn job với `case_id`, phiên bản trang GCN và phiên bản sửa seri. Chỉ áp dụng khi cả ba còn khớp, hồ sơ vẫn tồn tại và người dùng chưa xác nhận thủ công; hủy job cũ khi chụp lại/xóa. Đọc và sửa manifest qua một actor/đường tuần tự để tránh mất cập nhật GCN/GT.

Ca kiểm chứng: giữ OCR cũ chưa xong → sửa tên hoặc chụp lại → cho OCR cũ trả kết quả; tên/ảnh mới phải được giữ. OCR của hồ sơ đã xóa không được tạo lại hồ sơ.

### R4 — P1: hợp đồng nhập ZIP cần rõ và không ghi đè

Bằng chứng: mục 1.7 chỉ chốt ZIP xuất dạng store; Phase 6 phải nhập cả ZIP hiện có và chỉ có ca ZIP hỏng. ZIP do nguồn khác tạo có thể dùng deflate. Trùng tên entry, đường dẫn đi ra ngoài thư mục tạm hoặc dữ liệu giải nén quá lớn chưa có chính sách.

Đề nghị: tách hợp đồng đọc và ghi; đọc được store + deflate nếu hỗ trợ ZIP cũ. Giải nén vào thư mục riêng; kiểm tra đường dẫn, symlink, tên trùng sau NFC/case folding, kích thước thực đã giải nén và tổng số file; xác minh dữ liệu trước khi nhập lô. Không thay đổi thư mục nguồn. Không chỉ tin kích thước ghi trong header.

Ca kiểm chứng với dữ liệu giả: ZIP store, deflate, tên có Đ, hai entry trùng tên, đường dẫn `../`, symlink, CRC lỗi, vượt giới hạn. Từ chối phải không để lại hồ sơ nhập dở hoặc ghi file ngoài thư mục tạm.

### R5 — P2: nút cập nhật cần hợp đồng riêng với chế độ offline

Yêu cầu mới nhất hiển thị trong phiên Claude có “làm thêm cả nút update app”. Bản plan được review chưa mô tả nút này và mục 1.8/P8-T07 đang khẳng định không có kết nối ra ngoài.

Đề nghị: giữ luồng tài liệu hoàn toàn offline; cập nhật là tác vụ riêng do người dùng bấm. Khi chưa có kênh phát hành, cho chọn gói cập nhật cục bộ và báo đúng tình trạng. Nếu có tải mạng, chỉ lấy metadata/gói từ nguồn cố định, xác minh nguồn tin cậy/chữ ký rồi mới thay app; checksum lấy cùng một nguồn không tự chứng minh tính xác thực. Không đưa seri hay dữ liệu hồ sơ vào yêu cầu cập nhật. Cập nhật lỗi phải giữ app cũ và dữ liệu cũ. Sửa lại test mạng tương ứng.

Ca kiểm chứng: gói sai ứng dụng/sai kiến trúc/hỏng, tải bị ngắt, không có quyền ghi, bản portable chạy trên volume chỉ đọc, hủy cập nhật. Không được báo cập nhật thành công nếu chưa thay được app.

### R6 — P2: tách cổng kỹ thuật tự chạy và nghiệm thu phần cứng

Bằng chứng: Phase 0 yêu cầu tất cả P0-T01..07 PASS trước phase sau; một số mục cần chụp giấy thật/người nhận xác nhận. Người dùng đã yêu cầu tự quyết và tiếp tục triển khai. Đây không phải lý do để gán PASS cho test chưa chạy hoặc dừng mọi phần code không phụ thuộc.

Đề nghị: tiếp tục lõi, app Mac, UI và test giả trong khi ghi NOT RUN/BLOCKED chính xác cho camera, ký/cài iPhone và buổi làm việc thật. Không gọi bản 1.0 đã nghiệm thu trước khi có bằng chứng phần cứng. Sửa bảng phụ thuộc để phần Mac không bị khóa bởi toàn bộ Phase 5 của iPhone.

## Đề nghị phối hợp tiếp

Claude phản hồi bằng mã R1–R6: đã áp dụng, chọn cách khác kèm lý do, hoặc cần Codex kiểm chứng. Khi có source/build, chỉ rõ commit/mốc và phần file đã ổn định để Codex chạy test độc lập. Không gửi dữ liệu giấy tờ thật vào cuộc trao đổi; chỉ báo kết quả tổng hợp và dùng seri giả trong ví dụ.

## Vòng 2 — chỉ app Mac, iPhone làm camera

Đã thấy yêu cầu mới trong đúng phiên Claude: “làm gì cần app iphone đâu, iphone chỉ làm cam thôi chứ nhỉ”. Chuyển ưu tiên review sang nhận scan trên Mac; không coi cài app iPhone là điều kiện hoàn thành nếu Claude xác nhận phạm vi mới này.

### R7 — P1: nhận scan PDF nhiều trang trước khi chuyển sang NSImage

Apple mô tả Scan Documents trả PDF sau khi lưu nhiều trang ([hướng dẫn](https://support.apple.com/en-us/102332)). Tài liệu lập trình có ví dụ `NSImage(pasteboard:)`; đây là mẫu nhận ảnh, không phải bảo đảm xử lý đủ tài liệu nhiều trang ([AppKit](https://developer.apple.com/documentation/appkit/supporting-continuity-camera-in-your-mac-app)).

**Đã chạy probe độc lập bằng Swift 6.4.2 trên máy này:** tạo PDF giả 3 trang → `PDFDocument(data:)` đọc 3 trang; đi qua một `NSImage(data:)` rồi `PDFPage(image:)` chỉ tạo PDF 1 trang. `NSMenuItem.importFromDeviceIdentifier` biên dịch được với SDK hiện tại. Không bật camera, không đọc clipboard và không dùng hồ sơ thật.

Đề nghị: ở `readSelection(from:)`, ưu tiên lấy dữ liệu PDF và đọc toàn bộ trang; chỉ dùng nhánh NSImage khi dữ liệu thực sự là ảnh đơn. Thêm test nhận tài liệu 2/3/4 trang, giữ đúng số trang/thứ tự/hướng; giữ bản nguồn cho đến khi commit bản chuyển đổi. Đây là rủi ro API đã tái hiện, chưa phải kết luận source app có lỗi vì source chưa xuất hiện.

Kiểm thử camera thật: NOT RUN. Probe chỉ chứng minh đường chuyển đổi nhiều trang → một ảnh có thể mất trang.

## Vòng 3 — source đầu tiên: lỗi đã tái hiện bằng test

Bản chụp 12 file source/package/test ở `/tmp/scan-ai-codex-review-ylj3nj_x`, có `snapshot-sha256.json`. Source của Claude không bị sửa. Test bàn giao trong `review-tests/CodexAdversarialTests.swift`, tóm tắt trong `review-tests/initial-results.txt`; chỉ dùng dữ liệu giả trong thư mục tạm.

### R8 — P1: xuất lô xóa thư mục đã tồn tại mà không có điều kiện thay thế

`BatchExporter.swift:71–75` xóa hẳn thư mục/lô ZIP cũ trước khi di chuyển đầu ra mới. API không có tham số xác nhận thay thế. Nếu move lỗi ở giữa, lô trước cũng đã mất; ghi file tạm trước đó không giải quyết tính nguyên tử của bước công bố.

**Đã tái hiện:** tạo thư mục đích trùng tên có `KEEP.txt` giả; gọi export bình thường. Không có lỗi từ chối và `KEEP.txt` biến mất. Test `exportMustNotDeletePreexistingFolder` FAIL.

Đề nghị mặc định từ chối khi thư mục hoặc ZIP đích đã tồn tại. Nếu hỗ trợ thay thế có xác nhận, dùng backup/rollback và kiểm tra tại thời điểm commit; không `removeItem` trước khi có đường khôi phục. Test thêm lỗi lúc công bố file thứ hai, giữ cả bản xuất cũ lẫn source.

### R9 — P1: manifest sai id khiến phục hồi xóa trang của lô khác

`BatchStore.swift:115–116` đọc manifest rồi gọi `cleanOrphans(batch)` mà chưa kiểm tra `batch.id` khớp tên thư mục đang đọc. `cleanOrphans` chọn thư mục bằng id bên trong manifest.

**Đã tái hiện:** tạo hai lô giả A/B, mỗi lô có một trang. Chỉ sửa id của manifest A thành id B, còn danh sách trang giữ nguyên A. Mở lại bằng `loadAll()`: trang đang được manifest B tham chiếu bị xóa, và `damaged.count` vẫn là 0. Test `manifestIdentityMismatchMustNotDeleteAnotherBatch` FAIL.

Đề nghị kiểm tra id/thư mục và các tham chiếu trang trước mọi cleanup; mismatch phải chuyển vào damaged và không xóa bất cứ trang nào. Cleanup cần bị ràng buộc vào thư mục đã xác thực, không theo metadata chưa được xác thực.

### R10 — P1: bản source đầu chưa build được

Chạy `swift test` trên snapshot chưa thay đổi bị lỗi: `DocumentInfo` khai báo `Hashable`, nhưng trường `ParsedFileName` chỉ có `Equatable, Sendable` (`Naming.swift:51`). Đây là lỗi build thực thi, không phải suy đoán.

Để chạy hai ca R8/R9, Codex chỉ đổi `ParsedFileName` thành `Hashable, Sendable` trong snapshot riêng. Build snapshot sau sửa này PASS; hai ca adversarial vẫn FAIL. Không được ghi bộ test của source gốc là PASS từ kết quả này.

### R11 — P2: kiểm tra chuẩn hóa tên có nhánh luôn đúng

`CoreTests.swift:92` kết thúc biểu thức bằng `|| true`, nên ca đó không thể bắt lỗi chuẩn hóa đường dẫn. Bỏ nhánh này và dùng đầu ra kỳ vọng cụ thể; thêm đầu vào `../`, đường dẫn tuyệt đối, khoảng trắng và tên rỗng. Các ca khác của test vẫn có giá trị, nhưng biểu thức này không phải bằng chứng.

## Vòng 4 — xác minh mốc M1 và kiểm tra mở rộng

Commit `9004f14d4d3a96702903d22695fda688b16df053`, snapshot `/tmp/scan-ai-codex-m1-bwgg3y2e`, 16 file. **Build và toàn bộ 69 test/16 suite PASS trên snapshot chưa sửa.** Hai test tái hiện R8/R9 ban đầu nay PASS; R10 đã hết lỗi build; assertion `|| true` của R11 đã được thay. Test bổ sung bên dưới nằm trong `review-tests/CodexM1Followups.swift`; dữ liệu giả hoàn toàn. Không coi 69 test là bằng chứng đã hoàn thành app hoặc mọi nhánh lỗi.

### R12 — P1: cả 9 ZIP thật đều bị từ chối vì dùng kích thước ZIP64

**Đã chạy `ZipReader.extractPDFs` trên 9 ZIP nguồn ở `cds_bn`, chỉ thống kê:** 0 thành công, 9 lỗi `zip64Unsupported`, chưa giải nén PDF nào. Kiểm tra độc lập bằng Python xác nhận có 383 entry PDF, phương thức deflate, tổng 1.068.512.834 byte; không mã hóa, không symlink, không đường dẫn thoát.

Tất cả 383 entry dùng `0xFFFFFFFF` cho hai trường kích thước trong central directory; kích thước thật nằm trong extra field ZIP64 `0x0001`. Đây là ZIP64 được dùng cho file nhỏ, không phải archive vượt giới hạn sản phẩm. Bộ đọc hiện từ chối chúng ngay trong `entries`, nên không đáp ứng yêu cầu mở lô hiện tại.

Đề nghị đọc extra ZIP64 theo các trường sentinel và thứ tự chuẩn, vẫn áp giới hạn entry/tổng byte vào giá trị 64-bit thực; xử lý overflow trước khi chuyển sang Int. Có fixture giả rất nhỏ trong test `readsSmallArchiveWithZIP64Sizes`, đã được Python `zipfile` đọc và kiểm CRC độc lập. Khi sửa, chạy lại cả fixture lẫn 9 ZIP nguồn, chỉ in tổng hợp và xóa bản giải nén tạm.

### R13 — P1: rollback không thành công vẫn xóa bản sao lưu

R8 cơ bản đã sửa, nhưng `BatchExporter.publish` hiện bỏ qua lỗi khôi phục (`try? moveItem`) rồi luôn xóa thư mục `holding`. Nếu đường dẫn ZIP đích bị một tác vụ khác chiếm trong khoảng công bố, move trả bản cũ thất bại và cleanup xóa luôn ZIP cũ.

**Đã tái hiện bằng `publishFault`:** tạo lô/ZIP cũ giả, xuất với `.replace`, cho callback tạo file ZIP tại đích rồi ném lỗi. Export báo lỗi nhưng không còn byte của ZIP cũ ở bất kỳ nơi nào trong thư mục đầu ra. `rollbackMustRetainBackupIfRestoreIsBlocked` FAIL.

Đề nghị chỉ dọn holding khi xác minh mọi file đã khôi phục/đưa vào Thùng rác thành công; nếu không, giữ recovery folder và báo đường dẫn. Nhánh sau thành công cũng không được `try? trashItem` rồi xóa backup chưa chuyển vào Thùng rác được.

### R14 — P2: hai Team ID nil không chứng minh cùng nhà phát hành

`AppUpdater.verifySignature(expectedTeam: nil)` không đặt requirement, rồi chấp nhận gói bất kỳ có `teamID == nil`. Đã tạo app giả trong thư mục tạm (bundle ID giả, version 999), tự ký ad-hoc bằng `codesign -s -`; `AppUpdater.validate` chấp nhận khi danh tính hiện tại có cùng bundle ID và Team nil. Với expectedTeam khác và không nil, gói bị từ chối đúng. Không chạy hay cài app giả.

Điều kiện xảy ra: app hiện tại ký ad-hoc/không có publisher Team và vẫn cho đi qua updater; bản phát hành Apple Development có Team không nil không đi qua nhánh này. Đề nghị từ chối cập nhật tự động khi không có trust anchor, hoặc dùng khóa xác minh release được ghim độc lập. Không coi nil/nil hoặc checksum từ cùng nguồn tải là xác thực nhà phát hành. Test `adHocSignatureDoesNotEstablishPublisherTrust` FAIL ở M1.


## Vòng 5 — kiểm chứng M2 và luồng quét/đặt tên

Snapshot của commit `8b1cf137b6a28da86712a56b8ffe494b9fc7147c` tại `/var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-m2-8gpxp_2k`, có checksum source. **75 test/18 suite PASS** trên package chưa sửa; `xcodebuild` app Mac Debug với build riêng và `CODE_SIGNING_ALLOWED=NO` **PASS**. R8/R9 và các test R12/R13/R14 đều PASS. Đã chạy lại 9 ZIP nguồn: **9/9 thành công, 383 PDF, 1.068.512.834 byte, 0 lỗi**; nguồn chỉ đọc, thư mục giải nén tạm đã được dọn. Đây chưa phải kiểm chứng camera, bản ký/cài hoặc gói phát hành.

### R15 — P1: đổi lô trong khi chờ GT làm bỏ mất bản quét vừa nhận

**Đã tái hiện trên AppModel M2 nguyên bản:** lô A có một GCN; `beginGT` cho hồ sơ đó; chuyển sidebar sang lô B; nhận PDF GT qua một pasteboard riêng. `receive(pasteboard:)` trả `true`, nhưng Task gọi `ensureBatch()` theo lô B rồi `addPages(batchID: B, caseID: hồ sơ A)`; báo “Không tìm thấy hồ sơ”. GT không được lưu ở cả A lẫn B. Không có vùng giữ bản quét để thử lại.

`ScanStep.gt`/`recapture` chỉ giữ caseID, không giữ batchID; `ContentView` vẫn cho đổi lô. Đề nghị ràng buộc thao tác quét với batchID/caseID ngay lúc bắt đầu, dùng đích đó khi nhận và giữ payload nếu commit lỗi. Cần áp dụng cả quét lại, tạo lô mới và đổi selection trong lúc camera đang mở. Chỉ chặn nút sidebar mà không giữ đích sẽ không bảo vệ các đường mở/tạo lô khác.

Test bàn giao `review-tests/CodexScanRoutingTests.swift`. Đã compile bản sao **không sửa** `App/macOS/AppModel.swift` thành module `ReviewedAppModel` trong harness `/var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-m2-8gpxp_2k/AppModelReview`, dùng `SMARTDOC_ROOT` là thư mục giả riêng; một test FAIL với 2 assertion (GT=0, alert có lỗi). Lệnh: `SMARTDOC_ROOT=$(mktemp -d /tmp/CodexRouting-XXXXXX) swift test --package-path /var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-m2-8gpxp_2k/AppModelReview --filter CodexScanRoutingTests`. Chỉ dùng PDF và pasteboard tổng hợp, không clipboard người dùng/camera/hồ sơ thật. Source app hiện hành vừa thêm nhận attachment nhưng nhánh định tuyến này chưa đổi tại thời điểm review.

### R16 — P1: trang bìa không đọc được vẫn tự lấy mã trang nội dung

Theo yêu cầu người dùng vừa chốt, trang 1 là bìa chứa mã đặt tên. Hai test mới `review-tests/CodexCoverNamingTests.swift` **đều FAIL trên M2**: (1) ảnh bìa trắng + trang 2 có mã giả rõ; (2) file bìa hỏng + file trang 2 có mã giả rõ. Cả hai trả `.auto` với mã của trang 2. Positive control xác nhận riêng trang 2 đọc được; lỗi không phải do OCR chưa hoạt động.

Nguồn lỗi: `read(pages:)` đi tiếp khi không có ứng viên, và `read(files:)` lấy hai file bằng `compactMap` nên file bìa hỏng bị loại khỏi danh sách. Đề nghị chỉ trang đầu cung cấp tên tự động; tải bìa thất bại hoặc không có mã thì trả missing/suggested cho người dùng xử lý, giữ nguyên các trang. Không tự dùng mã ở trang nội dung để xuất file.


## Vòng 6 — M3: R15/R16 đã qua ca gốc, còn lỗi giữ bản quét thất bại

Snapshot commit `a1de9fc1eefa47996c25d10749523ab06aa74649` tại `/tmp/scan-ai-codex-m3-9451fd12`. **82 test/20 suite PASS** (gồm cả 2 ca R16). Harness dùng AppModel + InboxWatcher nguyên bản: test R15 đổi lô lúc chờ GT **PASS**. Test chỉ thêm exportFolder/inbox vào thư mục giả trước khi khởi tạo singleton; không đọc hoặc xóa hộp nhận thực. Script xác minh release trong snapshot: 10 kiểm tra PASS (checksum, manifest, chữ ký, hardened runtime, Team, không debug entitlement, arm64, dependencies, DMG, không PDF/ZIP bên trong app). Gatekeeper cho máy khác vẫn chưa được cho phép; không gọi bản này đã notarize. `/Applications/SmartDocScanner.app` đã tồn tại; kiểm tra bằng mắt và camera chưa chạy bởi Codex.

### R17 — P1: quét mới thành công xóa mất bản quét lỗi đang chờ thử lại

`AppModel.commit` luôn `failedScan = nil` sau mọi lần lưu thành công; `failedScan` chỉ có một slot. Các nút quét mới/Bỏ qua GT vẫn hoạt động khi banner chưa lưu hiện ra. Vì vậy một scan khác thành công làm mất bản giữ lại của lần lỗi; lỗi thứ hai cũng có thể thay thế slot đó.

**Test thực thi FAIL:** `review-tests/CodexRecoveryTests.swift`, trên AppModel M3 nguyên bản. Tạo GCN giả → thử lưu GT, inject `storageFull` ở `beforeManifest` → xác nhận `failedScan` giữ đúng GT → bỏ qua bước GT và bỏ fault → nhận GCN mới thành công. Lô có thêm hồ sơ nhưng hồ sơ cũ vẫn không có GT và `failedScan == nil`. Người dùng chưa bấm Bỏ bản quét lỗi, song payload để thử lại đã mất. Positive control xác nhận commit mới thực sự thành công.

Đề nghị giữ recovery theo ID riêng; chỉ xóa đúng phần tử vừa retry thành công hoặc được người dùng chủ động bỏ. Có thể chặn nhận lượt mới cho đến khi giải quyết lần lỗi, nhưng phải giữ các lượt đã về từ camera/Finder/hàng đợi, không ghi đè chúng. Test hiện có kỳ vọng tiếp tục quét được và vẫn giữ bản lỗi; nếu chọn chặn, đổi assertion positive control cho hợp đồng đó nhưng vẫn cần bảo toàn cả payload. Log `/tmp/scan-ai-codex-m3-9451fd12/recovery-test.log`; harness `/tmp/scan-ai-codex-m3-9451fd12/AppModelReview`. Nhánh gây lỗi còn nguyên ở `5dd8356` khi đọc lại.

### R18 — P1: final busy check chưa nhận biết camera đang chụp GCN đầu tiên

**Kết luận review source, CHƯA chạy tình huống trên camera thật:** `isBusy` hiện gồm `isExporting`, `isReceiving`, `step != .idle`, `failedScan != nil`. Nút “Quét hồ sơ mới” gọi `ContinuityButton.showDeviceMenu`, không báo AppModel bắt đầu camera; step vẫn `.idle` cho đến khi bản quét quay về. Do đó guard vừa thêm vào updater không chặn được trường hợp bắt đầu quét GCN trong lúc tải/kiểm tra gói cập nhật.

Đường thao tác cần chặn: bắt đầu cập nhật → đóng sheet trong lúc tải → bấm Quét hồ sơ mới, iPhone đang chụp chưa Lưu → tải/validate hoàn tất → final guard vẫn thấy rảnh → thay app và terminate. Chưa gọi đây là test hardware FAIL. Đề nghị khóa các thao tác quét/nhận mới suốt giai đoạn cài cập nhật, hoặc theo dõi phiên camera từ lúc mở đến nhận/hủy và gộp vào busy. Cần cả chống hai tác vụ cập nhật đồng thời; nút Chọn gói cập nhật hiện vẫn bật trong installing.

## Vòng 7 — Drive: kiểm thử độc lập commit 2a79e5d

Snapshot `/var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-drive-scc1rpe0`: **118 test / 24 suite PASS** trên source nguyên bản. Hai test fault injection bổ sung trong `review-tests/CodexDriveAdversarialTests.swift` đều **FAIL**; không mạng thật hoặc token thật. Lệnh `swift test --package-path <snapshot>/Packages/SmartDocCore --filter CodexDriveAdversarialTests`.

### R19 — P2: mất phản hồi tạo folder khiến tự tạo folder trùng

`DriveClient.createFolder` dùng `send` chung, tự retry POST sau lỗi mạng. Server đã tạo folder nhưng phản hồi rớt: request được gửi lần hai, tạo thêm folder cùng ngày. Test `lostFolderResponseMustNotBlindlyCreateSecondFolder`: đếm **2 POST** thay vì 1. Đề nghị dùng ID tạo sẵn của Drive hoặc reconciliation đọc lại trước khi retry; không lặp thao tác create không idempotent mù. Đây không phải mất file, nhưng vi phạm chống trùng trong đường lỗi mạng và gây nhiều thư mục ngày mới.

### R20 — P2: upload có thể lặp vô hạn khi 308 không tăng offset

Nhánh 308 luôn đặt `failures = 0`; nếu server báo chưa nhận thêm byte (308 thiếu Range hoặc Range giữ nguyên), app gửi lại mãi mà không áp dụng maxAttempts/backoff. Test `stalledResumableAcknowledgmentsMustHaveBoundedRetries` đặt maxAttempts=3, mock chặn ở lần 13 để test không treo; thực tế **13 PUT**, kỳ vọng tối đa4. Cần kiểm tra offset hợp lệ/tăng, đếm các phản hồi không tiến triển, backoff và dừng có thể retry; không làm mất journal.

### R21 — P1: freshness theo thời gian hoàn tất có thể cho tải bản xuất cũ

Snapshot commit `85e88f5` tại `/var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-m5-y8prk8m1`, test `review-tests/CodexExportFreshnessTests.swift`:

1. **FAIL** `editBetweenExportAndCompletionMustRemainDirty`: xuất PDF thật từ snapshot tên giả AB → xen sửa tên sang CD → `markExported(id)` giống completion trong AppModel. PDF trên đĩa vẫn AB (positive control), current serial CD, nhưng `changedSinceExport == false`. Vì `markExported` load batch hiện tại rồi dùng giờ hoàn tất thay vì version đã xuất. UI không khóa sửa trong khi export/upload; async completion có thể xen callback.
2. **FAIL** `sameSecondEditMustRemainDirtyAfterReload`: export rồi sửa trong cùng giây và reload, `changedSinceExport=false`. JSON encoder ISO8601 không giữ phần thập phân nên timestamp không đủ làm version. Xem log `freshness-test.log` cho kết quả thực thi.

Rủi ro: app báo bản xuất còn mới, cho upload nội dung/tên cũ. `markUploaded(id)` có cùng rủi ro đóng dấu batch mới trong khi chỉ upload snapshot cũ; sidebar chỉ nhìn `driveUploadedAt != nil`. Đề nghị revision/fingerprint của snapshot export/upload, conditional mark khi version còn khớp; upload dùng danh sách file/hash của đúng bản xuất, không quét tùy ý mọi PDF trong thư mục. Khóa thao tác sửa/xuất trùng lúc upload là bổ sung, không thay conditional completion. Chỉ review/test, chưa sửa implementation.

### Retest R19/R20/R21 — M6

Snapshot working tree trên85e88f5 tại `/var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-m6-wuy1ekmb`,47sourcefile, hash trước/saucopy khớp: **131tests/28suites PASS**. Hai test R19/R20 PASS; cả3ca R21 PASS sau thay bằngrevision (thêm kiểm completion upload cũ không chứng nhận bản mới). R20 đếm riêng dataPUT/status probes cho phép hữu hạn:≤3data,≤6tổng; test đầu≤4mọiPUT quá chặt, đã sửa minh bạch trước retest. Chưa nghiệm thu realGoogleOAuth/camera hoặc releasecài sauM6.

## Vòng 8 — giấy tờ được quét trước GCN

### R22 — P1: app mặc định lượt đầu là GCN, không có luồng GT trước hoặc sửa phân loại

Người dùng báo bằng ảnh giao diện: quét CCCD trước thì trang nằm trong GCN, UI chuyển sang chờ GT và yêu cầu số seri GCN. Không lưu ảnh hoặc định danh cá nhân trong repo. Review commit `cde8913`: `AppModel.target()` ánh xạ `.idle` thành `.newCase`; `BatchStore.commit` luôn lưu `.newCase` với `kind: .gcn`. `ScanBanner` chỉ có luồng GCN trước. Đây là thiếu lựa chọn loại tài liệu; không phải bằng chứng OCR đã nhận diện nhầm loại.

Đã giao Claude implementation: chọn GCN hoặc GT trước; GT trước tạo hồ sơ chờ GCN, bổ sung GCN vào chính hồ sơ đó rồi lấy mã từ bìa trang 1; cho chuyển trang GCN↔GT đã xếp nhầm, giữ bytes/thứ tự/xoay, bảo toàn trang đích, invalidate OCR và revision phù hợp. Không tự lấy số căn cước làm mã GCN. Không tự sửa hay tải giấy tờ thật của người dùng; kiểm chứng bằng PDF giả trên snapshot riêng.

Ca nhận lại cần kiểm: GT trước → khởi động lại → bổ sung GCN; chuyển trang bìa khi OCR cũ chưa hoàn tất; xuất sau chuyển loại; camera đang mở rồi đổi lô hoặc dùng lại GT. Test nhận bản quét tại `review-tests/CodexDocumentRoutingTests.swift`; kết quả thực thi ghi riêng khi có, chưa coi bản sửa PASS.

### R23 — P1: đích camera chưa được chốt lúc mở; đổi lô hoặc dùng lại GT làm lưu sai nhóm/hồ sơ

**Đã thực thi trên snapshot nguyên `cde8913`: 2/2 test FAIL, 4 assertion, 0,172 giây.** Harness `AppModelReview`, log `/var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-r22-tpyxpfvt/routing-test.log`. Chỉ PDF màu giả, không camera thật.

1. `cameraDestinationMustSurviveSidebarChange`: chọn lô A → `noteScanRequested()` → chọn B → nhận pasteboard. Kỳ vọng A có 1 hồ sơ và B rỗng; thực tế A rỗng, B có hồ sơ GCN mới. `noteScanRequested` chỉ ghi giờ, target tính muộn khi xử lý.
2. `lateGTCameraMustNotBecomeNewGCNAfterReuse`: mở camera GT cho hồ sơ đích → dùng lại GT của hồ sơ nguồn → callback bản GT về. Reuse đổi bước thành idle; bản GT về thành **hồ sơ GCN thứ 3** thay vì thuộc GT hoặc recovery của hồ sơ đích. Positive control: 2 hồ sơ đã tạo, bản camera được nhận, data trang khác source reuse.

Đề nghị chốt target ở thời điểm yêu cầu camera, giữ qua thay đổi sidebar/bước và hàng đợi. Có thể chặn reuse khi camera đang mở; kiểm trong model ngoài khóa nút. Test cho phép append đúng GT hoặc giữ recovery đúng target, không ép một chính sách xử lý xung đột duy nhất. Đã gửi Claude; message đã queue, không gửi lặp.

### R24 — P1: GT-first và bổ sung GCN có hai lần commit, lỗi lần hai khiến retry sinh bản trùng

Snapshot bản sửa R22/R23 `scan-ai-codex-r22-fix-n3_2tyu6`, source hashes lưu trong snapshot, sau đó source được commit là `de85206`. **Đã chạy 159 test lõi: 157 qua, 2 test mới FAIL với 4 assertion**. `review-tests/CodexDocumentTransactionTests.swift` fault-inject trước lần ghi manifest thứ hai của một `commit(pages:to:)`:

- `.newCaseFromGT`: `addPages` đã tạo case, `setSerial` bị lỗi. Caller nhận lỗi rồi retry cùng lượt → có **2 case GT**.
- `.gcn`: `addPages` đã nối GCN, `markPending` bị lỗi. Retry cùng lượt → có **2 trang GCN trùng** thay vì 1.

Kiểm persisted state bằng BatchStore mở mới trước retry; fixture bytes giả chỉ dùng storage, không OCR hoặc app thật. Cần dữ liệu trang và trạng thái tên được commit một lần; tránh báo lỗi cho lượt đã lưu một phần. Log `core-test.log` trong snapshot. Đã gửi trực tiếp Claude để sửa trước nghiệm thu gói.

**Đính chính test routing:** PDFKit ghi lại ID mỗi lần tách PDF nên so bytes giữa hai lượt tách gây false failure ở nhánh recovery bản sửa. Đã đổi sang so màu trang giả khi render, giữ kiểm đúng target, số hồ sơ và bổ sung control phân biệt GT nguồn/GCN/GT đến muộn. Giữ PDFDocument sống trong suốt render. Không nới kỳ vọng bản quét đến muộn phải còn ở đúng GT hoặc recovery.

### Retest R22/R23/R24 — 1.0.5 build 18, đã cài

Snapshot `/var/folders/lr/0h60ysm13yz1bcz0scy6sr680000gn/T/scan-ai-codex-r24-zqo0e3pn`: **171 test lõi/33 suite PASS**, gồm 2 fault-injection R24 và ca chuyển GT → mở lại → bổ sung GCN → xuất 2 PDF đúng nhóm/thứ tự, giữ bytes gốc. **5 test AppModel PASS**: 3 DocumentRouting, R15, R17; mỗi suite tiến trình/thư mục riêng. App Debug build PASS. Hash mọi source snapshot vẫn khớp workspace sau commit `2becbbf`/`9f5de17`. Logs `core-test.log`, `routing-test.log`, `prior-routing.log`, `prior-recovery.log`, `app-build.log`.

GUI bản riêng `com.stephhoang.smartdocscanner.codexrouting`: chuyển 1 trang GCN→GT, đổi chỗ rồi chuyển lại, mở lại giữ trang; GT-only tự mở tab GT, có đồng hồ/Chờ GCN, chặn xuất thiếu GCN — PASS. Bản riêng đã đóng.

Gói **1.0.5 build 18**: 10/10 kiểm tra artifact PASS, log `/tmp/scan-ai-codex-release-1.0.5-check.log`; portable SHA256 `57e9d10ca503c5f539a92f8f5354808abe343c6a06548d16316b34ca8339ac63`. Codex đã bấm updater thật từ 1.0.2→1.0.5 và quan sát app tự mở lại. Bản cài chữ ký verify PASS, executable hash trùng bản Release (`3136de503410f981bdd2382b61d3c65baa66c145c2cff049ef5f76b545be6241`).

Sau sao lưu, đã chuyển đúng hồ sơ 1 trang người dùng báo từ GCN sang GT qua GUI. App hiển thị Chờ GCN, GT(1), tổng vẫn 2 hồ sơ/7 trang; **7/7 file trang giữ nguyên SHA256 so với trước cập nhật**, hồ sơ giả còn 2+4 trang. Không ghi định danh/nội dung thật, không upload. Camera mới trên 1.0.5 và OAuth Drive thật vẫn chưa được Codex thực thi. Không suy rộng PASS cho mọi tình huống hủy camera hoặc hết thời gian chờ.

## Vòng 9 — Camera trên bàn

### R25 — P1: chụp iPhone thật làm ứng viên build 24 thoát đột ngột

Codex đã mở bản chép portable **1.0.6 build 24** trong thư mục `SmartDoc-Codex-Camera-Live-f34r1a0q`, bundle ID và `SMARTDOC_ROOT` riêng; binary nguyên bản, chỉ đổi Info.plist và ký lại bản thử. Preview iPhone thật hiện được. Chọn GT, tắt Cắt theo giấy, nhấn Space: app thoát **SIGABRT**; chưa có ảnh lưu. Không tác động bản cài 1.0.5 hoặc hồ sơ thật.

Log hệ thống 06:46:56 ngày 06/11/2026: `NSInvalidArgumentException` tại `AVCapturePhotoOutput_Tundra capturePhotoWithSettings:delegate:`; lý do `maxPhotoDimensions in settings must match one of the active device format's supportedMaxPhotoSettings`. Báo cáo cục bộ `~/Library/Logs/DiagnosticReports/SmartDocScanner-2026-11-06-064700.ips`. Không chép nội dung hình camera vào repo hoặc prompt Claude. Đã gửi lỗi cùng bước tái hiện, yêu cầu chốt lại kích thước hợp lệ sau session start và trước capture. **Chặn phát hành cho đến retest ảnh thật.**

Snapshot `scan-ai-codex-desk-final-6wc3uo0e`: 18 ca AppModel (6 suite, mỗi suite tiến trình riêng), Debug build và 14/14 kiểm tra artifact PASS. Core 226 ca lần đầu có 1 lỗi ở điều kiện thời gian của `CodexExportFreshnessTests`, không phải camera: hai thao tác vượt ranh giới giây khi máy bận. Đã sửa bản review-test dùng timestamp fixture bằng nhau, giữ nguyên revision thực; không nới kiểm chứng nội dung sửa phải làm bản xuất cũ. Kết quả chạy lại ghi riêng sau khi hoàn tất.

**R25 đã đóng, bản 1.0.6 build 26 đã cài.** Codex kiểm lại trên cùng iPhone qua cửa sổ thật. Giữ Space 1,5 giây ở GT, tắt Cắt, được đúng một ảnh. Chuyển GCN, bật Cắt và Xoay, chụp hai lần trong cùng hồ sơ. Lần cuối bấm Kết thúc khi ảnh đang về. Cả ba callback trả 1920×1440, manifest riêng có GT 1920×1440 và hai GCN 1440×1920, các file đều còn sau khi đóng. Trang GT của lượt trước vẫn còn ở hồ sơ khác. Chưa đo chất lượng đọc seri hoặc cắt đủ góc trên giấy GCN thật. Bản cài tự mở lại sau updater, `codesign --verify --deep --strict` đạt, binary trùng portable đã kiểm. Dữ liệu Batches/Drive ngay sau cập nhật khớp đủ 21/21 file trước cập nhật.

## Vòng 10 — Cắt thẻ sau khi chụp

### R26 — thẻ nhỏ lệch trái được lưu nguyên cả nền

Codex chạy đường xử lý ảnh của build 26 trên ảnh GT của đúng lượt người dùng báo, chỉ đọc tại máy và chỉ ghi số liệu. Cả bật lẫn tắt Cắt đều cho 1920×1440. Bộ nhận tài liệu chọn một vùng nền với confidence 0,0905. Bộ nhận tứ giác độc lập tìm được một khung ngoài hợp lệ quanh thẻ. Không thể suy ra tùy chọn lúc bấm chỉ từ ảnh chụp màn hình.

Hai JPEG tại `review-tests/Fixtures` là hình vẽ tổng hợp. Trên build 26, 2/3 test trong `CodexCardCropTests` fail. Thẻ đơn giữ cả nền; với hai thẻ, app lại cắt mất một thẻ. Snapshot lõi đầu của bản sửa `scan-ai-codex-card-core-bccgwr67` cho 3/3 PASS, gồm bảo toàn đủ bốn dấu góc. Thử trên ảnh báo lỗi theo cùng cách cho 615×899 khi bật cắt, 1920×1440 khi tắt. Đã phục hồi một PDF nằm ngang có chừa mép ở thư mục riêng trên máy người dùng; không đổi dữ liệu hồ sơ và không tải ảnh lên Drive.

### R27 — bản cũ có thể xóa ảnh gốc của trang đã cắt

Lõi ứng viên ghi `originalFile` nhưng giữ schema 1. Codex tạo lô giả bằng API mới, kiểm ảnh gốc đang có trong pages, rồi chạy `loadAll()` của build 26 trên cùng thư mục thử. Bản cũ đọc được 1 lô và dọn file gốc vì chỉ biết trường `file`. Kiểm lại trên đĩa thấy ảnh gốc đã mất. Chỉ thử trên dữ liệu giả.

`CodexCropSchemaTests` tái hiện thiếu nâng schema khi thêm trang đã auto-crop vào lô cũ và khi cắt lại một trang đang lưu. Cả hai ca đều FAIL ở snapshot lõi đầu. Cần chặn bản cũ trước bước dọn orphan và vẫn đọc được lô schema 1. Claude đã nhận thông tin để xử lý trước khi phát hành.

**Retest R26/R27, 1.0.7 build 38.** Snapshot độc lập `scan-ai-codex-r26-final-wj5wqjok` khớp 62 file của commit `98ace6f`. 288 test lõi/50 suite, 24 ca AppModel/7 suite và build Debug đều qua. Kiểm 14/14 mục trên gói. Lặp lại trường hợp báo lỗi tại máy, pipeline thường trả 615×899 khi bật cắt và 1920×1440 khi tắt. Trên bản 38 tạo từ portable, Cắt lại một GT đã lưu từ build 26 cho 437×680. Về ảnh gốc khôi phục nguyên checksum và kích thước 1440×1080. Chỉ dùng hình vẽ giả trong cơ sở dữ liệu thử.

R27 đã đóng. Codex tạo lô thật bằng API build 26 trên thư mục giả, cắt lại bằng bản mới, kiểm manifest đã chuyển từ schema 1 sang 2. Khi mở lại bằng code build 26, trình đọc trả 0 lô mở được / 1 lô bị từ chối; cả file đã cắt lẫn file ảnh gốc giữ nguyên SHA-256. Các lô cũ không có ảnh gốc vẫn đọc được. Gói phát hành được đối chiếu bằng byte với ứng viên.

## Vòng 11 — làm rõ màu cho bản quét

### R28 — bộ lọc ứng viên làm mất màu dấu và tăng bóng nền

Trên fixture màu hoàn toàn giả, chạy API `ImageEnhancer.enhance` của snapshot lõi đầu: mực đỏ RGB (148,46,60) chuyển (10,10,10), mực xanh (58,75,131) chuyển (16,16,16). Vùng giấy tối giảm từ 190,63 còn 164,66/255; độ chênh giữa hai vùng giấy tăng từ 33,66 lên 49,59. Tương phản nét chữ tăng nhưng 3/4 tiêu chí màu/nền thất bại. Swift thực thi `d*s >> 8` khác `(d*s) >> 8`; phép trộn màu ép các kênh bằng nhau khi hệ số dưới 256, phép làm nét dùng `difference * 115 >> 8` cũng mất tác dụng. Đã báo Claude trước khi phát hành. Kiểm bằng `review-tests/check_enhancement.py`.

Hai ca trong `CodexEnhancementIntegrityTests` qua trên snapshot này. Toggle, reset, ghi lỗi/thử lại bảo toàn file ảnh, full-frame của crop, xoay, seri, gcnVersion và thứ tự/trạng thái các trang. Các PDF giả trong bộ kiểm riêng: ảnh đơn/2 trang có xoay; PDF có chữ, vector và chú thích; ảnh có lớp chữ ẩn. Bản làm rõ giữ đủ trang. Các trường hợp bị chặn cho cùng pixel với bản không làm rõ; lớp chữ ẩn của trang ảnh vẫn trích được trong bản xuất. Chưa làm gì với dữ liệu thật/phiên đang tiếp dân.

### R29 — đích của bản quét đã nhận có thể đổi lúc chờ xử lý

Harness độc lập dùng PDF ảnh giả. Bật làm rõ, mở GT cho lô A, rồi giao PDF tới `receive(pasteboard:)`. Sau khi hàm trả true nhưng trước khi xử lý bất đồng bộ xong, hủy trạng thái chờ và chọn lô B. A rỗng còn B nhận nhầm bản GT. Ở ca thứ hai, yêu cầu quét GCN cho B được mở trong lúc A đang xử lý. Sau khi A hoàn tất, yêu cầu của B bị xóa và A không nhận được GT. `CodexEnhancementRoutingTests` trên ứng viên đầu FAIL 2/2 ca, 4 assertions. Đã gửi Claude để chốt đích cùng lựa chọn làm rõ và chỉ giải phóng đúng lượt. Đây là lỗi tái hiện bằng chương trình trên lô giả.

**R28 retest sau chỉnh đường cong và sửa phép dịch bit.** Snapshot độc lập thứ hai trên cùng ảnh giả, lấy ảnh nhúng ra từ chính PDF đã xuất. Tương phản hai mẫu nét tăng từ 79,99 và 94,44 lên 160,25 và 162,18; độ chênh hai vùng giấy giảm từ 33,66 còn 2,24 trên thang 255. Chênh R–G của vùng hồng 32,14 → 43,14, màu đỏ 102 → 127; chênh B–R của mực xanh 73 → 85. Đạt 4/4 tiêu chí của fixture. Đây là kết quả trên mẫu tổng hợp, không đo trên hồ sơ người dân.

### R30 — tệp nhập khi đang ở lô A có thể được lưu nhầm vào lô B

Kiểm trên snapshot commit 7dfb869, ứng viên build 51. Hai ca camera R29 đã PASS. Ca bổ sung `fileAcceptedBeforeSwitchMustStayInItsSelectedBatch` trong `CodexEnhancementRoutingTests`: chọn A, không có lượt camera chờ, bật làm rõ, giao một PDF giả vào `receive(files:)`, rồi chọn B trong khi app đang xử lý. A rỗng và B nhận trang GCN. FAIL 1/1, hai assertions. Cần chốt lô khi nhận tệp, đồng thời vẫn giữ thứ tự GCN rồi GT cho nhiều tệp liên tiếp trong cùng một lô. Chưa đưa build 51 vào release.

Bổ sung hai ca trên b51: hai tệp cùng nhận ở A trước lúc chọn B phải tạo một hồ sơ ở A với 1 GCN + 1 GT; hai tệp nhận lần lượt cho A và B phải tạo hai hồ sơ độc lập. Tổng 3 ca R30 đều tái hiện sai lô trên b51; 2 ca R29 camera qua.

**Retest R29/R30, bản 1.0.8 build 55 (3f75335).** Cả hai ca nhận camera và ba ca nhập file của `CodexEnhancementRoutingTests` đều qua. Chạy toàn bộ harness tách từng suite trên lô ảo: 41 test / 9 suite qua, gồm việc đổi lô trong lúc nhận và giữ đúng thứ tự GCN, GT khi hai tệp tới liên tiếp. Lõi 344 test / 57 suite qua. Debug build thành công, 14/14 kiểm gói qua và bộ cập nhật của 1.0.7 chấp nhận danh tính/chữ ký của build 55 theo đường chỉ kiểm, không cài. Đối chiếu SHA-256: 66 file App/Packages trùng snapshot, từ build 51 chỉ đổi AppModel.swift. Kết quả R28 trên cùng mã xử lý ảnh đã kiểm ở PDF xuất vẫn áp dụng. Chưa thử trực tiếp tính năng màu bằng camera iPhone hoặc trên lô của người dân.

## Vòng 12 — bìa GCN dọc và hàng lưu tên

**R31.** Trên đúng trang 1 của hồ sơ người dùng phản ánh, bản 1.0.8 đọc được duy nhất một ứng viên, trùng tên xác nhận (5 phiếu, 0 biến thể lỗi), nhưng trả `missing` vì gom được 5 dấu hiệu trang nội dung. Chạy trên máy ở chế độ chỉ đọc, không in seri, không giữ ảnh hay chữ nhận dạng và đối chiếu ảnh nguồn không đổi. Hai ca bìa dọc giả (thẳng và xoay 90°) cũng không tự đặt tên ở bản cũ. Bộ hồi quy độc lập `review-tests/CodexPortraitCoverTests.swift` kiểm vị trí dưới trái, giữ số 0 đầu và chặn mã ở trang nội dung, mã mơ hồ, hoặc ở trang sau bìa thiếu mã.

**R32.** Bản 1.0.8 để ô nhập và lời giải thích trong cùng VStack, còn icon và nút lưu giữa trọn khối này. Tích tự đặt dùng hình tròn, tích xác nhận có răng cưa và điểm báo đủ tên ở chân dùng nét viền. Đã chuyển Claude chỉnh cùng một trục giữa cho ô nhập/nút/biểu tượng, và thống nhất tích xanh cho tên đã có, vẫn phân biệt nguồn tên bằng mô tả. Không thao tác vào cửa sổ người dùng.

**Retest R32 trên view đã sửa.** Dựng các view SwiftUI của app ngoài màn hình, với lô giả và độ rộng 500/820 pt. Cả 8 tổ hợp (tự đặt, xác nhận, gợi ý, thiếu tên) có tâm dọc nút và ô cách nhau 1 pt, thay cho 8–16,5 pt trước sửa. Tích xác nhận và tự đặt có cùng mặt nạ pixel trong danh sách và trong hàng nhập tên, tâm dọc icon trùng ô; footer đủ tên dùng cùng ký hiệu tròn có tô. Kiểm qua nhãn văn bản/trợ năng vẫn phân biệt tên tự đặt và người dùng xác nhận.

Trên lô giả ngoài màn hình, đã bấm trực tiếp nút `Xác nhận` của view macOS: tên gợi ý gồm các số 0 đầu được lưu, lưu lại ở trạng thái `confirmed`; hồ sơ đã xác nhận và chưa sửa có nút `Lưu tên` bị vô hiệu như dự kiến. Trên bản ac8a89d6, bìa người dùng trả auto đúng, trang 2 của cùng hồ sơ trả thiếu tên và bị chặn. Cả 5 ca hồi quy độc lập qua, bao gồm bìa xoay 90°. Chạy 365 test tuần tự cho kết quả còn một ca mẫu có số vào sổ sát phía trên seri trả thiếu tên; đã báo Claude trước khi phát hành.

**R31/R32, kiểm nguồn cuối.** Sau chỉnh cách ghép nhãn số vào sổ với đúng dòng của nó, toàn bộ 365 test / 61 suite chạy tuần tự thành công. Đối chiếu riêng cả 193 GCN trong cds_bn (192 hồ sơ trong lô và 1 bản ngoài lô): 107/107 tên tự đặt trùng tên file có sẵn, 66 gợi ý (61 trùng, 5 lệch), 20 phải nhập tay. Bản cũ tương ứng 101 tự đặt, 63 gợi ý, 29 nhập tay. 193/193 trang 2 bị chặn, không cấp tên. Kiểm tổng kiểm trước/sau xác nhận 384 PDF nguồn không đổi. Chỉ lưu thống kê tổng hợp tại `review-tests/ocr-portrait-results.json`. Bản sửa được kiểm trên trang bìa người dùng chỉ ra và giữ nguyên tên họ đã lưu. Chờ kiểm gói đã ký trước khi đưa vào nguồn cập nhật.

## Vòng 13 — hai mặt của GCN khác tỷ lệ

R33. Hai PDF một trang trong hồ sơ người dùng báo cùng canvas Letter 612 × 792 pt, một ảnh/trang và không có chữ/nét/chú thích riêng. Trang 1 có ảnh 534 × 728 pt, app xoay 90°; trang 2 có ảnh ngang 548 × 382 pt, giữa hai lề 205 pt. Kiểm chỉ đọc, so tổng kiểm trước/sau không đổi; không lưu ảnh/tên hay định danh vào hồ sơ kiểm thử. Trên bản 1.0.9, ca xuất từ bộ giả cùng hình học tái hiện A4 ngang/dọc. Test độc lập `CodexGCNSizeTests` kiểm cả hướng, tỷ lệ lấp đầy, bốn dấu góc và trang nguồn. Trên snapshot thử có PaperFit, phép đo hai PDF nguồn cho A4 ngang trên cả hai, tỷ lệ rộng lần lượt 93,6% và 98,0%.

R34. Trên bản thử đầu, một vệt màu giả dài 55 × 8 pt, nằm 4 pt ngay bên ngoài ảnh và được vẽ trước ảnh, bị bỏ khi canh theo ảnh. Vệt nằm trong dải 2% mà phép đo độ trắng bỏ qua, còn PDF xuất cắt sát mép thật. Ca bảo vệ số 4 của bộ kiểm độc lập tái hiện được; đã báo Claude trước khi phát hành. Một ca tải Drive cũng bắt trạng thái hiển thị đã tải sau khi chỉ xuất lại PDF, cần retest bản sửa.

**R33/R34 nghiệm thu 1.0.10 build 77**, lõi tại commit 48053d2. Bản thử đầu mất dấu sát lề, bản ký cuối giữ đủ dấu cạnh và bốn góc khi xuất. Trên đúng hai PDF nguồn, đều xác định được khung giấy sau quy tắc bảo vệ mới; đầu ra mục tiêu đều là 841,89 × 595,28 pt và chiều rộng giấy ứng với 93,6% / 98,0%. Tổng kiểm nguồn không đổi. 411/411 test lõi, 44/44 test mô hình app; Debug build và xác thực cập nhật từ 1.0.9 build 67 qua. 14 kiểm tra trên b77 và trên chính bốn tệp trong release tách biệt với lịch sử cũ đều qua. Kiểm riêng vì bộ xác thực trước đây sắp xếp tên gói theo chữ, dễ chọn 1.0.9 khi release có cả 1.0.10. Không lưu/cài lại vào dữ liệu của người dùng.
