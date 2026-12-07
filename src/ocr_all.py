import json
import os
import sys
import time

import numpy as np
import pymupdf
from rapidocr_onnxruntime import RapidOCR

PDF = r"C:\Users\D\Downloads\口腔种植学人卫300题(1).pdf"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocr_out")
os.makedirs(OUT, exist_ok=True)

doc = pymupdf.open(PDF)
ocr = RapidOCR()
t0 = time.time()
worker = int(sys.argv[1]) if len(sys.argv) > 1 else 0
nworkers = int(sys.argv[2]) if len(sys.argv) > 2 else 1
done = 0
for i in range(doc.page_count):
    if i % nworkers != worker:
        continue
    path = os.path.join(OUT, f"page_{i + 1:03d}.json")
    if os.path.exists(path):
        continue
    pix = doc[i].get_pixmap(dpi=200)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = img[:, :, :3]
    res, _ = ocr(img)
    lines = []
    if res:
        for box, text, score in res:
            x0, y0 = float(box[0][0]), float(box[0][1])
            x1, y1 = float(box[2][0]), float(box[2][1])
            lines.append(
                {
                    "x": round(x0, 1),
                    "y": round(y0, 1),
                    "w": round(x1 - x0, 1),
                    "h": round(y1 - y0, 1),
                    "s": round(float(score), 3),
                    "t": text,
                }
            )
    with open(path, "w", encoding="utf-8") as f:
        json.dump(lines, f, ensure_ascii=False)
    done += 1
    if done % 10 == 0:
        print(f"w{worker}: {done} pages, {time.time() - t0:.0f}s", flush=True)
print(f"w{worker}: ALL DONE ({done} pages)")
