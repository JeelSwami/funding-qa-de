import argparse

from . import answer, corpus, retrieve


def main() -> None:
    parser = argparse.ArgumentParser(prog="foerderqa")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="chunk the PDFs in data/raw and embed the chunks")
    ingest.add_argument("--model", default=retrieve.DEFAULT_MODEL)
    for name, text in (("search", "show the passages retrieved for a question"),
                       ("ask", "answer a question with citations (needs Claude credentials)")):
        p = sub.add_parser(name, help=text)
        p.add_argument("question")
        p.add_argument("-k", type=int, default=5)
        p.add_argument("--mode", choices=("bm25", "dense", "hybrid"), default="dense")
    args = parser.parse_args()

    if args.command == "ingest":
        chunks = corpus.build()
        retrieve.build_vectors(chunks, args.model)
        print(f"{len(chunks)} chunks indexed with {args.model}")
        return

    passages = retrieve.Retriever().search(args.question, k=args.k, mode=args.mode)
    if args.command == "ask":
        print(answer.ask(args.question, passages), "\n")
    for n, p in enumerate(passages, start=1):
        text = "" if args.command == "ask" else "\n    " + p["text"][:300] + " ..."
        print(f"[{n}] {p['title']}, Seite {p['page']}{text}")
