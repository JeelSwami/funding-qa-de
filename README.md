# funding-qa-de

Dieses System beantwortet deutsche Fragen zur Forschungsförderung mit Quellenangabe, und seine Fehlerquote ist gemessen. Die Antworten stammen aus elf offiziellen Dokumenten der DFG und des ERC. Es sind elf der Dokumente, auf denen der [German Funding Navigator](https://github.com/JeelSwami/german-funding-navigator) beruht, die DFG-Texte hier in der deutschen Fassung.

*English summary: German-language question answering over 295 pages of DFG and ERC funding rules. On 50 test questions written one by one during the build (see below), retrieval finds the right passage in the top 5 for 42 of 45 answerable questions, and none of the 50 answers contained a claim that its cited sources did not support (95 % interval: 0 to 7 %). The limits of these numbers are listed below.*

```
$ foerderqa ask "Ich habe in Indien studiert und arbeite seit zwei Jahren als Postdoc in München. Kann ich ein Walter Benjamin-Stipendium für einen Forschungsaufenthalt in den USA bekommen?"

Nach den Auszügen voraussichtlich noch nicht: Wer den Großteil seiner Schul- und
Hochschulausbildung im Ausland absolviert hat, ist für das Stipendium nur
antragsberechtigt, wenn er zum Zeitpunkt der Antragstellung seit mindestens drei
Jahren ununterbrochen wissenschaftlich in Deutschland arbeitet und den Antrag aus
Deutschland heraus stellt [2]. Mit zwei Jahren in München wäre dieses Kriterium
nicht erfüllt [2].

[2] Merkblatt Walter Benjamin-Programm (DFG-Vordruck 50.10), Seite 5
```

Die Antwort stammt aus dem Testlauf (Frage q15, um den letzten Satz gekürzt, von den fünf Quellenzeilen nur die zitierte), nicht aus einem Aufruf dieses Befehls. Warum, steht unter „Was gelaufen ist und was nicht“.

## Ergebnisse

Gemessen mit 50 Testfragen in `eval/questions.jsonl`. 45 davon lassen sich aus den Dokumenten beantworten, 5 absichtlich nicht.

**Retrieval.** Ein Treffer bei k heißt: Unter den ersten k Textstellen ist eine, die aus dem richtigen Dokument stammt und die Beleg-Textstelle wörtlich enthält.

| Verfahren | Treffer bei 1 | Treffer bei 3 | Treffer bei 5 | 95-%-Intervall (bei 5) |
|---|---|---|---|---|
| BM25 (Stichwortsuche, deutsches Stemming) | 38 % | 56 % | 58 % | 43 bis 71 % |
| Vektorsuche, multilingual-e5-large | 58 % | 87 % | **93 %** (42 von 45) | 82 bis 98 % |
| Beide kombiniert (Reciprocal Rank Fusion) | 56 % | 71 % | 80 % | 66 bis 89 % |
| Vektorsuche, MiniLM-L12 (kleines Modell) | 27 % | 38 % | 44 % | 31 bis 59 % |

Nach Dokumentsprache, Vektorsuche mit e5-large: 32 von 33 bei den deutschen DFG-Dokumenten, 10 von 12 bei den englischen ERC-Dokumenten. BM25 findet bei den ERC-Fragen nichts (0 von 12), weil deutsche Suchwörter in englischem Text nicht vorkommen. Deshalb schadet die Kombination hier: Die Stichwortsuche zieht richtige Treffer der Vektorsuche nach unten.

**Antworten.** Erzeugt mit den fünf besten Textstellen der Vektorsuche.

| Messgröße | Ergebnis | 95-%-Intervall |
|---|---|---|
| Antworten mit mindestens einer unbelegten Aussage | 0 von 50 | 0 bis 7,1 % |
| Unbelegte Einzelaussagen | 0 von 165 | 0 bis 2,3 % |
| Beantwortbare Fragen richtig beantwortet | 42 von 45 (93 %) | 82 bis 98 % |
| Beantwortbare Fragen, bei denen das System „keine Angabe“ sagte | 3 von 45 | 2 bis 18 % |
| Nicht beantwortbare Fragen korrekt abgelehnt | 5 von 5 | 57 bis 100 % |

Die drei Fehler sind genau die drei Fragen, bei denen das Retrieval die Belegstelle nicht geliefert hat. Das Modell hat in diesen Fällen „Dazu enthalten die Quellen keine Angabe“ geantwortet. Für die Nutzerin ist das trotzdem ein Fehler, weil die Antwort im Dokument steht.

Die drei Fehlfragen:

- q10, maximale Länge eines Gutachtens im Emmy Noether-Programm. Die Suche lieferte drei andere Abschnitte des richtigen Dokuments, der Abschnitt mit dem Satz lag auf Rang 8.
- q39, Budget und Zahl der Starting Grants 2027. Die Antwort steht in einer Tabellenzeile („Budget (EUR, m) 594 618 798 500 210“). Als Fließtext extrahiert trägt so eine Zeile kaum Bedeutung, die ein Embedding erfassen könnte.
- q40, Wiederbewerbung nach einem B in Stufe 1. Ebenfalls eine Tabelle (Resubmission Restrictions), dazu deutsch gefragt und englisch belegt.

Zwei von drei Fehlern liegen also an Tabellen. Der nächste sinnvolle Schritt wäre, Tabellen beim Einlesen zeilenweise mit ihren Spaltenköpfen zu verbinden.

## Was die Zahlen nicht sagen

Null unbelegte Antworten bei 50 Fragen heißt nicht null Fehler. Das Intervall reicht bis 7 %. Um eine Quote unter 1 % zu belegen, bräuchte man etwa 380 fehlerfreie Antworten.

Die Fragen sind beim Bau des Systems entstanden, nach dem Lesen der Dokumente. Echte Nutzerfragen sind unordentlicher: mehrdeutig und mit falschen Annahmen. Viele reichen über mehrere Dokumente hinweg, während 28 der 45 beantwortbaren Testfragen genau eine Belegstelle haben.

Es gibt keinen getrennten Entwicklungs- und Testsatz. Zwei Entscheidungen fielen nach dem ersten Blick auf die Ergebnisse. Erstens läuft die Antwortstufe mit reiner Vektorsuche statt mit der Kombination, die zuerst als Standard gesetzt war. Zweitens wurden 24 weitere Belegstellen für 13 Fragen nachgetragen, nachdem eine Durchsicht der Fehltreffer zeigte, dass dieselbe Regel oft in zwei Dokumenten steht (zum Beispiel im ERC-Arbeitsprogramm und in den Information for Applicants). Die Nachträge gelten für alle Verfahren gleich. Beides macht die 93 % etwas optimistischer, als ein frischer Fragensatz sie zeigen würde.

Ob eine Aussage belegt ist, hat ein Sprachmodell beurteilt. Zwölf der heikelsten Aussagen wurden zusätzlich von Hand gegen den Quelltext geprüft, alle zwölf waren belegt. Ein vollständiger zweiter Durchgang durch einen Menschen steht aus. Dafür gibt es `eval/results/review.md` mit allen 50 Fragen, Antworten und Urteilen auf einer Seite.

Die Dokumente haben den Stand Dezember 2026. Antworten daraus sind keine Rechtsauskunft, und die Regeln ändern sich jährlich.

## Wie es funktioniert

`scripts/fetch_sources.py` lädt die elf PDFs von dfg.de und ec.europa.eu und schreibt je Datei eine SHA-256-Prüfsumme nach `data/manifest.json`. Neun Dokumente sind deutsch (DFG-Merkblätter, Begutachtungshinweise, Personalmittelsätze, Verwendungsrichtlinien), zwei englisch (ERC Work Programme 2027, Information for Applicants). Eine deutsche Fassung der ERC-Dokumente gibt es nicht.

`foerderqa ingest` zerlegt den Text in 707 Abschnitte von rund 1.000 Zeichen mit zwei Zeilen Überlappung. Vorher entfernt es den Briefkopf jeder DFG-Seite und fügt am Zeilenende getrennte Wörter wieder zusammen („Kar-rierephasen“ wird „Karrierephasen“, „Emmy Noether-Gruppe“ behält den Bindestrich). Jeder Abschnitt bekommt den Dokumenttitel vorangestellt, damit ein Absatz über „die Antragsfrist“ weiß, zu welchem Programm er gehört.

Die Vektoren rechnet `intfloat/multilingual-e5-large` lokal über fastembed. Kein Dokument verlässt dafür den Rechner.

Für die Antwort gehen die Frage und die fünf besten Abschnitte an Claude. Der Systemprompt (`src/foerderqa/answer.py`) verlangt einen Beleg in eckigen Klammern für jede Aussage und einen festen Satz, wenn die Abschnitte die Frage nicht beantworten. Er sagt dem Modell auch, dass sein eigenes Wissen über diese Programme veraltet sein kann. Ein Beispiel: Das Arbeitsprogramm 2027 öffnet den Starting Grant für bis zu zehn Jahre nach der Promotion, und ältere Texte nennen andere Fristen.

## Wie gemessen wird

Jede Testfrage hat eine Referenzantwort und mindestens eine Belegstelle: Dokument plus ein wörtliches Zitat daraus. Das Zitat macht die Messung unabhängig davon, wie der Text zerlegt wird. `eval/run_retrieval.py` bricht ab, wenn ein Zitat im Korpus nicht vorkommt.

Die fünf nicht beantwortbaren Fragen sind so gewählt, dass eine falsche Antwort naheliegt. Beispiel: „Wie viele Seiten darf die Vorhabenbeschreibung in einem Emmy-Noether-Antrag haben?“ Das Emmy-Noether-Merkblatt verweist dafür auf einen Leitfaden außerhalb des Korpus. Im Korpus steht aber die Seitengrenze für Walter-Benjamin-Anträge.

`eval/run_answers.py` hat fünf Schritte, die nur über Dateien in `eval/results/` verbunden sind: Prompts schreiben, Antworten erzeugen, Prüf-Prompts schreiben, Antworten prüfen, auszählen. Die Prüfung zerlegt jede Antwort in Einzelaussagen und entscheidet für jede, ob die zitierten Abschnitte sie tragen. Der Prüfer sieht nur die zitierten Abschnitte. Eine wahre Aussage mit falschem Beleg zählt deshalb als unbelegt. Alle Intervalle sind Wilson-Intervalle.

## Was gelaufen ist und was nicht

Gelaufen auf diesem Rechner: Download, Einlesen, beide Embedding-Modelle, die Retrieval-Auswertung und die Auszählung.

Die 50 Antworten und die 50 Prüfurteile stammen von Claude, aber nicht über die API. Beim Bau lag kein API-Zugang vor. Die Prompts aus `prompts.jsonl` und `judge_prompts.jsonl` (nicht im Repository, mit `prepare` und `judge-prepare` neu erzeugbar) gingen deshalb unverändert an Claude-Instanzen in Claude Code: Opus für die Antworten, Fable 5.2 für die Prüfung, jeweils zehn Fragen pro Instanz. Bei einem API-Lauf wäre jede Frage ein eigener Aufruf. Hier sah eine Instanz zehn Fragen nacheinander, mit der Anweisung, jede nur aus ihren eigenen Abschnitten zu beantworten.

Nicht gelaufen: `foerderqa ask` sowie die Schritte `generate` und `judge` über die API. Der Code dafür ist geschrieben und ungetestet.

Das Projekt wurde mit Claude Code gebaut. Auch die Testfragen sind in dieser Sitzung entstanden: einzeln, nach dem Lesen der Dokumente, jede mit einer Belegstelle, die der Code prüft.

## Schnellstart

Python 3.12 oder neuer und [uv](https://docs.astral.sh/uv/).

```bash
uv venv && uv pip install -e .
```

```bash
.venv/bin/python scripts/fetch_sources.py
```

```bash
.venv/bin/foerderqa ingest
```

Der erste `ingest` lädt das Embedding-Modell (2,2 GB) und braucht auf einem Laptop etwa drei Minuten. Danach ohne Zugangsdaten:

```bash
.venv/bin/foerderqa search "Wie lange nach der Promotion kann ich mich für Emmy Noether bewerben?"
```

```bash
.venv/bin/python eval/run_retrieval.py
```

Für Antworten braucht es Claude-Zugangsdaten, entweder `ant auth login` oder `ANTHROPIC_API_KEY`:

```bash
.venv/bin/foerderqa ask "Darf ich auf einer Walter Benjamin-Stelle unterrichten?"
```

Die ganze Antwort-Auswertung, 100 Modellaufrufe:

```bash
cd eval && for step in prepare generate judge-prepare judge score; do ../.venv/bin/python run_answers.py $step; done
```

## Quellen

Alle Dokumente sind öffentlich und in `sources.json` mit Adresse aufgeführt. Sie gehören der Deutschen Forschungsgemeinschaft und der Europäischen Kommission und liegen deshalb nicht in diesem Repository. Das Projekt ist unabhängig und steht in keiner Verbindung zu DFG, ERC oder Europäischer Kommission.
