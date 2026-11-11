import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Gõ nhanh nhiều thửa và đọc phiếu kê bằng AI. Không test nào gọi mạng thật: yêu cầu và trả lời đi qua đường gửi giả.
@Suite struct ParcelSlipTests {
    // MARK: Gõ nhanh

    /// Các ô của một dòng thành chữ để so.
    private static func cells(_ rows: [ParcelSlipRow]) -> [[String]] {
        rows.map { [$0.sheet, $0.number, $0.area, $0.place] }
    }

    @Test func eachTypedLineIsOneParcel() {
        let rows = ParcelQuickEntry.parse("7 12 773,4 Đồng Cao\n\n  7   13   520  \n8 14a 1250.5 Cửa Mẫu trên\n")
        #expect(Self.cells(rows) == [["7", "12", "773,4", "Đồng Cao"], ["7", "13", "520", ""], ["8", "14a", "1250,5", "Cửa Mẫu trên"]])
        #expect(rows.allSatisfy { !$0.unsure && $0.note.isEmpty })
        #expect(Set(rows.map(\.id)).count == 3)
        #expect(ParcelQuickEntry.parse("").isEmpty)
        #expect(ParcelQuickEntry.parse(" \n\t\n").isEmpty)
    }

    @Test func theAreaKeepsWhatWasTypedButUsesADecimalComma() {
        func area(_ typed: String) -> String { ParcelQuickEntry.parse("7 12 \(typed)").first?.area ?? "?" }
        #expect(area("773,4") == "773,4")
        #expect(area("773.4") == "773,4")
        #expect(area("520") == "520")
        #expect(area("0.5") == "0,5")
        // Đã có dấu phẩy thập phân thì dấu chấm là dấu ngăn hàng nghìn của người gõ: giữ nguyên.
        #expect(area("1.250,5") == "1.250,5")
        #expect(area("773,4m2") == "773,4")
        #expect(area("773.4m²") == "773,4")
    }

    @Test func tabsSemicolonsAndBarsSeparateCells() {
        let expected = [["7", "12", "773,4", "Đồng Cao"], ["7", "13", "520", ""]]
        #expect(Self.cells(ParcelQuickEntry.parse("7\t12\t773,4\tĐồng Cao\n7\t13\t520\t")) == expected)
        #expect(Self.cells(ParcelQuickEntry.parse("7; 12; 773,4; Đồng Cao\r\n7;13;520")) == expected)
        #expect(Self.cells(ParcelQuickEntry.parse("| 7 | 12 | 773,4 | Đồng Cao |\n|7|13|520|")) == expected)
        // Xứ đồng gõ trước diện tích (thứ tự cột của nhiều phiếu kê tay) vẫn nhận ra diện tích.
        #expect(Self.cells(ParcelQuickEntry.parse("7 12 Đồng Cao 773,4\n7 13 Khu 2 520")) == [["7", "12", "773,4", "Đồng Cao"], ["7", "13", "520", "Khu 2"]])
        // Ô trống giữa dòng dán từ bảng: giữ đúng cột.
        let gap = ParcelQuickEntry.parse("7\t\t773,4\tĐồng Cao")
        #expect(Self.cells(gap) == [["7", "", "773,4", "Đồng Cao"]])
        #expect(gap[0].unsure)
    }

    @Test func aLeadingRowNumberIsDropped() {
        let expected = [["7", "12", "773,4", "Đồng Cao"], ["7", "13", "520", ""]]
        #expect(Self.cells(ParcelQuickEntry.parse("1. 7 12 773,4 Đồng Cao\n2. 7 13 520")) == expected)
        #expect(Self.cells(ParcelQuickEntry.parse("1) 7 12 773,4 Đồng Cao\n2) 7 13 520")) == expected)
        #expect(Self.cells(ParcelQuickEntry.parse("1, 7 12 773,4 Đồng Cao\n2, 7 13 520")) == expected)
        // Bốn số liền nhau: số đầu là số thứ tự.
        #expect(Self.cells(ParcelQuickEntry.parse("1 7 12 773,4 Đồng Cao\n2 7 13 520")) == expected)
        #expect(Self.cells(ParcelQuickEntry.parse("5\t7\t12\t773,4")) == [["7", "12", "773,4", ""]])
        // Cột đầu đếm liên tiếp và xứ đồng đứng trước diện tích.
        #expect(Self.cells(ParcelQuickEntry.parse("3 7 12 Đồng Cao 773,4\n4 7 13 Cửa Mẫu 520")) == [["7", "12", "773,4", "Đồng Cao"], ["7", "13", "520", "Cửa Mẫu"]])
        // Không có số thứ tự: số tờ không bị nuốt, kể cả khi xứ đồng có chữ số.
        #expect(Self.cells(ParcelQuickEntry.parse("7 12 300 Khu 2")) == [["7", "12", "300", "Khu 2"]])
        #expect(Self.cells(ParcelQuickEntry.parse("7 12 773,4 2 vụ\n7 13 520 Khu 3")) == [["7", "12", "773,4", "2 vụ"], ["7", "13", "520", "Khu 3"]])
        #expect(Self.cells(ParcelQuickEntry.parse("7 12 300 Đồng Cao\n8 13 310 Cửa Mẫu")) == [["7", "12", "300", "Đồng Cao"], ["8", "13", "310", "Cửa Mẫu"]])
    }

