import Foundation

/// Kết quả đọc seri đi qua stdout của tiến trình phụ. Chỉ những gì app ghi vào hồ sơ; vị trí số trên bìa không đi kèm.
public struct SerialReadingWire: Codable, Equatable, Sendable {
    public struct Candidate: Codable, Equatable, Sendable {
        public var serial: String
        public var votes: Int
        public var confidence: Float
    }

    public var status: SerialStatus
    public var serial: String?
    public var suggestion: String?
    public var candidates: [Candidate]
    public var variantsRun: Int
    public var variantsFailed: Int
    public var isContentPage: Bool
    public var contentMarkers: Int
    public var isPortraitCover: Bool

    public init(_ reading: SerialReading) {
        status = reading.status
        serial = reading.serial?.description
        suggestion = reading.suggestion?.description
        candidates = reading.candidates.map { Candidate(serial: $0.serial.description, votes: $0.votes, confidence: $0.confidence) }
        variantsRun = reading.variantsRun
        variantsFailed = reading.variantsFailed
        isContentPage = reading.isContentPage
        contentMarkers = reading.contentMarkers
        isPortraitCover = reading.isPortraitCover
    }

    /// Nil khi tên không còn đúng dạng: thà coi như không có kết quả còn hơn ghi một tên méo.
    public var reading: SerialReading? {
        var name: Serial?, hint: Serial?
        if let serial {
            guard let parsed = Serial(serial) else { return nil }
            name = parsed
        }
        if let suggestion {
            guard let parsed = Serial(suggestion) else { return nil }
            hint = parsed
        }
        let list = candidates.compactMap { item in
            Serial(item.serial).map { SerialCandidate(serial: $0, votes: item.votes, confidence: item.confidence) }
        }
        guard list.count == candidates.count else { return nil }
        return SerialReading(status: status, serial: name, suggestion: hint, candidates: list,
                             variantsRun: variantsRun, variantsFailed: variantsFailed, isContentPage: isContentPage,
                             contentMarkers: contentMarkers, isPortraitCover: isPortraitCover)
    }
}

extension SerialReading {
    /// Vision lỗi ở mọi lượt: không phải bìa khó đọc mà là bộ đọc chữ của máy không chạy.
    public var engineFailed: Bool { variantsRun > 0 && variantsFailed == variantsRun }
}

/// Đọc seri trong một tiến trình mới. Bộ đọc chữ của macOS có lúc hỏng hẳn trong một tiến trình đang chạy, và khi đó
/// bìa nào cũng thành "không đọc được" cho tới lúc mở lại app.
///
/// Nguyên nhân đo được ngày 10/11/2026: ổ đĩa gần đầy (còn 6,9 GB), macOS chạy dọn bộ nhớ đệm khẩn cấp vài phút một lần
/// và xóa luôn mô hình đọc chữ đã biên dịch (`…/com.apple.e5rt.e5bundlecache`), ở thư mục nhà nào cũng xóa. Tiến trình
/// đang dùng mô hình ấy báo lỗi E5RT ở mọi lần đọc sau đó; tiến trình mới thì biên dịch lại và đọc bình thường. Tiến
/// trình phụ chỉ sống vài giây cho một bìa, nên hiếm khi trúng một đợt dọn.
public enum SerialHelper {
    public static let flag = "--read-serial"

    /// Kết quả của một lần đọc có dự phòng.
    public struct Outcome: Sendable {
        public let reading: SerialReading
        /// Lần đọc trong tiến trình này lỗi ở mọi lượt, dù bản dự phòng có cứu được hay không.
        public let localEngineFailed: Bool
    }

    /// Gọi đầu `main`. App mở như thường lệ thì trả về ngay; có cờ thì đọc một bìa, in JSON rồi thoát.
    public static func runIfRequested(arguments: [String] = CommandLine.arguments) {
        guard let at = arguments.firstIndex(of: flag) else { return }
        guard arguments.count > at + 1 else { exit(2) }
        let rotation = arguments.count > at + 2 ? Int(arguments[at + 2]) ?? 0 : 0
        let reading = SerialReader().read(files: [URL(fileURLWithPath: arguments[at + 1])], rotation: rotation)
        guard let data = try? JSONEncoder().encode(SerialReadingWire(reading)) else { exit(3) }
        FileHandle.standardOutput.write(data)
        exit(0)
    }

    /// Hạn chờ rộng vì sau một đợt dọn tiến trình phụ phải biên dịch lại mô hình: đo 10/11/2026 mất 38–49 giây, so với
    /// 2,4 giây khi đệm còn ấm. Hết hạn sớm thì lần thử lại cũng phải biên dịch từ đầu.
    public static let defaultTimeout: TimeInterval = 180

