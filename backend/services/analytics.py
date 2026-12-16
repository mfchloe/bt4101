"""Class analytics, built from accepted essays only.

"Ask about your class" never lets the AI write SQL or see the marks: the AI
only picks one of the fixed, read-only questions below and fills in its
arguments, then the app runs it, so every number in an answer comes straight
from the database.
"""
import json
from collections import Counter
from datetime import datetime

from config import AT_RISK_MAX, WEAKNESS_TAGS
from services.llm import chat_json


def _date(timestamp):
    # SQLite stores UTC as "2026-10-26 02:16:46"
    d = datetime.strptime(timestamp[:10], "%Y-%m-%d")
    return f"{d.day} {d:%b %Y}"


def _num(x):
    """24.0 -> "24", 7.25 -> "7.3"."""
    x = round(x, 1)
    return str(int(x)) if x == int(x) else str(x)


def accepted_essays(conn):
    """Every accepted essay with the teacher's final mark per criterion, oldest batch first.

    Marks come from the essay's latest marking run; a criterion the teacher
    left unchanged has no final_score, so the AI's mark stands.
    """
    rows = conn.execute(
        """SELECT s.id, s.assignment_id, s.student_id, st.display_name AS student,
                  s.weakness_tags, s.accepted_at,
                  a.sbb, a.format, a.theme, a.question, a.created_at,
                  c.criterion, c.max_mark, COALESCE(c.final_score, c.ai_score) AS score
           FROM submissions s
           JOIN students st ON st.id = s.student_id
           JOIN assignments a ON a.id = s.assignment_id
           JOIN marking_runs r ON r.id = (
               SELECT MAX(id) FROM marking_runs WHERE submission_id = s.id)
           JOIN criterion_scores c ON c.run_id = r.id
           WHERE s.status = 'accepted'
           ORDER BY a.created_at, a.id, s.id, c.id"""
    ).fetchall()

    essays = {}
    for row in rows:
        essay = essays.get(row["id"])
        if essay is None:
            essay = essays[row["id"]] = {
                "id": row["id"],
                "assignmentId": row["assignment_id"],
                "studentId": row["student_id"],
                "student": row["student"],
                "sbb": row["sbb"],
                "weaknesses": json.loads(row["weakness_tags"] or "[]"),
                "criteria": [],
                "assignment": {
                    "id": row["assignment_id"],
                    "sbb": row["sbb"],
                    "format": row["format"],
                    "theme": row["theme"],
                    "question": row["question"] or "",
                    "date": _date(row["created_at"]),
                },
            }
        essay["criteria"].append({"name": row["criterion"], "score": row["score"], "max": row["max_mark"]})

    for essay in essays.values():
        essay["total"] = sum(c["score"] for c in essay["criteria"])
        essay["maxTotal"] = sum(c["max"] for c in essay["criteria"])
    return list(essays.values())


def assignments_of(essays):
    """The marking batches that have accepted essays, oldest first, with how many."""
    batches = {}
    for e in essays:
        batch = batches.setdefault(e["assignmentId"], {**e["assignment"], "essays": 0})
        batch["essays"] += 1
    return list(batches.values())


def overview(essays):
    """Essays without the nested assignment, plus the batch list for the filter."""
    return {
        "assignments": assignments_of(essays),
        "essays": [{k: v for k, v in e.items() if k != "assignment"} for e in essays],
    }


# ---------- Read-only questions ----------
# Each returns (answer sentence, rows); rows are {"label", "value"} for the chat to list.

def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _title(assignment, length=45):
    title = assignment["question"].strip() or f'{assignment["format"]} essay on {assignment["theme"]}'
    return title if len(title) <= length else f"{title[:length - 1].rstrip()}…"


def _label(assignment):
    return f'{_title(assignment)} ({assignment["date"]})'


def _score(essay, criterion):
    """(score, max) for a criterion name or "Total"."""
    if criterion == "Total":
        return essay["total"], essay["maxTotal"]
    for c in essay["criteria"]:
        if c["name"] == criterion:
            return c["score"], c["max"]
    return None


def _averages(essays):
    """[(criterion, average, max)] in rubric order, Total last."""
    names = list(dict.fromkeys(c["name"] for e in essays for c in e["criteria"]))
    result = []
    for name in [*names, "Total"]:
        scores = [s for e in essays if (s := _score(e, name))]
        result.append((name, sum(x for x, _ in scores) / len(scores), scores[0][1]))
    return result


def _change(mine):
    """Percentage-point change from a student's first to latest essay."""
    first, last = mine[0], mine[-1]
    return 100 * (last["total"] / last["maxTotal"] - first["total"] / first["maxTotal"])