    @Test func aPastedTableWithAHeaderMapsItsColumns() {
        let pasted = """
        STT\tSố tờ\tSố thửa\tXứ đồng\tDiện tích (m2)\tGhi chú
        1\t7\t12\tĐồng Cao\t773,4\tlúa 2 vụ
        2\t7\t13\tCửa Mẫu\t520.5\t
        \t\t\t\t\t
        3\t8\t\tBãi Mẫu\t1.250\t
        Tổng\t\t\t\t2543,9\t
        """
        let rows = ParcelQuickEntry.parse(pasted)
        #expect(Self.cells(rows) == [["7", "12", "773,4", "Đồng Cao"], ["7", "13", "520,5", "Cửa Mẫu"], ["8", "", "1,250", "Bãi Mẫu"]])
        #expect(rows.map(\.note) == ["lúa 2 vụ", "", "Thiếu số thửa"])
        #expect(rows.map(\.unsure) == [false, false, true])

        // Cột xếp theo tiêu đề, kể cả tiêu đề của bảng trên đơn (thửa trước tờ, "Địa chỉ thửa đất" không phải số thửa).
        let form = """
        Số thứ tự;Thửa đất số (nếu có);Tờ bản đồ số (nếu có);Địa chỉ thửa đất;Diện tích (m²);Sử dụng vào mục đích
        (1);(2);(3);(4);(5);(6)
        1;12;7;Thôn Đồng Mẫu, Xã Mẫu Sơn;773,4;LUC
        """
        #expect(Self.cells(ParcelQuickEntry.parse(form)) == [["7", "12", "773,4", "Thôn Đồng Mẫu, Xã Mẫu Sơn"]])
        // Tiêu đề gõ bằng dấu cách không tách được cột: chỉ bỏ dòng tiêu đề.
        #expect(Self.cells(ParcelQuickEntry.parse("Số tờ  Số thửa  Diện tích\n7 12 773,4")) == [["7", "12", "773,4", ""]])
        #expect(Self.cells(ParcelQuickEntry.parse("tờ thửa dt\n7 12 773,4")) == [["7", "12", "773,4", ""]])
    }

    @Test func aLineMissingPartsStillComesOutMarkedUnsure() {
        func only(_ line: String) -> ParcelSlipRow { ParcelQuickEntry.parse(line)[0] }
        // Hai ô mà ô sau là số thập phân: thửa và diện tích, thiếu số tờ.
        var row = only("12 773,4")
        #expect([row.sheet, row.number, row.area] == ["", "12", "773,4"])
        #expect(row.unsure && row.note == "Thiếu số tờ")
        // Hai số nguyên: tờ và thửa, hay thửa và diện tích? Để người dùng xem lại.
        row = only("7 12")
        #expect([row.sheet, row.number, row.area] == ["7", "12", ""])
        #expect(row.unsure && row.note == "Thiếu diện tích")
        row = only("12")
        #expect([row.sheet, row.number, row.area] == ["", "12", ""])
        #expect(row.unsure && row.note == "Thiếu số tờ, diện tích")
        row = only("Đồng Cao")
        #expect(row.unsure)
        // Số tờ, số thửa không phải số: vẫn giữ chữ đã gõ, đánh dấu để xem lại.
        row = only("bảy 12 773,4")
        #expect([row.sheet, row.number, row.area] == ["bảy", "12", "773,4"])
        #expect(row.unsure && row.note == "Số tờ hoặc số thửa không đúng dạng số")
        #expect(ParcelQuickEntry.parse("7 12\n7 13 520").map(\.unsure) == [true, false])
    }

    @Test func aSlipRowBecomesAParcelOfTheForm() {
        let defaults = LandParcel(number: "x", sheet: "y", address: "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu", area: "z",
                                  landUse: "LUC", term: "50 năm", origin: "Nhà nước giao đất không thu tiền sử dụng đất")
        let row = ParcelSlipRow(sheet: "7", number: "12", area: "773,4", place: "Cửa Mẫu", note: "lúa", unsure: true)
        let plain = LandParcel(row: row, defaults: defaults)
        #expect([plain.number, plain.sheet, plain.area] == ["12", "7", "773,4"])
        #expect(plain.address == "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
        #expect([plain.landUse, plain.term, plain.origin] == ["LUC", "50 năm", "Nhà nước giao đất không thu tiền sử dụng đất"])
        // Ghép xứ đồng vào đầu địa chỉ khi được yêu cầu.
        #expect(LandParcel(row: row, defaults: defaults, placePrefix: true).address == "Xứ đồng Cửa Mẫu, Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
        var named = row
        named.place = "xứ đồng Cửa Mẫu"
        #expect(LandParcel(row: named, defaults: defaults, placePrefix: true).address == "xứ đồng Cửa Mẫu, Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
        #expect(LandParcel(row: row, placePrefix: true).address == "Xứ đồng Cửa Mẫu")
        named.place = "  "
        #expect(LandParcel(row: named, defaults: defaults, placePrefix: true).address == defaults.address)
        #expect(LandParcel(row: row).address == "")
        // Hàm khởi tạo cũ (không có `placePrefix`) vẫn còn nguyên tên cho nơi đang gọi nó.
        let old: (ParcelSlipRow, LandParcel) -> LandParcel = LandParcel.init(row:defaults:)
        #expect(old(row, defaults).address == defaults.address)
    }

    // MARK: Ảnh thử

