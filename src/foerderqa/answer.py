"""Answer a German question from retrieved passages, with numbered citations."""
import os
import re

MODEL = os.environ.get("FOERDERQA_MODEL", "claude-opus-5-5")
ABSTAIN = "Dazu enthalten die Quellen keine Angabe."

SYSTEM = f"""Du beantwortest Fragen zur Forschungsförderung der DFG und des ERC. Grundlage sind \
allein die nummerierten Quellenauszüge in der Nachricht. Sie stammen aus offiziellen Dokumenten; \
die ERC-Dokumente sind englisch, die DFG-Dokumente deutsch.

Förderregeln ändern sich von Jahr zu Jahr. Was du aus anderen Quellen über diese Programme weißt, \
kann veraltet sein und zählt hier nicht. Maßgeblich ist nur der Text der Auszüge.

- Antworte auf Deutsch, in höchstens vier Sätzen, und beginne mit der eigentlichen Antwort.
- Belege jede Aussage mit der Nummer des Auszugs in eckigen Klammern, zum Beispiel [2].
- Prüfe am Dokumenttitel, ob ein Auszug zum gefragten Programm gehört. Eine Regel aus dem \
Walter Benjamin-Programm beantwortet keine Frage zum Emmy Noether-Programm.
- Wenn die Auszüge die Frage nicht beantworten, schreibe genau: „{ABSTAIN}“ Danach darfst du in \
einem Satz sagen, worauf die Auszüge verweisen, wieder mit Beleg. Rate nicht."""


def format_passages(passages: list[dict]) -> str:
    return "\n\n".join(
        f"[{n}] {p['title']}, Seite {p['page']}\n{p['text']}" for n, p in enumerate(passages, start=1)
    )


def user_message(question: str, passages: list[dict]) -> str:
    return f"Quellenauszüge:\n\n{format_passages(passages)}\n\nFrage: {question}"


def cited_numbers(answer: str) -> set[int]:
    return {int(n) for n in re.findall(r"\[(\d+)\]", answer)}


def abstained(answer: str) -> bool:
    return ABSTAIN.rstrip(".") in answer


def complete(system: str, user: str) -> str:
    """One Claude call. Needs credentials: `ant auth login` or ANTHROPIC_API_KEY."""
    import anthropic

    response = anthropic.Anthropic().beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        # If a safety classifier declines the request, the API reruns it on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("The model declined to answer this request.")
    return "".join(block.text for block in response.content if block.type == "text").strip()


def ask(question: str, passages: list[dict]) -> str:
    return complete(SYSTEM, user_message(question, passages))
