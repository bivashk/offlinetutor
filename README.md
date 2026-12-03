# StudyLoop — Offline AI Tutor

The Dashboard brings study material, syllabus, written practice, feedback, topic accuracy and upcoming reviews into one workspace. The app runs on localhost and keeps documents and study history under `data/`.

## Run locally

Use Python 3.12 and Ollama. From this directory:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start Ollama with `OLLAMA_NO_CLOUD=1 ollama serve` if the service is stopped. In another terminal:

```sh
ollama pull llama3.2
ollama pull nomic-embed-text
.venv/bin/streamlit run app.py
```

Open the local URL printed by Streamlit. Model downloads are a one-time setup. Set `TUTOR_CHAT_MODEL` or `TUTOR_EMBED_MODEL` before launch to select another installed model. Each embedding model has a separate index. Import documents again when switching embedding models.

## Study flow

1. In **Library**, add a document and give it a starting topic. Markdown headings in pasted notes create additional topics. PDF references use the physical page number starting at 1.
2. In **Ask my notes**, select a document. The tutor combines ChromaDB semantic matches with exact term matches from the selected document to retrieve up to six passages; the chat model receives those passages with numbered references.
3. In **Practice**, pick a topic. The app chooses a passage, preferring those used least often, and generates a conceptual question from a complete bullet or passage. A second model call checks the choices and explanation against that evidence before the question is shown. SQLite stores the answer key before submission.
4. Open **Today's review** to see due, new, and upcoming topics. A miss schedules a review tomorrow. Consecutive correct answers schedule reviews after 3, 7, then 14 days.

### Offline dashboard

After the one-time dependency and model installation, start Ollama and Streamlit locally. Use installed on-device models for both generation and embeddings. Read digital PDFs, paste text, or import photos of printed notes with local OCR (macOS Vision with Swift command-line tools, or locally installed Tesseract). For a scanned PDF, import page images. Saved URL import accepts local HTML or pasted page text and saves a copy by URL. Original webpages need to be saved while available. No webpage assets are fetched.

New dashboard imports organize passages into document and topic sections. Generate a practice question, write an answer, inspect the local model’s feedback and supporting passage, and confirm or correct the grade before saving it. Progress shows recorded accuracy and the number of attempts. Revision includes regular topics and concept checks. Documents and learning history are stored locally in SQLite and ChromaDB.

### Organize a chapter by topic

Open the document in Library and choose **Detect topics**. It groups existing indexed passages using slide headings, with continuation pages carried into the preceding section. New PDFs also use available bookmarks during import. Select a topic to practice, rename it, or merge it with another topic in the same document. Earlier questions follow their source passages, and review dates are recalculated from the saved attempts. Topic detection works locally without generating new embeddings.

### Concept checks

Select a document in **Concept checks**, open **Build a check from your notes**, choose a source topic, and generate a check. Local Ollama drafts a distinction using two concepts present in the source passages and creates three questions. A second call solves the questions using the notes before the app saves them. Checks, source passages, and answer history are scoped to the selected document. Existing authored checks are also available when their evidence appears in that document.

A missed question opens a follow-up. Repeating the confusion schedules an application problem for tomorrow. Answering the diagnostic or follow-up correctly schedules it in three days. **Today's review** lists pending checks and the learning history keeps the prompt, answer, feedback and date.

### Today's study session

The dashboard selects one activity and explains the recommendation using the learner’s recorded history. An unanswered diagnostic follow-up takes priority, followed by the oldest due topic or concept review, unfinished session questions, and topics with the fewest attempts. An unanswered session question persists across launches. After answering, return to the dashboard for the next activity.

### Launch on macOS

After the one-time installation above, double-click **Start Tutor.command**. The launcher checks both installed models, starts local Ollama if needed, and opens the dashboard. It reuses an existing tutor instance or selects a free localhost port.

### Portfolio walkthrough

1. Import a chapter. Show its extracted topics and the page metadata retained on each passage.
2. Ask a question and inspect the supporting passage. Retrieval combines ChromaDB vector search with exact-term matches scoped to the selected document.
3. Start the recommended activity. For topic practice, the tutor retrieves passages assigned to that topic, generates a question with local Ollama, and checks its choices against the evidence.
4. Answer, inspect the source, and return to the dashboard. SQLite stores the attempt and review date. Reopen the app to show how that history determines the next activity.

### Local retrieval benchmark

Run **.venv/bin/python benchmark.py --details** with local Ollama running. The command indexes three original study documents in a temporary library and uses the app’s retrieval code. Each document contains eight passages and ten questions. For the eight answerable questions per subject, a hit means the labeled supporting passage appeared in the first three results. The remaining two questions per subject ask for information absent from the notes.

| Retrieval method | Supporting passage in top three |
| --- | --- |
| Keyword | 19/24 (79.2%) |
| Embeddings | 23/24 (95.8%) |
| Hybrid | 22/24 (91.7%) |

This run used nomic-embed-text for embeddings and llama3.2 for answers. The hybrid tutor explicitly declined all 6 unsupported questions. This counts the app’s insufficient-evidence response. Answer quality on supported questions is a separate measurement.

* **Where hybrid helped.** For “Why can rain falling on opposite sides of a ridge reach different rivers?”, embedding search returned passages on meanders, weathering and deposition. Hybrid search promoted the drainage-divide passage to second place.
* **Where hybrid struggled.** For “What do I sacrifice by using my own shop space instead of renting it out?”, embedding search ranked opportunity cost second. Hybrid search ranked break-even, average cost and sunk cost in the top three, missing the gold passage.

Embeddings led by one question on this small, authored dataset. The result identifies a trade-off to investigate on longer, independently labeled notes. Scores cover retrieval within a selected document and exclude OCR quality, document selection and learning outcomes. The fixtures and passage labels are in [benchmarks/fixtures.json](benchmarks/fixtures.json).
