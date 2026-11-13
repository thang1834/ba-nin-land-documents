import Foundation
import Testing
@testable import SmartDocCore

// Chỉ là danh sách trong bộ nhớ. Không mạng, không Keychain, không UserDefaults.

@Suite struct DriveRecentFoldersTests {
    private let a = "a@example.com", b = "b@example.com"
    private func folder(_ id: String, _ name: String? = nil, _ account: String = "a@example.com") -> DriveDestination {
        DriveDestination(id: id, name: name ?? "Thư mục \(id)", account: account)
    }

    @Test func theLatestFolderComesFirst() {
        var recent = DriveRecentFolders()
        recent.note(folder("TAM_KIEU", "Tam Kiệu"))
        recent.note(folder("YEN_PHONG", "Yên Phong"))
        recent.note(folder("QUE_VO", "Quế Võ"))
        #expect(recent.list(for: a).map(\.name) == ["Quế Võ", "Yên Phong", "Tam Kiệu"])
    }

    @Test func usingAFolderAgainMovesItUpWithoutADuplicate() {
        var recent = DriveRecentFolders()
        ["F1", "F2", "F3"].forEach { recent.note(folder($0)) }
        recent.note(folder("F1"))
        #expect(recent.list(for: a).map(\.id) == ["F1", "F3", "F2"])
    }

    /// Thư mục đổi tên trên Drive: lần kiểm sau trả tên mới, danh sách theo tên đó.
    @Test func aRenamedFolderKeepsOneLineWithTheNewName() {
        var recent = DriveRecentFolders()
        recent.note(folder("F1", "Tên cũ"))
        recent.note(folder("F2"))
        recent.note(folder("F1", "Tên mới"))
        #expect(recent.list(for: a) == [folder("F1", "Tên mới"), folder("F2")])
    }

    @Test func onlyTheLastEightAreKept() {
        var recent = DriveRecentFolders()
        (1...12).forEach { recent.note(folder("F\($0)")) }
        #expect(DriveRecentFolders.limit == 8)
        #expect(recent.list(for: a).map(\.id) == (5...12).reversed().map { "F\($0)" })
    }

    @Test func oneAccountNeverSeesAnothersFolders() {
        var recent = DriveRecentFolders()
        recent.note(folder("FA", "Của A", a))
        recent.note(folder("FB", "Của B", b))
        #expect(recent.list(for: a).map(\.id) == ["FA"])
        #expect(recent.list(for: b).map(\.id) == ["FB"])
        #expect(recent.list(for: "c@example.com").isEmpty)
        #expect(recent.list(for: nil).isEmpty, "Chưa đăng nhập thì không mời thư mục của ai")
        #expect(recent.list(for: "").isEmpty)
    }

    /// Google coi địa chỉ thư không phân biệt hoa thường, như `DriveFolderPicker.sameAccount`.
    @Test func theAccountIsComparedWithoutCase() {
        var recent = DriveRecentFolders()
        recent.note(folder("F1", "Một", "Lan@Example.com"))
        recent.note(folder("F1", "Một", "lan@example.com"))
        #expect(recent.folders.count == 1)
        #expect(recent.list(for: "LAN@EXAMPLE.COM").map(\.id) == ["F1"])
    }

    /// Cùng một thư mục chia sẻ dùng ở hai tài khoản là hai dòng riêng.
    @Test func theSameFolderUnderTwoAccountsIsTwoEntries() {
        var recent = DriveRecentFolders()
        recent.note(folder("CHUNG", "Chung", a))
        recent.note(folder("CHUNG", "Chung", b))
        recent.remove(id: "CHUNG", account: a)
        #expect(recent.list(for: a).isEmpty)
        #expect(recent.list(for: b).map(\.id) == ["CHUNG"])
    }

    @Test func theLimitIsPerAccount() {
        var recent = DriveRecentFolders()
        recent.note(folder("FB", "Của B", b))
        (1...20).forEach { recent.note(folder("F\($0)", nil, a)) }
        #expect(recent.list(for: a).count == 8)
        #expect(recent.list(for: b).map(\.id) == ["FB"], "A dùng nhiều không đẩy mất thư mục của B")
    }

