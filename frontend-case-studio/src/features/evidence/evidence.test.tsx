import {useState} from "react";
import {cleanup,fireEvent,render,screen,within,waitFor} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {afterEach,describe,expect,it,vi} from "vitest";
import {completed,corrected,correctedTranscript,publication,stats,transcript} from "../../../tests/fixtures/studio";
import {StudioError} from "@/lib/api";
import type {Detail} from "@/lib/contracts";
import {Evidence} from ".";
import type {EvidenceApi} from "./attempt";

const otherPub="00000000-0000-0000-0000-000000001901";
const nextAttempt="00000000-0000-0000-0000-000000001902";
const scope={pathId:publication.path_id,stepId:completed.attempt.step_id,publicationId:publication.publication_id};
function mockApi() {
  return {
    publications:vi.fn<EvidenceApi["publications"]>().mockResolvedValue([publication,{...publication,
      publication_id:otherPub,version_number:2,draft_revision:2}]),
    stats:vi.fn<EvidenceApi["stats"]>().mockImplementation(async s=>({...stats,
      publication_id:s.publicationId,attempt_count:s.publicationId===otherPub?0:1})),
    attempts:vi.fn<EvidenceApi["attempts"]>().mockImplementation(async (s,cursor)=>s.publicationId===otherPub ?
      {items:[],next_cursor:null} : cursor ? {items:[{...completed.attempt,id:nextAttempt}],next_cursor:null} :
        {items:[completed.attempt],next_cursor:"cursor-2"}),
    detail:vi.fn<EvidenceApi["detail"]>().mockResolvedValue(completed),
    transcript:vi.fn<EvidenceApi["transcript"]>().mockImplementation(async (_id,version)=>
      version===1?transcript:correctedTranscript),
    retryReview:vi.fn<EvidenceApi["retryReview"]>().mockResolvedValue(completed),
  };
}
function Harness({api,open=false}:{api:EvidenceApi;open?:boolean}) {
  const [pub,setPub] = useState(publication.publication_id);
  const [attempt,setAttempt] = useState<string|null>(open?completed.attempt.id:null);
  return <Evidence api={api} {...scope} publicationId={pub} attemptId={attempt}
    onSelect={(p,a)=>{setPub(p);setAttempt(a)}}/>;
}
afterEach(cleanup);
describe("publication evidence",()=>{
  it("reads independent cohorts and pages through their server cursors",async()=>{
    const user=userEvent.setup();
    const api=mockApi();
    render(<Harness api={api}/>);
    await user.click(await screen.findByRole("button",{name:"Next page"}));
    expect(await screen.findByRole("button",{name:"Open attempt "+nextAttempt})).toBeVisible();
    expect(api.attempts).toHaveBeenCalledWith(scope,"cursor-2",expect.anything());
    await user.click(screen.getByRole("button",{name:"Previous page"}));
    await screen.findByRole("button",{name:"Open attempt "+completed.attempt.id});
    await user.selectOptions(screen.getByLabelText("Publication"),otherPub);
    expect(await screen.findByText("No recorded attempts for this step in this publication.")).toBeVisible();
    expect(api.stats).toHaveBeenLastCalledWith({...scope,publicationId:otherPub},expect.anything());
    expect(screen.queryByRole("button",{name:"Next page"})).toBeNull();
  });
  it("opens neighboring turns, focuses a cited stable ID and drops old highlights on correction",async()=>{
    const user = userEvent.setup();
    const api = mockApi();
    const neighboring={...transcript.turns[0],id:nextAttempt,speaker:"patient" as const,
      text:"Usually.",verified_prefix_chars:8,delivery:"played" as const,start_ms:1200};
    api.transcript.mockResolvedValueOnce({...transcript,turns:[...transcript.turns,neighboring]});
    render(<Harness api={api}/>);
    await user.click(await screen.findByRole("button",{name:"Open attempt "+completed.attempt.id}));
    const quote=transcript.turns[0].text;
    const link=await screen.findByRole("link",{name:"“"+quote+"”"});
    await user.click(link);
    expect(document.activeElement?.id).toBe("turn-"+transcript.turns[0].id);
    expect(document.querySelector("mark")).toHaveTextContent(quote);
    expect(screen.getByText("Usually.")).toBeVisible();
    api.detail.mockResolvedValue(corrected);
    await user.click(screen.getByRole("button",{name:"Refresh evidence"}));
    expect(await screen.findByText("Could you repeat that?")).toBeVisible();
    expect(screen.queryByText(quote)).toBeNull();
    expect(document.querySelector("mark")).toBeNull();
    expect(screen.getByText("partial")).toBeVisible();
    expect(screen.getByText("Feedback is being prepared for this revision.")).toBeVisible();
    expect(api.stats.mock.calls.length).toBeGreaterThan(1);
  });
  it("withholds rating and quotation when the selected evidence is outside the verified prefix",async()=>{
    const api=mockApi();
    api.transcript.mockResolvedValue({...transcript,turns:transcript.turns.map(t=>({...t,verified_prefix_chars:4}))});
    render(<Harness api={api} open/>);
    expect(await screen.findByText("The feedback could not be verified against this transcript revision.")).toBeVisible();
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.queryByText("100%")).toBeNull();
    expect(screen.queryByText(transcript.turns[0].text)).toBeNull();
  });
  it("shows unavailable counts separately from a true zero or scope denial",async()=>{
    const user=userEvent.setup();
    const api=mockApi();
    api.stats.mockRejectedValueOnce(new StudioError(503));
    render(<Harness api={api}/>);
    expect(await screen.findByRole("alert")).toHaveTextContent("unavailable");
    expect(screen.queryByText("Recorded attempts",{selector:"dt"})).toBeNull();
    api.stats.mockRejectedValueOnce(new StudioError(404));
    await user.click(screen.getByRole("button",{name:"Retry"}));
    await waitFor(()=>expect(screen.getByRole("alert")).toHaveTextContent("unavailable to this workspace"));
    expect(screen.queryByRole("button",{name:"Open attempt "+completed.attempt.id})).toBeNull();
  });
  it("retries assessment for the originally selected failed attempt",async()=>{
    const user=userEvent.setup();
    const api=mockApi();
    const failed:Detail={...completed,attempt:{...completed.attempt,review_status:"failed"},review:null};
    api.detail.mockResolvedValueOnce(failed);
    render(<Harness api={api} open/>);
    await user.click(await screen.findByRole("button",{name:"Retry assessment"}));
    expect(api.retryReview).toHaveBeenCalledWith(scope,completed.attempt.id,expect.anything());
    expect(await screen.findByRole("link",{name:"“"+transcript.turns[0].text+"”"})).toBeVisible();
  });
  it("removes the displayed pin, quote and obsolete row on a scope loss during inspection",async()=>{
    const api=mockApi();
    render(<Harness api={api} open/>);
    await screen.findByRole("link");
    api.detail.mockRejectedValue(new StudioError(404));
    api.attempts.mockResolvedValue({items:[],next_cursor:null});
    fireEvent.focus(window);
    await screen.findByText("No recorded attempts for this step in this publication.");
    expect(screen.queryByText("Case ID")).toBeNull();
    expect(screen.queryByText(transcript.turns[0].text)).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });
  it("detects a correction on tab focus without activating the refresh control",async()=>{
    const api=mockApi();
    render(<Harness api={api} open/>);
    await screen.findByRole("link");
    api.detail.mockResolvedValue(corrected);
    fireEvent.focus(window);
    expect(await within(screen.getByLabelText("Assessment")).findByRole("status")).toHaveTextContent("being prepared");
    expect(await screen.findByText("Could you repeat that?")).toBeVisible();
    expect(screen.queryByRole("link")).toBeNull();
  });
});
