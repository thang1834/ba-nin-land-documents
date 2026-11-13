import Foundation
import Darwin

/// Đi theo độ dài từng đoạn để tìm dấu kết thúc thật. ImageIO vẫn báo hoàn tất với JPEG lũy tiến hay PNG mới có một phần,
/// nên chỉ giải mã thử là chưa đủ. Dữ liệu thừa sau dấu kết thúc được chấp nhận.
enum ImageEndMarker {
    enum Result { case complete, incomplete, malformed }

    static func jpeg(_ data: Data) -> Result {
        data.withUnsafeBytes { buffer in
            let bytes = buffer.bindMemory(to: UInt8.self)
            guard bytes.count >= 2 else { return .incomplete }
            guard bytes[0] == 0xff, bytes[1] == 0xd8 else { return .malformed }
            var next = 2
            var inScan = false
            var sawScan = false
            while next < bytes.count {
                // Trong vùng scan là dữ liệu nén. Ngoài vùng đó một số bộ ghi chèn byte đệm mà bộ đọc JPEG vẫn bỏ qua.
                let start = bytes.baseAddress! + next
                guard let found = memchr(start, 0xff, bytes.count - next) else { return .incomplete }
                next += Int(bitPattern: found) - Int(bitPattern: start)
                while next < bytes.count && bytes[next] == 0xff { next += 1 }
                guard next < bytes.count else { return .incomplete }
                let marker = bytes[next]
                next += 1
                switch marker {
                case 0x00, 0xd0...0xd7:
                    guard inScan else { return .malformed }
                case 0xd9:
                    return sawScan ? .complete : .malformed
                case 0xd8:
                    return .malformed
                case 0x01: // TEM is stand-alone.
                    continue
                default:
                    guard bytes.count - next >= 2 else { return .incomplete }
                    let length = Int(bytes[next]) * 256 + Int(bytes[next + 1])
                    guard length >= 2 else { return .malformed }
                    guard length <= bytes.count - next else { return .incomplete }
                    next += length
                    if marker == 0xda {
                        inScan = true
                        sawScan = true
                    } else if marker != 0xdc { inScan = false }
                }
            }
            return .incomplete
        }
    }

    static let pngHeader: [UInt8] = [137, 80, 78, 71, 13, 10, 26, 10]

    static func png(_ data: Data) -> Result {
        data.withUnsafeBytes { buffer in
            let bytes = buffer.bindMemory(to: UInt8.self)
            guard bytes.count >= pngHeader.count else { return .incomplete }
            guard bytes.starts(with: pngHeader) else { return .malformed }
            var next = pngHeader.count
            var first = true
            var sawPixels = false
            while bytes.count - next >= 8 {
                let length = bytes[next..<next + 4].reduce(0) { $0 * 256 + Int($1) }
                guard length <= 0x7fffffff else { return .malformed }
                guard bytes.count - next >= 12, length <= bytes.count - next - 12 else { return .incomplete }
                let type = bytes[next + 4..<next + 8]
                if first {
                    guard type.elementsEqual("IHDR".utf8), length == 13 else { return .malformed }
                    first = false
                }
                if type.elementsEqual("IDAT".utf8) { sawPixels = true }
                if type.elementsEqual("IEND".utf8) {
                    return length == 0 && sawPixels && bytes[next + 8..<next + 12].elementsEqual([174, 66, 96, 130]) ? .complete : .malformed
                }
                next += length + 12
            }
            return .incomplete
        }
    }
}
