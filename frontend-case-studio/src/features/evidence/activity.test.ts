import {createElement} from "react";
import {renderToStaticMarkup} from "react-dom/server";
import {expect, it} from "vitest";
import type {Stats} from "@/lib/contracts";
import {ActivitySummary} from "./activity";

const empty: Stats = {
  path_id: "00000000-0000-4000-8000-000000000001",
  publication_id: "00000000-0000-4000-8000-000000000002",
  step_id: "00000000-0000-4000-8000-000000000003",
  attempt_count: 0,
  in_progress: 0,
  ended_by_student: 0,
  objectives_completed: 0,
  interrupted: 0,
  failed_to_start: 0,
  objectives: [],
};

it("draws proportional outcome segments and keeps authoritative counts in the legend", () => {
  const html = renderToStaticMarkup(createElement(ActivitySummary, {stats: {
    ...empty, attempt_count: 4, ended_by_student: 1, objectives_completed: 2, interrupted: 1,
  }}));
  expect(html).toContain("var(--activity-ended) 0%, var(--activity-ended) 25%");
  expect(html).toContain("var(--activity-automatic) 25%, var(--activity-automatic) 75%");
  expect(html).toContain("var(--activity-interrupted) 75%, var(--activity-interrupted) 100%");
  expect(html).toContain("Ended automatically</dt><dd>2</dd>");
  expect(html).toContain("Failed to start</dt><dd>0</dd>");
});

it("shows a neutral zero ring and keeps objective counts in a closed disclosure", () => {
  const html = renderToStaticMarkup(createElement(ActivitySummary, {stats: {
    ...empty, objectives: [{
      objective_id: "00000000-0000-4000-8000-000000000004", label: "Invite the patient's story",
      demonstrated: 0, assessable: 0, cannot_assess: 0, awaiting_or_failed_review: 0,
    }],
  }}));
  expect(html).not.toContain("conic-gradient");
  expect(html).toContain("<strong>0</strong><span>Recorded attempts</span>");
  expect(html).toMatch(/<details[^>]*><summary>Objective coverage/);
  expect(html).not.toMatch(/<details[^>]*\sopen/);
});
