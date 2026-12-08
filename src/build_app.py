"""Build the single-file quiz app from parsed questions + template."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "questions_raw.json")
SRC_DOCX = os.path.join(HERE, "questions_docx.json")
FIX = os.path.join(HERE, "corrections.json")
TPL = os.path.join(HERE, "app_template.html")
DIST = os.path.join(HERE, "dist")
OUT = os.path.join(DIST, "口腔种植学600题.html")


# recurring OCR confusions in the source screenshots
NORM = [
    ("领", "颌"),
    ("颜孔", "颏孔"),
    ("骨颜部", "骨颏部"),
    ("颜神经", "颏神经"),
    ("颜神", "颏神"),
    ("颜部", "颏部"),
    ("冲洗的己定", "冲洗的氯己定"),
    ("槽唇侧", "槽嵴唇侧"),
    ("槽顶", "槽嵴顶"),
    ("伴有顶纵向", "伴有嵴顶纵向"),
    ("吸烟刁顺", "吸烟习惯"),
    ("骨重均可", "骨量均可"),
]


def fix_text(t):
    for a, b in NORM:
        t = t.replace(a, b)
    return t


def main():
    questions = json.load(open(SRC, encoding="utf-8"))
    if os.path.exists(FIX):
        fixes = json.load(open(FIX, encoding="utf-8"))
        by_page = {q["page"]: q for q in questions}
        for page_s, patch in fixes.items():
            q = by_page.get(int(page_s))
            if q:
                q.update(patch)

    # OCR-only clean-up; the .docx papers are clean text and contain valid
    # words such as 肩领 that these rules would corrupt.
    for q in questions:
        q["stem"] = fix_text(q["stem"])
        q["explanation"] = fix_text(q.get("explanation") or "")
        for o in q["options"]:
            o["t"] = fix_text(o["t"])

    if os.path.exists(SRC_DOCX):
        questions += json.load(open(SRC_DOCX, encoding="utf-8"))

    good = []
    seen = set()
    for q in questions:
        if not q["answer"] or any(not o["t"] for o in q["options"]) or not q["stem"]:
            print("skip", q["page"])
            continue
        if q["id"] in seen:
            print("dup", q["id"])
            continue
        seen.add(q["id"])
        good.append(
            {
                "id": q["id"],
                "exam": q["exam"],
                "qno": q["qno"],
                "type": q.get("type") or "A1",
                "stem": q["stem"],
                "options": q["options"],
                "answer": q["answer"],
                "explanation": q["explanation"],
            }
        )
    good.sort(key=lambda q: (q["exam"], q["qno"]))

    data = json.dumps(good, ensure_ascii=False, separators=(",", ":"))
    html = open(TPL, encoding="utf-8").read()
    html = html.replace("/*__QUESTIONS__*/", "const QUESTIONS = " + data + ";", 1)
    os.makedirs(DIST, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(DIST, "quiz-600.html"), "w", encoding="utf-8") as f:
        f.write(html)
    size = os.path.getsize(OUT) / 1024
    print(f"built {OUT}  questions={len(good)}  {size:.0f} KB")
    # sanity summary
    from collections import Counter
    print("types:", Counter(q["type"] for q in good))
    print("multi:", sum(1 for q in good if len(q["answer"]) > 1))
    print("no expl:", sum(1 for q in good if not q["explanation"]))
    for q in good:
        if q["answer"] and any(c not in "ABCDE" for c in q["answer"]):
            print("bad answer", q["id"], q["answer"])


if __name__ == "__main__":
    main()