def class_overview(essays):
    students = {e["student"] for e in essays}
    totals = sorted(e["total"] for e in essays)
    rows = [{"label": f"Average {name.lower() if name == 'Total' else name}",
             "value": f"{_num(avg)}/{max_mark}"} for name, avg, max_mark in _averages(essays)]
    rows += [
        {"label": "Highest total", "value": f'{totals[-1]}/{essays[0]["maxTotal"]}'},
        {"label": "Lowest total", "value": f'{totals[0]}/{essays[0]["maxTotal"]}'},
        {"label": "At risk", "value": f"{sum(t <= AT_RISK_MAX for t in totals)} of {len(essays)}"},
    ]
    return f"{_plural(len(essays), 'accepted essay')} from {_plural(len(students), 'student')}:", rows


def ranked(essays, criterion, order, count):
    """The `count` lowest (or highest) scoring students, averaged over their essays.
    Students tied with the last one are included, so no one is silently left out."""
    by_student = {}
    for e in essays:
        score = _score(e, criterion)
        if score:
            by_student.setdefault(e["student"], []).append(score)
    if not by_student:
        return "There are no marks for that yet.", []
    averages = sorted(
        ((sum(s for s, _ in scores) / len(scores), scores[0][1], name)
         for name, scores in by_student.items()),
        reverse=order == "highest",
    )
    cutoff = averages[min(count, len(averages)) - 1][0]
    keep = [a for a in averages if (a[0] >= cutoff if order == "highest" else a[0] <= cutoff)]
    what = "total" if criterion == "Total" else f"{criterion} mark"
    first = (f"The {order} {what} is" if len(keep) == 1
             else f"The {len(keep)} {order} {what}s are")
    return (
        f"{first}:",
        [{"label": name, "value": f"{_num(avg)}/{max_mark}"} for avg, max_mark, name in keep],
    )


COMPARISONS = {
    "below": lambda s, m: s < m,
    "at most": lambda s, m: s <= m,
    "above": lambda s, m: s > m,
    "at least": lambda s, m: s >= m,
    "exactly": lambda s, m: s == m,
}


def students_by_mark(essays, criterion, comparison, mark):
    test = COMPARISONS[comparison]
    hits = [(e, score) for e in essays if (score := _score(e, criterion)) and test(score[0], mark)]
    hits.sort(key=lambda h: h[1][0], reverse=comparison in ("above", "at least"))
    what = "in total" if criterion == "Total" else f"for {criterion}"
    if not hits:
        return f"No essays scored {comparison} {_num(mark)} {what}.", []
    return (
        f"{_plural(len(hits), 'essay')} scored {comparison} {_num(mark)} {what}:",
        [{"label": f'{e["student"]} · {_label(e["assignment"])}', "value": f"{s}/{m}"}
         for e, (s, m) in hits],
    )


def at_risk_students(essays):
    hits = sorted((e for e in essays if e["total"] <= AT_RISK_MAX), key=lambda e: e["total"])
    if not hits:
        return f"No essays have a total of {AT_RISK_MAX} or below.", []
    return (
        f"{len(hits)} essay{'s are' if len(hits) != 1 else ' is'} at risk "
        f"(total of {AT_RISK_MAX} or below):",
        [{"label": f'{e["student"]} · {", ".join(e["weaknesses"][:2]) or "no weaknesses tagged"}',
          "value": f'{e["total"]}/{e["maxTotal"]}'} for e in hits],
    )


def criterion_strengths(essays):
    """Rubric criteria from weakest to strongest, compared as a share of their maximum."""
    criteria = sorted((a for a in _averages(essays) if a[0] != "Total"), key=lambda a: a[1] / a[2])
    weakest, strongest = criteria[0], criteria[-1]
    return (
        f"The class is weakest in {weakest[0]} and strongest in {strongest[0]}, "
        "comparing each criterion's average with its maximum:",
        [{"label": name, "value": f"{_num(avg)}/{max_mark} ({_num(100 * avg / max_mark)}%)"}
         for name, avg, max_mark in criteria],
    )


def students_with_weakness(essays, tag):
    hits = [e for e in essays if tag in e["weaknesses"]]
    if not hits:
        return f"No essays were tagged with {tag}.", []
    return (
        f"{_plural(len(hits), 'essay')} tagged with {tag}:",
        [{"label": f'{e["student"]} · {_label(e["assignment"])}',
          "value": f'{e["total"]}/{e["maxTotal"]}'} for e in sorted(hits, key=lambda e: e["total"])],
    )


def common_weaknesses(essays):
    counts = Counter(t for e in essays for t in e["weaknesses"]).most_common()
    if not counts:
        return "No weaknesses have been tagged on these essays.", []
    n = len(essays)
    return (
        f"Weaknesses tagged across {_plural(n, 'essay')}, most common first:",
        [{"label": tag, "value": f"{count} of {n}"} for tag, count in counts],
    )


