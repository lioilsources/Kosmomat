"""triage — does a harvested work matter to KosmoMat, and to which card? (plan §9, step 2)

Input:  out/triage/works.jsonl  — `harvester triage-export`: {"work", "title", "year", "categories", "abstract", …}
        out/triage/nodes.json   — the node catalog: [{"id", "type", "status", "title", "summary"}]
Output: out/triage/candidates.jsonl — {"work", "kind": update|new|ignore, "node_ids", "reason", "model"}
        for `harvester triage-import`, which validates and stores them.

Recall matters more than precision here: a person reviews every update/new candidate,
while an "ignore" is never looked at again. The prompt says so.

Model endpoint: LLM_BASE_URL, LLM_MODEL, LLM_API_KEY (see llm.py).

  python3 pipeline/triage.py [works.jsonl] [nodes.json] [candidates.jsonl]
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm import Chat, chat_from_env, done_ids, reply_json  # noqa: E402

PROMPT_VERSION = "triage-v1"

SYSTEM = """You triage new research papers for KosmoMat, a popular-science encyclopedia of the universe.
Every card shows where a claim came from, what supports it, who disagrees and how its predictions fared.

KosmoMat covers: cosmology and its rival models (ΛCDM, MOND, plasma/Electric Universe claims), dark matter and
dark energy, tests of gravity, the history of astronomy and its errors and reversals, the Solar System bodies,
the constellations, electricity and magnetism in space (aurorae, magnetospheres, solar wind, reconnection,
space weather), major missions and instruments, do-it-yourself experiments, and scientific method terms.
It does not cover horoscopes, engineering of launchers, or narrow technical results with no bearing on
any of these topics.

You get the CATALOG of existing cards and one PAPER (title + abstract). Decide:
- "update": the paper bears on one or more existing cards — new evidence for or against a claim, a test of a
  prediction, a better measurement of a number the card states. List those card ids in node_ids.
- "new": the paper is in scope and notable, but no existing card fits. node_ids may list related cards.
- "ignore": out of scope, or too narrow/technical to change what a general reader should learn.

When unsure between "update" and "ignore", choose "update": a person reviews every update, nobody
reviews an ignore. Use only ids from the catalog.
Reply with JSON only: {"kind": "update|new|ignore", "node_ids": ["..."], "reason": "one sentence"}"""

KINDS = ("update", "new", "ignore")


def catalog_message(nodes: list[dict]) -> str:
    lines = ["CATALOG:"]
    for n in nodes:
        status = f", {n['status']}" if n.get("status") else ""
        lines.append(f"- {n['id']} ({n['type']}{status}): {n['title']} — {n['summary']}")
    return "\n".join(lines)


def paper_message(work: dict) -> str:
    cats = " ".join(work.get("categories") or [])
    return f"PAPER ({work.get('year') or '?'}{', ' + cats if cats else ''}):\n{work['title']}\n\n{work['abstract']}"


def parse_reply(text: str, known: set) -> tuple[str, list, str]:
    """kind, node_ids, reason. Unknown ids are dropped; an update left without
    ids becomes "new" so it still reaches a person. Unparsable → "new" too."""
    obj = reply_json(text)
    if obj is None or str(obj.get("kind", "")).strip().lower() not in KINDS:
        return "new", [], f"unparsable reply, sent to review: {text[:200]!r}"
    kind = str(obj["kind"]).strip().lower()
    raw = obj.get("node_ids") or []
    ids = [i for i in raw if isinstance(i, str) and i in known] if isinstance(raw, list) else []
    reason = str(obj.get("reason", ""))
    dropped = [i for i in raw if i not in ids] if isinstance(raw, list) else []
    if dropped:
        reason += f" [unknown ids dropped: {dropped}]"
    if kind == "update" and not ids:
        kind = "new"
    return kind, list(dict.fromkeys(ids)), reason


def triage_work(work: dict, catalog: str, known: set, chat: Chat, model: str) -> dict:
    kind, ids, reason = parse_reply(chat([
        {"role": "system", "content": SYSTEM + "\n\n" + catalog},
        {"role": "user", "content": paper_message(work)},
    ]), known)
    return {"work": work["work"], "kind": kind, "node_ids": ids, "reason": reason,
            "model": f"{model}/{PROMPT_VERSION}"}


def run(works_path: str, nodes_path: str, out_path: str, chat: Chat, model: str, log=print) -> int:
    with open(nodes_path) as f:
        nodes = json.load(f)
    known = {n["id"] for n in nodes}
    catalog = catalog_message(nodes)  # same system prompt for every paper: prefix-cache friendly
    done = done_ids(out_path, "work")
    n = 0
    with open(works_path) as f, open(out_path, "a") as out:
        for line in f:
            if not line.strip():
                continue
            work = json.loads(line)
            if work["work"] in done:
                continue
            c = triage_work(work, catalog, known, chat, model)
            out.write(json.dumps(c, ensure_ascii=False) + "\n")
            out.flush()
            n += 1
            log(f"{c['kind']:7} {work['work']:>6} {','.join(c['node_ids']) or '-':40.40} {work['title'][:60]}")
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("works", nargs="?", default="out/triage/works.jsonl")
    ap.add_argument("nodes", nargs="?", default="out/triage/nodes.json")
    ap.add_argument("out", nargs="?", default="out/triage/candidates.jsonl")
    a = ap.parse_args()
    chat, model = chat_from_env("triage")
    n = run(a.works, a.nodes, a.out, chat, model)
    print(f"{n} works triaged → {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
