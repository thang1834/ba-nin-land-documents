import Foundation

/// Xuất một lô Đơn đăng ký đất đai: cây `<thôn>/<mã>/<mã>_GCN.pdf` (kèm `<mã>_GT.pdf` khi có thẻ) và ZIP chứa đúng cây
/// đó. Tách hẳn khỏi đường của lô quét: lô quét ra thư mục phẳng theo số seri, lô đơn không bao giờ ra dạng phẳng.
///
/// `BatchExporter.check` và `BatchExporter.export` rẽ sang đây ngay đầu khi `batch.isLandForm`; việc dựng ở thư mục tạm,
/// công bố và khôi phục khi lỗi vẫn là của `BatchExporter`.
public enum LandFormExport {
    /// Thư mục con của thư mục xuất dành cho mọi lô đơn: `<thư mục xuất>/Đơn đăng ký/<tên lô>/…`.
    public static let folderName = "Đơn đăng ký"

    /// Hồ sơ có file xuất mang tên này (`<mã>_GCN.pdf` hay `<mã>_GT.pdf`), để app mở đúng hồ sơ khi báo một trang của
    /// file đó không đọc được.
    public static func caseID(forFile name: String, in batch: Batch) -> UUID? {
        let wanted = name.precomposedStringWithCanonicalMapping.lowercased()
        return batch.cases.first { record in
            guard let code = record.form?.code else { return false }
            return DocumentKind.allCases.contains { LandFormCase.fileName(code: code, kind: $0).lowercased() == wanted }
        }?.id
    }

    /// Các đơn sẽ được xuất. Đơn hoàn toàn trống (mở ra rồi để đó) bị bỏ qua thay vì chặn cả lô.
    static func filled(_ batch: Batch) -> [CaseRecord] { batch.cases.filter { !$0.isBlankForm } }

    private static func form(_ record: CaseRecord) -> LandFormRecord { record.form ?? LandFormRecord() }

    /// Tên thôn đã gõ và mã của đơn làm tên thư mục được. Thôn còn trống là lỗi khác ("chưa chọn thôn").
    private static func hasUsableFolders(_ record: CaseRecord) -> Bool {
        let form = form(record)
        if !form.tidyHamlet.isEmpty, (try? LandFormCase.folderName(form.tidyHamlet)) == nil { return false }
        if let code = form.code, (try? LandFormCase.folderName(code)) == nil { return false }
        return true
    }

    /// Đơn chưa đủ mã hay chưa chọn thôn chặn xuất, vì mã và thôn là tên thư mục và tên file. Thiếu GT, chưa ký chỉ cảnh
    /// báo: đơn in ra để ký tay vẫn là hồ sơ hợp lệ.
    static func check(_ batch: Batch) -> ExportCheck {
        var result = ExportCheck()
        let cases = filled(batch)
        if batch.cases.isEmpty {
            result.blockers.append("Lô chưa có hồ sơ.")
        } else if cases.isEmpty {
            result.blockers.append("Lô chỉ có đơn trống. Hãy điền ít nhất một đơn rồi xuất lại.")
        }
        result.addReview(cases.filter { form($0).code == nil }) {
            "\($0) đơn chưa đủ mã: cần mã xã của địa bàn, số tờ, số thửa."
        }
        result.addReview(cases.filter { form($0).tidyHamlet.isEmpty }) { "\($0) đơn chưa chọn thôn." }
        result.addReview(cases.filter { !hasUsableFolders($0) }) {
            "\($0) đơn có tên thôn không làm tên thư mục được: bỏ dấu \"/\", \":\" và dấu chấm ở đầu tên thôn."
        }
        // Lưới an toàn: kho lô đã đánh " (2)" cho đơn sau cùng thửa (`Batch.numberSameParcelForms`), nên chỉ lô dựng tay
        // mới tới đây. Ổ đĩa của máy Mac thường không phân biệt hoa thường, nên "12a" và "12A" là một thư mục.
        let byCode = Dictionary(grouping: cases.filter { form($0).code != nil }) { form($0).code!.lowercased() }
        let repeated = byCode.values.filter { $0.count > 1 }
        let codes = repeated.compactMap { form($0[0]).code }.sorted()
        result.addReview(repeated.flatMap { $0 }) { _ in
            "Có mã đơn bị trùng: \(codes.prefix(3).joined(separator: ", "))\(codes.count > 3 ? "…" : ""). "
                + "Hai đơn không ghi chung một thư mục được."
        }
        // Chỉ đơn app phải dựng mới điền vào mẫu Word; đơn đã có trang quét thì chữ gõ không đi qua mẫu.
        result.addReview(cases.filter { $0.gcnPages.isEmpty && form($0).composed.containsBraces }) {
            "\($0) đơn có \"{{\" hoặc \"}}\" trong chữ đã gõ (trùng ô giữ chỗ của mẫu Word). Hãy bỏ các dấu đó."
        }
        let noGT = cases.filter(\.gtPages.isEmpty).count
        if noGT > 0 { result.warnings.append("\(noGT) đơn chưa có GT.") }
        let unsigned = cases.filter { $0.gcnPages.isEmpty && form($0).signature == nil }.count
        if unsigned > 0 { result.warnings.append("\(unsigned) đơn chưa ký và chưa có trang quét.") }
        // Một trang GT là tờ in cả hai mặt thẻ (đơn nhập từ file ba-nin): đúng dạng, không phải số trang lẻ.
        let oddGT = cases.filter { $0.gtPages.count > 1 && $0.gtPages.count % 2 != 0 }.count
        if oddGT > 0 { result.warnings.append("\(oddGT) đơn có GT số trang lẻ.") }
        return result
    }

