"""Merge only small edits to the existing sandbox greeting data, at the checked SHA."""
import json
import os
import time
import urllib.error
import urllib.request

REPO = "MomokaLiu/revmas-pr-audit-sandbox-20261204"
REPO_ID = 1483108959
AUDIT_APP = 6053957
ACTIONS_APP = 15368
AUDIT = "RevMas / authorization"
REQUIRED = {(AUDIT, AUDIT_APP), ("RevMas lint", ACTIONS_APP), ("RevMas tests", ACTIONS_APP)}


def api(path, data=None):
    url = "https://api.github.com/repos/" + REPO + path
    request = urllib.request.Request(url, method="GET" if data is None else "PUT", headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "User-Agent": "revmas-sandbox-low-risk-merge",
    }, data=None if data is None else json.dumps(data).encode())
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def eligible(pr):
    if pr["draft"] or pr["state"] != "open" or pr["base"]["ref"] != "main":
        return False
    if any((pr[side]["repo"] or {}).get("id") != REPO_ID for side in ("base", "head")):
        return False
    if pr["changed_files"] != 1 or pr["additions"] + pr["deletions"] > 20:
        return False
    base, head = pr["base"]["sha"], pr["head"]["sha"]
    files = api(f"/compare/{base}...{head}")["files"]
    if len(files) != 1 or (files[0]["status"], files[0]["filename"]) != ("modified", "examples/greeting.json"):
        return False
    tree = api(f"/git/trees/{pr['head']['sha']}?recursive=1")
    return not tree["truncated"] and any(
        entry["path"] == "examples/greeting.json" and entry["mode"] == "100644"
        for entry in tree["tree"]
    )


def protected():
    rules = api("/rules/branches/main")
    checks = { (check["context"], check.get("integration_id"))
               for rule in rules if rule["type"] == "required_status_checks"
               and rule["parameters"]["strict_required_status_checks_policy"]
               for check in rule["parameters"]["required_status_checks"] }
    return REQUIRED <= checks


def quality(head):
    runs = api(f"/actions/workflows/quality.yml/runs?event=pull_request&head_sha={head}")
    if not runs["workflow_runs"]:
        return "pending"
    run = max(runs["workflow_runs"], key=lambda r: r["id"])
    if run["head_sha"] != head or run["head_repository"]["id"] != REPO_ID:
        return "failure"
    if run["status"] != "completed":
        return "pending"
    if run["conclusion"] != "success":
        return "failure"
    jobs = api(f"/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs")["jobs"]
    outcomes = {job["name"]: job["conclusion"] for job in jobs}
    return "success" if all(outcomes.get(name) == "success" for name in ("RevMas lint", "RevMas tests")) else "failure"


def try_merge(number):
    pr = api(f"/pulls/{number}")
    if not eligible(pr):
        return False
    head, base = pr["head"]["sha"], pr["base"]["sha"]
    expected = f"revmas:{REPO.lower()}:{number}:{base}:{head}"
    audits = api(f"/commits/{head}/check-runs?app_id={AUDIT_APP}&filter=latest")
    audit = next((r for r in audits["check_runs"] if r["name"] == AUDIT and
                  r["app"]["id"] == AUDIT_APP and r["external_id"] == expected), None)
    if audit and audit["conclusion"] == "failure":
        return False
    ci = quality(head)
    if ci == "failure":
        return False
    if ci != "success" or not audit or audit["conclusion"] != "success" or pr["mergeable_state"] != "clean":
        return True
    if not protected():
        print("Required sandbox checks are not configured.")
        return False
    try:
        result = api(f"/pulls/{number}/merge", {"sha": head, "merge_method": "merge"})
    except urllib.error.HTTPError as exc:
        if exc.code in (405, 409):
            print(f"PR {number}: gate or head changed ({exc.code}).")
            return True
        raise
    if not result.get("merged"):
        raise RuntimeError(f"GitHub did not confirm merging PR {number}")
    print(f"Merged PR {number} at {head} into {result['sha']}.")
    return False


def main():
    if os.environ.get("GITHUB_REPOSITORY") != REPO:
        raise SystemExit("Unexpected repository")
    if not protected():
        print("Waiting for the three required checks to be configured.")
        return
    page, numbers = 1, []
    while True:
        batch = api(f"/pulls?state=open&base=main&per_page=100&page={page}")
        numbers.extend(pr["number"] for pr in batch)
        if len(batch) < 100:
            break
        page += 1
    for attempt in range(5):
        numbers = [number for number in numbers if try_merge(number)]
        if not numbers or attempt == 4:
            break
        time.sleep(15)


if __name__ == "__main__":
    main()
