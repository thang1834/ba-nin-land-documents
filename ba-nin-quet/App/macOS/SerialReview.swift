import AppKit
import SmartDocCore
import SwiftUI

/// Đúng bìa và đúng đề xuất đang đối chiếu. Đổi hồ sơ, thay hay xoay bìa, hoặc có đề xuất mới đều là đích khác.
struct SerialReviewTarget: Identifiable, Equatable {
    let batchID: UUID
    let caseID: UUID
    let cover: PageRecord
    let gcnVersion: Int
    let suggestion: Serial?

    var id: UUID { caseID }

    /// Chỉ dùng vùng của lần đọc này khi nó nói về đúng đề xuất đang lưu, trên đúng file và độ xoay của bìa.
    /// Lần đọc mới có thể ra số khác đề xuất: vùng đó là vùng của số khác, không được đem ra đối chiếu.
    func gate(_ reading: SerialReading, file: URL) -> (region: SerialRegion?, fallback: SerialReviewFallback?) {
        guard let suggestion else { return (nil, .noSuggestion) }
        guard let region = reading.region, region.file == file, region.rotation == cover.rotation else { return (nil, .noUniqueRegion) }
        guard region.serial == suggestion else { return (nil, .otherSerial(region.serial)) }
        return (region, nil)
    }
}

/// Vì sao hiện cả bìa thay vì vùng seri.
enum SerialReviewFallback: Equatable {
    case noSuggestion, noUniqueRegion, otherSerial(Serial)

    var message: String {
        switch self {
        case .noSuggestion: return "Chưa có đề xuất seri"
        case .noUniqueRegion: return "Không xác định được đúng một vị trí seri trên bìa"
        case .otherSerial(let serial): return "Lần đọc này ra \(serial.description), khác đề xuất đang lưu"
        }
    }
}

struct SerialReviewOutput {
    /// Bìa đúng chiều đang xem, sau khi áp độ xoay của trang.
    let cover: CGImage
    let crop: CGImage?
    let fallback: SerialReviewFallback?
}

enum SerialReviewFailure: Error, Equatable {
    case unreadableCover
}

extension AppModel {
    /// Đích đối chiếu của hồ sơ đang chọn. Nil khi không có bìa, hoặc tên đã chốt.
    var serialReviewTarget: SerialReviewTarget? {
        // Hồ sơ đơn không có bìa hay số seri để đối chiếu.
        guard let batch = currentBatch, let record = currentCase, record.form == nil, let cover = record.gcnPages.first,
              record.serialStatus == .suggested || record.serialStatus == .missing else { return nil }
        return SerialReviewTarget(batchID: batch.id, caseID: record.id, cover: cover, gcnVersion: record.gcnVersion, suggestion: record.suggestion)
    }

    /// Chỉ đọc, không ghi gì vào lô. Đọc ảnh và OCR ngoài luồng chính; hủy thì dừng trước bước OCR.
    /// Trả nil khi đã bị hủy hoặc đích không còn là đích hiện tại, để kết quả cũ không bao giờ hiện lên.
    func serialReview(of target: SerialReviewTarget) async -> Result<SerialReviewOutput, SerialReviewFailure>? {
        let url = await store.pageURL(batchID: target.batchID, page: target.cover)
        let work = Task.detached(priority: .userInitiated) { () -> Result<SerialReviewOutput, SerialReviewFailure>? in
            guard let image = ImageTools.loadImage(url: url, maxEdge: 3400),
                  let cover = ImageTools.rotated(image, degrees: target.cover.rotation) else { return .failure(.unreadableCover) }
            guard target.suggestion != nil else { return .success(SerialReviewOutput(cover: cover, crop: nil, fallback: .noSuggestion)) }
            guard !Task.isCancelled else { return nil }
            let reading = SerialReader().read(files: [url], rotation: target.cover.rotation)
            let gate = target.gate(reading, file: url)
            let crop = gate.region?.crop(from: cover)
            return .success(SerialReviewOutput(cover: cover, crop: crop, fallback: gate.fallback ?? (crop == nil ? .noUniqueRegion : nil)))
        }
        let result = await withTaskCancellationHandler { await work.value } onCancel: { work.cancel() }
        guard !Task.isCancelled, serialReviewTarget == target else { return nil }
        return result
    }
}

