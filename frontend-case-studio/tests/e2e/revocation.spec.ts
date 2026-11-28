import {expect, test} from "@playwright/test";
import {studioFixture, signIn} from "./fixture";
import {saved} from "../fixtures/studio";

test("a path lost during learner preview also removes the private builder behind it",async({page})=>{
  const fixture=studioFixture();
  await fixture.install(page);
  await page.goto("/");
  await signIn(page);
  const action=page.getByRole("button",{name:"Learner preview",exact:true});
  await expect(action).toBeVisible();
  await page.route(/\/paths\/[^/]+\/(draft|preview)(\?|$)/,route=>
    route.fulfill({status:404,json:{error:{code:"not_found",fields:[]}}}));
  await action.click();
  await expect(page.getByRole("link",{name:"Return to learning paths"})).toBeVisible();
  await expect(action).toHaveCount(0);
  await expect(page.getByRole("heading",{name:saved.draft.title})).toHaveCount(0);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
