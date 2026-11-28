import type {Reporter, TestCase, TestResult} from "@playwright/test/reporter";

export default class StudioServiceReporter implements Reporter {
  onTestEnd(test:TestCase, result:TestResult) {
    const entries = result.annotations.filter(a=>a.type==="gate" || a.type==="proof");
    console.log([result.status,test.title,...entries.map(a=>a.description)].join(" · "));
  }
  onError() { console.error("Studio service harness could not complete."); }
}
