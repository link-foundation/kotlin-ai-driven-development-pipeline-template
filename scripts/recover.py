"""Retry only confirmed hosted runner shortages, from trusted workflow_run code."""

import json
import os
import subprocess
from urllib.parse import quote, urlencode

SHORTAGE = "The job was not acquired by Runner of type hosted even after multiple attempts"
PATHS = {".github/workflows/ci.yml", ".github/workflows/maintenance.yml"}


def api(path, *args):
    data = subprocess.check_output(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}", *args])
    return json.loads(data or b"null")


def pages(path, field=None):
    for page in api(path, "--paginate", "--slurp"):
        yield from page[field] if field else page


def only_shortages(jobs):
    missing = set()
    verdict = False
    for job in jobs:
        result = job["conclusion"]
        if result in ("success", "skipped"):
            continue
        if result == "failure" and job["name"] == "quality / Pipeline Status":
            failed = [s["name"] for s in job["steps"] if s["conclusion"] != "success"]
            if verdict or failed != ["Check required results"]:
                return False
            verdict = True
            continue
        if (result not in ("cancelled", "abandoned") or job["steps"] != []
                or job["runner_name"] or job.get("runner_id") or "self-hosted" in job["labels"]):
            return False
        failures = [a["message"] for a in pages(f'check-runs/{job["id"]}/annotations')
                    if a["annotation_level"] == "failure"]
        if failures != [SHORTAGE]:
            return False
        missing.add(job["name"])
    return bool(missing) and (not verdict or any(n.startswith("quality / ") for n in missing))


def current(run):
    branch = run["head_branch"]
    if not branch or run["head_repository"]["full_name"] != os.environ["GITHUB_REPOSITORY"]:
        return False
    if run["event"] == "pull_request":
        if len(run["pull_requests"]) != 1:
            return False
        pr = api(f'pulls/{run["pull_requests"][0]["number"]}')
        if pr["state"] != "open" or pr["head"]["sha"] != run["head_sha"]:
            return False
    elif api("git/ref/heads/" + quote(branch))["object"]["sha"] != run["head_sha"]:
        return False
    query = urlencode(dict(branch=branch, per_page=100))
    runs = pages(f'actions/workflows/{run["workflow_id"]}/runs?{query}', "workflow_runs")
    for other in runs:
        if other["run_number"] > run["run_number"]:
            return False
        if other["id"] == run["id"]:
            return other["status"] == "completed" and other["run_attempt"] == run["run_attempt"]
    return False


def recover(run):
    attempt = run["run_attempt"]
    if (run["path"] not in PATHS or run["conclusion"] not in ("failure", "cancelled")
            or attempt not in (1, 2)):
        return
    path = f'actions/runs/{run["id"]}'
    if only_shortages(pages(f"{path}/attempts/{attempt}/jobs", "jobs")) and current(run):
        print(f"Retrying failed jobs in {path} after attempt {attempt}")
        api(f"{path}/rerun-failed-jobs", "--method", "POST")
    else:
        print("No isolated runner shortage on a current run.")


if __name__ == "__main__":
    with open(os.environ["GITHUB_EVENT_PATH"]) as event:
        recover(json.load(event)["workflow_run"])
