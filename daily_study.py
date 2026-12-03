"""Rank learning activities from recorded history, scoped to the active library."""
from datetime import date

from diagnostics import pair_label
from tutor import EMBED


def activities(tutor, today=None):
    day = (today or date.today()).isoformat()
    ranked = []
    for row in tutor.rows("""
        SELECT a.*, d.title FROM diagnostic_answers a JOIN documents d ON d.id=a.doc
        WHERE d.model=? AND a.step=(SELECT MAX(b.step) FROM diagnostic_answers b
                                    WHERE b.doc=a.doc AND b.pair=a.pair)
    """, EMBED):
        pending = row["outcome"] == "Follow-up needed"
        if not pending and (not row["due"] or row["due"] > day):
            continue
        reason = (f"On {row['day']} you chose “{row['answer']}”. A follow-up will check the underlying rule."
                  if pending else f"Your {row['day']} result was “{row['outcome']}”. A new application problem is due {row['due']}.")
        rank = (0 if pending else 1, row["day"] if pending else row["due"])
        ranked.append((rank, dict(kind="check", key=row["pair"], doc=row["doc"], title=row["title"],
                                  name=pair_label(tutor, row["doc"], row["pair"]), reason=reason,
                                  action="Resume follow-up" if pending else "Start review")))

    for row in tutor.rows("""
        SELECT t.*,d.title,COUNT(a.question) AS attempts, SUM(a.correct) AS correct,
               MAX(a.answered) AS last_day,
               MAX(s.question IS NOT NULL AND a.question IS NULL) AS pending
        FROM topics t JOIN documents d ON d.id=t.doc
        LEFT JOIN questions q ON q.topic=t.id LEFT JOIN attempts a ON a.question=q.id
        LEFT JOIN session_questions s ON s.question=q.id
        WHERE d.model=? GROUP BY t.id ORDER BY t.rowid
    """, EMBED):
        n = row["attempts"]
        if row["due"] and row["due"] <= day:
            rank = (1, row["due"])
            reason = f"Review due {row['due']}. You answered {row['correct']} of {n} correctly; your last practice was {row['last_day']}."
            action = "Start review"
        else:
            rank = (3, n, row["last_day"] or "")
            reason = ("Unexplored · You haven’t answered a practice question on this topic yet." if not n
                      else f"Optional practice · {n} recorded answers. Your next scheduled review is {row['due']}.")
            action = "Start practice"
        if row["pending"]:
            if rank[0] == 3:
                rank = (2, "")
            reason = "Your source-backed question is saved and waiting for an answer. " + reason
            action = "Resume practice"
        ranked.append((rank, dict(kind="topic", key=row["id"], doc=row["doc"], title=row["title"],
                                  name=row["name"], reason=reason, action=action)))
    return [item for _, item in sorted(ranked, key=lambda entry: entry[0])]
