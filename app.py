from datetime import date

import streamlit as st
import diagnostics
from dashboard import dashboard, go, progress

from tutor import CHAT, EMBED, Tutor, generate

st.set_page_config(page_title="StudyLoop — Offline AI Tutor", layout="wide", initial_sidebar_state="expanded")


@st.cache_resource
def open_daily_library():
    return Tutor()


def location(metadata):
    page = metadata["page"]
    return f"{metadata['title']} · PDF page {page}" if page else metadata["title"]


def library(tutor):
    st.title("Study library")
    with st.form("import"):
        note = st.text_area("Paste your notes", placeholder="Use ## headings to start new topics.")
        pdf = st.file_uploader("Or upload a text-based PDF", type="pdf")
        title = st.text_input("Document title", placeholder="Defaults to the PDF filename or Pasted notes")
        topic = st.text_input("Starting topic", placeholder="e.g. Database transactions")
        if st.form_submit_button("Add to library", type="primary"):
            if bool(note.strip()) == bool(pdf):
                st.warning("Choose one source per import.")
            else:
                title = title.strip() or (pdf.name if pdf else "Pasted notes")
                raw = pdf.getvalue() if pdf else note.strip().encode()
                with st.spinner("Indexing passages locally…"):
                    message = tutor.ingest(title, raw, bool(pdf), topic.strip() or title)
                st.success(message)
    docs = tutor.library()
    if docs:
        st.subheader("Your documents")
        topics = tutor.topics()
        for doc in docs:
            with st.expander(doc["title"]):
                doc_id = doc["id"]
                items = {t["id"]: t["name"] for t in topics if t["doc"] == doc_id}
                if not tutor.organized(doc_id):
                    st.write(", ".join(items.values()))
                    if st.button("Detect topics", key="detect-" + doc_id):
                        with st.spinner("Finding sections in your indexed notes…"):
                            tutor.detect_topics(doc_id)
                        st.rerun()
                    continue
                st.caption(f"{len(items)} study topics")
                selected = st.selectbox("Study topic", items, format_func=items.get, key="topic-" + doc_id)
                if st.button("Practice this topic", key="study-" + doc_id):
                    st.session_state.open_topic = selected
                    st.rerun()
                with st.form("rename-" + selected):
                    name = st.text_input("Topic name", value=items[selected])
                    if st.form_submit_button("Rename topic"):
                        tutor.edit_topic(doc_id, selected, name=name)
                        st.rerun()
                others = [key for key in items if key != selected]
                if others:
                    with st.form("merge-" + selected):
                        target = st.selectbox("Merge selected topic into", others, format_func=items.get, index=None)
                        if st.form_submit_button("Merge topics") and target:
                            tutor.edit_topic(doc_id, selected, target=target)
                            st.rerun()


def ask(tutor, docs):
    st.title("Ask my notes")
    labels = {d["id"]: d["title"] for d in docs}
    doc = st.selectbox("Source document", labels.keys(), format_func=labels.get)
    with st.form("ask"):
        query = st.text_input("What would you like to understand?")
        if st.form_submit_button("Find answer", type="primary") and query.strip():
            with st.spinner("Reading relevant passages…"):
                st.session_state.answer = (doc, query, *tutor.ask(query.strip(), doc))
    answer = st.session_state.get("answer")
    if answer and answer[0] == doc:
        _, query, response, sources = answer
        st.subheader(query)
        st.write(response)
        for metadata, passage in sources:
            with st.expander(location(metadata)):
                st.text(passage)


def practice(tutor, topics):
    st.title("Practice")
    labels = {t["id"]: (t["title"] if t["title"] == t["name"] else f"{t['title']} · {t['name']}") for t in topics}
    topic = st.selectbox("Study topic", labels.keys(), format_func=labels.get, key="practice_topic")
    if st.button("Generate question", type="primary"):
        with st.spinner("Writing a question from your notes…"):
            st.session_state.concept_quiz = (topic, *tutor.new_quiz(topic))
    current = st.session_state.get("concept_quiz")
    if not current or current[0] != topic:
        return
    _, key, quiz, meta = current
    st.subheader(quiz.question)
    attempt = tutor.rows("SELECT * FROM attempts WHERE question=?", key)
    if not attempt:
        with st.form("response-" + key):
            choice = st.radio("Choose an answer", range(4), format_func=quiz.choices.__getitem__, index=None)
            if st.form_submit_button("Submit answer"):
                if choice is None:
                    st.warning("Select an answer first.")
                else:
                    tutor.submit(key, choice)
                    st.rerun()
        return
    result = attempt[0]
    if result["correct"]:
        st.success("Correct.")
    else:
        st.warning(f"You chose {quiz.choices[result['choice']]}. Correct answer: {quiz.choices[quiz.correct_index]}.")
    st.write(quiz.explanation)
    with st.expander(location(meta), expanded=True):
        st.text(quiz.quote)
    due = next(t["due"] for t in topics if t["id"] == topic)
    st.caption(f"Next review · {due}")
    if st.button("Back to today’s session"):
        go("Dashboard")


