import AVFoundation
import SmartDocCore
import SwiftUI
import VisionKit

/// Cài đặt › Đồng bộ với Mac: Mac đã ghép và lần đồng bộ gần nhất, Đồng bộ ngay, quét mã QR trên Mac để ghép (hay ghép
/// lại khi Mac đổi mã), Bỏ ghép. Chưa ghép thì chỉ có nút quét mã và lời chỉ chỗ tìm mã trên Mac.
struct PhoneSyncView: View {
    @ObservedObject private var sync = PhoneSync.shared
    @State private var scanning = false
    @State private var cameraBlocked = false
    @State private var confirmsUnpair = false

    var body: some View {
        Form {
            if let peer = sync.peer {
                statusSection(peer)
                actionSection
                Section {
                    Button(role: .destructive) { confirmsUnpair = true } label: {
                        Label("Bỏ ghép", systemImage: "minus.circle")
                    }
                }
            } else {
                pairSection
            }
        }
        .navigationTitle("Đồng bộ với Mac")
        .navigationBarTitleDisplayMode(.inline)
        .sheet(isPresented: $scanning) { PairScanSheet() }
        .confirmationDialog("Bỏ ghép với \(sync.peer?.name ?? "Mac")?", isPresented: $confirmsUnpair,
                            titleVisibility: .visible) {
            Button("Bỏ ghép", role: .destructive) { sync.unpair() }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text("Đơn và hồ sơ quét trên iPhone vẫn giữ nguyên. Ghép lại thì hai máy gộp lại, không xóa gì.")
        }
    }

    // MARK: Đã ghép

    private func statusSection(_ peer: FormSyncPeer) -> some View {
        Section {
            LabeledContent {
                if sync.syncing {
                    HStack(spacing: 6) {
                        ProgressView()
                        Text("Đang đồng bộ")
                    }
                } else {
                    Text(sync.lastSynced.map { "Lúc \(PhoneSync.time($0))" } ?? "Chưa đồng bộ")
                        .monospacedDigit()
                }
            } label: {
                Label(peer.name, systemImage: "desktopcomputer")
                    .lineLimit(1)
                    .truncationMode(.middle)
            }
            if let exchange = sync.lastExchange {
                LabeledContent("Đơn qua lại", value: Self.text(exchange))
                    .monospacedDigit()
            }
            if let problem = sync.problem {
                Label {
                    Text(problem.text).foregroundStyle(problem.action != nil ? Color.primary : Color.secondary)
                } icon: {
                    Image(systemName: problem.action != nil ? "exclamationmark.triangle.fill" : "wifi.slash")
                        .foregroundStyle(problem.action != nil ? Color.orange : Color.secondary)
                }
                .font(.callout)
            }
        } footer: {
            Text("Tự đồng bộ khi mở app và khi có thay đổi, lúc iPhone cùng Wi‑Fi với Mac. Lô đơn đồng bộ hai chiều. Lô quét: Mac là kho chính, iPhone chỉ giữ lô hôm nay; xóa trên iPhone chỉ xóa ở iPhone.")
        }
    }

    /// "Nhận 3 · gửi 1 hồ sơ · 10:30".
    static func text(_ exchange: PhoneSync.Exchange) -> String {
        var parts: [String] = []
        if exchange.received > 0 { parts.append("Nhận \(exchange.received)") }
        if exchange.sent > 0 { parts.append(parts.isEmpty ? "Gửi \(exchange.sent)" : "gửi \(exchange.sent)") }
        return parts.joined(separator: " · ") + " hồ sơ · \(PhoneSync.time(exchange.at))"
    }

    private var actionSection: some View {
        Section {
            Button { sync.request(.manual) } label: {
                Label("Đồng bộ ngay", systemImage: "arrow.triangle.2.circlepath")
            }
            .disabled(sync.syncing)
            scanButton
            if sync.problem?.isUnreachable == true {
                // Từ chối quyền Mạng cục bộ thì iOS không hỏi lại: chỉ bật được trong Cài đặt của iOS.
                Button(action: SettingsView.openSystemSettings) {
                    SettingsValueRow("Mạng cục bộ", symbol: "network", tint: .blue, leavesApp: true)
                }
                .accessibilityHint("Mở Cài đặt của iOS cho Bá Nin Quét")
            }
            if cameraBlocked { cameraRow }
        } footer: {
            if sync.problem?.isUnreachable == true {
                Text("Mac đang mở mà vẫn không thấy: bật Mạng cục bộ cho SmartDoc.")
            } else if cameraBlocked || !PairScanner.isSupported {
                Text("Ghép lại: " + Self.cameraAppHint.prefix(1).lowercased() + Self.cameraAppHint.dropFirst())
            }
        }
    }

    // MARK: Chưa ghép