/// Đối chiếu số seri với bìa GCN. Không đổi tên hay lưu gì, trừ khi bấm Xác nhận (khi có `confirm`).
struct SerialReviewSheet: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss
    let target: SerialReviewTarget
    /// Xác nhận đúng số đề xuất đang đối chiếu, ngay trong bảng (Enter): khỏi Đóng rồi bấm Xác nhận ở hàng tên. Nil khi ô
    /// seri đang có số khác đề xuất hay tên không chờ xác nhận: bảng chỉ để xem.
    var confirm: (() -> Void)? = nil

    private enum Load {
        case loading
        case failed
        case ready(SerialReviewOutput)
    }

    private enum Shown: Hashable {
        case region, cover
    }

    @State private var load = Load.loading
    @State private var attempt = 0
    @State private var shown = Shown.region
    @State private var actualSize = false

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Đối chiếu seri").font(.headline)
            Text(target.suggestion.map { "Đề xuất: \($0.description)" } ?? "Chưa có đề xuất")
                .font(.title3.monospaced())
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            HStack {
                Spacer()
                Button("Đóng") { dismiss() }
                    .keyboardShortcut(.cancelAction)
                if let confirm {
                    Button("Xác nhận") {
                        confirm()
                        dismiss()
                    }
                    .keyboardShortcut(.defaultAction)
                    // Chỉ khi đã thấy bìa: chưa mở được bìa thì chưa có gì để đối chiếu.
                    .disabled(!coverShown)
                }
            }
        }
        .padding(16)
        .frame(width: 760, height: 620)
        .task(id: attempt) {
            load = .loading
            switch await model.serialReview(of: target) {
            case .success(let output): load = .ready(output)
            case .failure: load = .failed
            case nil: break
            }
        }
    }

    private var coverShown: Bool {
        if case .ready = load { return true }
        return false
    }

    @ViewBuilder private var content: some View {
        switch load {
        case .loading:
            ProgressView("Đang đọc bìa GCN…")
        case .failed:
            ContentUnavailableView {
                Label("Không mở được bìa GCN", systemImage: "exclamationmark.triangle")
            } description: {
                Text("File bìa bị thiếu hoặc hỏng. Hãy thử lại, nếu vẫn lỗi thì dùng Quét lại trang.")
            } actions: {
                Button("Thử lại") { attempt += 1 }
            }
        case .ready(let output):
            ready(output)
        }
    }

    @ViewBuilder private func ready(_ output: SerialReviewOutput) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                if output.crop != nil {
                    Picker("", selection: $shown) {
                        Text("Vùng seri").tag(Shown.region)
                        Text("Toàn bìa").tag(Shown.cover)
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .frame(width: 220)
                }
                Spacer()
                if output.crop == nil || shown == .cover {
                    Toggle("Kích thước thật", isOn: $actualSize)
                }
            }
            if let fallback = output.fallback {
                Label(fallback.message, systemImage: "info.circle").font(.callout).foregroundStyle(.secondary)
            }
            if let crop = output.crop, shown == .region {
                Image(crop, scale: 1, label: Text("Vùng seri trên bìa"))
                    .resizable()
                    .interpolation(.high)
                    .scaledToFit()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else if actualSize {
                ScrollView([.horizontal, .vertical]) {
                    Image(output.cover, scale: 1, label: Text("Toàn bìa GCN"))
                }
            } else {
                Image(output.cover, scale: 1, label: Text("Toàn bìa GCN"))
                    .resizable()
                    .interpolation(.high)
                    .scaledToFit()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
    }
}
