import Foundation
import Testing
@testable import SmartDocCore

// Danh sách thư mục để chọn thư mục gốc trên iPhone. Máy chủ giả trong bộ nhớ: không mạng thật, không dữ liệu thật.

/// Ghi lại câu truy vấn, trả hai trang kết quả cố định.
private final class ListingProtocol: URLProtocol {
    nonisolated(unsafe) static var queries: [String] = []
    nonisolated(unsafe) static var tokens: [String?] = []
    static let lock = NSLock()

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        let items = URLComponents(url: request.url!, resolvingAgainstBaseURL: false)?.queryItems ?? []
        let page = items.first { $0.name == "pageToken" }?.value
        Self.lock.lock()
        Self.queries.append(items.first { $0.name == "q" }?.value ?? "")
        Self.tokens.append(page)
        Self.lock.unlock()
        let folder = DriveClient.folderType
        let body: [String: Any] = page == nil
            ? ["files": [["id": "A1", "name": "Cẩm Lý", "mimeType": folder]], "nextPageToken": "next"]
            : ["files": [["id": "B2", "name": "Hồ Sơ Scan", "mimeType": folder]]]
        let data = try! JSONSerialization.data(withJSONObject: body)
        client?.urlProtocol(self, didReceive: HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: nil, headerFields: nil)!,
                            cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: data)
        client?.urlProtocolDidFinishLoading(self)
    }
}

@Suite(.serialized) struct DriveSharedFoldersTests {
    private func client() -> DriveClient {
        ListingProtocol.queries = []
        ListingProtocol.tokens = []
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [ListingProtocol.self]
        return DriveClient(session: URLSession(configuration: config), token: { _ in "good" }, maxAttempts: 2, sleeper: { _ in })
    }

    @Test func sharedFoldersAsksOnlyForFoldersSharedWithMeAndReadsEveryPage() async throws {
        let folders = try await client().sharedFolders()
        #expect(folders.map(\.name) == ["Cẩm Lý", "Hồ Sơ Scan"])
        #expect(folders.filter { !$0.isFolder }.isEmpty)
        #expect(ListingProtocol.queries == Array(repeating: "sharedWithMe = true and mimeType = '\(DriveClient.folderType)' and trashed = false", count: 2))
        #expect(ListingProtocol.tokens == [nil, "next"])
    }

    @Test func childrenKeepsItsQuery() async throws {
        let items = try await client().children(of: "root")
        #expect(items.count == 2)
        #expect(ListingProtocol.queries.first == "'root' in parents and trashed = false")
    }

    @Test func childrenRefusesAnIDThatWouldBreakTheQuery() async throws {
        await #expect(throws: DriveError.folderNotFound) { try await client().children(of: "x' or name contains '") }
        #expect(ListingProtocol.queries.isEmpty)
    }
}
