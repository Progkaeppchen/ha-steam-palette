"""Fill repository metadata locally after choosing an owner and accepting MIT."""
import argparse
import json
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("owner", help="GitHub user or organization")
parser.add_argument("--repo", default="ha-steam-palette")
parser.add_argument("--copyright-holder", required=True)
parser.add_argument("--accept-mit", action="store_true", required=True)
args = parser.parse_args()
if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", args.owner):
    parser.error("Invalid GitHub owner")
if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.repo) or args.repo in {".", ".."}:
    parser.error("Invalid repository name")
if not args.copyright_holder.strip() or "\n" in args.copyright_holder:
    parser.error("Invalid copyright holder")
root = Path(__file__).resolve().parents[1]
manifest = root / "custom_components/steam_palette/manifest.json"
data = json.loads(manifest.read_text())
url = f"https://github.com/{args.owner}/{args.repo}"
data.update(codeowners=[f"@{args.owner}"], documentation=url, issue_tracker=f"{url}/issues")
manifest.write_text(json.dumps(data, indent=2) + "\n")
license_file = root / "LICENSE"
license_text = license_file.read_text()
license_text = re.sub(r"(?m)^Copyright \(c\) 2026 .+$",
                      lambda _: f"Copyright (c) 2026 {args.copyright_holder}", license_text)
license_file.write_text(license_text)
print(f"Repository metadata set to {url}. Review files before uploading.")
