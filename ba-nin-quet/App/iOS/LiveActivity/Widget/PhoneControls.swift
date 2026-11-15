import AppIntents
import SwiftUI
import WidgetKit

// Điều khiển của Trung tâm điều khiển, màn khóa và nút Tác vụ (iOS 18): chạm là mở app vào thẳng camera, như nút cam giữa
// thanh dưới. Intent ở `OpenIntents.swift` (chung app và phần mở rộng này).

struct ScanControl: ControlWidget {
    var body: some ControlWidgetConfiguration {
        StaticControlConfiguration(kind: "com.stephhoang.smartdoc.phone.control.scan") {
            ControlWidgetButton(action: ScanCaseIntent()) {
                Label("Quét hồ sơ", systemImage: "camera.fill")
            }
        }
        .displayName("Quét hồ sơ")
    }
}

struct CardFormControl: ControlWidget {
    var body: some ControlWidgetConfiguration {
        StaticControlConfiguration(kind: "com.stephhoang.smartdoc.phone.control.card-form") {
            ControlWidgetButton(action: CardFormIntent()) {
                Label("Đơn mới từ căn cước", systemImage: "person.text.rectangle")
            }
        }
        .displayName("Đơn mới từ căn cước")
    }
}
