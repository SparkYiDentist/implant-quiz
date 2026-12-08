"""Parse the 口腔种植学001/002/003.docx question papers into structured questions.

Layout of the source documents:
  1.题干...
  A、选项
  ...
  正确答案: D
  解析：...
  （36-39共用题干）病例...
  （76-79）共用备选答案
  A、...
"""
import json
import os
import re

import docx

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "questions_docx.json")

CASE_RE = re.compile(r"^[(（]\s*(\d+)\s*[-–—~～]\s*(\d+)\s*共用题[干千]\s*[)）]?\s*(.*)$")
SHARED_RE = re.compile(r"^[(（]\s*(\d+)\s*[-–—~～]\s*(\d+)\s*[)）]?\s*共用备选答案\s*(.*)$")
Q_RE = re.compile(r"^(\d{1,3})\s*[.．、]\s*(.*)$")
OPT_RE = re.compile(r"^([A-E])\s*[、.．,，]\s*(.*)$")
DUP_KEY_RE = re.compile(r"^([A-E])\s*[、.．,，]\s*")
ANS_RE = re.compile(r"^正确答案\s*[:：]?\s*([A-E]+)\s*$")
EXPL_RE = re.compile(r"^解析\s*[:：]?\s*(.*)$")

SOURCES = [
    (4, r"D:\口腔种植学001.docx"),
    (5, r"D:\口腔种植学002.docx"),
    (6, r"D:\口腔种植学003.docx"),
]


def parse_doc(exam, path):
    lines = [p.text.strip() for p in docx.Document(path).paragraphs]
    lines = [l for l in lines if l]

    questions = []
    problems = []
    case = None          # (start, end, text) of the active 共用题干 group
    shared = None        # (start, end, options) of the active 共用备选答案 group
    cur = None
    expect = 1
    state = "idle"       # idle | stem | option | expl

    def close():
        nonlocal cur
        if cur is not None:
            questions.append(cur)
        cur = None

    for idx, line in enumerate(lines):
        m = CASE_RE.match(line)
        if m:
            close()
            case = (int(m.group(1)), int(m.group(2)), m.group(3).strip())
            shared = None
            state = "idle"
            continue
        m = SHARED_RE.match(line)
        if m:
            close()
            shared = [int(m.group(1)), int(m.group(2)), []]
            case = None
            state = "shared"
            continue

        m = Q_RE.match(line)
        if m and int(m.group(1)) == expect:
            close()
            cur = {
                "qno": expect,
                "type": None,
                "stem": m.group(2).strip(),
                "options": [],
                "answer": "",
                "explanation": "",
                "exam": exam,
                "id": f"E{exam}-{expect:03d}",
            }
            if case and case[0] <= expect <= case[1]:
                cur["type"] = "A3"
                if case[2]:
                    cur["stem"] = case[2] + "\n" + cur["stem"]
            elif shared and shared[0] <= expect <= shared[1]:
                cur["type"] = "B1"
            else:
                cur["type"] = "A1"
            expect += 1
            state = "stem"
            continue

        if cur is None:
            if shared is not None and state == "shared":
                m = OPT_RE.match(line)
                if m:
                    shared[2].append({"k": m.group(1), "t": m.group(2).strip()})
                else:
                    if shared[2]:
                        shared[2][-1]["t"] += line
                    else:
                        problems.append((exam, f"shared stray: {line[:30]}"))
            else:
                problems.append((exam, f"stray: {line[:30]}"))
            continue

        m = ANS_RE.match(line.replace(" ", ""))
        if m:
            cur["answer"] = "".join(sorted(set(m.group(1))))
            if cur["type"] == "B1" and shared:
                cur["options"] = [dict(o) for o in shared[2]]
            state = "ans"
            continue

        m = EXPL_RE.match(line)
        if m:
            cur["explanation"] = m.group(1).strip()
            state = "expl"
            continue

        if state == "expl":
            cur["explanation"] = (cur["explanation"] + line).strip()
            continue

        m = OPT_RE.match(line)
        if m and state in ("stem", "option"):
            cur["options"].append(
                {"k": m.group(1), "t": DUP_KEY_RE.sub("", m.group(2).strip())}
            )
            state = "option"
            continue

        if state == "stem":
            cur["stem"] += line
        elif state == "option":
            cur["options"][-1]["t"] += line
        elif state == "ans":
            cur["explanation"] = line
            state = "expl"
        else:
            problems.append((exam, f"unplaced q{cur['qno']}: {line[:30]}"))

    close()

    for q in questions:
        if q["type"] != "B1" and len(q["answer"]) > 1:
            q["type"] = "X"
        keys = [o["k"] for o in q["options"]]
        if not q["answer"]:
            problems.append((exam, f"q{q['qno']} empty answer"))
        if [a for a in q["answer"] if a not in keys]:
            problems.append((exam, f"q{q['qno']} answer {q['answer']} not in {keys}"))
        if keys != list("ABCDE"[: len(keys)]):
            problems.append((exam, f"q{q['qno']} option keys {keys}"))
        if len(q["options"]) < 4:
            problems.append((exam, f"q{q['qno']} only {len(q['options'])} options"))
        for o in q["options"]:
            if not o["t"]:
                problems.append((exam, f"q{q['qno']} empty option {o['k']}"))
        if not q["stem"]:
            problems.append((exam, f"q{q['qno']} empty stem"))
    return questions, problems


def main():
    allq, allp = [], []
    for exam, path in SOURCES:
        qs, ps = parse_doc(exam, path)
        print(f"exam {exam}: {len(qs)} questions from {os.path.basename(path)}")
        allq += qs
        allp += ps
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(allq, f, ensure_ascii=False, indent=1)
    print("total:", len(allq), "problems:", len(allp))
    for p in allp:
        print(" ", p)
    from collections import Counter
    print("types:", Counter(q["type"] for q in allq))
    print("no explanation:", sum(1 for q in allq if not q["explanation"]))


if __name__ == "__main__":
    main()
