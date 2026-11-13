import ActivityKit
import SwiftUI
import WidgetKit

// Phần mở rộng SmartDocLiveActivity: chỉ vẽ Live Activity của app (Dynamic Island và màn khóa), không có widget màn hình
// chính. App gửi trạng thái qua `LiveJob`; chạm vào đảo hay thẻ trên màn khóa là mở app.

@main
struct SmartDocWidgets: WidgetBundle {
    var body: some Widget {
        JobLiveActivity()
    }
}

struct JobLiveActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: JobActivityAttributes.self) { context in
            JobLockScreenView(look: JobLook(context))
                .activitySystemActionForegroundColor(.primary)
        } dynamicIsland: { context in
            let look = JobLook(context)
            return DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    Label {
                        Text(look.title).lineLimit(1)
                    } icon: {
                        Image(systemName: look.symbol)
                    }
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(look.tint)
                    .padding(.leading, 6)
                    .dynamicIsland(verticalPlacement: .belowIfTooWide)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    JobCounter(look: look)
                        .font(.subheadline.weight(.semibold))
                        .padding(.trailing, 6)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    VStack(alignment: .leading, spacing: 6) {
                        Text(look.status)
                            .font(.headline)
                            .lineLimit(2)
                        if let line = look.secondLine {
                            Text(line)
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                                .lineLimit(1)
                        }
                        if let progress = look.progress {
                            ProgressView(value: progress).tint(look.tint)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 6)
                }
            } compactLeading: {
                Image(systemName: look.symbol)
                    .foregroundStyle(look.tint)
                    .accessibilityLabel(look.title)
            } compactTrailing: {
                JobCounter(look: look, compact: true)
                    .font(.caption.weight(.semibold))
            } minimal: {
                JobMinimal(look: look)
            }
            .keylineTint(look.tint)
        }
    }
}

/// Cách vẽ một trạng thái: việc đang chạy theo màu của việc; xong, hỏng, hay app đã ngừng giữa chừng (quá hạn) theo dấu chung.
struct JobLook {
    let kind: JobActivityAttributes.Kind
    let subject: String
    let startedAt: Date
    let stage: JobActivityAttributes.ContentState.Stage
    let status: String
    let detail: String?
    let progress: Double?
    let counter: String?
    /// App không còn cập nhật (bị iOS dừng khi chạy nền, hay bị tắt): nói thật là đang chờ, không giả vờ vẫn chạy.
    let stalled: Bool

    init(_ context: ActivityViewContext<JobActivityAttributes>) {
        let state = context.state
        kind = context.attributes.kind
        subject = context.attributes.subject
        startedAt = context.attributes.startedAt
        stage = state.stage
        stalled = state.stage == .running && context.isStale
        status = stalled ? "Đang chờ Bá Nin Quét" : state.status
        detail = stalled ? "Mở app để chạy tiếp" : state.detail
        progress = state.stage == .running && !stalled ? state.progress.map { min(max($0, 0), 1) } : nil
        counter = state.stage == .running && !stalled ? state.counter : nil
    }

    var title: String { kind.title }

    var symbol: String {
        if stalled { return "pause.circle.fill" }
        switch stage {
        case .running: return kind.symbol
        case .done: return "checkmark.circle.fill"
        case .failed: return "exclamationmark.triangle.fill"
        }
    }

    var tint: Color {
        if stalled { return .gray }
        switch stage {
        case .done: return .green
        case .failed: return .orange
        case .running:
            switch kind {
            case .sync: return .blue
            case .slip: return .purple
            case .drive: return .cyan
            case .export: return .mint
            case .print: return .indigo
            }
        }
    }

    /// Đang chạy mà không đo được tiến độ: đồng hồ đếm lên cho thấy việc vẫn đi.
    var showsTimer: Bool { stage == .running && !stalled && progress == nil && counter == nil }

    /// "Lô 13.11.26 · Hồ Sơ Scan/13/11/An Đức"
    var secondLine: String? {
        let parts = [subject, detail ?? ""].map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
        return parts.isEmpty ? nil : parts.joined(separator: " · ")
    }
}

/// Bên phải đảo và thẻ màn khóa: số đếm, vòng tiến độ, đồng hồ, hay dấu xong/hỏng.
struct JobCounter: View {
    let look: JobLook
    var compact = false

    var body: some View {
        if let counter = look.counter {
            Text(counter)
                .monospacedDigit()
                .foregroundStyle(look.tint)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
        } else if let progress = look.progress {
            // Đảo thu gọn không có chỗ cho thanh tiến độ: vòng tròn. Dạng mở rộng và màn khóa đã có thanh: ghi số.
            if compact {
                JobRing(progress: progress, tint: look.tint)
                    .frame(width: 16, height: 16)
                    .accessibilityLabel("\(Int((progress * 100).rounded()))%")
            } else {
                Text("\(Int((progress * 100).rounded()))%")
                    .monospacedDigit()
                    .foregroundStyle(look.tint)
            }
        } else if look.showsTimer {
            Text(timerInterval: look.startedAt...Date.distantFuture, countsDown: false)
                .monospacedDigit()
                .foregroundStyle(look.tint)
                .multilineTextAlignment(.trailing)
                .frame(maxWidth: compact ? 42 : 56, alignment: .trailing)
        } else if compact, look.stage != .running {
            // Bên trái đảo đã là dấu xong/hỏng: bên phải nói bằng chữ.
            Text(look.stage == .done ? "Xong" : "Lỗi")
                .foregroundStyle(look.tint)
        } else {
            Image(systemName: look.symbol).foregroundStyle(look.tint)
        }
    }
}

/// Đảo thu nhỏ nhất (khi có việc của app khác cùng lúc): vòng tiến độ quanh biểu tượng.
struct JobMinimal: View {
    let look: JobLook

    var body: some View {
        ZStack {
            if let progress = look.progress {
                JobRing(progress: progress, tint: look.tint)
            }
            Image(systemName: look.symbol)
                .font(.system(size: look.progress == nil ? 14 : 9, weight: .semibold))
                .foregroundStyle(look.tint)
        }
        .accessibilityLabel(look.title)
    }
}

struct JobRing: View {
    let progress: Double
    let tint: Color

    var body: some View {
        ZStack {
            Circle().stroke(tint.opacity(0.25), lineWidth: 2.5)
            Circle()
                .trim(from: 0, to: progress)
                .stroke(tint, style: StrokeStyle(lineWidth: 2.5, lineCap: .round))
                .rotationEffect(.degrees(-90))
        }
    }
}

/// Thẻ trên màn khóa (và trong banner khi máy không có Dynamic Island).
struct JobLockScreenView: View {
    let look: JobLook

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 12) {
                ZStack {
                    Circle().fill(look.tint.opacity(0.18))
                    Image(systemName: look.symbol)
                        .font(.title3.weight(.semibold))
                        .foregroundStyle(look.tint)
                }
                .frame(width: 44, height: 44)
                VStack(alignment: .leading, spacing: 2) {
                    Text(look.title)
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(.secondary)
                    Text(look.status)
                        .font(.headline)
                        .lineLimit(2)
                    if let line = look.secondLine {
                        // Xong hay hỏng thì dòng này là việc phải làm tiếp: để đủ hai dòng.
                        Text(line)
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                            .lineLimit(look.stage == .running ? 1 : 2)
                    }
                }
                Spacer(minLength: 8)
                if look.stage == .running && !look.stalled {
                    JobCounter(look: look)
                        .font(.title3.weight(.semibold))
                }
            }
            if let progress = look.progress {
                ProgressView(value: progress).tint(look.tint)
            }
        }
        .padding(16)
    }
}