    /// Lô đơn không có dạng phẳng `<seri>-GCN.pdf`: xuất ngày, dựng phẳng cho Drive đều từ chối (Drive của lô đơn đi
    /// đường riêng `LandFormDriveCache`, theo thôn và mã), để một đơn không bao giờ lẫn
    /// vào thư mục của lô quét dưới một cái tên sai.
    static func refuseFlat(_ batch: Batch) throws {
        guard batch.isLandForm else { return }
        throw SmartDocError.exportBlocked("Lô đơn \(batch.name) chỉ xuất riêng ở khu Đăng ký đất đai, theo thôn và mã. "
            + "Không gộp vào bản xuất của ngày; tải lên Drive cũng xếp theo thôn và mã.")
    }

    /// Một file sẽ dựng: đơn hay căn cước của một hồ sơ, đặt ở `<thôn>/<mã>/<tên>`.
    struct Job {
        let record: CaseRecord
        let kind: DocumentKind
        let code: String
        let hamlet: String
        let folderCode: String
        let name: String

        /// Thư mục con của file, từ gốc lô: thôn rồi mã.
        var folders: [String] { [hamlet, folderCode] }
        var path: String { "\(hamlet)/\(folderCode)/\(name)" }
    }

    /// Mọi file của lô theo thứ tự dựng. Người gọi đã qua `check`. Một thôn gõ hai kiểu hoa thường vẫn là một thư mục
    /// trên ổ của Mac; ZIP và Drive cũng phải gom về một tên, là tên gặp đầu tiên.
    static func jobs(_ batch: Batch) throws -> [Job] {
        var hamlets: [String: String] = [:]
        var out: [Job] = []
        for record in filled(batch) {
            guard let form = record.form, let code = form.code, let folderCode = try? LandFormCase.folderName(code),
                  let typed = try? LandFormCase.folderName(form.tidyHamlet) else {
                throw SmartDocError.exportBlocked("Đơn \(form(record).title) chưa đủ mã hoặc chưa chọn thôn.")
            }
            let hamlet = hamlets[typed.lowercased(), default: typed]
            hamlets[typed.lowercased()] = hamlet
            for kind in DocumentKind.allCases where kind == .gcn || !record.pages(kind).isEmpty {
                out.append(Job(record: record, kind: kind, code: code, hamlet: hamlet, folderCode: folderCode,
                               name: LandFormCase.fileName(code: code, kind: kind)))
            }
        }
        return out
    }

