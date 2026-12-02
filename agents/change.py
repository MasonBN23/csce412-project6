
import argparse
import difflib
import json
import os
import urllib.request
from pathlib import Path

from agents.run import emit, pipeline_agent, testing_agent

parser = argparse.ArgumentParser()
parser.add_argument("file")
parser.add_argument("instruction")
args = parser.parse_args()

site = Path("site").resolve()
path = Path(args.file).resolve()

if not path.is_relative_to(site):
    raise SystemExit("Only files inside site/ can be edited")

if path.suffix not in {".html", ".css", ".js"}:
    raise SystemExit("Unsupported website file type")

if not path.is_file():
    raise SystemExit("Website file does not exist")

original = path.read_text()

key = os.getenv("AI_API_KEY")
if not key:
    raise SystemExit("Missing AI_API_KEY")

endpoint = os.getenv(
    "AI_API_URL",
    "https://api.openai.com/v1/chat/completions"
)

if not endpoint.startswith("https://"):
    raise SystemExit("AI endpoint must use HTTPS")

payload = {
    "model": os.getenv("AI_MODEL", "gpt-4o-mini"),
    "messages": [
        {
            "role": "system",
            "content": (
                "You edit website source files. "
                "Return JSON with a single key named content "
                "containing the complete revised file. "
                "Preserve unrelated functionality."
            )
        },
        {
            "role": "user",
            "content": json.dumps({
                "instruction": args.instruction,
                "filename": path.name,
                "original": original
            })
        }
    ],
    "response_format": {"type": "json_object"}
}

request = urllib.request.Request(
    endpoint,
    json.dumps(payload).encode(),
    headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json"
    },
    method="POST"
)

with urllib.request.urlopen(request, timeout=60) as response:
    result = json.load(response)

revised = json.loads(
    result["choices"][0]["message"]["content"]
)["content"]

if not isinstance(revised, str) or not revised.strip():
    raise SystemExit("Invalid generated content")

print("".join(difflib.unified_diff(
    original.splitlines(keepends=True),
    revised.splitlines(keepends=True),
    fromfile="original",
    tofile="proposed"
)))

if input("Apply this change? [y/N]: ").lower() != "y":
    raise SystemExit("Change cancelled")

path.write_text(revised)

emit("website-change-workflow", "change-applied", {
    "file": str(path.relative_to(site)),
    "instruction": args.instruction
})

if not pipeline_agent() or not testing_agent():
    raise SystemExit("Validation failed. Review changes before pushing.")

emit("website-change-workflow", "validation-passed", {
    "file": str(path.relative_to(site))
})

print("Change validated. Review git diff before committing.")
