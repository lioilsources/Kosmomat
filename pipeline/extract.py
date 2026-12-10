"""extract — structured claims from an abstract (plan §9, step 3)

Input:  JSONL of works {"work", "title", "year", "abstract", …} — e.g. the "update"/"new"
        candidates of triage joined with their works (`harvester candidates -json` + works.jsonl).
Output: JSONL, one line per work:
        {"work", "claims": [{"text", "kind": observation|interpretation, "quantities": [...],
          "method", "dataset", "evidence_span"}], "dropped": [...], "model"}

`evidence_span` must be a verbatim passage of the abstract; it is kept internally for
verify and never published. Claims whose span is not found in the abstract (after
whitespace normalisation), and quantities that do not occur in their span, are dropped
in code and listed under "dropped" so a person can see what the model invented.

Model endpoint: LLM_BASE_URL, LLM_MODEL, LLM_API_KEY (see llm.py).

  python3 pipeline/extract.py works.jsonl out/extract/claims.jsonl
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from llm import Chat, chat_from_env, done_ids, reply_json  # noqa: E402
from numcheck import numbers  # noqa: E402

PROMPT_VERSION = "extract-v2"

SYSTEM = """You extract claims from a research abstract for a popular-science encyclopedia.
Return the abstract's main results as separate claims, at most 6, most important first.

For each claim:
- "text": the claim in one plain English sentence, faithful to the abstract (no new facts, no hedging removed).
- "kind": "observation" (what was measured or seen) or "interpretation" (what the authors conclude it means).
- "quantities": numbers with units and uncertainties exactly as written in the abstract, e.g. "1830 ± 40 km", "5.2σ".
- "method": how it was obtained (instrument, technique, simulation), or "" if not stated.
- "dataset": the data used (survey, mission, sample size), or "" if not stated.
- "evidence_span": the shortest passage copied VERBATIM from the abstract that states the claim, one
  contiguous run of text; do not shorten it with "..." and do not expand LaTeX macros.

Do not use outside knowledge. Skip background sentences that only restate earlier work.
Reply with JSON only: {"claims": [{"text": "...", "kind": "...", "quantities": [], "method": "", "dataset": "", "evidence_span": "..."}]}"""

KINDS = ("observation", "interpretation")


def norm(s: str) -> str:
    """Form used to find a span in the abstract: insensitive to whitespace, dashes and
    LaTeX inline markup ($...$, \\%, braces), since models copy the rendered text."""
    s = s.replace("−", "-").replace("–", "-").replace("—", "-")
    s = re.sub(r"\\([%&_#$])", r"\1", s)
    s = re.sub(r"[${}]", "", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def span_in(span: str, body: str) -> bool:
    """span occurs in the normalised body; "..." in a span marks omitted text, so its
    fragments must occur in order."""
    pos = 0
    for frag in re.split(r"\s*(?:\.\.\.|…)\s*", norm(span)):
        if not frag:
            continue
        i = body.find(frag, pos)
        if i < 0:
            return False
        pos = i + len(frag)
    return pos > 0


def check_claims(raw, abstract: str) -> tuple[list, list]:
    """Keep claims whose evidence_span is in the abstract; drop quantities not in their span."""
    kept, dropped = [], []
    if not isinstance(raw, list):
        return kept, [{"reason": "claims is not a list"}]
    body = norm(abstract)
    for c in raw:
        if not isinstance(c, dict):
            dropped.append({"reason": "not an object"})
            continue
        span = str(c.get("evidence_span", "")).strip()
        text = str(c.get("text", "")).strip()
        if not text or not span:
            dropped.append({"text": text, "reason": "empty text or span"})
            continue
        if not span_in(span, body):
            dropped.append({"text": text, "span": span, "reason": "span not verbatim in abstract"})
            continue
        kind = str(c.get("kind", "")).strip().lower()
        if kind not in KINDS:
            kind = "interpretation"  # the weaker reading when the model is unclear
        span_nums = set(numbers(span))
        quantities, bad_q = [], []
        for q in c.get("quantities") or []:
            q = str(q)
            (quantities if set(numbers(q)) <= span_nums else bad_q).append(q)
        if bad_q:
            dropped.append({"text": text, "quantities": bad_q, "reason": "quantity not in span"})
        kept.append({"text": text, "kind": kind, "quantities": quantities,
                     "method": str(c.get("method", "")), "dataset": str(c.get("dataset", "")),
                     "evidence_span": span})
    return kept, dropped


def extract_work(work: dict, chat: Chat, model: str) -> dict:
    reply = chat([
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"TITLE: {work['title']}\n\nABSTRACT:\n{work['abstract']}"},
    ])
    obj = reply_json(reply)
    if obj is None or "claims" not in obj:  # no object, or only a nested one of a cut-off reply
        claims, dropped = [], [{"reason": f"unparsable reply: {reply[:200]!r}"}]
    else:
        claims, dropped = check_claims(obj.get("claims"), work["abstract"])
    return {"work": work["work"], "claims": claims, "dropped": dropped, "model": f"{model}/{PROMPT_VERSION}"}


def run(works_path: str, out_path: str, chat: Chat, model: str, log=print) -> int:
    done = done_ids(out_path, "work")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    n = 0
    with open(works_path) as f, open(out_path, "a") as out:
        for line in f:
            if not line.strip():
                continue
            work = json.loads(line)
            if work["work"] in done or not work.get("abstract"):
                continue
            r = extract_work(work, chat, model)
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            out.flush()
            n += 1
            log(f"{len(r['claims']):2} claims {len(r['dropped']):2} dropped  {work['work']:>6} {work['title'][:60]}")
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("works")
    ap.add_argument("out", nargs="?", default="out/extract/claims.jsonl")
    a = ap.parse_args()
    chat, model = chat_from_env("extract", max_tokens=4096)
    n = run(a.works, a.out, chat, model)
    print(f"{n} works extracted → {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
