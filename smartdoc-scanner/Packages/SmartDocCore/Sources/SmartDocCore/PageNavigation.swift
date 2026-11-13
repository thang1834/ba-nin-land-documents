import Foundation

/// Vị trí trang khi xem liền một hồ sơ: hết GCN là sang GT, như lật một tập giấy.
public struct CasePosition: Equatable, Sendable {
    public var kind: DocumentKind
    public var index: Int

    public init(kind: DocumentKind, index: Int) {
        self.kind = kind
        self.index = index
    }
}

public enum CasePager {
    /// Trang cách `position` một bước (`delta` ±1) khi đọc GCN rồi GT; nil khi đã ở đầu hay cuối hồ sơ.
    /// Loại giấy không có trang được bỏ qua, nên tab GCN rỗng bấm sang là tới GT.
    public static func step(from position: CasePosition, by delta: Int, gcnCount: Int, gtCount: Int) -> CasePosition? {
        guard delta != 0 else { return nil }
        let count = position.kind == .gcn ? gcnCount : gtCount
        let next = position.index + delta
        if next >= 0, next < count { return CasePosition(kind: position.kind, index: next) }
        if delta > 0, position.kind == .gcn, gtCount > 0 { return CasePosition(kind: .gt, index: 0) }
        if delta < 0, position.kind == .gt, gcnCount > 0 { return CasePosition(kind: .gcn, index: gcnCount - 1) }
        return nil
    }
}

/// Phím mũi tên lật trang ở cửa sổ chính. Tách khỏi AppKit để kiểm được mọi nhánh.
public enum PageKey {
    public static let upArrowKeyCode: UInt16 = 126
    public static let downArrowKeyCode: UInt16 = 125

    public enum Decision: Equatable, Sendable {
        case previous
        case next
        case pass
    }

    /// `inList`: danh sách hồ sơ đang nhận phím, lên/xuống của nó là đổi hồ sơ nên để yên; trái/phải vẫn lật trang.
    /// Giữ phím lật tiếp, nên không chặn phím lặp.
    public static func decide(keyCode: UInt16, hasModifiers: Bool, windowActive: Bool, isEnteringText: Bool, inList: Bool) -> Decision {
        guard windowActive, !isEnteringText, !hasModifiers else { return .pass }
        switch keyCode {
        case ShutterKey.leftArrowKeyCode: return .previous
        case ShutterKey.rightArrowKeyCode: return .next
        case upArrowKeyCode where !inList: return .previous
        case downArrowKeyCode where !inList: return .next
        default: return .pass
        }
    }
}
