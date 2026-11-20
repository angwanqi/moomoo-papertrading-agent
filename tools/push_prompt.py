#!/usr/bin/env python3
"""Show or push one agent's prompt without touching anything else on the deployed desk.

  python3 tools/push_prompt.py desk-lead            diff: deployed prompt vs prompts/ in this repo
  python3 tools/push_prompt.py desk-lead --apply    push the repo prompt, repoint that agent's schedules
  python3 tools/push_prompt.py all                  diff every agent

Only the system prompt changes. Tools, skills, model and permissions are sent back as deployed.
"""
import difflib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desk_sync  # noqa: E402

KEEP = ("name", "description", "model", "system", "tools", "skills", "mcp_servers", "multiagent",
        "metadata", "version")


def repo_prompt(name):
    shared = open(os.path.join(ROOT, "prompts", "_shared.md")).read()
    return open(os.path.join(ROOT, "prompts", f"{name}.md")).read() + "\n\n" + shared


def main():
    import requests
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    desk_sync.load_env()
    ids = json.load(open(os.path.join(ROOT, "ids.json")))
    http = requests.Session()
    http.headers["Authorization"] = "Bearer " + os.environ["QODER_PAT"]
    names = [k.split(":", 1)[1] for k in ids if k.startswith("agent:")] if args[0] == "all" else args
    for name in names:
        if not os.path.exists(os.path.join(ROOT, "prompts", f"{name}.md")):
            print(f"{name}: no prompts/{name}.md in this repo, skipped")
            continue
        aid = ids[f"agent:{name}"]
        agent = http.get(f"{desk_sync.BASE}/agents/{aid}", timeout=60).json()
        new = repo_prompt(name)
        diff = list(difflib.unified_diff(agent["system"].splitlines(), new.splitlines(),
                                         f"deployed {name} v{agent['version']}", f"prompts/{name}.md", lineterm="", n=1))
        if not diff:
            print(f"{name}: deployed v{agent['version']} matches the repo")
            continue
        print("\n".join(diff))
        if "--apply" not in sys.argv:
            continue
        body = {k: agent[k] for k in KEEP if agent.get(k) is not None}
        body["system"] = new
        r = http.post(f"{desk_sync.BASE}/agents/{aid}", json=body, timeout=60)
        if not r.ok:
            sys.exit(f"{name}: update failed, HTTP {r.status_code} {r.text[:300]}")
        after = http.get(f"{desk_sync.BASE}/agents/{aid}", timeout=60).json()
        changed = [k for k in KEEP if k not in ("system", "version")
                   and json.dumps(agent.get(k), sort_keys=True) != json.dumps(after.get(k), sort_keys=True)]
        print(f"{name}: v{agent['version']} -> v{after['version']}"
              + (f"  WARNING: these fields also changed: {changed}" if changed else "  (nothing else changed)"))
        for key, dep_id in ids.items():
            if not key.startswith("deployment:"):
                continue
            dep = http.get(f"{desk_sync.BASE}/deployments/{dep_id}", timeout=60).json()
            if dep["agent"]["id"] == aid:
                r = http.post(f"{desk_sync.BASE}/deployments/{dep_id}", timeout=60,
                              json={"agent": {"id": aid, "type": "agent", "version": after["version"]}})
                print(f"  {dep['name']}: {'now on v' + str(after['version']) if r.ok else 'repoint FAILED ' + str(r.status_code)}")


if __name__ == "__main__":
    main()
