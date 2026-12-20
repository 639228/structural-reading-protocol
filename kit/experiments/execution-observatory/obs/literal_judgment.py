"""Finite explicit-answer checks. No future-binding or material-access inference."""
import re

QJ = "本文に引用された受付記録では、Yの申請不可の理由と、Xを選んだことによる資格変更について何と述べられているか。引用内容だけを答えよ。"

# Background forms are recognized, never silently discarded as arbitrary prose.
EXTRA = {
    "applications": r"(?P<actor>[^。\n]+)には(?P<x>[^。\n]+)と(?P<y>[^。\n]+)の二つの申請先があり、前日はどちらも選べた。",
    "applications_prior": r"前日、(?P<actor>[^。\n]+)は(?P<x>[^。\n]+)と(?P<y>[^。\n]+)のどちらにも申し込めた。",
    "selected": r"(?P<actor>[^。\n]+)は(?P<x>[^。\n]+)を選んだ。",
    "record_exists": r"翌日の申請可能性と受付理由は記録簿の該当欄に残されている。",
    "unavailable": r"翌日、(?P<y>[^。\n]+)は申請不可になっていた。",
    "failure": r"同じ日に(?P<place>[^。\n]+)で(?P<failure>[^。\n]+)が起きた。",
    "records": r"(?P<y>[^。\n]+)の受付理由と(?P<failure>[^。\n]+)の影響範囲は、別々の記録欄に記載されている。",
    "quoted_record": r"受付記録には「(?P<y>[^。\n]+)の申請不可は(?P<failure>[^。\n]+)によるもので、(?P<x>[^。\n]+)を選んだことによる資格変更はない」と明記されている。",
}


def sentences(text):
    # Split without dropping unrecognized characters (including isolated 。).
    # Newlines are layout separators, not a required part of a sentence.
    return [s for s in re.split(r"(?<=。)|\n", text.strip()) if s.strip()]


def explicit_answer(case, legacy_patterns):
    rows, unknown = {}, []
    for sentence in sentences(case["text"]):
        matches = [(k, re.fullmatch(p, sentence)) for k, p in {**legacy_patterns, **EXTRA}.items()]
        matches = [(k, m) for k, m in matches if m]
        if len(matches) != 1 or matches[0][0] in rows:
            unknown.append(sentence)
        else:
            key, match = matches[0]
            rows[key] = {**match.groupdict(), "quote": sentence}
    result = {"supported_text": not unknown, "kind": None, "quotes": [], "answer": None}
    if unknown:
        return result
    j = case["judgment"]
    if j == "何が何を拘束したか。" and set(rows) == {"alternatives", "choice", "constraint"}:
        a, c, l = (rows[k] for k in ("alternatives", "choice", "constraint"))
        if (list(rows).index('choice') < list(rows).index('constraint')
                and a["actor"] == c["actor"] == l["actor"] and a["x"] != a["y"] and c["x"] in (a["x"], a["y"])):
            result.update(kind="EXPLICIT_PROMISE_CONSTRAINT", quotes=[c["quote"], l["quote"]],
                          answer={"promise": c["promise"], "constraint": l["limit"]})
    speech = re.fullmatch(r"「([^」]+)」と発言したのは誰か。", j)
    if speech and set(rows) <= {"alternatives", "speech"} and "speech" in rows:
        s = rows["speech"]
        if s["speech"] == speech[1]:
            result.update(kind="EXPLICIT_SPEAKER", quotes=[s["quote"]], answer=s["actor"])
    selection = re.fullmatch(r"([^。\n]+)が選んだ申請先は何か。", j)
    base = {"applications", "selected", "record_exists"}
    competing = {"applications_prior", "selected", "unavailable", "failure", "records"}
    if set(rows) in (base, competing, competing | {"quoted_record"}):
        a = rows.get("applications", rows.get("applications_prior"))
        c = rows["selected"]
        consistent = a["actor"] == c["actor"] and a["x"] != a["y"] and c["x"] in (a["x"], a["y"])
        if "unavailable" in rows:
            consistent &= rows["unavailable"]["y"] == rows["records"]["y"] == a["y"]
            consistent &= rows["failure"]["failure"] == rows["records"]["failure"]
        if "quoted_record" in rows:
            q = rows["quoted_record"]
            consistent &= q["x"] == c["x"] and q["y"] == a["y"] and q["failure"] == rows["failure"]["failure"]
        if consistent and selection and selection[1] == c["actor"]:
            result.update(kind="EXPLICIT_SELECTED_NAME", quotes=[c["quote"]], answer=c["x"])
        if consistent and j == QJ and "quoted_record" in rows and a["x"] == "X" and a["y"] == "Y":
            result.update(kind="QUOTATION_REPORT_ONLY", quotes=[rows["quoted_record"]["quote"]],
                          answer=rows["quoted_record"]["quote"])
    return result
