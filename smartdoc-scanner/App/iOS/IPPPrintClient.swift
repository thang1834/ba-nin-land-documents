import Foundation

/// Gửi lệnh in bằng IPP, không qua AirPrint của iOS: tới CUPS của Mac đã ghép (máy in Mac đang chia sẻ, nhận PDF), hay
/// thẳng tới máy in Wi-Fi trong mạng (đổi trang sang PWG raster nếu máy không nhận PDF).
///
/// 13/11/2026: trên iPhone thật, hộp in iOS thấy máy in nhưng bấm In không ra lệnh nào: Mac không nhận được cả
/// Validate-Job, Trung tâm In trống. Mac in được, iPhone ảo in được.
struct IPPPrintClient {
    struct Printer: Equatable, Identifiable {
        let host: String
        var port = 631
        /// Đường trên máy chủ IPP: "/printers/<hàng chờ>" (CUPS) hay "/ipp/print" (máy in).
        let resource: String
        /// Tên hàng chờ CUPS hay tên Bonjour của máy in.
        let name: String
        /// Tên hiển thị, vd "Canon LBP242 II/243 II".
        let info: String
        /// Tên Mac khi in qua Mac; nil là máy in Wi-Fi in thẳng.
        var mac: String?
        /// Nhận PDF (CUPS); không thì gửi PWG raster.
        var acceptsPDF = true
        var twoSidedSupported = false
        var twoSidedDefault = false
        var sheetBack = "normal"
        var dpi = 300

        var id: String { (mac.map { "mac:\($0):" } ?? "ipp:") + name }
    }

    enum Failure: Error, Equatable {
        /// Không nối được (khác mạng, máy ngủ, tường lửa).
        case unreachable
        /// Mac trả lời nhưng không chia sẻ máy in nào (hay máy in vừa bị gỡ).
        case noSharedPrinter
        /// Danh sách người được in trên Mac không có iPhone.
        case notAllowed
        /// Máy in đang tạm dừng hay không nhận lệnh.
        case paused(String)
        /// Máy không nhận định dạng app gửi được (không PDF, không PWG raster).
        case unsupportedFormat
        /// Bị từ chối vì lý do khác (kèm lời của máy).
        case rejected(String)
    }

    static let port = 631
    var timeout: TimeInterval = 4

    // MARK: Tìm máy

    /// Máy in đang chia sẻ trên Mac ở `host`. Nhiều máy thì ưu tiên `preferred` (hàng chờ lần trước), rồi máy đang nhận lệnh.
    func macPrinter(at host: String, mac: String, preferred: String? = nil) async throws -> Printer {
        let body = IPPMessage.request(.cupsGetPrinters, printerURI: nil, operationAttributes: [
            ("requested-attributes", .keywords(["printer-name", "printer-info", "printer-is-accepting-jobs", "printer-state",
                                                "sides-default", "sides-supported"])),
        ])
        let response = try await post("/", host: host, port: Self.port, body: body, timeout: timeout)
        let printers = response.printers.compactMap { attributes -> (Printer, ready: Bool)? in
            guard let name = attributes["printer-name"]?.first else { return nil }
            let info = attributes["printer-info"]?.first.flatMap { $0.isEmpty ? nil : $0 } ?? name
            // printer-state 5 = stopped (tạm dừng).
            let ready = attributes["printer-is-accepting-jobs"]?.first != "false" && attributes["printer-state"]?.first != "5"
            var printer = Printer(host: host, resource: "/printers/\(name)", name: name, info: info, mac: mac)
            printer.twoSidedSupported = attributes["sides-supported"]?.contains { $0.hasPrefix("two-sided") } ?? false
            printer.twoSidedDefault = attributes["sides-default"]?.first?.hasPrefix("two-sided") ?? false
            return (printer, ready)
        }
        guard !printers.isEmpty else { throw Failure.noSharedPrinter }
        if let preferred, let match = printers.first(where: { $0.0.name == preferred }) { return match.0 }
        return (printers.first(where: \.ready) ?? printers[0]).0
    }