    private static func bitmap(width: Int, height: Int, alpha: Bool = false) -> CGImage {
        let info = alpha ? CGImageAlphaInfo.premultipliedLast : CGImageAlphaInfo.noneSkipLast
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: info.rawValue)!
        if !alpha {
            c.setFillColor(CGColor(gray: 0.95, alpha: 1))
            c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        }
        // Vài nét mực, để ảnh không phải một màu.
        c.setStrokeColor(CGColor(red: 0.1, green: 0.1, blue: 0.5, alpha: 1))
        c.setLineWidth(CGFloat(max(width, height)) / 200)
        for step in 1...6 {
            let y = CGFloat(height) * CGFloat(step) / 7
            c.move(to: CGPoint(x: CGFloat(width) * 0.1, y: y))
            c.addLine(to: CGPoint(x: CGFloat(width) * 0.9, y: y + CGFloat(step) * 3))
        }
        c.strokePath()
        return c.makeImage()!
    }

    private static func encode(_ image: CGImage, as type: UTType, properties: [CFString: Any] = [:]) throws -> Data {
        let data = NSMutableData()
        let destination = try #require(CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(destination, image, properties as CFDictionary)
        try #require(CGImageDestinationFinalize(destination))
        return data as Data
    }

    private static func slip() throws -> Data { try encode(bitmap(width: 600, height: 800), as: .jpeg) }

    private static func facts(_ data: Data) throws -> (type: String, width: Int, height: Int, properties: [CFString: Any]) {
        let source = try #require(CGImageSourceCreateWithData(data as CFData, nil))
        let properties = try #require(CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any])
        return (try #require(CGImageSourceGetType(source) as String?), try #require(properties[kCGImagePropertyPixelWidth] as? Int),
                try #require(properties[kCGImagePropertyPixelHeight] as? Int), properties)
    }

    private static func json(_ request: URLRequest) throws -> [String: Any] {
        let body = try #require(request.httpBody)
        return try #require(try JSONSerialization.jsonObject(with: body) as? [String: Any])
    }

    private static func json(_ text: String) throws -> [String: Any] {
        try #require(try JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any])
    }

    /// Schema đúng luật "strict": mọi object đủ `required`, `additionalProperties: false`, không ràng buộc số hay độ dài.
    private static func checkSchema(_ schema: [String: Any]) throws {
        #expect(schema["type"] as? String == "object")
        #expect(schema["additionalProperties"] as? Bool == false)
        #expect(schema["required"] as? [String] == ["holder_name", "rows", "remarks"])
        let properties = try #require(schema["properties"] as? [String: [String: Any]])
        #expect(Set(properties.keys) == ["holder_name", "rows", "remarks"])
        #expect(properties["holder_name"]?["type"] as? String == "string")
        #expect(properties["remarks"]?["type"] as? String == "string")
        #expect(properties["rows"]?["type"] as? String == "array")
        let row = try #require(properties["rows"]?["items"] as? [String: Any])
        #expect(row["type"] as? String == "object")
        #expect(row["additionalProperties"] as? Bool == false)
        #expect(row["required"] as? [String] == ["sheet", "number", "area", "place", "note", "unsure"])
        let cells = try #require(row["properties"] as? [String: [String: Any]])
        #expect(cells.mapValues { $0["type"] as? String } == ["sheet": "string", "number": "string", "area": "string",
                                                               "place": "string", "note": "string", "unsure": "boolean"])
        let text = String(decoding: try JSONSerialization.data(withJSONObject: schema), as: UTF8.self)
        for banned in ["minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "pattern", "multipleOf"] {
            #expect(!text.contains(banned))
        }
    }

    // MARK: Nhà cung cấp

    @Test func eachProviderNamesItsCompanyModelsAndKeyPage() {
        #expect(ParcelSlipProvider.allCases == [.claude, .openAI, .grok])
        #expect(ParcelSlipProvider.allCases.map(\.rawValue) == ["claude", "openai", "grok"])
        #expect(ParcelSlipProvider.allCases.map(\.id) == ["claude", "openai", "grok"])
        #expect(ParcelSlipProvider.allCases.map(\.title) == ["Claude", "ChatGPT", "Grok"])
        #expect(ParcelSlipProvider.allCases.map(\.company) == ["Anthropic", "OpenAI", "xAI"])
        // Mặc định là loại rẻ của từng nhà; loại kỹ hơn để chuyển sang khi đọc chưa tốt.
        #expect(ParcelSlipProvider.allCases.map(\.defaultModel) == ["claude-haiku-5-5", "gpt-6-luna", "grok-4.3"])
        #expect(ParcelSlipProvider.allCases.map(\.strongerModel) == ["claude-sonnet-5-5", "gpt-6.1-terra", "grok-4.7"])
        #expect(ParcelSlipProvider.allCases.map(\.keyPage) == ["console.anthropic.com", "platform.openai.com", "console.x.ai"])
        #expect(ParcelSlipReader.model == "claude-haiku-5-5")
        #expect(ParcelSlipReader.model == ParcelSlipProvider.claude.defaultModel)
        #expect(ParcelSlipProvider(rawValue: "openai") == .openAI)
    }

    // MARK: Yêu cầu gửi Claude

    @Test func theClaudeRequestFollowsTheMessagesAPI() throws {
        let request = try ParcelSlipReader.request(image: try Self.slip(), apiKey: "  khoa-thu-claude\n")
        #expect(request.url?.absoluteString == "https://api.anthropic.com/v1/messages")
        #expect(request.httpMethod == "POST")
        #expect(request.timeoutInterval == 120)
        #expect(request.value(forHTTPHeaderField: "Content-Type") == "application/json")
        #expect(request.value(forHTTPHeaderField: "x-api-key") == "khoa-thu-claude")
        #expect(request.value(forHTTPHeaderField: "anthropic-version") == "2026-10-21")
        #expect(request.value(forHTTPHeaderField: "Authorization") == nil)

        let body = try Self.json(request)
        #expect(body["model"] as? String == "claude-haiku-5-5")
        #expect(body["max_tokens"] as? Int == 16000)
        #expect(body["thinking"] as? [String: String] == ["type": "adaptive"])
        let output = try #require(body["output_config"] as? [String: Any])
        #expect(Set(output.keys) == ["effort", "format"])
        #expect(output["effort"] as? String == "high")
        let format = try #require(output["format"] as? [String: Any])
        #expect(Set(format.keys) == ["type", "schema"])
        #expect(format["type"] as? String == "json_schema")
        try Self.checkSchema(try #require(format["schema"] as? [String: Any]))
        // Haiku 5.5 không có model dự phòng phía máy chủ: không gửi tham số lẫn header của tính năng đó.
        #expect(body["fallbacks"] == nil)
        #expect(request.value(forHTTPHeaderField: "anthropic-beta") == nil)
        // Không có tham số nào API bản này từ chối hay việc này không cần.
        #expect(Set(body.keys) == ["model", "max_tokens", "thinking", "output_config", "messages"])
        let raw = String(decoding: try #require(request.httpBody), as: UTF8.self)
        for banned in ["temperature", "top_p", "top_k", "budget_tokens", "tool_choice", "\"system\"", "\"assistant\"", "\"store\""] {
            #expect(!raw.contains(banned))
        }
        // Thứ tự khóa của schema là thứ tự model viết ra: các dòng trước, lời nhắn chung sau.
        let order = try ["\"holder_name\"", "\"rows\"", "\"sheet\"", "\"number\"", "\"area\"", "\"place\"", "\"note\"", "\"unsure\"", "\"remarks\""]
            .map { try #require(raw.range(of: $0)).lowerBound }
        #expect(order == order.sorted())

        let messages = try #require(body["messages"] as? [[String: Any]])
        #expect(messages.count == 1)
        #expect(messages[0]["role"] as? String == "user")
        let content = try #require(messages[0]["content"] as? [[String: Any]])
        #expect(content.map { $0["type"] as? String } == ["image", "text"])
        let source = try #require(content[0]["source"] as? [String: String])
        #expect(source["type"] == "base64")
        #expect(source["media_type"] == "image/jpeg")
        let data = try #require(source["data"])
        #expect(!data.contains("\n") && !data.contains("\r") && !data.contains(" "))
        let image = try #require(Data(base64Encoded: data))
        #expect(try Self.facts(image).type == UTType.jpeg.identifier)
        let text = try #require(content[1]["text"] as? String)
        #expect(text == ParcelSlipReader.instructions)
        #expect(text.contains("phiếu kê các thửa đất viết tay") && text.contains("unsure = true") && text.contains("Không bịa dòng"))
    }

    @Test func serverSideFallbackIsOnlyAskedOfModelsThatHaveIt() throws {
        for model in ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5"] {
            let request = try ParcelSlipReader.request(image: try Self.slip(), provider: .claude, apiKey: "k", model: model)
            let body = try Self.json(request)
            #expect(body["model"] as? String == model)
            #expect(body["fallbacks"] as? String == "default", "\(model)")
            #expect(request.value(forHTTPHeaderField: "anthropic-beta") == "server-side-fallback-2026-07-01", "\(model)")
            #expect(Set(body.keys) == ["model", "max_tokens", "thinking", "output_config", "fallbacks", "messages"])
            #expect(body["thinking"] as? [String: String] == ["type": "adaptive"])
        }
        for model in ["claude-haiku-5-5", "claude-opus-5", "claude-sonnet-5", "model-khac"] {
            let request = try ParcelSlipReader.request(image: try Self.slip(), provider: .claude, apiKey: "k", model: model)
            #expect(try Self.json(request)["fallbacks"] == nil, "\(model)")
            #expect(request.value(forHTTPHeaderField: "anthropic-beta") == nil, "\(model)")
        }
        // Model sonnet là loại "kỹ hơn" mà giao diện gợi ý: phải rơi vào nhánh có dự phòng.
        #expect(ParcelSlipProvider.claude.strongerModel.hasPrefix("claude-sonnet-5-5"))
    }

    @Test func theModelCanBeChosenAndFallsBackToTheDefault() throws {
        for provider in ParcelSlipProvider.allCases {
            let image = try Self.slip()
            func model(_ chosen: String?) throws -> String? {
                try Self.json(try ParcelSlipReader.request(image: image, provider: provider, apiKey: "k", model: chosen))["model"] as? String
            }
            #expect(try model(nil) == provider.defaultModel)
            #expect(try model("") == provider.defaultModel)
            #expect(try model("  \n") == provider.defaultModel)
            #expect(try model(provider.strongerModel) == provider.strongerModel)
            // Tên model người dùng gõ đi vào JSON an toàn, kể cả ký tự lạ.
            #expect(try model(" model \"thử\"\\1 ") == "model \"thử\"\\1")
        }
        // Hàm cũ không có nhà cung cấp là Claude với model mặc định.
        let old = try ParcelSlipReader.request(image: try Self.slip(), apiKey: "k")
        let new = try ParcelSlipReader.request(image: try Self.slip(), provider: .claude, apiKey: "k")
        #expect(old.url == new.url && old.allHTTPHeaderFields == new.allHTTPHeaderFields && old.httpBody == new.httpBody)
    }

    // MARK: Yêu cầu gửi OpenAI và xAI

    @Test func theOpenAIAndGrokRequestsFollowTheResponsesAPI() throws {
        let cases: [(ParcelSlipProvider, String, String, String)] = [
            (.openAI, "https://api.openai.com/v1/responses", "gpt-6-luna", "auto"),
            (.grok, "https://api.x.ai/v1/responses", "grok-4.3", "high"),
        ]
        for (provider, url, model, detail) in cases {
            let request = try ParcelSlipReader.request(image: try Self.slip(), provider: provider, apiKey: " khoa-thu ")
            #expect(request.url?.absoluteString == url)
            #expect(request.httpMethod == "POST")
            #expect(request.value(forHTTPHeaderField: "Content-Type") == "application/json")
            #expect(request.value(forHTTPHeaderField: "Authorization") == "Bearer khoa-thu")
            // Header của Anthropic không lẫn sang.
            for header in ["x-api-key", "anthropic-version", "anthropic-beta"] {
                #expect(request.value(forHTTPHeaderField: header) == nil)
            }
            let body = try Self.json(request)
            #expect(Set(body.keys) == ["model", "store", "input", "text"])
            #expect(body["model"] as? String == model)
            // Không cho nhà cung cấp giữ lại yêu cầu và trả lời: đây là giấy tờ của người dân.
            let store = try #require(body["store"] as? NSNumber)
            #expect(CFGetTypeID(store) == CFBooleanGetTypeID() && store.boolValue == false)
            let input = try #require(body["input"] as? [[String: Any]])
            #expect(input.count == 1)
            #expect(input[0]["role"] as? String == "user")
            let content = try #require(input[0]["content"] as? [[String: Any]])
            #expect(content.map { $0["type"] as? String } == ["input_text", "input_image"])
            #expect(content[0]["text"] as? String == ParcelSlipReader.instructions)
            #expect(Set(content[1].keys) == ["type", "image_url", "detail"])
            #expect(content[1]["detail"] as? String == detail)
            let link = try #require(content[1]["image_url"] as? String)
            #expect(link.hasPrefix("data:image/jpeg;base64,"))
            let image = try #require(Data(base64Encoded: String(link.dropFirst("data:image/jpeg;base64,".count))))
            #expect(try Self.facts(image).type == UTType.jpeg.identifier)
            let text = try #require(body["text"] as? [String: Any])
            #expect(Set(text.keys) == ["format"])
            let format = try #require(text["format"] as? [String: Any])
            #expect(Set(format.keys) == ["type", "name", "strict", "schema"])
            #expect(format["type"] as? String == "json_schema")
            #expect(format["name"] as? String == "phieu_ke_thua")
            let strict = try #require(format["strict"] as? NSNumber)
            #expect(CFGetTypeID(strict) == CFBooleanGetTypeID() && strict.boolValue)
            try Self.checkSchema(try #require(format["schema"] as? [String: Any]))
            let raw = String(decoding: try #require(request.httpBody), as: UTF8.self)
            for banned in ["reasoning", "max_output_tokens", "max_tokens", "temperature", "thinking", "output_config", "fallbacks", "\"messages\""] {
                #expect(!raw.contains(banned), "\(provider) \(banned)")
            }
        }
    }

    // MARK: Khóa và ảnh

    @Test func anEmptyKeyStopsBeforeAnythingIsBuilt() throws {
        for provider in ParcelSlipProvider.allCases {
            for key in ["", "   ", "\n\t"] {
                #expect(throws: ParcelSlipReader.Failure.missingKey) {
                    try ParcelSlipReader.request(image: Data("không phải ảnh".utf8), provider: provider, apiKey: key)
                }
            }
        }
        #expect(throws: ParcelSlipReader.Failure.missingKey) { try ParcelSlipReader.request(image: try Self.slip(), apiKey: "") }
    }

    @Test func thePhotoIsSentAsAnUprightJPEGNoLargerThanNeeded() throws {
        // Ảnh PNG lớn có nền trong suốt: thu về cạnh dài 2200, thành JPEG nền trắng.
        let large = try Self.encode(Self.bitmap(width: 3000, height: 4000, alpha: true), as: .png)
        var sent = try Self.facts(try ParcelSlipReader.jpeg(from: large))
        #expect(sent.type == UTType.jpeg.identifier)
        #expect(sent.width == 1650 && sent.height == 2200)
        #expect(sent.properties[kCGImagePropertyHasAlpha] as? Bool != true)
        let sentSource = try #require(CGImageSourceCreateWithData(try ParcelSlipReader.jpeg(from: large) as CFData, nil))
        let flat = try #require(CGImageSourceCreateImageAtIndex(sentSource, 0, nil))
        let corner = try #require(flat.cropping(to: CGRect(x: 0, y: 0, width: 1, height: 1))?.dataProvider?.data as Data?)
        #expect(corner.prefix(3).allSatisfy { $0 > 240 })

        // Ảnh HEIC của iPhone thành JPEG.
        let heic = try Self.encode(Self.bitmap(width: 1200, height: 900), as: .heic)
        #expect(try Self.facts(heic).type == UTType.heic.identifier)
        sent = try Self.facts(try ParcelSlipReader.jpeg(from: heic))
        #expect(sent.type == UTType.jpeg.identifier)
        #expect(sent.width == 1200 && sent.height == 900)

        // Ảnh chụp dọc ghi chiều trong EXIF: dựng lại đúng chiều, và thông tin kèm ảnh (nơi chụp) không đi theo.
        let turned = try Self.encode(Self.bitmap(width: 800, height: 600), as: .jpeg, properties: [
            kCGImagePropertyOrientation: 6,
            kCGImagePropertyGPSDictionary: [kCGImagePropertyGPSLatitude: 21.0, kCGImagePropertyGPSLatitudeRef: "N",
                                            kCGImagePropertyGPSLongitude: 106.0, kCGImagePropertyGPSLongitudeRef: "E"],
        ])
        #expect(try Self.facts(turned).properties[kCGImagePropertyGPSDictionary] != nil)
        sent = try Self.facts(try ParcelSlipReader.jpeg(from: turned))
        #expect(sent.width == 600 && sent.height == 800)
        #expect(sent.properties[kCGImagePropertyGPSDictionary] == nil)
        #expect((sent.properties[kCGImagePropertyOrientation] as? Int ?? 1) == 1)

        // Ảnh nhỏ không bị phóng to.
        sent = try Self.facts(try ParcelSlipReader.jpeg(from: try Self.slip()))
        #expect(sent.width == 600 && sent.height == 800)

        for bad in [Data(), Data("không phải ảnh".utf8), Data([0xff, 0xd8, 0xff])] {
            #expect(throws: ParcelSlipReader.Failure.unreadable("ảnh không mở được")) { try ParcelSlipReader.jpeg(from: bad) }
            #expect(throws: ParcelSlipReader.Failure.unreadable("ảnh không mở được")) {
                try ParcelSlipReader.request(image: bad, provider: .openAI, apiKey: "k")
            }
        }
    }

    // MARK: Trả lời của Claude

    private static let answer = """
    {"holder_name":" Nguyễn Văn Mẫu ","rows":[\
    {"sheet":"7","number":"12","area":"773,4","place":"Đồng Cao","note":"","unsure":false},\
    {"sheet":"7","number":"441","area":"1250,5","place":"Cửa\\nMẫu","note":"số thửa có thể là 444","unsure":true}],\
    "remarks":"Dòng 6 bị che một phần"}
    """

    private static func claude(_ content: [[String: Any]], stop: String = "end_turn", model: String = "claude-haiku-5-5") throws -> Data {
        try JSONSerialization.data(withJSONObject: [
            "id": "msg_thu", "type": "message", "role": "assistant", "model": model, "content": content, "stop_reason": stop,
            "usage": ["input_tokens": 1200, "output_tokens": 300],
        ] as [String: Any])
    }

    private static func check(_ reading: ParcelSlipReading) {
        #expect(reading.holderName == "Nguyễn Văn Mẫu")
        #expect(reading.remarks == "Dòng 6 bị che một phần")
        #expect(cells(reading.rows) == [["7", "12", "773,4", "Đồng Cao"], ["7", "441", "1250,5", "Cửa Mẫu"]])
        #expect(reading.rows.map(\.note) == ["", "số thửa có thể là 444"])
        #expect(reading.rows.map(\.unsure) == [false, true])
    }

    @Test func theClaudeAnswerIsTheTextBlockWhereverItSits() throws {
        // Khối thinking (rỗng) đứng trước khối text.
        let thinking: [String: Any] = ["type": "thinking", "thinking": "", "signature": "chu-ky-thu"]
        Self.check(try ParcelSlipReader.parse(status: 200, body: try Self.claude([thinking, ["type": "text", "text": Self.answer]])))
        // Model dự phòng trả lời thay: khối fallback đứng đầu.
        let fallback: [String: Any] = ["type": "fallback", "from": ["model": "claude-sonnet-5-5"], "to": ["model": "claude-sonnet-5"]]
        Self.check(try ParcelSlipReader.parse(provider: .claude, status: 200,
                                              body: try Self.claude([fallback, thinking, ["type": "text", "text": Self.answer]], model: "claude-sonnet-5")))
        // Chữ chia làm hai khối text thì ghép lại.
        let half = Self.answer.index(Self.answer.startIndex, offsetBy: 80)
        Self.check(try ParcelSlipReader.parse(status: 200, body: try Self.claude([
            ["type": "text", "text": String(Self.answer[..<half])], thinking, ["type": "text", "text": String(Self.answer[half...])],
        ])))
        // Phiếu không có dòng nào đọc được vẫn là một kết quả hợp lệ.
        let empty = try ParcelSlipReader.parse(status: 200, body: try Self.claude([["type": "text", "text": #"{"holder_name":"","rows":[],"remarks":"Ảnh không phải phiếu kê"}"#]]))
        #expect(empty == ParcelSlipReading(rows: [], holderName: "", remarks: "Ảnh không phải phiếu kê"))
    }

    @Test func aClaudeAnswerThatStoppedEarlyIsNotParsed() throws {
        // Từ chối: nội dung có gì cũng không đọc.
        #expect(throws: ParcelSlipReader.Failure.refused) {
            try ParcelSlipReader.parse(status: 200, body: try Self.claude([], stop: "refusal"))
        }
        #expect(throws: ParcelSlipReader.Failure.refused) {
            try ParcelSlipReader.parse(status: 200, body: try Self.claude([["type": "text", "text": Self.answer]], stop: "refusal"))
        }
        #expect(throws: ParcelSlipReader.Failure.unreadable("kết quả bị cắt")) {
            try ParcelSlipReader.parse(status: 200, body: try Self.claude([["type": "text", "text": String(Self.answer.prefix(90))]], stop: "max_tokens"))
        }
        // Chỉ có khối thinking, không có chữ.
        #expect(throws: ParcelSlipReader.Failure.unreadable("AI không trả lời gì")) {
            try ParcelSlipReader.parse(status: 200, body: try Self.claude([["type": "thinking", "thinking": "", "signature": "x"]]))
        }
        #expect(throws: ParcelSlipReader.Failure.unreadable("máy chủ trả lời trống")) { try ParcelSlipReader.parse(status: 200, body: Data()) }
        #expect(throws: ParcelSlipReader.Failure.unreadable("trả lời không đúng dạng")) {
            try ParcelSlipReader.parse(status: 200, body: Data("<html>cổng mạng</html>".utf8))
        }
    }

    @Test func anAnswerOffTheSchemaIsRejectedWhole() throws {
        let malformed = ParcelSlipReader.Failure.unreadable("kết quả không đúng dạng")
        let wrong = [
            "không phải JSON",
            #"["holder_name"]"#,
            // Thiếu khóa.
            #"{"rows":[],"remarks":""}"#,
            #"{"holder_name":"","rows":[]}"#,
            #"{"holder_name":"","remarks":""}"#,
            #"{"holder_name":"","rows":[{"sheet":"7","number":"12","area":"1","place":"","unsure":false}],"remarks":""}"#,
            // Sai kiểu.
            #"{"holder_name":"","rows":{},"remarks":""}"#,
            #"{"holder_name":"","rows":[{"sheet":7,"number":"12","area":"1","place":"","note":"","unsure":false}],"remarks":""}"#,
            #"{"holder_name":"","rows":[{"sheet":"7","number":"12","area":"1","place":"","note":"","unsure":1}],"remarks":""}"#,
            #"{"holder_name":"","rows":[{"sheet":"7","number":"12","area":"1","place":"","note":"","unsure":"true"}],"remarks":""}"#,
            #"{"holder_name":null,"rows":[],"remarks":""}"#,
        ]
        for text in wrong {
            #expect(throws: malformed, "\(text)") {
                try ParcelSlipReader.parse(status: 200, body: try Self.claude([["type": "text", "text": text]]))
            }
            #expect(throws: malformed, "\(text)") {
                try ParcelSlipReader.parse(provider: .openAI, status: 200, body: try Self.responses([Self.message(text)]))
            }
        }
    }

    private static func error(_ type: String, _ message: String) -> Data {
        Data(#"{"type":"error","error":{"type":"\#(type)","message":"\#(message)"},"request_id":"req_thu"}"#.utf8)
    }

    @Test func claudeHTTPErrorsBecomeFailuresTheUserCanActOn() {
        func failure(_ status: Int, _ body: Data) -> ParcelSlipReader.Failure? {
            do {
                _ = try ParcelSlipReader.parse(status: status, body: body)
                return nil
            } catch {
                return error as? ParcelSlipReader.Failure
            }
        }
        #expect(failure(401, Self.error("authentication_error", "invalid x-api-key")) == .rejectedKey)
        #expect(failure(403, Self.error("permission_error", "not allowed")) == .rejectedKey)
        #expect(failure(429, Self.error("rate_limit_error", "too many requests")) == .rateLimited)
        #expect(failure(529, Self.error("overloaded_error", "Overloaded")) == .rateLimited)
        #expect(failure(402, Self.error("billing_error", "billing problem")) == .outOfCredit("Anthropic"))
        #expect(failure(500, Self.error("api_error", "internal")) == .network("máy chủ Anthropic đang lỗi (500). Thử lại sau ít phút."))
        #expect(failure(503, Data()) == .network("máy chủ Anthropic đang lỗi (503). Thử lại sau ít phút."))
        // 4xx khác: đưa lời của máy chủ cho người dùng.
        #expect(failure(404, Self.error("not_found_error", "model: model-khac")) == .unreadable("model: model-khac"))
        #expect(failure(400, Self.error("invalid_request_error", "  max_tokens:\\n too large ")) == .unreadable("max_tokens: too large"))
        #expect(failure(413, Data("quá lớn".utf8)) == .unreadable("yêu cầu không được nhận (413)"))
        #expect(failure(400, Data()) == .unreadable("yêu cầu không được nhận (400)"))
        #expect(failure(302, Data()) == .unreadable("máy chủ trả lời lạ (302)"))
        // Trả lời đúng mà mã không phải 200 thì không coi là đọc được.
        #expect(failure(201, Data("{}".utf8)) == .unreadable("máy chủ trả lời lạ (201)"))
    }

    // MARK: Trả lời của OpenAI và xAI

    private static func message(_ text: String) -> [String: Any] {
        ["type": "message", "id": "msg_thu", "status": "completed", "role": "assistant",
         "content": [["type": "output_text", "text": text, "annotations": [Any]()] as [String: Any]]]
    }

    private static func responses(_ output: [[String: Any]], status: String = "completed") throws -> Data {
        try JSONSerialization.data(withJSONObject: [
            "id": "resp_thu", "object": "response", "status": status, "error": NSNull(), "model": "gpt-6-luna", "output": output,
            "usage": ["input_tokens": 1200, "output_tokens": 300],
        ] as [String: Any])
    }

    @Test func theResponsesAnswerIsTheOutputTextOfTheMessage() throws {
        let reasoning: [String: Any] = ["type": "reasoning", "id": "rs_thu", "summary": [Any]()]
        for provider in [ParcelSlipProvider.openAI, .grok] {
            // Phần tử reasoning đứng trước message.
            Self.check(try ParcelSlipReader.parse(provider: provider, status: 200, body: try Self.responses([reasoning, Self.message(Self.answer)])))
            // Chữ chia làm hai mục output_text thì ghép lại.
            let half = Self.answer.index(Self.answer.startIndex, offsetBy: 80)
            var split = Self.message(String(Self.answer[..<half]))
            split["content"] = [["type": "output_text", "text": String(Self.answer[..<half])], ["type": "output_text", "text": String(Self.answer[half...])]]
            Self.check(try ParcelSlipReader.parse(provider: provider, status: 200, body: try Self.responses([reasoning, split])))

            var refusal = Self.message("")
            refusal["content"] = [["type": "refusal", "refusal": "Tôi không thể giúp việc này."]]
            #expect(throws: ParcelSlipReader.Failure.refused) {
                try ParcelSlipReader.parse(provider: provider, status: 200, body: try Self.responses([reasoning, refusal]))
            }
            #expect(throws: ParcelSlipReader.Failure.unreadable("kết quả bị cắt")) {
                try ParcelSlipReader.parse(provider: provider, status: 200,
                                           body: try Self.responses([reasoning, Self.message(String(Self.answer.prefix(90)))], status: "incomplete"))
            }
            // Chỉ có reasoning, không có message.
            #expect(throws: ParcelSlipReader.Failure.unreadable("AI không trả lời gì")) {
                try ParcelSlipReader.parse(provider: provider, status: 200, body: try Self.responses([reasoning]))
            }
            #expect(throws: ParcelSlipReader.Failure.unreadable("máy chủ trả lời trống")) {
                try ParcelSlipReader.parse(provider: provider, status: 200, body: Data())
            }
            // Trả lời 200 mà mang lỗi (status "failed").
            let failed = Data(#"{"status":"failed","error":{"code":"server_error","message":"model gặp lỗi"},"output":[]}"#.utf8)
            #expect(throws: ParcelSlipReader.Failure.unreadable("model gặp lỗi")) {
                try ParcelSlipReader.parse(provider: provider, status: 200, body: failed)
            }
        }
        // Trả lời của nhà này không đọc nhầm theo kiểu của nhà kia.
        #expect(throws: ParcelSlipReader.Failure.unreadable("AI không trả lời gì")) {
            try ParcelSlipReader.parse(provider: .claude, status: 200, body: try Self.responses([Self.message(Self.answer)]))
        }
    }

    @Test func responsesHTTPErrorsTellQuotaFromRateLimit() {
        func failure(_ provider: ParcelSlipProvider, _ status: Int, _ body: String) -> ParcelSlipReader.Failure? {
            do {
                _ = try ParcelSlipReader.parse(provider: provider, status: status, body: Data(body.utf8))
                return nil
            } catch {
                return error as? ParcelSlipReader.Failure
            }
        }
        let key = #"{"error":{"message":"Incorrect API key provided: khoa***thu","type":"invalid_request_error","param":null,"code":"invalid_api_key"}}"#
        #expect(failure(.openAI, 401, key) == .rejectedKey)
        #expect(failure(.grok, 403, #"{"code":"permission","error":"khóa không có quyền"}"#) == .rejectedKey)
        // 429 thường: gọi quá nhanh.
        #expect(failure(.openAI, 429, #"{"error":{"message":"Rate limit reached","type":"requests","code":"rate_limit_exceeded"}}"#) == .rateLimited)
        #expect(failure(.grok, 429, "") == .rateLimited)
        // 429 vì hết tiền hay hết hạn mức chi tiêu: chờ không hết, phải nạp thêm.
        #expect(failure(.openAI, 429, #"{"error":{"message":"You exceeded your current quota","type":"insufficient_quota","code":"insufficient_quota"}}"#) == .outOfCredit("OpenAI"))
        #expect(failure(.grok, 429, #"{"error":{"message":"hết tiền","code":"credit_balance_exhausted"}}"#) == .outOfCredit("xAI"))
        #expect(failure(.grok, 429, #"{"code":"team_spend_limit_reached","error":"đã chạm hạn mức chi tiêu"}"#) == .outOfCredit("xAI"))
        #expect(failure(.openAI, 429, #"{"error":{"message":"x","type":"monthly_usage_limit_exceeded"}}"#) == .outOfCredit("OpenAI"))
        #expect(failure(.openAI, 402, "") == .outOfCredit("OpenAI"))
        #expect(failure(.openAI, 500, #"{"error":{"message":"server"}}"#) == .network("máy chủ OpenAI đang lỗi (500). Thử lại sau ít phút."))
        // 529 chỉ là "quá tải, chờ rồi thử lại" ở Anthropic; nơi khác là lỗi máy chủ.
        #expect(failure(.grok, 529, "") == .network("máy chủ xAI đang lỗi (529). Thử lại sau ít phút."))
        // 4xx khác: lời của máy chủ, `error` là object hoặc chuỗi.
        #expect(failure(.openAI, 404, #"{"error":{"message":"The model `model-khac` does not exist","type":"invalid_request_error","code":"model_not_found"}}"#)
            == .unreadable("The model `model-khac` does not exist"))
        #expect(failure(.grok, 400, #"{"code":"invalid_argument","error":"ảnh không hợp lệ"}"#) == .unreadable("ảnh không hợp lệ"))
        #expect(failure(.grok, 422, "") == .unreadable("yêu cầu không được nhận (422)"))
        #expect(failure(.openAI, 400, #"{"error":null}"#) == .unreadable("yêu cầu không được nhận (400)"))
    }

    // MARK: Đọc qua đường gửi giả

    private final class Wire: ParcelSlipTransport, @unchecked Sendable {
        private let lock = NSLock()
        private var sent: [URLRequest] = []
        private let reply: @Sendable (URLRequest) throws -> (Int, Data)

        init(_ reply: @escaping @Sendable (URLRequest) throws -> (Int, Data)) { self.reply = reply }

        var requests: [URLRequest] { lock.withLock { sent } }

        func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
            lock.withLock { sent.append(request) }
            let (status, body) = try reply(request)
            return (body, HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: "HTTP/1.1", headerFields: nil)!)
        }
    }

    @Test func readingSendsOneRequestAndReturnsTheRows() async throws {
        let image = try Self.slip()
        let claudeBody = try Self.claude([["type": "thinking", "thinking": "", "signature": "x"], ["type": "text", "text": Self.answer]])
        var wire = Wire { _ in (200, claudeBody) }
        // Hàm cũ: Claude.
        Self.check(try await ParcelSlipReader.read(image: image, apiKey: "khoa-claude", transport: wire))
        #expect(wire.requests.count == 1)
        #expect(wire.requests[0].url?.host == "api.anthropic.com")
        #expect(wire.requests[0].value(forHTTPHeaderField: "x-api-key") == "khoa-claude")
        #expect(try Self.json(wire.requests[0])["model"] as? String == "claude-haiku-5-5")

        let responsesBody = try Self.responses([["type": "reasoning", "id": "rs", "summary": [Any]()], Self.message(Self.answer)])
        for (provider, host) in [(ParcelSlipProvider.openAI, "api.openai.com"), (.grok, "api.x.ai")] {
            wire = Wire { _ in (200, responsesBody) }
            Self.check(try await ParcelSlipReader.read(image: image, provider: provider, apiKey: "khoa-rieng", model: provider.strongerModel, transport: wire))
            #expect(wire.requests.count == 1)
            #expect(wire.requests[0].url?.host == host)
            #expect(wire.requests[0].value(forHTTPHeaderField: "Authorization") == "Bearer khoa-rieng")
            #expect(try Self.json(wire.requests[0])["model"] as? String == provider.strongerModel)
        }
    }

    @Test func readingFailsWithoutTouchingTheNetworkWhenItCannotStart() async throws {
        let wire = Wire { _ in (200, Data()) }
        for provider in ParcelSlipProvider.allCases {
            await #expect(throws: ParcelSlipReader.Failure.missingKey) {
                try await ParcelSlipReader.read(image: try Self.slip(), provider: provider, apiKey: " ", transport: wire)
            }
            await #expect(throws: ParcelSlipReader.Failure.unreadable("ảnh không mở được")) {
                try await ParcelSlipReader.read(image: Data("không phải ảnh".utf8), provider: provider, apiKey: "k", transport: wire)
            }
        }
        await #expect(throws: ParcelSlipReader.Failure.missingKey) {
            try await ParcelSlipReader.read(image: try Self.slip(), apiKey: "", transport: wire)
        }
        #expect(wire.requests.isEmpty)
    }

    @Test func readingMapsServerAndNetworkTrouble() async throws {
        let image = try Self.slip()
        func failure(_ provider: ParcelSlipProvider = .claude, _ reply: @escaping @Sendable (URLRequest) throws -> (Int, Data)) async -> Error? {
            do {
                _ = try await ParcelSlipReader.read(image: image, provider: provider, apiKey: "k", transport: Wire(reply))
                return nil
            } catch {
                return error
            }
        }
        #expect(await failure { _ in (401, Self.error("authentication_error", "invalid x-api-key")) } as? ParcelSlipReader.Failure == .rejectedKey)
        #expect(await failure { _ in (429, Data()) } as? ParcelSlipReader.Failure == .rateLimited)
        #expect(await failure(.openAI) { _ in (429, Data(#"{"error":{"code":"insufficient_quota"}}"#.utf8)) } as? ParcelSlipReader.Failure == .outOfCredit("OpenAI"))
        let refusal = try Self.claude([], stop: "refusal")
        #expect(await failure { _ in (200, refusal) } as? ParcelSlipReader.Failure == .refused)
        // Lỗi mạng thành câu tiếng Việt làm được ngay.
        #expect(await failure { _ in throw URLError(.notConnectedToInternet) } as? ParcelSlipReader.Failure
            == .network("máy đang không có mạng. Kiểm tra mạng rồi thử lại."))
        #expect(await failure(.grok) { _ in throw URLError(.timedOut) } as? ParcelSlipReader.Failure == .network("chờ quá lâu chưa có trả lời. Thử lại."))
        #expect(await failure { _ in throw URLError(.cannotFindHost) } as? ParcelSlipReader.Failure
            == .network("không kết nối được tới máy chủ. Kiểm tra mạng rồi thử lại."))
        #expect(await failure { _ in throw URLError(.badServerResponse) } as? ParcelSlipReader.Failure == .network("lỗi mạng (-1011). Thử lại."))
        // Người dùng bấm Hủy: không phải lỗi để báo.
        #expect(await failure { _ in throw URLError(.cancelled) } is CancellationError)
        #expect(await failure { _ in throw CancellationError() } is CancellationError)
        // Đường gửi tự ném `Failure` thì giữ nguyên.
        #expect(await failure { _ in throw ParcelSlipReader.Failure.rateLimited } as? ParcelSlipReader.Failure == .rateLimited)
    }

    @Test func failureSentencesSayWhatToDo() {
        typealias Failure = ParcelSlipReader.Failure
        #expect(Failure.outOfCredit("OpenAI").errorDescription
            == "Tài khoản OpenAI hết hạn mức hoặc hết tiền. Nạp thêm hoặc đổi sang nhà cung cấp khác rồi thử lại.")
        #expect(Failure.unreadable("kết quả bị cắt").errorDescription == "Không đọc được kết quả của AI: kết quả bị cắt")
        #expect(Failure.network("lỗi mạng").errorDescription == "Không gọi được AI: lỗi mạng")
        // Câu riêng theo nhà cung cấp: khóa của nhà nào, tạo ở đâu.
        #expect(Failure.missingKey.message(for: .grok) == "Chưa có khóa API của Grok. Tạo khóa ở console.x.ai, nhập vào rồi thử lại.")
        #expect(Failure.rejectedKey.message(for: .openAI) == "Khóa API của ChatGPT không được chấp nhận. Kiểm tra lại khóa ở platform.openai.com.")
        #expect(Failure.refused.message(for: .claude) == "Claude từ chối đọc ảnh này. Gõ tay các dòng của phiếu hoặc thử nhà cung cấp khác.")
        #expect(Failure.rateLimited.message(for: .claude) == Failure.rateLimited.errorDescription)
        #expect(Failure.outOfCredit("xAI").message(for: .grok) == Failure.outOfCredit("xAI").errorDescription)
    }
}
