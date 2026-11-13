import Combine
import SmartDocCore
import SwiftUI

// Đọc phiếu kê ở nền (người dùng 13/11/2026: "trong lúc chatgpt đang đọc tờ kê tôi có thể chụp căn cước đơn mới"). Sheet
// Đọc phiếu đóng lúc AI còn đang đọc (Đóng, hay Chụp đơn mới để chụp căn cước người kế tiếp), hay đóng khi có dòng đọc được
// mà chưa đưa vào đơn: lượt đọc không bị hủy, kết quả không bị bỏ. Bản sheet được giữ ở đây theo hồ sơ đơn, kết quả chờ ở
// đơn đó: dòng đơn có dấu (đang đọc, đã đọc xong, chưa đọc được), cột nhập của đơn có thanh trạng thái với nút Xem, quay lại
// đơn sau khi rời nó để chụp người kế tiếp là sheet tự mở với kết quả để đối chiếu rồi đưa vào. Chỉ trong bộ nhớ: thoát app
// là bỏ, như một sheet đang mở.

@MainActor
final class LandFormSlipJobs: ObservableObject {
    static let shared = LandFormSlipJobs()

    enum State: Equatable {
        case reading
        /// Đọc xong; số dòng chờ đưa vào đơn.
        case done(Int)
        /// Không đọc được (mạng, khóa, AI không thấy dòng nào): mở sheet để đọc lại hay chụp lại.
        case failed

        var finished: Bool { self != .reading }
    }

    /// Trạng thái của từng hồ sơ đơn có phiếu đọc ở nền. Dòng đơn và cột nhập theo dõi cái này.
    @Published private(set) var states: [UUID: State] = [:]
    /// Hồ sơ có kết quả mà người dùng chưa xem: về khi sheet đã đóng, hay để lại khi rời sheet sang người kế tiếp. Mở lại
    /// đơn đó là sheet tự mở.
    @Published private(set) var unseen: Set<UUID> = []
    private var models: [UUID: LandFormSlipModel] = [:]
    private var watchers: [UUID: AnyCancellable] = [:]

    func state(_ caseID: UUID) -> State? { states[caseID] }

    /// Bản sheet đang giữ của một đơn, vẫn để ở nền.
    func model(_ caseID: UUID) -> LandFormSlipModel? { models[caseID] }

    /// Kết quả (hay lỗi) đã có mà người dùng chưa xem: cột nhập của đơn mở sheet ngay khi hiện ra.
    func waitsToBeSeen(_ caseID: UUID) -> Bool { unseen.contains(caseID) && states[caseID]?.finished == true }

    /// Sheet Đọc phiếu của hồ sơ `caseID` đóng: giữ bản sheet khi AI còn đang đọc, hay khi có dòng đọc được mà chưa đưa vào
    /// đơn. `unseen`: người dùng rời sheet để chụp người kế tiếp, quay lại đơn là sheet tự mở. Trả về đã giữ hay không; không
    /// giữ thì nơi gọi hủy lượt đọc như trước.
    @discardableResult
    func park(_ model: LandFormSlipModel, caseID: UUID, unseen: Bool = false) -> Bool {
        guard model.image != nil, model.delivered == 0, model.isReading || !model.rows.isEmpty else { return false }
        if models[caseID] !== model {
            drop(caseID)
            models[caseID] = model
            states[caseID] = Self.state(model.phase, rows: model.rows.count)
            // `$phase` báo trước khi gán, kèm giá trị mới; các dòng đã gán trước pha (`finish`).
            watchers[caseID] = model.$phase.dropFirst().sink { [weak self, weak model] phase in
                guard let self, let model else { return }
                self.update(caseID, phase: phase, rows: model.rows.count)
            }
        }
        if unseen { self.unseen.insert(caseID) }
        return true
    }

    private static func state(_ phase: LandFormSlipModel.Phase, rows: Int) -> State {
        switch phase {
        case .reading: return .reading
        case .failed: return .failed
        case .idle, .done: return rows > 0 ? .done(rows) : .failed
        }
    }

    private func update(_ caseID: UUID, phase: LandFormSlipModel.Phase, rows: Int) {
        guard let before = states[caseID] else { return }
        // Lượt đọc bị hủy, không còn gì để giữ.
        if phase == .idle, rows == 0 {
            states[caseID] = nil
            unseen.remove(caseID)
            models[caseID] = nil
            // Không hủy theo dõi ngay trong lần báo của chính nó.
            let watcher = watchers.removeValue(forKey: caseID)
            Task { @MainActor in _ = watcher }
            return
        }
        let after = Self.state(phase, rows: rows)
        states[caseID] = after
        // Đọc xong khi sheet đã đóng: người dùng chưa thấy kết quả.
        if before == .reading, after.finished { unseen.insert(caseID) }
    }

    /// Lấy bản sheet ra để hiện lại (cột nhập mở sheet, ảnh điện thoại mới cho đơn này): thôi giữ ở nền.
    func take(_ caseID: UUID) -> LandFormSlipModel? {
        guard let model = models.removeValue(forKey: caseID) else { return nil }
        watchers[caseID] = nil
        states[caseID] = nil
        unseen.remove(caseID)
        return model
    }

    /// Bỏ phiếu đọc ở nền của một đơn: hủy lượt đang đọc, bỏ kết quả chưa đưa vào.
    func drop(_ caseID: UUID) {
        take(caseID)?.cancel()
    }
}