def assignment_summary(essays, assignment_id):
    batch = [e for e in essays if e["assignmentId"] == assignment_id]
    a = batch[0]["assignment"]
    n = len(batch)
    rows = [{"label": "Average total" if name == "Total" else name, "value": f"{_num(avg)}/{max_mark}"}
            for name, avg, max_mark in _averages(batch)]
    rows.append({"label": "At risk", "value": f'{sum(e["total"] <= AT_RISK_MAX for e in batch)} of {n}'})
    weak = Counter(t for e in batch for t in e["weaknesses"]).most_common(3)
    if weak:
        rows.append({"label": "Most common weaknesses", "value": ", ".join(t for t, _ in weak)})
    return f'{_plural(n, "accepted essay")} for "{_title(a, 80)}" ({a["sbb"]}, {a["date"]}):', rows


def compare(essays, by):
    """Average total per essay assignment or per level, highest first."""
    groups = {}
    for e in essays:
        key = e["sbb"] if by == "level" else e["assignmentId"]
        groups.setdefault(key, []).append(e)
    rows = []
    for key, group in groups.items():
        avg = sum(e["total"] for e in group) / len(group)
        label = key if by == "level" else _label(group[0]["assignment"])
        rows.append((avg / group[0]["maxTotal"], {
            "label": f"{label} · {_plural(len(group), 'essay')}",
            "value": f'{_num(avg)}/{group[0]["maxTotal"]}'}))
    rows.sort(key=lambda r: r[0], reverse=True)
    what = "level" if by == "level" else "essay"
    return f"Average total for each {what}, highest first:", [row for _, row in rows]


def student_progress(essays, student):
    mine = [e for e in essays if e["student"] == student]
    rows = []
    for e in mine:
        breakdown = ", ".join(f'{c["name"]} {c["score"]}/{c["max"]}' for c in e["criteria"])
        rows.append({"label": f'{_label(e["assignment"])} · {breakdown}',
                     "value": f'{e["total"]}/{e["maxTotal"]}'})
    if mine[-1]["weaknesses"]:
        rows.append({"label": "Latest weaknesses", "value": ", ".join(mine[-1]["weaknesses"])})
    if len(mine) == 1:
        return f"{student} has 1 accepted essay so far:", rows
    change = _change(mine)
    trend = f"up {_num(change)}" if change > 0 else f"down {_num(-change)}" if change < 0 else "no change"
    return (f"{student} has {len(mine)} accepted essays; from the first to the latest, "
            f"{trend} percentage points:", rows)


def change_over_time(essays, direction):
    """Students whose total rose (or fell) most from their first to latest essay."""
    by_student = {}
    for e in essays:
        by_student.setdefault(e["student"], []).append(e)
    changes = [(_change(mine), name, mine[0], mine[-1])
               for name, mine in by_student.items() if len(mine) >= 2]
    if not changes:
        return "No student has two accepted essays yet, so changes over time can't be measured.", []
    if direction == "declined":
        changes = sorted((c for c in changes if c[0] < 0), key=lambda c: c[0])
        if not changes:
            return "No student's total has gone down from their first to latest essay.", []
    else:
        changes.sort(key=lambda c: c[0], reverse=True)
    return (
        "Change from each student's first to latest essay, in percentage points:",
        [{"label": name,
          "value": f'{"+" if ch > 0 else ""}{_num(ch)} ({f["total"]}/{f["maxTotal"]} → '
                   f'{l["total"]}/{l["maxTotal"]})'}
         for ch, name, f, l in changes[:5]],
    )


HELP = ("I can answer questions about the class average, the lowest or highest scores, marks "
        "above or below a score, at-risk students, the strongest and weakest criteria, common "
        "weaknesses and who has them, how the class did on an essay, comparisons between essays "
        "or levels, one student's progress, and who improved or declined the most.")

