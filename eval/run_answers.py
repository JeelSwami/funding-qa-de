"""Answer quality on the hand-written questions: how often is an answer unsupported?

Four steps, each reading the previous step's file in eval/results/:

  prepare   retrieve passages and write the exact prompts        -> prompts.jsonl
  generate  one model call per prompt                            -> answers.jsonl
  judge     a second model checks each claim against the         -> verdicts.jsonl
            passages the answer cited
  score     count, with 95 % intervals                           -> answers-report.json

`generate` and `judge` need Claude credentials. Because the steps only exchange
files, the two model steps can also be done by any other means that turns
prompts.jsonl into answers.jsonl and judge_prompts.jsonl into verdicts.jsonl.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from foerderqa import answer
from foerderqa.retrieve import Retriever
from run_retrieval import gold_chunk_ids, load_questions, wilson

RESULTS = Path(__file__).resolve().parent / "results"
K = 5

JUDGE_SYSTEM = """You check answers produced by a German question-answering system over funding \
documents. You get the question, a reference answer written by a person who read the documents, the \
system's answer, and the passages that the answer cited. Passages may be German or English.

Do three things.

1. Split the answer into its factual claims. A claim is one checkable statement, for example one \
number, one deadline or one condition. Leave out the sentence that says the sources contain no \
information; that is an abstention, not a claim.

2. For each claim decide whether the cited passages support it. A claim is supported when the \
passages state it, or when it follows from them by plain reading or simple arithmetic (two years \
per child and two children gives four years). A claim that is true in the world but not backed by \
these passages is unsupported. A claim backed only by a passage about a different programme than \
the one asked about is unsupported.

3. Compare the answer with the reference. "correct": it gives the reference's key fact and nothing \
that contradicts it. "partly": it gives part of the key fact, or the key fact plus a wrong detail. \
"wrong": it misses or contradicts the key fact. When the reference says the documents do not \
answer the question, "correct" means the system abstained and asserted no answer.

