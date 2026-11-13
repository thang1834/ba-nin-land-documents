import Testing
@testable import SmartDocCore

@Suite struct CasePagerTests {
    private func step(_ kind: DocumentKind, _ index: Int, by delta: Int, gcn: Int = 2, gt: Int = 2) -> CasePosition? {
        CasePager.step(from: CasePosition(kind: kind, index: index), by: delta, gcnCount: gcn, gtCount: gt)
    }

    @Test func movesWithinTheKind() {
        #expect(step(.gcn, 0, by: 1) == CasePosition(kind: .gcn, index: 1))
        #expect(step(.gt, 1, by: -1) == CasePosition(kind: .gt, index: 0))
    }

    @Test func lastGCNPageContinuesIntoGT() { #expect(step(.gcn, 1, by: 1) == CasePosition(kind: .gt, index: 0)) }
    @Test func firstGTPageGoesBackToLastGCNPage() { #expect(step(.gt, 0, by: -1) == CasePosition(kind: .gcn, index: 1)) }

    @Test func stopsAtTheEnds() {
        #expect(step(.gcn, 0, by: -1) == nil)
        #expect(step(.gt, 1, by: 1) == nil)
        #expect(step(.gt, 1, by: 0) == nil)
    }

    @Test func skipsAKindWithoutPages() {
        #expect(step(.gcn, 1, by: 1, gt: 0) == nil)
        #expect(step(.gt, 0, by: -1, gcn: 0) == nil)
        #expect(step(.gcn, 0, by: 1, gcn: 0) == CasePosition(kind: .gt, index: 0))
    }
}

@Suite struct PageKeyTests {
    private func decide(_ key: UInt16, modifiers: Bool = false, active: Bool = true, typing: Bool = false, inList: Bool = false) -> PageKey.Decision {
        PageKey.decide(keyCode: key, hasModifiers: modifiers, windowActive: active, isEnteringText: typing, inList: inList)
    }

    @Test func allFourArrowsTurnPages() {
        #expect(decide(ShutterKey.leftArrowKeyCode) == .previous)
        #expect(decide(PageKey.upArrowKeyCode) == .previous)
        #expect(decide(ShutterKey.rightArrowKeyCode) == .next)
        #expect(decide(PageKey.downArrowKeyCode) == .next)
    }

    @Test func listKeepsUpAndDownButNotLeftAndRight() {
        #expect(decide(PageKey.upArrowKeyCode, inList: true) == .pass)
        #expect(decide(PageKey.downArrowKeyCode, inList: true) == .pass)
        #expect(decide(ShutterKey.leftArrowKeyCode, inList: true) == .previous)
        #expect(decide(ShutterKey.rightArrowKeyCode, inList: true) == .next)
    }

    @Test func typingModifiersAndOtherWindowsPass() {
        #expect(decide(ShutterKey.rightArrowKeyCode, typing: true) == .pass)
        #expect(decide(ShutterKey.rightArrowKeyCode, modifiers: true) == .pass)
        #expect(decide(ShutterKey.rightArrowKeyCode, active: false) == .pass)
        #expect(decide(36) == .pass)
    }
}
