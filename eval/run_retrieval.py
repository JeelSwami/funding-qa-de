"""Retrieval accuracy on the hand-written questions. Makes no model calls.

A question counts as a hit at k when one of the first k retrieved chunks comes
from the gold document and contains the gold evidence string word for word.
"""
import argparse
import json
from math import sqrt
from pathlib import Path

from foerderqa import corpus
from foerderqa.retrieve import DEFAULT_MODEL, Retriever

HERE = Path(__file__).resolve().parent
MODES = ("bm25", "dense", "hybrid")
DEPTH = 10


def load_questions() -> list[dict]:
    return [json.loads(line) for line in (HERE / "questions.jsonl").read_text().splitlines() if line.strip()]


def gold_chunk_ids(question: dict, chunks: list[dict]) -> set[str]:
    ids = set()
    for gold in question["gold"]:
        found = {c["id"] for c in chunks if c["doc"] == gold["doc"] and gold["evidence"] in c["text"]}
        if not found:
            raise SystemExit(f"{question['id']}: evidence not found in {gold['doc']}: {gold['evidence']!r}")
        ids |= found
    return ids


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95 % Wilson score interval for a proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def summarise(ranks: list[int | None]) -> dict:
    n = len(ranks)
    out = {"n": n}
    for k in (1, 3, 5):
        hits = sum(1 for r in ranks if r is not None and r <= k)
        low, high = wilson(hits, n)
        out[f"hit@{k}"] = {"hits": hits, "rate": round(hits / n, 3), "ci95": [round(low, 3), round(high, 3)]}
    out["mrr@10"] = round(sum(1 / r for r in ranks if r is not None) / n, 3)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    retriever = Retriever(args.model)
    questions = [q for q in load_questions() if q["gold"]]
    org_of = {c["doc"]: c["org"] for c in retriever.chunks}
    per_question, report = [], {"model": args.model, "chunks": len(retriever.chunks), "modes": {}}

    ranks = {mode: [] for mode in MODES}
    for q in questions:
        gold = gold_chunk_ids(q, retriever.chunks)
        row = {"id": q["id"], "org": org_of[q["gold"][0]["doc"]]}
        for mode in MODES:
            retrieved = [c["id"] for c in retriever.search(q["question"], k=DEPTH, mode=mode)]
            rank = next((i for i, cid in enumerate(retrieved, start=1) if cid in gold), None)
            ranks[mode].append(rank)
            row[mode] = rank
        per_question.append(row)

    for mode in MODES:
        report["modes"][mode] = {"all": summarise(ranks[mode])}
        for org in ("DFG", "ERC"):
            subset = [r for r, row in zip(ranks[mode], per_question) if row["org"] == org]
            report["modes"][mode][org] = summarise(subset)
    report["per_question"] = per_question

    print(f"{'mode':8}{'set':5}{'n':>4}{'hit@1':>8}{'hit@3':>8}{'hit@5':>8}{'95% CI hit@5':>16}{'MRR@10':>8}")
    for mode in MODES:
        for name, s in report["modes"][mode].items():
            h5 = s["hit@5"]
            print(f"{mode:8}{name:5}{s['n']:>4}{s['hit@1']['rate']:>8.2f}{s['hit@3']['rate']:>8.2f}"
                  f"{h5['rate']:>8.2f}{f'{h5['ci95'][0]:.2f} to {h5['ci95'][1]:.2f}':>16}{s['mrr@10']:>8.2f}")
    missed = [row["id"] for row in per_question if row["hybrid"] is None or row["hybrid"] > 5]
    print("hybrid misses at 5:", ", ".join(missed) or "none")

    out = Path(args.out) if args.out else HERE / "results" / f"retrieval-{args.model.split('/')[-1]}.json"
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
