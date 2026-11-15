import ActivityKit
import SwiftUI
import WidgetKit

// Phần mở rộng SmartDocLiveActivity: vẽ Live Activity của app (Dynamic Island và màn khóa) và hai điều khiển mở camera
// (`PhoneControls`), không có widget màn hình chính. App gửi trạng thái qua `LiveJob`; chạm vào đảo hay thẻ trên màn khóa
// là mở app ở đúng khu của việc (`Kind.link`).
//
// Kiểu "ly nước" (chốt 15/11/2026): tờ hồ sơ đầy dần theo tiến độ như ly nước, số file lớn, đồng hồ đếm ngược thời gian
// còn lại, hàng ô mỗi file một ô, nút mở app. Nền đảo đen tuyền; thẻ màn khóa kính mờ. Biểu tượng đậm trong ô 24 pt, chữ
// 13–15 pt, số đều cột; dạng mở rộng không quá 160 pt.

@main
struct SmartDocWidgets: WidgetBundle {
    var body: some Widget {
        JobLiveActivity()
        ScanControl()
        CardFormControl()
    }
}

struct JobLiveActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: JobActivityAttributes.self) { context in
            let look = JobLook(context)
            JobLockScreenView(look: look)
                .widgetURL(look.kind.link)
                .activityBackgroundTint(Color(white: 0.06).opacity(0.55))
                .activitySystemActionForegroundColor(.white)
                .environment(\.colorScheme, .dark)
        } dynamicIsland: { context in
            let look = JobLook(context)
            return DynamicIsland {
                // Hàng trên, hai bên camera: tờ hồ sơ đầy dần và đồng hồ. Dưới camera: tên việc, số file. Đáy: hàng ô từng
                // file (hay thanh tiến độ), nút mở app, nơi file vào.
                DynamicIslandExpandedRegion(.leading) {
                    JobDocFill(look: look, width: 46)
                        .padding(.leading, 8)
                        .padding(.top, 6)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    JobClock(look: look, size: 22, captioned: true)
                        .padding(.trailing, 8)
                        .padding(.top, 8)
                }
                DynamicIslandExpandedRegion(.center) {
                    JobHeadline(look: look)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.top, 2)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    // Đảo mở rộng cao tối đa 160 pt: nơi file vào chỉ hiện khi không có hàng ô / thanh tiến độ.
                    JobFooter(look: look, showsPlace: false)
                        .padding(.horizontal, 8)
                        .padding(.top, 4)
                }
            } compactLeading: {
                JobDocFill(look: look, width: 15)
                    .frame(width: 24, height: 24)
                    .accessibilityLabel(look.title)
            } compactTrailing: {
                JobClock(look: look, size: 15, captioned: false)
            } minimal: {
                JobDocFill(look: look, width: 16)
                    .accessibilityLabel(look.title)
            }
            .keylineTint(look.tint)
            .widgetURL(look.kind.link)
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
    let eta: Date?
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
        let live = state.stage == .running && !stalled
        progress = live ? state.progress.map { min(max($0, 0), 1) } : nil
        counter = live ? state.counter : nil
        eta = live ? state.eta : nil
    }

    var title: String { kind.title }

    var running: Bool { stage == .running && !stalled }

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

    /// "3/12" của app → (3, 12).
    private var tally: (done: Int, total: Int)? {
        guard let counter, let slash = counter.firstIndex(of: "/"),
              let done = Int(counter[..<slash].trimmingCharacters(in: .whitespaces)),
              let total = Int(counter[counter.index(after: slash)...].trimmingCharacters(in: .whitespaces)),
              total > 0 else { return nil }
        return (done, total)
    }

    /// Số file đã xong / tổng: theo tiến độ khi có (số đếm của app là file đang tải), không thì theo số đếm.
    var count: (done: Int, total: Int)? {
        guard let tally else { return nil }
        if let progress { return (min(Int((progress * Double(tally.total)).rounded(.down)), tally.total), tally.total) }
        return tally
    }

    var percent: Int? { progress.map { Int(($0 * 100).rounded()) } }

    /// Mực "nước" trong tờ hồ sơ: theo tiến độ khi đang chạy; xong, hỏng, chờ thì đầy để dấu trắng nổi lên.
    var level: Double {
        if !running { return 1 }
        if let progress { return progress }
        if let count { return Double(count.done) / Double(count.total) }
        return 0
    }

    /// Dấu giữa tờ hồ sơ: xong / hỏng / chờ; việc không đo được tiến độ thì là biểu tượng của việc.
    var mark: String? {
        if stalled { return "pause.fill" }
        switch stage {
        case .done: return "checkmark"
        case .failed: return "exclamationmark"
        case .running: return progress == nil && count == nil ? kind.symbol : nil
        }
    }

    /// "13.11.26 · Hồ Sơ Scan/13/11/An Đức"
    var secondLine: String? {
        let parts = [subject, detail ?? ""].map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
        return parts.isEmpty ? nil : parts.joined(separator: " · ")
    }
}

