import Darwin
import Foundation
import SmartDocCore

enum FaultCheck: Error { case failed(String) }

func verify() throws {
    guard CommandLine.arguments.count == 3 else { throw FaultCheck.failed("Thiếu thư mục thử hoặc chế độ") }
    let root = URL(fileURLWithPath: CommandLine.arguments[1])
    guard root.lastPathComponent.hasPrefix("CodexZipRead-") else { throw FaultCheck.failed("Cần thư mục thử riêng") }
    let mode = CommandLine.arguments[2]
    guard ["control", "fault"].contains(mode) else { throw FaultCheck.failed("Chế độ thử không hợp lệ") }
    let manager = FileManager.default
    let dir = root.appendingPathComponent(mode)
    try manager.createDirectory(at: dir, withIntermediateDirectories: false)
    let old = dir.appendingPathComponent("cu.pdf")
    try Data("Trang giả của lần xuất trước".utf8).write(to: old)
    let zip = dir.appendingPathComponent("lo.zip")
    try ZipWriter.write(files: [old], to: zip)
    let previous = try Data(contentsOf: zip)
    let input = root.appendingPathComponent("nguon.pdf")
    do {
        try ZipWriter.write(files: [input], to: zip)
        guard mode == "control" else { throw FaultCheck.failed("ZIP đã bỏ qua lỗi đọc đầu vào") }
    } catch {
        let fileError = error as NSError
        let underlying = fileError.userInfo[NSUnderlyingErrorKey] as? NSError
        let code = Int(EIO)
        let direct = fileError.domain == NSPOSIXErrorDomain && fileError.code == code
        let wrapped = fileError.domain == NSCocoaErrorDomain && fileError.code == CocoaError.Code.fileReadUnknown.rawValue
            && underlying?.domain == NSPOSIXErrorDomain && underlying?.code == code
        guard mode == "fault", direct || wrapped else { throw error }
        guard try Data(contentsOf: zip) == previous else { throw FaultCheck.failed("ZIP cũ đã bị thay") }
    }
    guard try Set(manager.contentsOfDirectory(atPath: dir.path)) == Set(["cu.pdf", "lo.zip"]) else {
        throw FaultCheck.failed("Còn file tạm sau khi ghi ZIP")
    }
    let contents = try ZipReader.extractPDFs(zip: zip, into: dir.appendingPathComponent("unpacked"))
    let expected = mode == "fault" ? old : input
    guard contents.pdfFiles.count == 1, let extracted = contents.pdfFiles.first,
          extracted.lastPathComponent == expected.lastPathComponent,
          try Data(contentsOf: extracted) == Data(contentsOf: expected) else {
        throw FaultCheck.failed("Nội dung ZIP không khớp")
    }
    print(mode == "fault" ? "Lỗi đọc đúng loại, ZIP cũ nguyên vẹn." : "Đối chứng xuất ZIP thành công.")
}

do { try verify() } catch { print("Phép thử ZIP thất bại.", error); exit(1) }
