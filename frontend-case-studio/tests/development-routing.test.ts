import { PHASE_DEVELOPMENT_SERVER, PHASE_PRODUCTION_BUILD } from "next/constants";
import { getRewrittenUrl, isRewrite, unstable_getResponseFromNextConfig } from "next/experimental/testing/server";
import { expect, it } from "vitest";
import config from "../next.config";

function localRequest(path: string) {
  return unstable_getResponseFromNextConfig({
    url: "http://127.0.0.1:3000" + path,
    nextConfig: config(PHASE_DEVELOPMENT_SERVER),
  });
}

it.each(["register", "login", "session", "logout"])("keeps Studio account %s off the production proxy", async (action) => {
  const response = await localRequest("/v2/auth/studio/" + action);
  expect(isRewrite(response)).toBe(false);
});

it.each(["/v2/studio/paths", "/v2/attempts/example/transcript?revision=1"])(
  "preserves development workspace requests to %s",
  async (path) => {
    const response = await localRequest(path);
    expect(getRewrittenUrl(response)).toBe("https://doubleu.team" + path);
  },
);

it("keeps the local HTTPS link out of the production export", () => {
  const production = config(PHASE_PRODUCTION_BUILD);
  expect(production.output).toBe("export");
  expect(production.env?.NEXT_PUBLIC_STUDIO_LOCAL_ACCOUNT_URL).toBeUndefined();
  expect(production.rewrites).toBeUndefined();
});