// MARK: - Tờ hồ sơ đầy dần

/// Tờ giấy góc phải trên gấp lại.
struct DocShape: Shape {
    func path(in rect: CGRect) -> Path {
        let fold = min(rect.width, rect.height) * 0.3
        let radius = min(rect.width, rect.height) * 0.14
        var path = Path()
        path.move(to: CGPoint(x: rect.minX + radius, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.maxX - fold, y: rect.minY))
        path.addLine(to: CGPoint(x: rect.maxX, y: rect.minY + fold))
        path.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY - radius))
        path.addQuadCurve(to: CGPoint(x: rect.maxX - radius, y: rect.maxY), control: CGPoint(x: rect.maxX, y: rect.maxY))
        path.addLine(to: CGPoint(x: rect.minX + radius, y: rect.maxY))
        path.addQuadCurve(to: CGPoint(x: rect.minX, y: rect.maxY - radius), control: CGPoint(x: rect.minX, y: rect.maxY))
        path.addLine(to: CGPoint(x: rect.minX, y: rect.minY + radius))
        path.addQuadCurve(to: CGPoint(x: rect.minX + radius, y: rect.minY), control: CGPoint(x: rect.minX, y: rect.minY))
        path.closeSubpath()
        return path
    }
}

/// Mặt nước dâng tới `level` (0…1), mép trên gợn sóng; đổi mực thì sóng dâng theo (hoạt ảnh của Live Activity).
struct WaveFill: Shape {
    var level: Double
    var phase: Double

    var animatableData: AnimatablePair<Double, Double> {
        get { AnimatablePair(level, phase) }
        set { level = newValue.first; phase = newValue.second }
    }

    func path(in rect: CGRect) -> Path {
        let amplitude = level <= 0.001 || level >= 0.999 ? 0 : min(rect.height * 0.05, 3)
        let top = rect.maxY - rect.height * level
        var path = Path()
        path.move(to: CGPoint(x: rect.minX, y: rect.maxY))
        let steps = 24
        for step in 0...steps {
            let t = Double(step) / Double(steps)
            path.addLine(to: CGPoint(x: rect.minX + rect.width * t, y: top + amplitude * sin(t * .pi * 3 + phase)))
        }
        path.addLine(to: CGPoint(x: rect.maxX, y: rect.maxY))
        path.closeSubpath()
        return path
    }
}

struct JobDocFill: View {
    let look: JobLook
    var width: CGFloat

