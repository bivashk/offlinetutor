"""Authored diagnostic problems and a persistent, evidence-linked review loop."""
import hashlib
import json
from pydantic import BaseModel, Field, ValidationError
import random
from contextlib import closing
from datetime import date, timedelta

PAIRS = {
    "codes": ("Linearity and cyclicity", ["a1ci + a2cj", "all cyclic shifts"]),
    "equalizers": ("LMS and RLS", ["minimization of the mean square error", "stochastic gradient algorithm", "rapid convergence relies on error measures"]),
    "diversity": ("Selection and equal-gain diversity", ["highest instantaneous snr", "branch weights are all set to unity"]),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS diagnostic_sets (
    doc TEXT NOT NULL REFERENCES documents(id), pair TEXT NOT NULL, label TEXT NOT NULL,
    payload TEXT NOT NULL, passages TEXT NOT NULL, PRIMARY KEY(doc,pair));
CREATE TABLE IF NOT EXISTS diagnostic_answers (
    doc TEXT NOT NULL REFERENCES documents(id), pair TEXT NOT NULL,
    step INTEGER NOT NULL, stage TEXT NOT NULL, day TEXT NOT NULL,
    prompt TEXT NOT NULL, answer TEXT NOT NULL, outcome TEXT NOT NULL, feedback TEXT NOT NULL,
    due TEXT, PRIMARY KEY(doc, pair, step)
);
"""


class Scenario(BaseModel):
    situation: str = Field(min_length=12, description="One concrete observation in declarative form. Omit both concept names.")
    answer: str
    explanation: str = Field(min_length=10)


class DocumentCheck(BaseModel):
    concepts: list[str] = Field(min_length=2, max_length=2)
    diagnostic: Scenario
    follow_up: Scenario
    transfer: Scenario


class Solution(BaseModel):
    answer: str
    supported: bool
    other_choice_also_applies: bool
    explanation_is_accurate: bool


def build_check(tutor, doc, topic, generate):
    hits = tutor.index.get(where={"doc": doc}, include=["documents", "metadatas"])
    assigned = tutor.rows("SELECT passage FROM passage_topics WHERE topic=?", topic)
    ids = {row["passage"] for row in assigned}
    records = [(pid, text) for pid, meta, text in zip(hits["ids"], hits["metadatas"], hits["documents"])
               if (topic is None or (pid in ids if ids else meta["topic"] == topic)) and len(text.split()) >= 6]
    if not records:
        raise ValueError("This topic needs explanatory text before it can support a concept check.")
    existing = tutor.rows("SELECT label, passages FROM diagnostic_sets WHERE doc=?", doc)
    used = {p for row in existing for p in json.loads(row["passages"])}
    records.sort(key=lambda record: record[0] in used)
    starts = list(range(0, min(len(records), 18), 6))
    rejected = []
    for start in (starts + starts)[:4]:
        batch = records[start:start + 6]
        texts = [text for _, text in batch]
        try:
            draft = generate(DocumentCheck, "Choose two distinct, easily confused concepts named in the notes. "
                             "Copy their short names exactly into concepts. Use one object per example with one defining feature. Avoid calculations and examples mixing both concepts. Create three DIFFERENT standalone "
                             "situations that a learner can classify as EXACTLY ONE of these concepts. Describe an observable example in a sentence, without asking a question: an initial example, a follow-up "
                             "that distinguishes the other concept, and a fresh application scenario. For each "
                             "answer use an exact concept name. Explain the deciding clue. Avoid existing pairs.",
                             {"notes": texts, "avoid_ambiguous_examples": rejected, "existing_pairs": [row["label"] for row in existing]})
            names = [n.strip() for n in draft.concepts]
            key = hashlib.sha256(json.dumps(sorted(n.casefold() for n in names)).encode()).hexdigest()
            if (len({n.casefold() for n in names if n}) < 2
                    or any(n.casefold() not in " ".join(texts).casefold() for n in names)
                    or tutor.rows("SELECT 1 FROM diagnostic_sets WHERE doc=? AND pair=?", doc, key)):
                continue
            scenarios = [draft.diagnostic, draft.follow_up, draft.transfer]
            answers = [x.answer.strip().casefold() for x in scenarios]
            if (set(answers) != {n.casefold() for n in names}
                    or len({x.situation.strip().casefold() for x in scenarios}) != 3):
                continue
            for scenario in scenarios:
                solved = generate(Solution, "Classify the situation. Return the exact name of the single "
                                  "best matching concept as answer. Set supported true only if its defining "
                                  "feature from the notes is observable in the situation. Explicitly check if the other choice also applies. "
                                  "Check the proposed explanation for factual, arithmetic and reasoning errors.",
                                  {"source_notes": texts, "choices": names, "situation": scenario.situation, "proposed_explanation": scenario.explanation})
                if (not solved.supported or solved.other_choice_also_applies or not solved.explanation_is_accurate
                        or solved.answer.strip().casefold() != scenario.answer.strip().casefold()):
                    rejected.append(scenario.situation)
                    break
            else:
                break
        except ValidationError:
            continue
    else:
        raise ValueError("Couldn’t verify a new distinction from this topic. Choose a broader topic or add notes explaining two related concepts.")
    draft.concepts = names
    for scenario in scenarios:
        scenario.answer = next(n for n in names if n.casefold() == scenario.answer.strip().casefold())
    with closing(tutor.connect()) as db, db:
        db.execute("INSERT OR IGNORE INTO diagnostic_sets VALUES(?,?,?,?,?)",
                   (doc, key, " and ".join(names), draft.model_dump_json(),
                    json.dumps([pid for pid, _ in batch])))
    return key


def pair_label(tutor, doc, pair):
    if pair in PAIRS:
        return PAIRS[pair][0]
    return tutor.rows("SELECT label FROM diagnostic_sets WHERE doc=? AND pair=?", doc, pair)[0]["label"]


def evidence_for(tutor, doc):
    hits = tutor.index.get(where={"doc": doc}, include=["documents", "metadatas"])
    found = {}
    for pair, (_, anchors) in PAIRS.items():
        sources = {}
        for anchor in anchors:
            for pid, meta, text in zip(hits["ids"], hits["metadatas"], hits["documents"]):
                if anchor in " ".join(text.lower().split()):
                    sources[pid] = (meta, text)
                    break
            else:
                break
        else:
            found[pair] = list(sources.values())
    by_id = dict(zip(hits["ids"], zip(hits["metadatas"], hits["documents"])))
    for row in tutor.rows("SELECT pair,passages FROM diagnostic_sets WHERE doc=?", doc):
        found[row["pair"]] = [by_id[p] for p in json.loads(row["passages"]) if p in by_id]
    return found


def problem(pair, stage, step, doc, tutor=None):
    # Stable on reload or concurrent tabs; later attempts get fresh parameters.
    rng = random.Random(json.dumps([doc, pair, step]))
    follow = stage == "follow-up"
    transfer = stage == "transfer"
    if pair not in PAIRS:
        data = tutor.rows("SELECT payload FROM diagnostic_sets WHERE doc=? AND pair=?", doc, pair)
        check = DocumentCheck.model_validate_json(data[0]["payload"])
        scenario = {"diagnostic": check.diagnostic, "follow-up": check.follow_up, "transfer": check.transfer}[stage]
        options = check.concepts.copy()
        rng.shuffle(options)
        return (scenario.situation.rstrip() + " Which concept applies?", options, scenario.answer, scenario.explanation,
                f"These answers suggest reviewing the distinction between {' and '.join(check.concepts)}.")
    if pair == "codes":
        if follow:
            prompt = "A binary code is known to be linear. Which rule follows from that information alone?"
            choices = ["The bitwise XOR of any two codewords is a codeword.",
                       "Every cyclic shift of a codeword is a codeword."]
            reason = "Linearity gives closure under binary addition (XOR). Closure under rotation requires cyclicity."
        else:
            # Vary the word length on transfer to guarantee a new first review example.
            width = 4 if not transfer else 5 + step % 4
            while True:
                a, b = rng.sample(range(1, 2**width), 2)
                shifted = ((a << 1) % (2**width)) | (a >> (width - 1))
                if shifted not in (0, a, b, a ^ b):
                    break
            x, y, total, rotation = [format(v, f"0{width}b") for v in (a,b,a ^ b,shifted)]
            prompt = f"A binary linear code contains {x} and {y}. Which additional word must it contain?"
            choices = [total, rotation]
            reason = f"{x} XOR {y} is {total}. The other choice, {rotation}, rotates {x}; linearity alone does not guarantee it."
        confusion = "Applied the cyclic-shift rule when only linearity was given."
    elif pair == "equalizers":
        if follow:
            prompt = "Which clue specifically points to RLS in this chapter’s comparison with LMS?"
            choices = ["A recursive least-squares update using an error criterion over received samples.",
                       "A stochastic-gradient step to reduce mean square error."]
            reason = "RLS recursively updates a least-squares solution. The stochastic-gradient update describes LMS."
        elif transfer:
            prompt = "A receiver replaces its stochastic-gradient update with recursive least squares to improve convergence. Which algorithm is it switching to?"
            choices = ["RLS", "LMS"]
            reason = "The replacement uses recursive least squares (RLS). The stochastic-gradient method being replaced is LMS."
        else:
            prompt = "An equalizer uses a stochastic-gradient update to minimize mean square error. Which algorithm is described?"
            choices = ["LMS", "RLS"]
            reason = "LMS uses a stochastic-gradient update. The chapter contrasts it with the faster-converging recursive least-squares approach."
        confusion = "Interchanged the LMS and RLS update rules."
    else:
        if follow:
            prompt = "Which receiver operation identifies selection diversity?"
            choices = ["Route the single branch with the highest instantaneous SNR to the demodulator.",
                       "Co-phase the branches and combine them with unity weights."]
            reason = "Selection routes one branch. Equal-gain combining uses signals from multiple co-phased branches."
        elif transfer:
            snrs = rng.sample(range(5, 25), 3)
            best = "ABC"[snrs.index(max(snrs))]
            prompt = f"A selection receiver sees SNRs of {snrs[0]}, {snrs[1]}, and {snrs[2]} dB on A, B, and C. What does it do?"
            choices = [f"Use branch {best} alone.", "Co-phase and sum all three branches with unity weights."]
            reason = f"Branch {best} has the highest instantaneous SNR. Combining all three with unity weights would be equal-gain diversity."
        else:
            prompt = "A receiver co-phases all antenna branches and combines them with unity weights. Which diversity method is it using?"
            choices = ["Equal-gain combining", "Selection diversity"]
            reason = "Unity weights and co-phasing identify equal-gain combining. Selection uses only the strongest branch."
        confusion = "Interchanged branch selection and equal-gain combining."
    correct = choices[0]
    rng.shuffle(choices)
    return prompt, choices, correct, reason, confusion


def history(tutor, doc, pair):
    return tutor.rows("SELECT * FROM diagnostic_answers WHERE doc=? AND pair=? ORDER BY step", doc, pair)


def next_stage(rows, today):
    if not rows:
        return "diagnostic"
    last = rows[-1]
    if last["outcome"] == "Follow-up needed":
        return "follow-up"
    if last["due"] and last["due"] <= today.isoformat():
        return "transfer"
    return None


def record(tutor, doc, pair, step, choice, today=None):
    today = today or date.today()
    with closing(tutor.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT * FROM diagnostic_answers WHERE doc=? AND pair=? ORDER BY step",
                          (doc, pair)).fetchall()
        if len(rows) != step:
            return
        stage = next_stage(rows, today)
        if stage is None:
            raise ValueError("This review is already scheduled.")
        prompt, options, correct, reason, confusion = problem(pair, stage, step, doc, tutor)
        if choice not in options:
            raise ValueError("Choose one of the current answers.")
        due = None
        if choice == correct:
            outcome = {"diagnostic":"Correct on first attempt", "follow-up":"Distinguished on follow-up",
                       "transfer":"Applied on a new problem"}[stage]
            if stage != "transfer":
                due = today + timedelta(days=3)
        elif stage == "follow-up":
            outcome = "Repeated confusion"
            reason = confusion + " " + reason
            due = today + timedelta(days=1)
        else:
            outcome = "Follow-up needed"
            reason = "Try a second question about the underlying rule."
        db.execute("INSERT INTO diagnostic_answers VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (doc, pair, step, stage, today.isoformat(), prompt, choice, outcome, reason, due))