    // Tiến trình phụ chỉ có trên macOS; iOS đọc trong tiến trình app (`rescue` là nil).
    #if os(macOS)
    /// Chạy `executable` với cờ đọc seri và chờ kết quả. Nil khi không chạy được, quá hạn hoặc trả lời không đúng dạng.
    /// `home` là thư mục nhà riêng của tiến trình phụ: mô hình đã biên dịch của nó nằm trong đó, tách khỏi đệm của app.
    public static func read(executable: URL, file: URL, rotation: Int, home: URL? = nil,
                            timeout: TimeInterval = defaultTimeout) -> SerialReading? {
        let process = Process()
        process.executableURL = executable
        process.arguments = [flag, file.path, String(rotation)]
        if let home {
            try? FileManager.default.createDirectory(at: caches(in: home), withIntermediateDirectories: true)
            var environment = ProcessInfo.processInfo.environment
            environment["HOME"] = home.path
            environment["CFFIXED_USER_HOME"] = home.path
            process.environment = environment
        }
        let output = Pipe()
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        process.standardInput = FileHandle.nullDevice
        let finished = DispatchSemaphore(value: 0)
        process.terminationHandler = { _ in finished.signal() }
        do { try process.run() } catch { return nil }
        // Câu trả lời chỉ vài trăm byte, nằm gọn trong bộ đệm của pipe, nên chờ thoát rồi mới đọc.
        guard finished.wait(timeout: .now() + timeout) == .success else {
            process.terminate()
            return nil
        }
        guard process.terminationStatus == 0 else { return nil }
        let data = output.fileHandleForReading.readDataToEndOfFile()
        return (try? JSONDecoder().decode(SerialReadingWire.self, from: data))?.reading
    }

    static func caches(in home: URL) -> URL { home.appendingPathComponent("Library/Caches") }

    /// Đọc bằng tiến trình phụ có bộ nhớ đệm mô hình riêng trong `home`. Đệm riêng không tránh được đợt dọn của macOS
    /// (đo 10/11/2026: đệm ở thư mục nhà giả cũng bị làm rỗng), nhưng là đệm app được phép bỏ: lượt đầu mà Vision vẫn lỗi
    /// (đệm vừa bị dọn dở, hoặc tiến trình phụ trước bị dừng giữa lúc biên dịch mô hình) thì xóa nó và thử lại đúng một
    /// lần, để lần thử lại biên dịch từ đầu. Bìa không mở được thì không thử lại: đệm không cứu được gì.
    public static func readWithPrivateCache(executable: URL, file: URL, rotation: Int, home: URL,
                                            timeout: TimeInterval = defaultTimeout) -> SerialReading? {
        let first = read(executable: executable, file: file, rotation: rotation, home: home, timeout: timeout)
        if let first, first.variantsFailed == 0 { return first }
        try? FileManager.default.removeItem(at: caches(in: home))
        let second = read(executable: executable, file: file, rotation: rotation, home: home, timeout: timeout)
        guard let first else { return second }
        return better(first, second)
    }

    #endif

    /// Chỉ nhận bản dự phòng khi nó thật sự đọc được nhiều lượt hơn; bản không chạy lượt nào không thay được gì.
    public static func better(_ first: SerialReading, _ retry: SerialReading?) -> SerialReading {
        guard let retry, retry.variantsRun > 0, retry.variantsFailed < first.variantsFailed else { return first }
        return retry
    }

    /// Đọc trong tiến trình này trước; có lượt Vision lỗi thì đọc lại bằng `rescue` và lấy bản đủ bằng chứng hơn.
    public static func read(files: [URL], rotation: Int, rescue: ((URL, Int) -> SerialReading?)?,
                            local: (([URL], Int) -> SerialReading)? = nil) -> Outcome {
        let first = local?(files, rotation) ?? SerialReader().read(files: files, rotation: rotation)
        guard first.variantsFailed > 0, let cover = files.first, let rescue else {
            return Outcome(reading: first, localEngineFailed: first.engineFailed)
        }
        return Outcome(reading: better(first, rescue(cover, rotation)), localEngineFailed: first.engineFailed)
    }
}

/// Ổ đĩa gần đầy là lúc macOS dọn bộ nhớ đệm khẩn cấp và xóa luôn mô hình đọc chữ app đang dùng (xem `SerialHelper`).
public enum LowDisk {
    /// Ngày 10/11/2026 việc dọn chạy 5–6 phút một lần khi còn 6,9 GB. Lấy dư ra để lời nhắc tới trước khi chạm mức đó.
    public static let threshold: Int64 = 15 * 1_073_741_824

    /// Chỗ trống thật của ổ chứa thư mục nhà, tính theo byte. Nil khi không hỏi được.
    public static func freeBytes(at url: URL = URL(fileURLWithPath: NSHomeDirectory())) -> Int64? {
        (try? url.resourceValues(forKeys: [.volumeAvailableCapacityKey]))?.volumeAvailableCapacity.map(Int64.init)
    }

    public static func isLow(_ bytes: Int64?) -> Bool {
        guard let bytes else { return false }
        return bytes < threshold
    }

    /// "6,9 GB", theo cách macOS đếm (1 GB = 1024³ byte) để khớp con số trong Finder và Terminal.
    public static func describe(_ bytes: Int64) -> String {
        let gigabytes = Double(max(bytes, 0)) / 1_073_741_824
        return String(format: gigabytes < 10 ? "%.1f GB" : "%.0f GB", gigabytes).replacingOccurrences(of: ".", with: ",")
    }
}