    var body: some View {
        ZStack {
            DocShape().fill(look.tint.opacity(0.18))
            // Ba dòng chữ trên tờ giấy (tờ nhỏ ở dạng thu gọn thì thôi): nước dâng lên che dần.
            if width >= 30 {
                VStack(alignment: .leading, spacing: width * 0.11) {
                    ForEach([0.56, 0.42, 0.5], id: \.self) { part in
                        Capsule().fill(look.tint.opacity(0.45)).frame(width: width * part, height: max(2, width * 0.06))
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.leading, width * 0.18)
                .offset(y: -width * 0.02)
            }
            WaveFill(level: look.level, phase: look.level * 9)
                .fill(LinearGradient(colors: [look.tint.opacity(0.7), look.tint], startPoint: .top, endPoint: .bottom))
                .clipShape(DocShape())
            DocShape().stroke(look.tint, lineWidth: max(1.2, width * 0.045))
            if let mark = look.mark {
                Image(systemName: mark)
                    .font(.system(size: width * 0.44, weight: .heavy))
                    .foregroundStyle(look.running ? look.tint : .white)
                    .contentTransition(.symbolEffect(.replace))
            }
        }
        .frame(width: width, height: width * 1.24)
        .animation(.spring(duration: 0.8, bounce: 0.3), value: look.level)
        .accessibilityHidden(true)
    }
}

// MARK: - Chữ và số

/// Dưới camera: tên việc, số file lớn (hay phần trăm), dòng trạng thái.
struct JobHeadline: View {
    let look: JobLook

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(look.title)
                .font(.system(size: 13, weight: .semibold))
                .foregroundStyle(look.tint)
            if let count = look.count {
                HStack(alignment: .firstTextBaseline, spacing: 4) {
                    Text("\(count.done)")
                        .font(.system(size: 30, weight: .bold, design: .rounded))
                        .contentTransition(.numericText(value: Double(count.done)))
                    Text("/ \(count.total) file")
                        .font(.system(size: 15, weight: .semibold))
                        .foregroundStyle(.white.opacity(0.6))
                }
                .foregroundStyle(.white)
                .monospacedDigit()
                Text(look.status)
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(.white.opacity(0.6))
            } else if let percent = look.percent {
                Text("\(percent)%")
                    .font(.system(size: 30, weight: .bold, design: .rounded))
                    .monospacedDigit()
                    .foregroundStyle(.white)
                    .contentTransition(.numericText(value: Double(percent)))
                Text(look.status)
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(.white.opacity(0.6))
            } else {
                Text(look.status)
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundStyle(.white)
                    .padding(.top, 2)
            }
        }
        .lineLimit(1)
        .minimumScaleFactor(0.8)
    }
}

/// Đồng hồ: đếm ngược tới lúc dự kiến xong; chưa đoán được thì đếm lên từ lúc bắt đầu. Ở dạng thu gọn, khi không có đồng
/// hồ thì là số file, phần trăm hay chữ Xong / Lỗi / Chờ.
struct JobClock: View {
    let look: JobLook
    var size: CGFloat
    var captioned: Bool

    var body: some View {
        if captioned {
            if look.running {
                VStack(alignment: .trailing, spacing: 1) {
                    Text(look.eta == nil ? "ĐÃ CHẠY" : "CÒN LẠI")
                        .font(.system(size: 11, weight: .semibold))
                        .tracking(0.4)
                        .foregroundStyle(.white.opacity(0.55))
                        .fixedSize()
                    clock
                }
            }
        } else if look.eta != nil || (look.running && look.count == nil && look.percent == nil) {
            clock
        } else {
            Text(compactText)
                .font(.system(size: size, weight: .semibold))
                .monospacedDigit()
                .foregroundStyle(look.tint)
                .contentTransition(.numericText())
                .lineLimit(1)
                .minimumScaleFactor(0.6)
        }
    }

    private var clock: some View {
        Group {
            if let eta = look.eta {
                Text(timerInterval: Date()...max(eta, Date().addingTimeInterval(1)), countsDown: true)
            } else {
                Text(timerInterval: look.startedAt...Date.distantFuture, countsDown: false)
            }
        }
        .font(.system(size: size, weight: .semibold))
        .monospacedDigit()
        .foregroundStyle(look.tint)
        .multilineTextAlignment(.trailing)
        .frame(maxWidth: captioned ? 80 : 44, alignment: .trailing)
        .lineLimit(1)
        .minimumScaleFactor(0.6)
    }

