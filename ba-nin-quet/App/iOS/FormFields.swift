import SmartDocCore
import SwiftUI

// Các mảnh ô nhập của đơn trên iPhone: ô có nhãn nhỏ phía trên, ô có danh sách gợi ý, ô mã loại đất.

/// Một ô nhập có nhãn nhỏ phía trên, để nhãn vẫn thấy khi ô đã có chữ.
struct FormLabeled<Content: View>: View {
    let label: String
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            content
        }
    }
}

/// Ô gõ có danh sách gợi ý: gõ tự do, hoặc chọn một câu có sẵn ở nút mũi tên. Chữ dài xuống dòng, tối đa ba dòng.
struct FormSuggestField: View {
    let title: String
    @Binding var text: String
    let choices: [String]

    var body: some View {
        HStack(spacing: 6) {
            TextField(title, text: $text, prompt: Text(""), axis: .vertical)
                .lineLimit(1...3)
            if !choices.isEmpty {
                Menu {
                    ForEach(choices, id: \.self) { choice in
                        Button(choice) { text = choice }
                    }
                } label: {
                    Image(systemName: "chevron.down.circle")
                        .imageScale(.large)
                }
                .accessibilityLabel("Chọn \(title.lowercased())")
            }
        }
    }
}

/// Ô mã loại đất của mẫu nông nghiệp: gõ mã ("LUC", "LUC+CLN") hoặc đánh dấu trong danh sách; nhiều mã ghép bằng dấu +.
struct FormLandUseField: View {
    @Binding var text: String
    let codes: [LandUseCode]
    /// Mã khác bản đồ: chữ màu cam.
    var flagged = false

    private var chosen: [String] {
        text.split(separator: "+").map { $0.trimmingCharacters(in: .whitespaces).uppercased() }.filter { !$0.isEmpty }
    }

    private func toggle(_ code: String) {
        var list = chosen
        if let index = list.firstIndex(of: code) { list.remove(at: index) } else { list.append(code) }
        text = list.joined(separator: "+")
    }

    var body: some View {
        HStack(spacing: 6) {
            TextField("Mã loại đất", text: $text, prompt: Text(""))
                .textInputAutocapitalization(.characters)
                .autocorrectionDisabled()
                .foregroundStyle(flagged ? Color.orange : Color.primary)
            if !codes.isEmpty {
                Menu {
                    ForEach(codes) { item in
                        Toggle("\(item.code) · \(item.name)",
                               isOn: Binding(get: { chosen.contains(item.code) }, set: { _ in toggle(item.code) }))
                    }
                } label: {
                    Image(systemName: "chevron.down.circle")
                        .imageScale(.large)
                }
                .accessibilityLabel("Chọn mã loại đất")
            }
        }
    }
}

/// Tiêu đề mục giữ đúng chữ hoa thường (danh sách nhóm của iOS mặc định viết hoa toàn bộ).
struct FormHeader: View {
    let text: String

    init(_ text: String) { self.text = text }

    var body: some View { Text(text).textCase(nil) }
}

/// Dấu ô có số khác bản đồ (chỉ biểu tượng): chạm thấy số của bản đồ, chọn là lấy.
struct FormMapMark: View {
    /// Số hay mã của bản đồ, viết như trên đơn.
    let value: String
    var unit = ""
    let label: String
    let take: () -> Void

    var body: some View {
        Menu {
            Button(action: take) {
                Label(unit.isEmpty ? value : "\(value) \(unit)", systemImage: "map")
            }
        } label: {
            Image(systemName: "map.fill")
                .foregroundStyle(Color.orange)
        }
        .accessibilityLabel(label)
    }
}

/// Dấu cảnh báo nhỏ (chỉ biểu tượng) cạnh ô còn thiếu.
struct FormWarningMark: View {
    let label: String
    var blocking = false

    var body: some View {
        Image(systemName: "exclamationmark.triangle.fill")
            .foregroundStyle(blocking ? Color.red : Color.orange)
            .accessibilityLabel(label)
    }
}
