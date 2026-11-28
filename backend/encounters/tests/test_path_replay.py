from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from avelius_contracts.examples import example_v2
from sqlalchemy import delete

from app import attempts_v2
from app.db import transaction
from app.models_v2 import PathAttempt, PathReview, TranscriptSnapshot
from test_path_attempts import make_call, path_call, path_token


def test_replay_restores_only_previous_heard_dialogue_under_new_identity(path_call, monkeypatch):
    monkeypatch.setenv("AVELIUS_V2_REPLAY", "1")
    client, sub, pin = path_call
    headers, _, aid = make_call(path_call)
    admit = client.post(f"/v2/attempts/{aid}/join", headers=headers).json()
    binding = attempts_v2.redeem(aid, admit["ticket"])
    attempts_v2.mark_open(aid, binding.epoch, "fixture-"+aid)
    client.post(f"/v2/attempts/{aid}/end", headers=headers, json={"reason":"ended_by_student"})
    attempts_v2.mark_closed(aid, binding.epoch, True)

    def turn(speaker, text, start, *, delivery=None, prefix=None):
        return dict(id=str(uuid4()), speaker=speaker, text=text, start_ms=start, end_ms=start+10,
                    finality="final", delivery=delivery or ("captured" if speaker=="student" else "played"),
                    interrupted=delivery=="partial", verified_prefix_chars=len(text) if prefix is None else prefix)
    turns = [turn("student","How did your week go?",0), turn("patient","Usually. Unheard.",120,delivery="partial",prefix=8),
             turn("student","What changed on busy days?",240), turn("patient","A later reply",360)]
    moment_id = uuid4()
    review = example_v2("review")
    review["moments"] = [dict(id=str(moment_id), at_ms=240, type="clarification", title="A cue", explanation="Private coaching.",
                              turn_ids=[turns[1]["id"],turns[2]["id"]], excerpt={"turn_id":turns[2]["id"],"quote":turns[2]["text"]},
                              objective_id=review["objectives"][0]["objective_id"])]
    with transaction() as session:
        a = session.get(PathAttempt, aid, with_for_update=True)
        a.transcript_revision, a.review_status, a.transcript_status = 1, "available", "partial"
        session.add(TranscriptSnapshot(attempt_id=aid, revision=1, turns=turns))
        session.add(PathReview(attempt_id=aid, revision=1, content=review))
    href = f"/v2/attempts/{aid}/replays"
    body = {"moment_id":str(moment_id), "expected_revision":1}
    replay_headers = headers | {"Idempotency-Key":str(uuid4())}
    assert client.post(href, headers=path_token("other", paths=[pin.path_id]) | {"Idempotency-Key":str(uuid4())}, json=body).status_code == 404
    def request(_):
        res = client.post(href, headers=replay_headers, json=body)
        assert res.status_code == 201, res.text
        return res.json()["id"]
    with ThreadPoolExecutor(2) as pool:
        children = list(pool.map(request, range(2)))
    assert children[0] == children[1]
    other = client.post(href, headers=headers | {"Idempotency-Key":str(uuid4())}, json=body)
    assert other.status_code == 201 and other.json()["id"] != children[0]
    for cid in [children[0],other.json()["id"]]:
        with transaction() as session:
            child = session.get(PathAttempt,cid)
            assert child.pin == pin.model_dump(mode="json") and str(child.checkpoint_turn_id) == turns[2]["id"]
            assert [t["text"] for t in child.replay_history] == ["How did your week go?","Usually."]
            assert "coaching" not in str(child.replay_history)
    nested = client.post(f"/v2/attempts/{children[0]}/replays", headers=headers | {"Idempotency-Key":str(uuid4())}, json=body)
    assert nested.status_code == 403
    with transaction() as session:
        a = session.get(PathAttempt, aid)
        assert a.transcript_revision == 1 and a.review_status == "available"
        a.transcript_revision, a.review_status = 2,"preparing"
    assert client.post(href, headers=headers | {"Idempotency-Key":str(uuid4())}, json=body).status_code == 409
    assert request(None) == children[0]
    with transaction() as session:
        session.execute(delete(PathAttempt).where(PathAttempt.id == aid))
        assert session.get(PathAttempt, children[0]) is None
    assert client.post(href, headers=replay_headers, json=body).status_code == 404