    private var compactText: String {
        if look.stalled { return "Chờ" }
        switch look.stage {
        case .done: return "Xong"
        case .failed: return "Lỗi"
        case .running:
            if let count = look.count { return "\(count.done)/\(count.total)" }
            if let percent = look.percent { return "\(percent)%" }
            return ""
        }
    }
}

// MARK: - Hàng dưới

/// Hàng ô (mỗi file một ô, tới 24 file) hay thanh tiến độ, nút mở app, rồi nơi file vào / việc phải làm tiếp.
struct JobFooter: View {
    let look: JobLook
    var detailLines = 1
    /// Dòng nơi file vào dưới hàng ô (thẻ màn khóa); đảo mở rộng không đủ cao.
    var showsPlace = true

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 12) {
                if let count = look.count, count.total <= 24 {
                    JobCells(filled: look.running ? count.done : count.total, total: count.total, tint: look.tint,
                             live: look.running)
                } else if let progress = look.progress {
                    JobBar(progress: progress, tint: look.tint)
                } else if let line = look.secondLine {
                    Text(line)
                        .font(.system(size: 13, weight: .medium))
                        .foregroundStyle(.white.opacity(0.6))
                        .lineLimit(detailLines)
                        .frame(maxWidth: .infinity, alignment: .leading)
                } else {
                    Spacer(minLength: 0)
                }
                Link(destination: look.kind.link) {
                    Text(look.kind.openLabel)
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundStyle(.black)
                        .padding(.horizontal, 12)
                        .frame(height: 28)
                        .background(look.tint, in: Capsule())
                }
            }
            if showsPlace, look.count != nil || look.progress != nil, let line = look.secondLine {
                Text(line)
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(.white.opacity(0.6))
                    .lineLimit(detailLines)
            }
        }
    }
}

/// Mỗi file một ô: xong thì đặc màu, file đang tải nhạt màu, còn lại xám.
struct JobCells: View {
    let filled: Int
    let total: Int
    let tint: Color
    let live: Bool

    var body: some View {
        HStack(spacing: total > 16 ? 2 : 3) {
            ForEach(0..<total, id: \.self) { index in
                Capsule()
                    .fill(index < filled ? tint : index == filled && live ? tint.opacity(0.4) : .white.opacity(0.14))
                    .frame(height: 10)
            }
        }
        .frame(maxWidth: .infinity)
        .animation(.spring(duration: 0.6, bounce: 0.3), value: filled)
        .accessibilityElement()
        .accessibilityLabel("\(filled) trên \(total) file")
    }
}

/// Thanh tiến độ dày 8 pt, hai đầu tròn, khi không đếm được file.
struct JobBar: View {
    let progress: Double
    let tint: Color

    var body: some View {
        GeometryReader { proxy in
            ZStack(alignment: .leading) {
                Capsule().fill(.white.opacity(0.14))
                Capsule().fill(tint).frame(width: max(8, proxy.size.width * progress))
            }
        }
        .frame(height: 8)
        .frame(maxWidth: .infinity)
        .animation(.spring(duration: 0.6), value: progress)
        .accessibilityElement()
        .accessibilityLabel("Tiến độ")
        .accessibilityValue("\(Int((progress * 100).rounded()))%")
    }
}

// MARK: - Màn khóa

/// Thẻ trên màn khóa (và banner khi máy không có Dynamic Island): kính mờ, cùng bố cục với đảo mở rộng.
struct JobLockScreenView: View {
    let look: JobLook

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .top, spacing: 14) {
                JobDocFill(look: look, width: 48)
                JobHeadline(look: look)
                Spacer(minLength: 8)
                JobClock(look: look, size: 22, captioned: true)
            }
            // Xong hay hỏng thì dòng dưới là việc phải làm tiếp: để đủ hai dòng.
            JobFooter(look: look, detailLines: look.running ? 1 : 2)
        }
        .padding(16)
    }
}
