import Foundation
import Testing
@testable import SmartDocCore

/// Independent fault injector: the server creates a folder but its response is lost.
private final class LostFolderResponseProtocol: URLProtocol {
    nonisolated(unsafe) static var creates = 0
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        if request.httpMethod == "POST" {
            Self.creates += 1
            if Self.creates == 1 {
                client?.urlProtocol(self, didFailWithError: URLError(.networkConnectionLost))
                return
            }
        }
        let item: [String:Any] = ["id":"created-folder", "name":"6/11", "mimeType":DriveClient.folderType]
        let data = try! JSONSerialization.data(withJSONObject:item)
        let response=HTTPURLResponse(url:request.url!,statusCode:200,httpVersion:nil,headerFields:[:])!
        client?.urlProtocol(self,didReceive:response,cacheStoragePolicy:.notAllowed)
        client?.urlProtocol(self,didLoad:data)
        client?.urlProtocolDidFinishLoading(self)
    }
}

/// A resumable server repeatedly reports no accepted bytes; cut off after 24 to avoid a hanging test.
private final class StalledUploadProtocol: URLProtocol {
    nonisolated(unsafe) static var sends = 0
    nonisolated(unsafe) static var dataSends = 0
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        Self.sends += 1
        if !(request.value(forHTTPHeaderField: "Content-Range") ?? "").hasPrefix("bytes */") { Self.dataSends += 1 }
        let status = Self.sends > 24 ? 400 : 308
        let response=HTTPURLResponse(url:request.url!,statusCode:status,httpVersion:nil,headerFields:[:])!
        client?.urlProtocol(self,didReceive:response,cacheStoragePolicy:.notAllowed)
        client?.urlProtocolDidFinishLoading(self)
    }
}

@Suite(.serialized) struct CodexDriveAdversarialTests {
    @Test func lostFolderResponseMustNotBlindlyCreateSecondFolder() async throws {
        LostFolderResponseProtocol.creates = 0
        let config=URLSessionConfiguration.ephemeral
        config.protocolClasses=[LostFolderResponseProtocol.self]
        let client=DriveClient(session:URLSession(configuration:config),token:{_ in "synthetic-token"},maxAttempts:3,sleeper:{_ in})
        // An uncertain create may fail closed or reconcile before retrying; repeating the POST is unsafe.
        _ = try? await client.createFolder(name:"6/11",parent:"SYNTHETIC_ROOT")
        #expect(LostFolderResponseProtocol.creates == 1, "A successful server-side create followed by lost response must not blindly repeat POST")
    }

    @Test func stalledResumableAcknowledgmentsMustHaveBoundedRetries() async throws {
        StalledUploadProtocol.sends = 0
        StalledUploadProtocol.dataSends = 0
        let config=URLSessionConfiguration.ephemeral
        config.protocolClasses=[StalledUploadProtocol.self]
        let client=DriveClient(session:URLSession(configuration:config),token:{_ in "synthetic-token"},maxAttempts:3,sleeper:{_ in})
        let file=FileManager.default.temporaryDirectory.appendingPathComponent("codex-drive-fake-\(UUID()).pdf")
        try Data(repeating:7,count:4096).write(to:file)
        defer {try? FileManager.default.removeItem(at:file)}
        _ = try? await client.upload(file:file,to:URL(string:"https://synthetic.invalid/session")!,total:4096,from:0,progress:{_ in})
        #expect(StalledUploadProtocol.dataSends <= 3, "308 without forward progress must not retransmit data forever")
        #expect(StalledUploadProtocol.sends <= 6, "Bounded status probes are allowed in addition to three data attempts")
    }
}