    private var pairSection: some View {
        Section {
            scanButton
            if cameraBlocked { cameraRow }
        } footer: {
            Text("Trên Mac: mở Bá Nin Quét › Cài đặt › Đồng bộ để hiện mã QR. iPhone và Mac cùng Wi‑Fi."
                 + (cameraBlocked || !PairScanner.isSupported ? "\n\n" + Self.cameraAppHint : ""))
        }
    }

    /// Hiện khi không quét được ngay trong app (máy không hỗ trợ hay camera bị chặn), nên không mở đầu bằng "Hoặc".
    static let cameraAppHint = "Mở app Camera, hướng vào mã QR trên Mac rồi chạm vào SmartDoc."

    @ViewBuilder private var scanButton: some View {
        if PairScanner.isSupported {
            Button { Task { await startScan() } } label: {
                Label("Quét mã QR trên Mac", systemImage: "qrcode.viewfinder")
            }
        }
    }

    private var cameraRow: some View {
        Button(action: SettingsView.openSystemSettings) {
            SettingsValueRow("Camera", symbol: "camera.fill", tint: .gray, value: "Bị chặn", warning: "Camera bị chặn",
                             leavesApp: true)
        }
        .accessibilityHint("Mở Cài đặt của iOS cho Bá Nin Quét")
    }

    private func startScan() async {
        if AVCaptureDevice.authorizationStatus(for: .video) == .notDetermined {
            _ = await AVCaptureDevice.requestAccess(for: .video)
        }
        cameraBlocked = !PairScanner.isAvailable
        if !cameraBlocked { scanning = true }
    }
}

// MARK: - Quét mã QR

/// Camera quét mã QR ghép trên Mac. Mã không phải mã ghép của Bá Nin Quét thì nói ngay dưới khung, quét tiếp.
struct PairScanSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var wrong = false
    @State private var done = false

    var body: some View {
        NavigationStack {
            PairScanner(found: found)
                .ignoresSafeArea(edges: .bottom)
                .overlay(alignment: .bottom) {
                    Label(wrong ? "Không phải mã ghép của SmartDoc." : "Hướng camera vào mã QR trên Mac.",
                          systemImage: wrong ? "exclamationmark.triangle" : "qrcode")
                        .font(.callout)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 10)
                        .background(.regularMaterial, in: Capsule())
                        .padding(.bottom, 32)
                        .animation(.default, value: wrong)
                }
                .navigationTitle("Quét mã QR")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button { dismiss() } label: { Image(systemName: "xmark") }
                            .accessibilityLabel("Hủy")
                    }
                }
        }
    }

    private func found(_ text: String) {
        guard !done else { return }
        guard let url = URL(string: text.trimmingCharacters(in: .whitespacesAndNewlines)),
              PhoneSync.shared.pair(link: url) else {
            wrong = true
            return
        }
        done = true
        dismiss()
    }
}

extension PhoneSync {
    /// Ghép theo mã QR trên Mac (`smartdoc-sync://pair…`), quét trong app hay mở từ app Camera (`onOpenURL`): một chỗ cho
    /// cả hai đường. False khi không phải mã ghép của Bá Nin Quét, để nơi gọi tự báo theo cách của nó.
    @discardableResult
    func pair(link: URL) -> Bool {
        guard let peer = FormSyncPeer(pairURL: link) else { return false }
        pair(peer)
        return true
    }
}

/// `DataScannerViewController` chỉ đọc mã QR. Không có trên Simulator và iPhone cũ (`isSupported`); bị chặn camera thì
/// `isAvailable` là false.
struct PairScanner: UIViewControllerRepresentable {
    let found: (String) -> Void

    @MainActor static var isSupported: Bool { DataScannerViewController.isSupported }
    @MainActor static var isAvailable: Bool { DataScannerViewController.isAvailable }

    func makeCoordinator() -> Coordinator { Coordinator(found: found) }

    func makeUIViewController(context: Context) -> DataScannerViewController {
        let scanner = DataScannerViewController(recognizedDataTypes: [.barcode(symbologies: [.qr])], qualityLevel: .balanced,
                                                recognizesMultipleItems: false, isHighFrameRateTrackingEnabled: false,
                                                isHighlightingEnabled: true)
        scanner.delegate = context.coordinator
        return scanner
    }

    func updateUIViewController(_ scanner: DataScannerViewController, context: Context) {
        context.coordinator.found = found
        if !scanner.isScanning { try? scanner.startScanning() }
    }

    static func dismantleUIViewController(_ scanner: DataScannerViewController, coordinator: Coordinator) {
        scanner.stopScanning()
    }

    @MainActor
    final class Coordinator: NSObject, DataScannerViewControllerDelegate {
        var found: (String) -> Void

        init(found: @escaping (String) -> Void) {
            self.found = found
        }

        func dataScanner(_ dataScanner: DataScannerViewController, didAdd addedItems: [RecognizedItem],
                         allItems: [RecognizedItem]) {
            for item in addedItems {
                if case .barcode(let code) = item, let text = code.payloadStringValue {
                    found(text)
                    return
                }
            }
        }
    }
}