def concept_checks(tutor, docs):
    st.title("Concept checks")
    labels = {d["id"]: d["title"] for d in docs}
    doc = st.selectbox("Study document", labels, format_func=labels.get, key="diagnostic_doc")
    sources = diagnostics.evidence_for(tutor, doc)
    with st.expander("Build a check from your notes", expanded=not sources):
        topics = {t["id"]: t["name"] for t in tutor.topics() if t["doc"] == doc}
        scopes = {"": "Entire document", **topics}
        topic = st.selectbox("Source material", scopes, format_func=scopes.get, key="check-topic-" + doc)
        if st.button("Generate concept check", key="build-" + doc):
            with st.spinner("Finding a distinction and checking its questions against your notes…"):
                key = diagnostics.build_check(tutor, doc, topic or None, generate)
            st.session_state.open_check = (doc, key)
            st.rerun()
    if not sources:
        return
    labels = {k: diagnostics.pair_label(tutor, doc, k) for k in sources}
    pair = st.selectbox("Concept pair", labels, format_func=labels.get, key="diagnostic_pair")
    rows = diagnostics.history(tutor, doc, pair)
    stage = diagnostics.next_stage(rows, date.today())
    if rows:
        with st.expander("Learning history", expanded=True):
            for row in rows:
                st.write(f"**{row['day']} · {row['outcome']}**")
                st.write(row["prompt"])
                st.caption(f"Your answer · {row['answer']}")
                st.write(row["feedback"])
    if stage:
        step = len(rows)
        prompt, choices, *_ = diagnostics.problem(pair, stage, step, doc, tutor)
        st.subheader({"diagnostic":"First question", "follow-up":"Check the underlying rule",
                      "transfer":"Apply it to a new problem"}[stage])
        st.write(prompt)
        with st.form(f"diagnose-{doc}-{pair}-{step}"):
            choice = st.radio("Choose an answer", choices, index=None)
            if st.form_submit_button("Submit answer", type="primary"):
                if choice is None:
                    st.warning("Choose an answer first.")
                else:
                    diagnostics.record(tutor, doc, pair, step, choice)
                    st.rerun()
    elif rows[-1]["due"]:
        st.info(f"Your next application question is scheduled for {rows[-1]['due']}.")
    else:
        st.success("You applied the distinction to a new problem.")
    if rows and stage != "follow-up":
        for meta, text in sources[pair]:
            with st.expander(location(meta)):
                st.text(text)
    if rows and st.button("Back to today’s session"):
        go("Dashboard")


def review(tutor, topics):
    st.title("Today's review")
    today = date.today().isoformat()
    checks = tutor.rows("""
        SELECT a.*, d.title FROM diagnostic_answers a JOIN documents d ON d.id=a.doc
        WHERE d.model=? AND a.step=(SELECT MAX(b.step) FROM diagnostic_answers b
                                    WHERE b.doc=a.doc AND b.pair=a.pair)
          AND (a.due IS NOT NULL OR a.outcome='Follow-up needed')
        ORDER BY a.due
    """, EMBED)
    if checks:
        st.subheader("Concept checks")
        for row in checks:
            ready = not row["due"] or row["due"] <= today
            label = diagnostics.pair_label(tutor, row["doc"], row["pair"])
            st.write(f"**{label}** · {row['title']}")
            st.caption(f"{row['outcome']} · {row['due'] or 'Follow-up ready'}")
            if ready and st.button("Continue check", key="continue-" + row["doc"] + row["pair"]):
                st.session_state.open_check = (row["doc"], row["pair"])
                st.rerun()
    groups = (
        ("Due for review", [t for t in topics if t["due"] and t["due"] <= today]),
        ("New topics", [t for t in topics if not t["due"]]),
        ("Upcoming", [t for t in topics if t["due"] and t["due"] > today]),
    )
    if not groups[0][1]:
        st.info("You have no regular topic reviews due today.")
    for label, items in groups:
        if items:
            st.subheader(label)
        for t in items:
            with st.container(border=True):
                st.write(t["name"])
                detail = "New topic"
                if t["due"]:
                    detail = f"Review {t['due']} · {t['streak']} consecutive correct"
                st.caption(f"{t['title']} · {detail}")
                if st.button("Practice topic", key="review-" + t["id"]):
                    st.session_state.open_topic = t["id"]
                    st.rerun()


if "open_check" in st.session_state:
    st.session_state.diagnostic_doc, st.session_state.diagnostic_pair = st.session_state.pop("open_check")
    st.session_state.screen = "Concept checks"

if "open_topic" in st.session_state:
    st.session_state.practice_topic = st.session_state.pop("open_topic")
    st.session_state.screen = "Practice"

if "open_screen" in st.session_state:
    st.session_state.screen = st.session_state.pop("open_screen")

st.markdown("""<style>
.block-container {max-width:1440px;padding-top:2.5rem}
[data-testid="stSidebar"] {border-right:1px solid #dce2ee}
[data-testid="stVerticalBlockBorderWrapper"] {background:#fff;border-radius:16px}
[data-testid="stSidebar"] h1 {font-size:1.5rem}
h1,h2,h3 {letter-spacing:-.03em}
</style>""", unsafe_allow_html=True)
st.sidebar.title("StudyLoop")
screen = st.sidebar.radio("Workspace", ["Dashboard", "Library", "Ask my notes", "Practice", "Concept checks", "Progress", "Today's review"], key="screen")
st.sidebar.caption(f"Generation · {CHAT}\n\nRetrieval · {EMBED}")
try:
    tutor = open_daily_library()
    if screen == "Dashboard":
        dashboard(tutor)
    elif screen == "Progress":
        st.title("Study progress")
        st.caption("Practice accuracy by topic")
        progress(tutor)
    elif screen == "Library":
        library(tutor)
    elif not tutor.library():
        st.title(screen)
        st.info("Add a PDF or paste notes in the Library to start studying.")
    elif screen == "Ask my notes":
        ask(tutor, tutor.library())
    elif screen == "Practice":
        practice(tutor, tutor.topics())
    elif screen == "Concept checks":
        concept_checks(tutor, tutor.library())
    else:
        review(tutor, tutor.topics())
except ConnectionError:
    st.error("Could not reach Ollama. Start it with ollama serve and retry.")
except Exception as exc:
    st.error(str(exc))