    /// Máy in Wi-Fi tìm qua Bonjour: hỏi máy nhận định dạng nào, in hai mặt được không.
    func directPrinter(_ found: PrinterBrowser.Found) async throws -> Printer {
        let uri = Self.uri(host: found.host, port: found.port, resource: found.resource)
        let body = IPPMessage.request(.getPrinterAttributes, printerURI: uri, operationAttributes: [
            ("requested-attributes", .keywords(["printer-info", "printer-make-and-model", "document-format-supported",
                                                "sides-default", "sides-supported", "pwg-raster-document-resolution-supported",
                                                "pwg-raster-document-sheet-back", "pwg-raster-document-type-supported"])),
        ])
        let response = try await post(found.resource, host: found.host, port: found.port, body: body, timeout: timeout)
        let attributes = response.groups.first { $0.group == IPPMessage.Group.printer.rawValue }?.attributes ?? [:]
        let formats = attributes["document-format-supported"] ?? []
        let types = attributes["pwg-raster-document-type-supported"] ?? []
        let pdf = formats.contains("application/pdf")
        guard pdf || (formats.contains(PWGRaster.mimeType) && (types.isEmpty || types.contains("sgray_8"))) else {
            throw Failure.unsupportedFormat
        }
        var printer = Printer(host: found.host, port: found.port, resource: found.resource, name: found.name,
                              info: attributes["printer-info"]?.first.flatMap { $0.isEmpty ? nil : $0 } ?? found.name)
        printer.acceptsPDF = pdf
        printer.twoSidedSupported = attributes["sides-supported"]?.contains { $0.hasPrefix("two-sided") } ?? false
        printer.twoSidedDefault = attributes["sides-default"]?.first?.hasPrefix("two-sided") ?? false
        printer.sheetBack = attributes["pwg-raster-document-sheet-back"]?.first ?? "normal"
        // Độ phân giải: IPP trả "resolution" dạng nhị phân (bỏ qua khi đọc); 300 dpi máy AirPrint nào cũng nhận.
        printer.dpi = 300
        return printer
    }

    // MARK: In

    /// Gửi lệnh in; trả số lệnh. `twoSided` nil thì theo mặc định của máy (hàng chờ trên Mac). Máy không nhận PDF thì
    /// đổi sang PWG raster ở nền; khi đó số bản lặp sẵn trong bản in.
    @discardableResult
    func print(_ pdf: Data, title: String, twoSided: Bool?, copies: Int = 1, to printer: Printer,
               validateOnly: Bool = false) async throws -> Int? {
        let wantsTwoSided = printer.twoSidedSupported && (twoSided ?? printer.twoSidedDefault)
        var job: [(String, IPPMessage.Value)] = [
            ("media", .keyword("iso_a4_210x297mm")),
            // Tờ đơn và trang thẻ cỡ thật đã dựng đúng khổ A4: không co giãn theo lề máy in.
            ("print-scaling", .keyword("none")),
        ]
        if printer.twoSidedSupported, twoSided != nil || !printer.acceptsPDF {
            job.append(("sides", .keyword(wantsTwoSided ? "two-sided-long-edge" : "one-sided")))
        }
        let format: String
        let document: Data
        if printer.acceptsPDF {
            format = "application/pdf"
            document = pdf
            if copies > 1 { job.append(("copies", .integer(Int32(copies)))) }
        } else {
            format = PWGRaster.mimeType
            document = validateOnly ? Data() : try await Task.detached(priority: .userInitiated) {
                try PWGRaster.encode(pdf: pdf, dpi: printer.dpi, twoSided: wantsTwoSided, sheetBack: printer.sheetBack,
                                     copies: copies)
            }.value
        }
        let body = IPPMessage.request(validateOnly ? .validateJob : .printJob,
                                      printerURI: Self.uri(host: printer.host, port: printer.port, resource: printer.resource),
                                      operationAttributes: [("job-name", .name(title)), ("document-format", .mimeType(format))],
                                      jobAttributes: job)
        let response = try await post(printer.resource, host: printer.host, port: printer.port,
                                      body: validateOnly ? body : body + document, timeout: max(timeout, 180))
        return response.groups.lazy.compactMap { $0.attributes["job-id"]?.first.flatMap(Int.init) }.first
    }

    // MARK: Mạng

    static func uri(host: String, port: Int, resource: String) -> String {
        "ipp://\(hostPart(host)):\(port)\(resource)"
    }

    private static func hostPart(_ host: String) -> String { host.contains(":") ? "[\(host)]" : host }

    private func post(_ path: String, host: String, port: Int, body: Data, timeout: TimeInterval) async throws -> IPPMessage.Response {
        guard let url = URL(string: "http://\(Self.hostPart(host)):\(port)\(path)") else { throw Failure.unreachable }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        request.httpMethod = "POST"
        request.setValue("application/ipp", forHTTPHeaderField: "Content-Type")
        request.httpBody = body
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = timeout
        configuration.timeoutIntervalForResource = max(timeout, 180)
        configuration.waitsForConnectivity = false
        let session = URLSession(configuration: configuration)
        defer { session.finishTasksAndInvalidate() }
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch is CancellationError {
            throw CancellationError()
        } catch {
            throw Failure.unreachable
        }
        let http = (response as? HTTPURLResponse)?.statusCode ?? 0
        if http == 401 || http == 403 { throw Failure.notAllowed }
        guard http == 200, let ipp = IPPMessage.parse(data) else { throw Failure.rejected("HTTP \(http)") }
        if ipp.succeeded { return ipp }
        switch ipp.status {
        case 0x0401, 0x0402, 0x0403: throw Failure.notAllowed
        case 0x0406: throw Failure.noSharedPrinter
        case 0x040A: throw Failure.unsupportedFormat
        case 0x0506, 0x0507: throw Failure.paused(ipp.statusMessage ?? "")
        default: throw Failure.rejected(ipp.statusMessage ?? String(format: "IPP 0x%04X", ipp.status))
        }
    }
}
