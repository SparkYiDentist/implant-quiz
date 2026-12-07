"""Parse per-page OCR JSON into structured questions.

Layouts handled:
- A1/A2/X: stem, 5 labelled options, 正确答案, 解析
- A3/A4: "(NN共用题干) case..." block, then numbered question + options
- B1: "(NN)共用备选答案" + 5 shared options, then numbered question;
      the row of A-E letters before the answer line is an answer-selector, ignored.
Pages are phone screenshots with varying margins/zoom, so all thresholds are
derived from the answer line x-position and the median option pitch.
"""
import glob
import json
import os
import re
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
OCR_DIR = os.path.join(HERE, "ocr_out")
OUT = os.path.join(HERE, "questions_raw.json")

TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")
TYPE_HEAD = re.compile(r"^(A1|A2|A3|A4|B1|B2|X)\s*型题")
LABEL = re.compile(r"^([A-E])\s*(.*)$")
NAV = {"查看试卷", "上一题", "下一题"}
HEADER_RE = re.compile(r"^\d+\s*/\s*\d+$")
CASE_RE = re.compile(r"^[(（][^)）]*共用题[干千]")
SHARED_RE = re.compile(r"^[(（][^)）]{0,8}[)）]?\s*共用备选答案")


def load_lines(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    navs = [l["y"] for l in raw if l["t"].strip() in ("上一题", "下一题")]
    nav_y = min(navs) if navs else 2180
    out = []
    for l in raw:
        t = l["t"].strip()
        if not t or t in NAV or TIME_RE.match(t) or HEADER_RE.match(t):
            continue
        if l["x"] > 1050:
            continue
        if l["y"] + l.get("h", 30) > nav_y - 18:
            continue  # clipped by bottom nav
        out.append(
            {"x": l["x"], "y": l["y"], "h": l.get("h", 30), "s": l.get("s", 1), "t": t}
        )
    out.sort(key=lambda l: (l["y"], l["x"]))
    return out, nav_y


def is_label_line(t, x, margin):
    if not t or t[0] not in "ABCDE":
        return False
    if not (margin + 4 <= x <= margin + 48):
        return False  # option text column (e.g. "CAD/CAM...") / stem margin
    rest = t[1:].strip()
    if not rest:
        return True
    first = rest[0]
    if not first.isascii():
        return True  # "A 有益于..." / "C刺激被..."
    return x >= margin + 10  # "AI类"(x+12) vs "CT片示"(x-2) / "C6，C7..."(x+1)


def assemble_options(block, margin, stem_lines):
    """Cluster option text lines by vertical spacing, then map A-E by order
    and verify against any detected label glyphs."""
    labels = []  # (k, y)
    items = []  # (y, text)
    for l in block:
        t, x, y = l["t"], l["x"], l["y"]
        if "我的答案" in t.replace(" ", ""):
            continue
        if len(t) == 1 and t.isascii() and t.isalpha() and t not in "ABCDE":
            continue  # stray misread glyph
        if is_label_line(t, x, margin):
            k = t[0]
            rest = t[1:].strip()
            if all(kk != k for kk, _ in labels):
                labels.append((k, y))
            if rest:
                items.append((y, rest))
            elif len(t) > 1:
                items.append((y, rest))
            continue
        if x >= margin + 25:
            if len(t) == 1 and t.isascii() and t.isalpha():
                continue
            if x < margin + 45 and not labels:
                stem_lines.append((y, t))  # stem continuation, before any option label
            else:
                items.append((y, t))
        else:
            stem_lines.append((y, t))

    if len(labels) < 2:
        return None, f"labels {labels}"

    items.sort()
    ks = [5, 4] if len(items) >= 5 else [len(items)]
    if len(items) < 4:
        return None, f"items {len(items)} labels {sorted(k for k, _ in labels)}"

    clusters = None
    err = None
    for nopt in ks:
        gaps = [(items[i + 1][0] - items[i][0], i) for i in range(len(items) - 1)]
        cut_idx = sorted(i for _, i in sorted(gaps, reverse=True)[: nopt - 1])
        cl = []
        prev = 0
        for i in cut_idx + [len(items) - 1]:
            cl.append(items[prev : i + 1])
            prev = i + 1

        def near(i, y):
            return cl[i][0][0] - 30 <= y <= cl[i][-1][0] + 85

        bad = None
        for k, y in labels:
            if k not in "ABCDE"[:nopt]:
                bad = f"label {k} but only {nopt} options"
                break
            if any(near(i, y) and "ABCDE"[i] == k for i in range(nopt)):
                continue
            idx = min(
                range(nopt),
                key=lambda i: min(abs(y - cl[i][0][0]), abs(y - cl[i][-1][0])),
            )
            if not near(idx, y):
                bad = f"label {k}@y{y:.0f} far from cluster {idx}"
            else:
                bad = f"label {k}@y{y:.0f} maps to cluster {idx}"
            break
        if bad is None:
            clusters = cl
            break
        err = bad
    if clusters is None:
        return None, err

    options = [
        {"k": k, "t": "".join(t for _, t in sorted(cl)).strip()} for k, cl in zip("ABCDE", clusters)
    ]
    missing = [k for k in "ABCDE"[: len(clusters)] if k not in [kk for kk, _ in labels]]
    warn = f"inferred {missing}" if missing else None
    return options, warn


OVERRIDE = {}
_ovf = Path(__file__).with_name("answer_override.json")
if _ovf.exists():
    OVERRIDE = json.loads(_ovf.read_text(encoding="utf-8"))


def parse_page(lines, nav_y, expect_qno, pageno):
    qtype = None
    for l in lines:
        m = TYPE_HEAD.match(l["t"])
        if m:
            qtype = m.group(1)
            break

    ans_i = next(
        (i for i, l in enumerate(lines) if re.search(r"正确\s*答\s*案", l["t"])), None
    )
    ov = OVERRIDE.get(str(pageno))
    truncated = ans_i is None and ov is not None
    if ans_i is None:
        if not truncated:
            return None, "no answer line"
        ans_i = len(lines)
    margin = lines[ans_i]["x"] if ans_i < len(lines) else None
    is_b1 = qtype == "B1" or any(SHARED_RE.match(l["t"]) for l in lines)

    stem_start = None
    stem_lines = []
    options = None
    warn = None

    if is_b1:
        marker_i = next((i for i, l in enumerate(lines) if SHARED_RE.match(l["t"])), None)
        if marker_i is None:
            return None, "b1 no marker"
        stem_start = next(
            (i for i in range(marker_i + 1, ans_i) if re.match(r"^\d[\d\s]*[.．,，]", lines[i]["t"])), None
        )
        if stem_start is None:
            return None, "b1 no stem"
        if margin is None:
            margin = lines[stem_start]["x"]
        options, warn = assemble_options(lines[marker_i + 1 : stem_start], margin, [])
        # stem: numbered line plus following non-selector lines
        m = re.match(r"^(\d[\d\s]*?)[.．,，]\s*(.*)$", lines[stem_start]["t"])
        qno = int(re.sub(r"\s", "", m.group(1)))
        qtext = re.sub(r"^[a-z](?=[一-龥])", "", m.group(2))
        stem_lines = [(lines[stem_start]["y"], qtext)]
        for l in lines[stem_start + 1 : ans_i]:
            t = l["t"]
            if l["x"] < margin + 55 and not re.match(r"^[A-E]{1,2}$", t):
                stem_lines.append((l["y"], t))
            elif l["x"] < margin + 55:
                if re.match(r"^[A-E]$", t):
                    break  # horizontal answer selector row ends the stem
                continue
    else:
        marker_i = next((i for i, l in enumerate(lines) if CASE_RE.match(l["t"])), None)
        cands = [i for i, l in enumerate(lines) if i < ans_i and re.match(r"^\d[\d\s]*[.．,，]", l["t"])]
        if not cands:
            return None, "no stem"
        exact = [i for i in cands if int(re.sub(r"\s", "", re.match(r"^(\d[\d\s]*?)[.．,，]", lines[i]["t"]).group(1))) == expect_qno]
        stem_start = exact[-1] if exact else cands[0]
        m = re.match(r"^(\d[\d\s]*?)[.．,，]\s*(.*)$", lines[stem_start]["t"])
        qno = int(re.sub(r"\s", "", m.group(1)))
        qtext = re.sub(r"^[a-z](?=[一-龥])", "", m.group(2))
        stem_lines = [(lines[stem_start]["y"], qtext)]
        if marker_i is not None and marker_i < stem_start:
            case_parts = []
            for j, l in enumerate(lines[marker_i:stem_start]):
                t = l["t"]
                if j == 0:
                    t = CASE_RE.sub("", t).lstrip(")]）")
                case_parts.append(t)
            case = "".join(case_parts).strip()
            if case:
                stem_lines = [(lines[marker_i]["y"] - 1, case + "\n")] + stem_lines
        elif qtype in ("A3", "A4") and stem_start > 0:
            # shared-case header scrolled off-screen; keep the visible fragment
            frag = [
                l for l in lines[:stem_start]
                if not TYPE_HEAD.match(l["t"]) and len(l["t"]) >= 3
                and re.search(r"[\u4e00-\u9fa5]", l["t"])
            ]
            frag.sort(key=lambda l: l["y"])
            case = "".join(l["t"] for l in frag).strip()
            if case:
                stem_lines = [(frag[0]["y"] - 1, case + "\n")] + stem_lines
        if margin is None:
            margin = lines[stem_start]["x"]
        options, warn = assemble_options(lines[stem_start + 1 : ans_i], margin, stem_lines)

    if options is None:
        return None, warn

    stem = "".join(t for _, t in sorted(stem_lines)).strip()
    stem = re.sub(r"\n+", "\n", stem)

    if truncated:
        answer = ov
    else:
        ans_txt = lines[ans_i]["t"]
        m = re.search(r"正确\s*答\s*案\s*[:：]?\s*([A-E](?:\s*[,，、]?\s*[A-E])*)", ans_txt)
        answer = "".join(sorted(set(re.sub(r"[^A-E]", "", m.group(1))))) if m else ""

    expl_lines = []
    for l in ([] if truncated else lines[ans_i + 1 :]):
        if "我的答案" in l["t"].replace(" ", ""):
            continue
        if l["x"] > margin + 80:
            continue
        if l["y"] > nav_y - 260 and l.get("s", 1) < 0.85:
            continue  # faint clipped fragment right above nav bar
        if len(l["t"]) <= 2 and not l["t"].endswith(("。", "．")):
            continue
        expl_lines.append((l["y"], l["t"]))
    explanation = ""
    if expl_lines:
        joined = "".join(t for _, t in sorted(expl_lines))
        explanation = re.sub(r"^解析\s*[:：]\s*", "", joined).strip()

    return {
        "qno": qno,
        "type": qtype,
        "stem": stem,
        "options": options,
        "answer": answer,
        "explanation": explanation,
    }, warn


def main():
    files = sorted(glob.glob(os.path.join(OCR_DIR, "page_*.json")))
    questions = []
    problems = []
    for f in files:
        pageno = int(os.path.basename(f)[5:8])
        lines, nav_y = load_lines(f)
        q, warn = parse_page(lines, nav_y, (pageno - 1) % 100 + 1, pageno)
        if q is None:
            problems.append((pageno, warn))
            continue
        exam = (pageno - 1) // 100 + 1
        expect_no = (pageno - 1) % 100 + 1
        q["page"] = pageno
        q["exam"] = exam
        q["id"] = f"E{exam}-{q['qno']:03d}"
        if warn:
            problems.append((pageno, warn))
        if not q["answer"]:
            problems.append((pageno, "empty answer"))
        if q["type"] in ("A1", "A2", "A3", "A4", "B1") and len(q["answer"]) > 1:
            problems.append((pageno, f"{q['type']} multi answer {q['answer']}"))
        if not q["stem"]:
            problems.append((pageno, "empty stem"))
        keys = {o["k"] for o in q["options"]}
        bad = [a for a in q["answer"] if a not in keys]
        if bad:
            problems.append((pageno, f"answer {q['answer']} not in options {sorted(keys)}"))
        for o in q["options"]:
            if not o["t"]:
                problems.append((pageno, f"empty option {o['k']}"))
        if q["qno"] != expect_no:
            problems.append((pageno, f"qno {q['qno']} != {expect_no}"))
        questions.append(q)

    seen = set()
    for q in questions:
        if q["id"] in seen:
            problems.append((q["page"], f"duplicate id {q['id']}"))
        seen.add(q["id"])

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=1)
    print("pages:", len(files), "questions:", len(questions), "problems:", len(problems))
    for p in problems:
        print(p)
    types = {}
    for q in questions:
        types[q["type"]] = types.get(q["type"], 0) + 1
    print("types:", types)
    print("no explanation:", sum(1 for q in questions if not q["explanation"]))


if __name__ == "__main__":
    main()