    @Test func removingDropsOnlyThatFolder() {
        var recent = DriveRecentFolders()
        ["F1", "F2", "F3"].forEach { recent.note(folder($0)) }
        recent.remove(id: "F2", account: a)
        recent.remove(id: "KHONG_CO", account: a)
        #expect(recent.list(for: a).map(\.id) == ["F3", "F1"])
    }

    @Test func entriesWithoutIDNameOrAccountAreIgnored() {
        var recent = DriveRecentFolders()
        recent.note(DriveDestination(id: "", name: "Không ID", account: a))
        recent.note(DriveDestination(id: "F1", name: "", account: a))
        recent.note(DriveDestination(id: "F2", name: "Không tài khoản", account: ""))
        #expect(recent.folders.isEmpty)
    }

    @Test func itSurvivesSavingAndLoading() {
        var recent = DriveRecentFolders()
        recent.note(folder("FA", "Tam Kiệu", a))
        recent.note(folder("FB", "Của B", b))
        recent.note(folder("FA2", "Yên Phong", a))
        let loaded = DriveRecentFolders(data: recent.data)
        #expect(loaded == recent)
        #expect(loaded.list(for: a).map(\.name) == ["Yên Phong", "Tam Kiệu"])
    }

    @Test func brokenOrMissingDataIsAnEmptyList() {
        #expect(DriveRecentFolders(data: nil).folders.isEmpty)
        #expect(DriveRecentFolders(data: Data("khong phai json".utf8)).folders.isEmpty)
        #expect(DriveRecentFolders(data: Data(#"{"id":"F1"}"#.utf8)).folders.isEmpty)
    }

    /// File cài đặt bị sửa tay: nạp lại vẫn không trùng, không quá giới hạn, giữ thứ tự mới nhất trước.
    @Test func loadedDataIsNormalised() throws {
        let saved = [folder("F1", "Bản mới")] + (1...12).map { folder("F\($0)") } + [DriveDestination(id: "", name: "Hỏng", account: a)]
        let loaded = DriveRecentFolders(data: try JSONEncoder().encode(saved))
        #expect(loaded.list(for: a).map(\.id) == (1...8).map { "F\($0)" })
        #expect(loaded.list(for: a).first?.name == "Bản mới")
    }
}

@Suite struct UploadDoneLineTests {
    private func report(uploaded: Int = 0, alreadyThere: Int = 0, conflicts: Int = 0, failed: Int = 0, folder: String = "Tam Kiệu") -> UploadReport {
        var report = UploadReport()
        report.folderName = folder
        var number = 0
        func add(_ count: Int, _ outcome: UploadOutcome) {
            for _ in 0..<count {
                number += 1
                report.outcomes["AB \(number)-GCN.pdf"] = outcome
            }
        }
        add(uploaded, .uploaded)
        add(alreadyThere, .alreadyThere)
        add(conflicts, .conflict)
        add(failed, .failed("mat mang"))
        return report
    }

    @Test func aCleanUploadIsOneLine() {
        #expect(report(uploaded: 12).doneLine(folder: "Khác") == "Đã tải 12 file lên Tam Kiệu.")
    }

    @Test func filesAlreadyThereAreMentioned() {
        #expect(report(uploaded: 9, alreadyThere: 3).doneLine(folder: "") == "Đã tải 9 file lên Tam Kiệu, 3 file đã có sẵn.")
        #expect(report(alreadyThere: 12).doneLine(folder: "") == "Tam Kiệu đã có đủ 12 file.")
    }

    /// Còn việc phải xem thì không báo gọn: bảng kết quả phải mở.
    @Test func conflictsFailuresAndEmptyRunsHaveNoLine() {
        #expect(report(uploaded: 11, conflicts: 1).doneLine(folder: "") == nil)
        #expect(report(uploaded: 11, failed: 1).doneLine(folder: "") == nil)
        #expect(report(alreadyThere: 3, conflicts: 1, failed: 1).doneLine(folder: "") == nil)
        #expect(report().doneLine(folder: "Tam Kiệu") == nil, "Không có file nào thì không phải là xong")
    }

    @Test func theFolderNameFallsBackToTheChosenOne() {
        #expect(report(uploaded: 2, folder: "").doneLine(folder: "Yên Phong") == "Đã tải 2 file lên Yên Phong.")
        #expect(report(uploaded: 2, folder: "").doneLine(folder: "") == "Đã tải 2 file lên Drive.")
    }
}