    /// Ghi đúng một file của `job` ra `file` (chưa có sẵn). Trang quét ghép bằng `PDFComposer`; đơn chưa có tờ đã ký
    /// quét lại là bản app dựng từ những gì đã gõ, kèm chữ ký nếu có.
    static func write(_ job: Job, batch: Batch, store: BatchStore, to file: URL) async throws {
        let pages = job.record.pages(job.kind)
        if !pages.isEmpty {
            var sources: [PDFComposer.Source] = []
            for page in pages {
                let url = await store.pageURL(batchID: batch.id, page: page)
                sources.append(.page(url: url, rotation: page.rotation, enhancement: page.enhancement,
                                     fit: page.fitsPaper(in: job.kind)))
            }
            try PDFComposer.write(sources, to: file) { SmartDocError.unreadableExportPage(job.name, $0) }
        } else {
            let signature = await store.signatureURL(batchID: batch.id, record: job.record)
            try write(try composed(form(job.record), code: job.code, signature: signature), to: file, name: job.name)
        }
    }

    /// Dựng cây thư mục của lô vào `folder`, trả từng file kèm đường dẫn của nó trong ZIP. Người gọi đã qua `check`.
    static func build(batch: Batch, store: BatchStore, into folder: URL,
                      progress: (@Sendable (Double) -> Void)? = nil) async throws -> [(name: String, file: URL)] {
        let fm = FileManager.default
        let jobs = try jobs(batch)
        var entries: [(name: String, file: URL)] = []
        for (index, job) in jobs.enumerated() {
            try Task.checkCancellation()
            let home = folder.appendingPathComponent(job.hamlet, isDirectory: true)
                .appendingPathComponent(job.folderCode, isDirectory: true)
            do {
                try fm.createDirectory(at: home, withIntermediateDirectories: true)
            } catch {
                throw ImportLibrary.isOutOfSpace(error) ? SmartDocError.storageFull : SmartDocError.outputNotWritten(job.folderCode)
            }
            let file = home.appendingPathComponent(job.name)
            try await write(job, batch: batch, store: store, to: file)
            entries.append((job.path, file))
            progress?(Double(index + 1) / Double(jobs.count))
        }
        return entries.sorted { $0.name < $1.name }
    }

    /// PDF của tờ đơn app dựng. Dữ liệu này được ghi thẳng ra file: không đưa qua PDFKit hay `PDFComposer`, vì vẽ lại
    /// trang làm mất lớp chữ ẩn sửa chữ "Ị" đậm và họ tên "THỊ" chép ra thành "THN" (xem `DocxRenderer.pdf(docx:sheets:)`).
    private static func composed(_ form: LandFormRecord, code: String, signature: URL?) throws -> Data {
        var ink: Data?
        if let signature {
            guard let data = try? Data(contentsOf: signature), !data.isEmpty else {
                throw SmartDocError.exportBlocked("Đơn \(code): không đọc được chữ ký đã lưu. Hãy ký lại rồi xuất lại.")
            }
            ink = data
        }
        do {
            return try LandFormComposer.compose(form, signature: ink).pdf
        } catch {
            throw SmartDocError.exportBlocked("Đơn \(code): \(error.localizedDescription)")
        }
    }

    /// Ghi và đẩy xuống ổ như `PDFComposer`, cùng cách báo lỗi ghi.
    private static func write(_ data: Data, to file: URL, name: String) throws {
        do {
            let descriptor = open(file.path, O_WRONLY | O_CREAT | O_EXCL, 0o666)
            guard descriptor >= 0 else { throw AtomicFile.posixError() }
            defer { close(descriptor) }
            try data.withUnsafeBytes { (buffer: UnsafeRawBufferPointer) in
                if let bytes = buffer.baseAddress { try AtomicFile.writeAll(bytes, count: buffer.count, to: descriptor) }
            }
            try AtomicFile.flush(descriptor)
        } catch SmartDocError.storageFull {
            throw SmartDocError.storageFull
        } catch {
            throw SmartDocError.outputNotWritten(name)
        }
    }
}
