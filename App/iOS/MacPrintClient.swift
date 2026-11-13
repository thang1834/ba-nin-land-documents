import Foundation

/// Gửi PDF thẳng tới CUPS của Mac (cổng 631) bằng IPP, không qua AirPrint của iOS.
///
/// 13/11/2026: hộp in iOS thấy máy "qua Mac" nhưng bấm In không ra lệnh nào (Mac không nhận được cả Validate-Job), trong
/// khi Mac in được và iPhone ảo in được. Đường này chỉ cần Mac bật Chia sẻ máy in và để Mọi người được in.
struct MacPrintClient {
    struct Printer: Equatable {
        let host: String
        /// Tên hàng chờ CUPS, vd "Canon_LBP242_II_243_II".
        let name: String
        /// Tên hiển thị, vd "Canon LBP242 II/243 II".
        let info: String
        /// Máy in hai mặt được, và hàng chờ trên Mac mặc định hai mặt.
        var twoSidedSupported = false
        var twoSidedDefault = false
    }

    enum Failure: Error, Equatable {
        /// Không nối được cổng 631 (khác mạng, Mac ngủ, tường lửa).
        case unreachable
        /// Mac trả lời nhưng không chia sẻ máy in nào (hay máy in vừa bị gỡ).
        case noSharedPrinter
        /// Danh sách người được in trên Mac không có iPhone.
        case notAllowed
        /// Máy in trên Mac đang tạm dừng hay không nhận lệnh.
        case paused(String)
        /// Mac từ chối vì lý do khác (kèm lời CUPS).
        case rejected(String)
    }

    static let port = 631
    var timeout: TimeInterval = 4

    /// Máy in đang chia sẻ trên Mac ở `host`. Nhiều máy thì ưu tiên `preferred` (hàng chờ lần trước), rồi máy đang nhận lệnh.
    func printer(at host: String, preferred: String? = nil) async throws -> Printer {
        let body = IPPMessage.request(.cupsGetPrinters, printerURI: nil, operationAttributes: [
            ("requested-attributes", .keywords(["printer-name", "printer-info", "printer-is-accepting-jobs", "printer-state",
                                                "sides-default", "sides-supported"])),
        ])
        let response = try await post("/", host: host, body: body, timeout: timeout)
        let printers = response.printers.compactMap { attributes -> (Printer, ready: Bool)? in
            guard let name = attributes["printer-name"]?.first else { return nil }
            let info = attributes["printer-info"]?.first.flatMap { $0.isEmpty ? nil : $0 } ?? name
            // printer-state 5 = stopped (tạm dừng).
            let ready = attributes["printer-is-accepting-jobs"]?.first != "false" && attributes["printer-state"]?.first != "5"
            let printer = Printer(host: host, name: name, info: info,
                                  twoSidedSupported: attributes["sides-supported"]?.contains { $0.hasPrefix("two-sided") } ?? false,
                                  twoSidedDefault: attributes["sides-default"]?.first?.hasPrefix("two-sided") ?? false)
            return (printer, ready)
        }
        guard !printers.isEmpty else { throw Failure.noSharedPrinter }
        if let preferred, let match = printers.first(where: { $0.0.name == preferred }) { return match.0 }
        return (printers.first(where: \.ready) ?? printers[0]).0
    }

    /// Gửi lệnh in; trả số lệnh CUPS. `sides` nil thì theo mặc định của hàng chờ trên Mac (như khi in từ app Mac).
    @discardableResult
    func print(_ pdf: Data, title: String, sides: String?, copies: Int = 1, to printer: Printer,
               validateOnly: Bool = false) async throws -> Int? {
        var job: [(String, IPPMessage.Value)] = [
            ("media", .keyword("iso_a4_210x297mm")),
            // Tờ đơn và trang thẻ cỡ thật đã dựng đúng khổ A4: không co giãn theo lề máy in.
            ("print-scaling", .keyword("none")),
        ]
        if let sides { job.append(("sides", .keyword(sides))) }
        if copies > 1 { job.append(("copies", .integer(Int32(copies)))) }
        let body = IPPMessage.request(validateOnly ? .validateJob : .printJob, printerURI: uri(printer),
                                      operationAttributes: [("job-name", .name(title)), ("document-format", .mimeType("application/pdf"))],
                                      jobAttributes: job)
        let response = try await post("/printers/\(printer.name)", host: printer.host,
                                       body: validateOnly ? body : body + pdf, timeout: max(timeout, 120))
        return response.operationAttributes["job-id"]?.first.flatMap(Int.init)
            ?? response.groups.lazy.compactMap { $0.attributes["job-id"]?.first.flatMap(Int.init) }.first
    }

    private func uri(_ printer: Printer) -> String {
        "ipp://\(Self.hostPart(printer.host)):\(Self.port)/printers/\(printer.name)"
    }

    private static func hostPart(_ host: String) -> String { host.contains(":") ? "[\(host)]" : host }

    private func post(_ path: String, host: String, body: Data, timeout: TimeInterval) async throws -> IPPMessage.Response {
        guard let url = URL(string: "http://\(Self.hostPart(host)):\(Self.port)\(path)") else { throw Failure.unreachable }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        request.httpMethod = "POST"
        request.setValue("application/ipp", forHTTPHeaderField: "Content-Type")
        request.httpBody = body
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = timeout
        configuration.timeoutIntervalForResource = max(timeout, 120)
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
        case 0x0506, 0x0507: throw Failure.paused(ipp.statusMessage ?? "")
        default: throw Failure.rejected(ipp.statusMessage ?? String(format: "IPP 0x%04X", ipp.status))
        }
    }
}
