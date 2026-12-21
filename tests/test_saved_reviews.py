import json

from test_web import site


def post(site, path, data, cookie=""):
    return site.call(path, json.dumps(data).encode(), cookie, **{"Content-Type": "application/json"})


def checked(site, cookie):
    text = b"Mamman Khan v. State of Haryana, 2025 INSC 9999."
    status, body, headers = site.call("/check", text, cookie=cookie, Accept="application/json")
    assert status == 200
    return body, headers["X-Review-Proof"]


def test_opt_in_save_reopen_edit_search_export_and_delete(site):
    cookie = site.sign_in("junior@firm.in")
    snapshot, proof = checked(site, cookie)
    assert "No saved reviews yet" in site.call("/saved-reviews", cookie=cookie)[1]
    annotation = {"target": "finding", "index": 0, "decision": "unresolved", "note": "Check the SCR number"}
    baseline = {"hash": "a" * 64, "entries": [{"key": "key", "wording": "draft", "label": "case", "status": "verified"}]}
    code, body, _ = post(site, "/saved-reviews", {
        "title": "Haryana <appeal>", "snapshot": snapshot, "proof": proof, "reviews": [annotation], "baseline": baseline,
    }, cookie)
    assert code == 200
    identity = json.loads(body)
    location = "/saved-reviews/" + identity["id"]
    code, body, _ = site.call("/saved-reviews?q=haryana", cookie=cookie)
    assert code == 200 and "Haryana &lt;appeal&gt;" in body and "1 unresolved" in body
    assert f'{location}#pending">Resume pending review' in body
    assert f'{location}#compare">Compare a revision' in body
    assert "No saved reviews match" in site.call("/saved-reviews?q=irrelevant", cookie=cookie)[1]
    assert f'data-saved-review="{identity["id"]}"' in site.call(location, cookie=cookie)[1]
    loaded = json.loads(site.call(location + "/data", cookie=cookie)[1])
    assert loaded["reviews"] == [annotation] and loaded["baseline"] == baseline
    assert loaded["report"] == json.loads(snapshot)["report"]

    annotation["decision"] = "corrected"
    update = {**identity, "title": "Revised title", "reviews": [annotation]}
    assert post(site, "/saved-reviews", update, cookie)[0] == 200
    assert "changed in another tab" in post(site, "/saved-reviews", update, cookie)[1]
    final_list = site.call("/saved-reviews", cookie=cookie)[1]
    assert "No pending findings" in final_list
    assert "Resume pending review" not in final_list
    status, data, headers = site.call("/saved-reviews/export", cookie=cookie)
    assert status == 200 and headers["Content-Disposition"].startswith("attachment")
    assert json.loads(data)[0]["reviews"] == [annotation]
    assert site.call(location + "/delete", {}, cookie)[0] == 303
    assert site.call(location, cookie=cookie)[0] == 404


def test_saved_review_ownership_and_snapshot_validation(site):
    owner = site.sign_in("junior@firm.in")
    admin = site.sign_in("boss@firm.in")
    snapshot, proof = checked(site, owner)
    draft = {"title": "Private review", "snapshot": snapshot, "proof": proof, "reviews": []}
    assert post(site, "/saved-reviews", draft, admin)[0] == 400
    assert post(site, "/saved-reviews", {**draft, "snapshot": snapshot + " "}, owner)[0] == 400
    status, body, _ = post(site, "/saved-reviews", draft, owner)
    assert status == 200
    saved = json.loads(body)
    location = "/saved-reviews/" + saved["id"]
    assert site.call(location + "/data", cookie=admin)[0] == 404
    assert site.call(location + "/delete", {}, admin)[0] == 404
    assert post(site, "/saved-reviews", {**saved, "reviews": []}, admin)[0] == 404
    assert json.loads(site.call("/saved-reviews/export", cookie=admin)[1]) == []
    assert site.call("/saved-reviews/delete-all", {"confirm": "yes"}, admin)[0] == 303
    assert site.call(location, cookie=owner)[0] == 200
    assert site.call("/saved-reviews/delete-all", {}, owner)[0] == 400
    assert site.call("/saved-reviews/delete-all", {"confirm": "yes"}, owner)[0] == 303
    assert site.call(location, cookie=owner)[0] == 404


def test_corpus_snapshot_survives_save_reopen_and_account_export(site):
    cookie = site.sign_in("junior@firm.in")
    snapshot, proof = checked(site, cookie)
    payload = json.loads(snapshot)
    corpus_id = payload["report"]["corpus_sha256"]
    assert len(corpus_id) == 64
    assert f"Corpus snapshot: <code>{corpus_id[:12]}</code>" in payload["html"]
    baseline = {"hash": payload["report"]["doc_sha256"], "entries": [], "corpus_sha256": corpus_id}
    draft = {"title": "Snapshot test", "snapshot": snapshot, "proof": proof, "reviews": [], "baseline": baseline}
    assert post(site, "/saved-reviews", {**draft, "baseline": {**baseline, "corpus_sha256": "garbage"}}, cookie)[0] == 400
    status, body, _ = post(site, "/saved-reviews", draft, cookie)
    assert status == 200
    review_id = json.loads(body)["id"]
    reopened = json.loads(site.call(f"/saved-reviews/{review_id}/data", cookie=cookie)[1])
    assert reopened["report"]["corpus_sha256"] == corpus_id
    assert reopened["baseline"] == baseline
    exported = json.loads(site.call("/saved-reviews/export", cookie=cookie)[1])[0]
    assert exported["report"]["corpus_sha256"] == corpus_id
    assert exported["baseline"] == baseline


def test_rename_is_private_versioned_and_keeps_saved_content(site):
    owner = site.sign_in("junior@firm.in")
    other = site.sign_in("boss@firm.in")
    snapshot, proof = checked(site, owner)
    annotation = {"target": "finding", "index": 0, "decision": "unresolved", "note": "Fictional note"}
    status, body, _ = post(site, "/saved-reviews", {
        "title": "Before rename", "snapshot": snapshot, "proof": proof, "reviews": [annotation],
        "baseline": {"hash": "a" * 64, "entries": []},
    }, owner)
    assert status == 200
    saved = json.loads(body)
    path = "/saved-reviews/" + saved["id"]
    rename = path + "/rename"
    before = json.loads(site.call(path + "/data", cookie=owner)[1])
    form = {"title": '  After "<rename>"  ', "version": str(saved["version"])}
    assert site.call(rename, form)[0] == 401
    assert site.call(rename, form, other)[0] == 404
    assert site.call(rename, form, owner, **{"Sec-Fetch-Site": "cross-site"})[0] == 403
    for title in (" ", "a" * 121):
        assert site.call(rename, {**form, "title": title}, owner)[0] == 400
    assert site.call(rename, form, owner)[0] == 303
    assert site.call(rename, form, owner)[0] == 400
    assert post(site, "/saved-reviews", {**saved, "reviews": []}, owner)[0] == 400
    after = json.loads(site.call(path + "/data", cookie=owner)[1])
    assert after == {**before, "title": 'After "<rename>"', "version": saved["version"] + 1}
    assert "No saved reviews match" in site.call("/saved-reviews?q=Before+rename", cookie=owner)[1]
    assert "After &quot;&lt;rename&gt;&quot;" in site.call("/saved-reviews?q=After", cookie=owner)[1]