ASK_PROMPT = """A teacher is asking about their students' essay marks. Choose the ONE function below that answers the question and fill in its arguments. You don't see the marks: the app runs the function.

Functions:
- class_overview {{}}: the class average, average per criterion, highest and lowest totals, number of essays and students
- ranked {{"criterion": <one of: {criteria}, Total>, "order": "lowest" or "highest", "count": <number of students, 1 if the question asks for one>}}: the lowest or highest scoring students, e.g. "who scored lowest", "top 3 for Content"
- students_by_mark {{"criterion": <one of: {criteria}, Total>, "comparison": "below", "at most", "above", "at least" or "exactly", "mark": <number>}}: essays compared with a given mark, e.g. "who scored above 25", "who got at least 8 for Content"
- at_risk_students {{}}: essays with a total of {at_risk} or below; only when the question asks who is at risk or needs support
- criterion_strengths {{}}: which rubric criterion the class is weakest or strongest in
- students_with_weakness {{"weakness": <one of: {tags}>}}: which students have a given weakness, e.g. "who struggles with grammar"
- common_weaknesses {{}}: the most common weaknesses across the class
- assignment_summary {{"assignment_id": <id from the list below>}}: how the class did on one essay assignment
- compare {{"by": "essay" or "level"}}: compare average totals between essay assignments, or between levels (G1, G2, G3)
- student_progress {{"student": <name from the list below>}}: one student's marks, criterion scores and weaknesses over time
- change_over_time {{"direction": "improved" or "declined"}}: students whose totals rose or fell most from their first to latest essay
- none {{}}: no function above answers the question

Assignments:
{assignments}

Students: {students}

Question: {question}

Return ONLY a JSON object: {{"function": "<name>", "args": {{...}}}}"""


def _match(value, options):
    """The option equal to value (ignoring case), else the first one containing it."""
    wanted = str(value or "").strip().lower()
    return next((o for o in options if o.lower() == wanted), None) or next(
        (o for o in options if wanted and wanted in o.lower()), None)


def ask(question, essays, assignment_id=None):
    """Answer with {answer, rows}. essays are already limited to the selected level;
    assignment_id is the page's essay filter, which applies to the questions about
    a set of essays but not to comparisons or changes over time."""
    if not essays:
        return {"answer": "There are no accepted essays to answer from yet.", "rows": []}
    scoped = [e for e in essays if e["assignmentId"] == assignment_id] if assignment_id else essays
    if not scoped:
        return {"answer": "There are no accepted essays for the selected essay.", "rows": []}
    batches = assignments_of(essays)
    criteria = list(dict.fromkeys(c["name"] for e in essays for c in e["criteria"]))
    students = sorted({e["student"] for e in essays})

    prompt = ASK_PROMPT.format(
        criteria=", ".join(criteria),
        at_risk=AT_RISK_MAX,
        tags=", ".join(WEAKNESS_TAGS),
        assignments="\n".join(
            f'- id {a["id"]}: {a["sbb"]}, {a["date"]}, {a["format"]} on {a["theme"]}: "{a["question"]}"'
            for a in batches),
        students=", ".join(students),
        question=question,
    )
    try:
        choice = chat_json(prompt)
        name = str(choice.get("function", "none"))
        args = choice.get("args") or {}
    except ValueError:
        name, args = "none", {}
    if not isinstance(args, dict):
        args = {}

    criterion = _match(args.get("criterion"), [*criteria, "Total"])
    try:
        mark = float(args.get("mark"))
    except (TypeError, ValueError):
        mark = None

    result = None
    if name == "class_overview":
        result = class_overview(scoped)
    elif name == "ranked":
        order = args.get("order") if args.get("order") in ("lowest", "highest") else "lowest"
        try:
            count = max(1, int(args.get("count") or 1))
        except (TypeError, ValueError):
            count = 1
        result = ranked(scoped, criterion or "Total", order, count)
    elif name == "students_by_mark":
        comparison = args.get("comparison") if args.get("comparison") in COMPARISONS else "below"
        if criterion and mark is not None:
            result = students_by_mark(scoped, criterion, comparison, mark)
    elif name == "at_risk_students":
        result = at_risk_students(scoped)
    elif name == "criterion_strengths":
        result = criterion_strengths(scoped)
    elif name == "students_with_weakness":
        tag = _match(args.get("weakness"), WEAKNESS_TAGS)
        if tag:
            result = students_with_weakness(scoped, tag)
    elif name == "common_weaknesses":
        result = common_weaknesses(scoped)
    elif name == "assignment_summary":
        ids = {a["id"] for a in batches}
        try:
            chosen = int(args.get("assignment_id"))
        except (TypeError, ValueError):
            chosen = None
        if chosen not in ids:
            # "How did the class do?" with one essay selected or only one essay marked
            chosen = assignment_id or (batches[0]["id"] if len(batches) == 1 else None)
        if chosen in ids:
            result = assignment_summary(essays, chosen)
    elif name == "compare":
        result = compare(essays, "level" if args.get("by") == "level" else "essay")
    elif name == "student_progress":
        student = _match(args.get("student"), students)
        if not student:
            return {"answer": "I couldn't find that student in the accepted essays.", "rows": []}
        result = student_progress(essays, student)
    elif name == "change_over_time":
        result = change_over_time(essays, "declined" if args.get("direction") == "declined" else "improved")

    if result is None:
        return {"answer": HELP, "rows": []}
    answer, rows = result
    return {"answer": answer, "rows": rows}
