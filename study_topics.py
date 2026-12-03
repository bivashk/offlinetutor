"""Recover slide sections from the text already stored in the local library."""
import re


def heading(text):
    # Older imports flattened line breaks. Bullet markers still delimit slide titles.
    prefix = re.split(r"[•\uf0b7\uf0d8]|\bFig\.\s|\bTable\s+\d|\b\d{1,2}-\d{1,2}-\d{4}", text, maxsplit=1)[0].strip()
    words = prefix.split()
    if not (1 <= len(words) <= 8 and prefix[0].isupper()):
        return None
    if re.search(r"[.!?=;]", prefix) or re.search(
        r"\b(is|are|was|were|the following|we|where|thus|based on)\b", prefix, re.I
    ):
        return None
    return re.sub(r"\s*[-–]\s*\d+$", "", prefix).strip(" :")


def section_labels(hits, names):
    records = sorted(zip(hits["ids"], hits["metadatas"], hits["documents"]),
                     key=lambda row: int(row[0].rsplit("-", 1)[1]))
    result = {}
    previous_page = previous_topic = None
    canonical = {}
    for passage, meta, text in records:
        original = meta["topic"]
        if original != previous_topic:
            label = names[original]
        if meta["page"] and meta["page"] != previous_page:
            candidate = heading(text)
            if candidate:
                label = canonical.setdefault(candidate.casefold(), candidate)
        result[passage] = label
        previous_page, previous_topic = meta["page"], original
    # A title-only slide cannot support a question. Keep it with the nearest
    # substantive section of its original topic.
    groups = {}
    for pid, meta, text in records:
        groups.setdefault((meta["topic"], result[pid]), []).append(text)
    substantive = {key for key, texts in groups.items()
                   if any(len(text.split()) >= 15 for text in texts)}
    anchors = {}
    for i, (pid, meta, _) in enumerate(records):
        if (meta["topic"], result[pid]) in substantive:
            anchors.setdefault(meta["topic"], []).append((i, result[pid]))
    for i, (pid, meta, _) in enumerate(records):
        options = anchors.get(meta["topic"])
        if options and (meta["topic"], result[pid]) not in substantive:
            result[pid] = min(options, key=lambda pair: abs(i - pair[0]))[1]

    acronyms = set(re.findall(r"\(([A-Z]{2,8})\)", " ".join(hits["documents"])))
    for pid, label in result.items():
        words = re.findall(r"[A-Za-z]+", re.sub(r"\s+algorithms?$", "", label, flags=re.I))
        initials = "".join(w[0] for w in words).upper()
        if initials in acronyms and "(" not in label:
            result[pid] = f"{label} ({initials})"
    return result


def pdf_pages(reader):
    bookmarks = {}
    def visit(entries):
        for entry in entries:
            if isinstance(entry, list):
                visit(entry)
            else:
                page = reader.get_destination_page_number(entry)
                if page is not None and page >= 0 and entry.title:
                    bookmarks[page] = " ".join(entry.title.split())
    visit(reader.outline)
    for index, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if index in bookmarks:
            text = "## " + bookmarks[index] + "\n" + text
        yield index + 1, text
