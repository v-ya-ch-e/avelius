import XCTest

@MainActor final class NavigationTests: XCTestCase {
  private func openMara(in app: XCUIApplication) {
    let row = app.buttons["learn-step-preview-mara"]
    for _ in 0..<8 {
      if row.exists && row.isHittable { break }
      app.scrollViews.firstMatch.swipeUp()
    }
    XCTAssertTrue(row.isHittable)
    row.tap()
    XCTAssertTrue(app.staticTexts["Before the call"].waitForExistence(timeout: 5))
  }

  private func swipeBack(in app: XCUIApplication) {
    let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.005, dy: 0.52))
    let end = app.coordinate(withNormalizedOffset: CGVector(dx: 0.83, dy: 0.52))
    start.press(forDuration: 0.07, thenDragTo: end)
  }

  func testBriefScrollBackAndSheetDismissal() {
    let app = XCUIApplication()
    app.launchArguments = ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityL"]
    app.launch()
    openMara(in: app)
    let back = app.navigationBars.buttons.firstMatch
    XCTAssertTrue(back.isHittable)
    let y = back.frame.midY
    let content = app.scrollViews.firstMatch
    let heading = app.staticTexts["Before the call"]
    let initial = heading.frame.midY
    content.swipeUp()
    XCTAssertTrue(back.isHittable)
    XCTAssertEqual(back.frame.midY, y, accuracy: 1)
    XCTAssertTrue(!heading.isHittable || heading.frame.midY < initial - 8)
    swipeBack(in: app)
    let account = app.buttons["Learner account"]
    XCTAssertTrue(account.waitForExistence(timeout: 4))
    account.tap()
    let close = app.buttons["Close"]
    XCTAssertTrue(close.waitForExistence(timeout: 4))
    let handle = app.staticTexts["Learner workspace"]
    let start = handle.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
    start.press(forDuration: 0.08, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.98)))
    XCTAssertTrue(account.waitForExistence(timeout: 4))
    XCTAssertFalse(close.exists)
  }

  func testSummaryBackGestureDoesNotReopenEndedCall() {
    let app = XCUIApplication()
    app.launch()
    openMara(in: app)
    app.buttons["Preview call"].tap()
    XCTAssertTrue(app.buttons["End call"].waitForExistence(timeout: 4))
    swipeBack(in: app)
    XCTAssertTrue(app.alerts.buttons["Keep talking"].waitForExistence(timeout: 4))
    app.alerts.buttons["Keep talking"].tap()
    XCTAssertTrue(app.buttons["Call details"].isHittable)
    app.buttons["End call"].tap()
    app.alerts.buttons["End call"].tap()
    XCTAssertTrue(app.staticTexts["Call summary"].waitForExistence(timeout: 4))
    XCTAssertTrue(app.navigationBars.buttons.firstMatch.isHittable)
    swipeBack(in: app)
    XCTAssertTrue(app.buttons["Learner account"].waitForExistence(timeout: 4))
    XCTAssertFalse(app.buttons["End call"].exists)
  }
}
