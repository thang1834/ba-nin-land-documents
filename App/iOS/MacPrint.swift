import Foundation
import SmartDocCore

/// In qua Mac đã ghép đồng bộ: gửi PDF tới máy in Mac đang chia sẻ (`MacPrintClient`), không qua hộp in AirPrint.
/// Chưa ghép Mac thì người gọi mở hộp in iOS như cũ; Mac không trong mạng này thì cũng mở hộp in iOS để chọn máy khác.
@MainActor
enum MacPrint {
    private static var busy = false
    private static let progress = PrintProgressHUD()
    /// Hàng chờ đã in lần trước, theo mã Mac.
    private static let preferredKey = "macPrint.printer."

    /// Có Mac đã ghép để thử in qua đó.
    static var available: Bool { PhoneSync.shared.peer != nil }

    /// `sides`: "one-sided" cho tờ thẻ cỡ thật; nil theo mặc định hàng chờ trên Mac. `fallback` mở hộp in iOS.
    static func print(_ pdf: Data, title: String, sides: String?, fallback: @escaping @MainActor () -> Void) {
        guard let peer = PhoneSync.shared.peer else { fallback(); return }
        guard !busy else { return }
        busy = true
        progress.show(after: .milliseconds(300))
        Task {
            defer {
                progress.hide()
                busy = false
            }
            let phone = PhoneModel.shared
            let key = preferredKey + peer.device.uuidString
            do {
                let printer = try await find(peer, preferred: UserDefaults.standard.string(forKey: key))
                try await MacPrintClient().print(pdf, title: title, sides: sides, to: printer)
                UserDefaults.standard.set(printer.name, forKey: key)
                phone.say("Đã gửi sang \(peer.name) in trên \(printer.info).", tone: .done)
            } catch MacPrintClient.Failure.unreachable {
                phone.say("Không tới được \(peer.name) (khác mạng hay Mac đang ngủ): chọn máy in khác.")
                fallback()
            } catch MacPrintClient.Failure.noSharedPrinter {
                phone.say("\(peer.name) chưa chia sẻ máy in. Trên Mac: Cài đặt › Cài đặt chung › Chia sẻ › bật Chia sẻ máy in.",
                          tone: .problem)
            } catch MacPrintClient.Failure.notAllowed {
                phone.say("\(peer.name) chặn iPhone in. Trên Mac: Chia sẻ máy in › Người dùng, để Mọi người được in.",
                          tone: .problem)
            } catch MacPrintClient.Failure.paused {
                phone.say("Máy in trên \(peer.name) đang tạm dừng. Mở hàng chờ in trên Mac rồi bấm Tiếp tục.", tone: .problem)
            } catch MacPrintClient.Failure.rejected(let reason) {
                phone.say("\(peer.name) không nhận lệnh in: \(reason)", tone: .problem)
            } catch {
                phone.say("Chưa in được qua \(peer.name). \(error.localizedDescription)", tone: .problem)
            }
        }
    }

    /// Thử các địa chỉ Mac đã biết (như đồng bộ), không được thì tìm Mac qua Bonjour (cần app Mac đang mở).
    private static func find(_ peer: FormSyncPeer, preferred: String?) async throws -> MacPrintClient.Printer {
        let client = MacPrintClient(timeout: 3)
        var tried = Set<String>()
        var failure: Error = MacPrintClient.Failure.unreachable
        for host in peer.hosts where tried.insert(host).inserted {
            do { return try await client.printer(at: host, preferred: preferred) } catch MacPrintClient.Failure.unreachable {
                continue
            } catch { failure = error }
        }
        if (failure as? MacPrintClient.Failure) == .unreachable, let found = await FormSyncLocator.find(device: peer.device),
           tried.insert(found.host).inserted {
            return try await client.printer(at: found.host, preferred: preferred)
        }
        throw failure
    }
}
