"""Run the local retrieval benchmark. Pass --details for per-question evidence."""
import argparse
import json
import tempfile
from pathlib import Path

import tutor


def run(engine, documents, details):
    totals = {method: 0 for method in ("keyword", "embedding", "hybrid")}
    answered = unsupported = declined = 0
    for document in documents:
        items = document["items"]
        notes = "\n".join(f"## {label}\n{text}" for label, text, _ in items)
        engine.ingest(document["title"], notes.encode(), False, "Notes")
        doc = next(d["id"] for d in engine.library() if d["title"] == document["title"])
        labels = {text: label for label, text, _ in items}
        for gold, _, question in items:
            rankings = engine.retrieval_rankings(question, doc)
            top = {name: [labels[text] for _, text in hits[:3]] for name, hits in rankings.items()}
            for method in totals:
                totals[method] += gold in top[method]
            answered += 1
            if details:
                print(json.dumps(dict(question=question, gold=gold, top3=top)))
        for question in document["absent"]:
            response, _ = engine.ask(question, doc)
            abstained = response.startswith("I couldn’t verify an answer from these passages.")
            declined += abstained
            unsupported += 1
            if details:
                print(json.dumps(dict(question=question, abstained=abstained, response=response)))
    print(f"Models: {tutor.EMBED} / {tutor.CHAT}")
    for method, hits in totals.items():
        print(f"{method} hit@3: {hits}/{answered} ({hits/answered:.1%})")
    print(f"Explicit hybrid tutor abstentions: {declined}/{unsupported}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    documents = json.loads(Path(__file__).with_name("benchmarks").joinpath("fixtures.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tutor.DATA = Path(tmp)
        run(tutor.Tutor(), documents, args.details)
