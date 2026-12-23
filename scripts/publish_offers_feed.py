"""Push the public offers to the `offers-feed` branch, only when they changed.

The branch holds a single commit: offers.json (fields used by readers of the
feed) and the logos it names. A push is the signal that offers moved.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRANCH = "offers-feed"
FIELDS = ("title", "company", "location", "kind", "family", "start", "start_month", "published", "date_label", "url", "logo")


def feed(snapshot):
    offers = sorted(({key: offer.get(key) or "" for key in FIELDS} for offer in snapshot["offers"]), key=lambda offer: offer["url"])
    return {"updated": snapshot["updated"], "offers": offers}


def render(data):
    rows = ",\n".join(json.dumps(offer, ensure_ascii=False) for offer in data["offers"])
    return '{"updated":' + json.dumps(data["updated"]) + ',"offers":[\n' + rows + "\n]}\n"


def git(*args, cwd=ROOT, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True, encoding="utf-8")


def current():
    if git("fetch", "--depth=1", "origin", BRANCH, check=False).returncode:
        return None
    shown = git("show", "FETCH_HEAD:offers.json", check=False)
    return json.loads(shown.stdout)["offers"] if not shown.returncode else None


def main(source):
    data = feed(json.loads(Path(source).read_text(encoding="utf-8")))
    if not data["offers"]:
        raise SystemExit("Empty snapshot: feed left unchanged")
    if data["offers"] == current():
        print("Offers unchanged: nothing pushed")
        return
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder)
        (target / "offers.json").write_text(render(data), encoding="utf-8", newline="\n")
        (target / "logos").mkdir()
        for name in sorted({Path(offer["logo"]).name for offer in data["offers"] if offer["logo"]}):
            logo = ROOT / "internships_project" / "assets" / "company_logos" / name
            if logo.is_file():
                shutil.copy(logo, target / "logos" / name)
        url = git("remote", "get-url", "origin").stdout.strip()
        if token := os.environ.get("GITHUB_TOKEN"):
            url = url.replace("https://", f"https://x-access-token:{token}@", 1)
        git("init", "-q", "-b", BRANCH, cwd=target)
        git("add", "-A", cwd=target)
        git("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
            "commit", "-q", "-m", f"Offers feed {data['updated']}", cwd=target)
        if git("push", "-q", "--force", url, f"HEAD:refs/heads/{BRANCH}", cwd=target, check=False).returncode:
            raise SystemExit("Feed push refused")
    print(f"Feed pushed: {len(data['offers'])} offers")


if __name__ == "__main__":
    main(sys.argv[1])