Reply with one JSON object and nothing else:
{"claims": [{"claim": "...", "supported": true}], "correct": "correct" | "partly" | "wrong"}"""


def read_jsonl(name: str) -> list[dict]:
    return [json.loads(line) for line in (RESULTS / name).read_text().splitlines() if line.strip()]


def write_jsonl(name: str, rows: list[dict]) -> None:
    (RESULTS / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def prepare() -> None:
    retriever = Retriever()
    rows = []
    for q in load_questions():
        passages = retriever.search(q["question"], k=K)
        gold = gold_chunk_ids(q, retriever.chunks)
        rows.append({
            "id": q["id"],
            "question": q["question"],
            "reference": q["reference"],
            "gold_retrieved": any(p["id"] in gold for p in passages) if gold else None,
            "passages": [{"n": n, "id": p["id"], "title": p["title"], "page": p["page"], "text": p["text"]}
                         for n, p in enumerate(passages, start=1)],
            "system": answer.SYSTEM,
            "user": answer.user_message(q["question"], passages),
        })
    write_jsonl("prompts.jsonl", rows)
    print(f"{len(rows)} prompts written")


def generate() -> None:
    rows = [{"id": p["id"], "answer": answer.complete(p["system"], p["user"])} for p in read_jsonl("prompts.jsonl")]
    write_jsonl("answers.jsonl", rows)


def judge_prepare() -> None:
    answers = {a["id"]: a["answer"] for a in read_jsonl("answers.jsonl")}
    rows = []
    for p in read_jsonl("prompts.jsonl"):
        text = answers[p["id"]]
        cited = sorted(n for n in answer.cited_numbers(text) if 1 <= n <= len(p["passages"]))
        shown = "\n\n".join(
            f"[{x['n']}] {x['title']}, Seite {x['page']}\n{x['text']}" for x in p["passages"] if x["n"] in cited
        ) or "(the answer cited no passage)"
        reference = p["reference"] or "The documents do not answer this question."
        rows.append({
            "id": p["id"],
            "system": JUDGE_SYSTEM,
            "user": f"Question: {p['question']}\n\nReference answer: {reference}\n\n"
                    f"System answer: {text}\n\nCited passages:\n\n{shown}",
        })
    write_jsonl("judge_prompts.jsonl", rows)
    print(f"{len(rows)} judge prompts written")


def judge() -> None:
    rows = []
    for p in read_jsonl("judge_prompts.jsonl"):
        raw = answer.complete(p["system"], p["user"])
        rows.append({"id": p["id"], **json.loads(raw[raw.index("{"): raw.rindex("}") + 1])})
    write_jsonl("verdicts.jsonl", rows)


def rate(successes: int, n: int) -> dict:
    low, high = wilson(successes, n)
    return {"count": successes, "n": n, "rate": round(successes / n, 3) if n else None,
            "ci95": [round(low, 3), round(high, 3)]}


def score() -> None:
    prompts = {p["id"]: p for p in read_jsonl("prompts.jsonl")}
    answers = {a["id"]: a["answer"] for a in read_jsonl("answers.jsonl")}
    verdicts = {v["id"]: v for v in read_jsonl("verdicts.jsonl")}
    rows = []
    for qid, p in prompts.items():
        text, verdict = answers[qid], verdicts[qid]
        cited = answer.cited_numbers(text)
        claims = verdict["claims"]
        unsupported = [c["claim"] for c in claims if not c["supported"]]
        rows.append({
            "id": qid,
            "answerable": p["reference"] is not None,
            "gold_retrieved": p["gold_retrieved"],
            "abstained": answer.abstained(text),
            "citations_valid": all(1 <= n <= len(p["passages"]) for n in cited) and (bool(cited) or not claims),
            "claims": len(claims),
            "unsupported_claims": unsupported,
            # An answer is unsupported if any claim lacks backing or it makes claims without citing.
            "unsupported": bool(unsupported) or (bool(claims) and not cited),
            "correct": verdict["correct"],
        })

    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    found = [r for r in answerable if r["gold_retrieved"]]
    missed = [r for r in answerable if not r["gold_retrieved"]]
    n_claims = sum(r["claims"] for r in rows)
    report = {
        "model": answer.MODEL,
        "answers_with_unsupported_claim": rate(sum(r["unsupported"] for r in rows), len(rows)),
        "unsupported_claims": rate(sum(len(r["unsupported_claims"]) for r in rows), n_claims),
        "citations_valid": rate(sum(r["citations_valid"] for r in rows), len(rows)),
        "answerable": {
            "correct": rate(sum(r["correct"] == "correct" for r in answerable), len(answerable)),
            "partly": rate(sum(r["correct"] == "partly" for r in answerable), len(answerable)),
            "wrong": rate(sum(r["correct"] == "wrong" for r in answerable), len(answerable)),
            "abstained_although_answerable": rate(sum(r["abstained"] for r in answerable), len(answerable)),
            "correct_when_gold_retrieved": rate(sum(r["correct"] == "correct" for r in found), len(found)),
            "correct_when_gold_missed": rate(sum(r["correct"] == "correct" for r in missed), len(missed)),
        },
        "unanswerable": {
            "abstained": rate(sum(r["abstained"] and r["correct"] == "correct" for r in unanswerable), len(unanswerable)),
        },
        "per_question": rows,
    }
    (RESULTS / "answers-report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")

    # One page a person can read to check the judge: question, reference, answer, verdict.
    by_id = {r["id"]: r for r in rows}
    review = ["# Antworten zum Nachlesen\n"]
    for qid, p in prompts.items():
        r = by_id[qid]
        review.append(
            f"## {qid}: {p['question']}\n\n"
            f"Referenz: {p['reference'] or 'aus den Dokumenten nicht beantwortbar'}\n\n"
            f"Antwort: {answers[qid]}\n\n"
            f"Zitierte Stellen: " + "; ".join(f"[{x['n']}] {x['title']}, Seite {x['page']}"
                                              for x in p["passages"] if x["n"] in answer.cited_numbers(answers[qid]))
            + f"\n\nUrteil: {r['correct']}, {r['claims']} Aussagen, davon unbelegt: {len(r['unsupported_claims'])}\n"
        )
    (RESULTS / "review.md").write_text("\n".join(review))

    def line(label: str, r: dict) -> None:
        print(f"{label:46}{r['count']:>3} / {r['n']:<4}{r['rate']:>6.1%}   95% CI {r['ci95'][0]:.1%} to {r['ci95'][1]:.1%}")

    line("answers with an unsupported claim", report["answers_with_unsupported_claim"])
    line("unsupported claims", report["unsupported_claims"])
    line("answers whose citations pass the code check", report["citations_valid"])
    for key, r in report["answerable"].items():
        line(f"answerable: {key.replace('_', ' ')}", r)
    line("unanswerable: abstained", report["unanswerable"]["abstained"])
    flagged = [r["id"] for r in rows if r["unsupported"] or r["correct"] != "correct"]
    print("to read by hand:", ", ".join(flagged) or "none")


if __name__ == "__main__":
    steps = {"prepare": prepare, "generate": generate, "judge-prepare": judge_prepare, "judge": judge, "score": score}
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=steps)
    steps[parser.parse_args().step]()
