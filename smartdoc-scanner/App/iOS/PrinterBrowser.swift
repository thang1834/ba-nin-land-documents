import Foundation
import Network

/// Tìm máy in AirPrint trong mạng (Bonjour `_ipp._tcp`) để in thẳng không qua hộp in iOS. Bỏ máy CUPS chia sẻ
/// (`rp=printers/…`: máy của Mac đã có đường qua Mac) và máy không nhận PDF hay PWG raster.
enum PrinterBrowser {
    struct Found: Sendable, Equatable {
        /// Tên Bonjour, vd "Canon LBP242 II/243 II".
        let name: String
        let host: String
        let port: Int
        /// Đường IPP trên máy in, vd "/ipp/print".
        let resource: String
    }

    /// Các máy trả lời trong `timeout` giây; một máy thấy qua nhiều đường mạng chỉ lấy một lần (theo UUID hay tên).
    static func find(timeout: TimeInterval = 3) async -> [Found] {
        await withCheckedContinuation { continuation in
            Search(timeout: timeout) { continuation.resume(returning: $0) }.start()
        }
    }

    /// Mọi trạng thái chỉ đụng trên `queue`; `done` gọi đúng một lần.
    private final class Search: @unchecked Sendable {
        let timeout: TimeInterval
        let queue = DispatchQueue(label: "smartdoc.print.browse")
        var done: (([Found]) -> Void)?
        var browser: NWBrowser?
        var connections: [NWConnection] = []
        var seen = Set<String>()
        var found: [String: Found] = [:]
        var order: [String] = []

        init(timeout: TimeInterval, done: @escaping ([Found]) -> Void) {
            self.timeout = timeout
            self.done = done
        }

        func start() {
            queue.async { [self] in
                let browser = NWBrowser(for: .bonjourWithTXTRecord(type: "_ipp._tcp", domain: nil), using: .tcp)
                self.browser = browser
                browser.browseResultsChangedHandler = { [self] results, _ in
                    for result in results {
                        guard case .service(let name, _, _, _) = result.endpoint,
                              case .bonjour(let txt) = result.metadata else { continue }
                        let rp = txt["rp"] ?? ""
                        let pdl = txt["pdl"] ?? ""
                        guard !rp.hasPrefix("printers/"), pdl.contains("image/pwg-raster") || pdl.contains("application/pdf")
                        else { continue }
                        let key = txt["UUID"]?.lowercased() ?? name
                        guard seen.insert(key).inserted else { continue }
                        order.append(key)
                        resolve(result.endpoint, key: key, name: name, resource: "/" + rp)
                    }
                }
                browser.stateUpdateHandler = { [self] state in
                    if case .failed = state { finish() }
                }
                browser.start(queue: queue)
                queue.asyncAfter(deadline: .now() + timeout) { [self] in finish() }
            }
        }

        /// Lấy địa chỉ IPv4 (không mang phạm vi giao diện mạng như IPv6 nội bộ) để dựng URL.
        private func resolve(_ endpoint: NWEndpoint, key: String, name: String, resource: String) {
            let parameters = NWParameters.tcp
            if let ip = parameters.defaultProtocolStack.internetProtocol as? NWProtocolIP.Options { ip.version = .v4 }
            let connection = NWConnection(to: endpoint, using: parameters)
            connections.append(connection)
            connection.stateUpdateHandler = { [self, weak connection] state in
                guard case .ready = state, let connection,
                      case .hostPort(let host, let port)? = connection.currentPath?.remoteEndpoint else { return }
                var address = "\(host)"
                if let scope = address.firstIndex(of: "%") { address = String(address[..<scope]) }
                found[key] = Found(name: name, host: address, port: Int(port.rawValue), resource: resource)
                connection.cancel()
            }
            connection.start(queue: queue)
        }

        private func finish() {
            guard let done else { return }
            self.done = nil
            browser?.cancel()
            browser = nil
            connections.forEach { $0.cancel() }
            connections = []
            done(order.compactMap { found[$0] })
        }
    }
}
