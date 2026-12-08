# 口腔种植学 600 题 · 刷题

单人、单文件、离线的刷题应用。题库 600 题 = 3 套人卫题库试卷截图 OCR（各 100 题）+ 3 份口腔种植学 docx 试卷（各 100 题），A1/A2/A3/A4/B1/X 型题均有。

## 在线使用

<https://sparkyidentist.github.io/implant-quiz/>

手机浏览器打开即可，可「添加到主屏幕」当应用用。进度保存在本机浏览器。

## 功能

- 分卷筛选（全部 / 卷一 ~ 卷六）
- 顺序练习、随机练习、错题本、我的收藏、背题模式
- A1–B1 单选即时判分，X 型多选提交后判分
- 每题附答案与解析（部分题源无解析）
- 错题自动记录，收藏 ★，答题进度自动保存，中断可续
- 键盘 A–E 作答（电脑上）

## 本地文件

`quiz-600.html`（与 index.html 相同）可直接双击用浏览器打开，无需联网。

## 重新构建

```
cd src
python parse_ocr.py     # 截图 OCR 结果 -> questions_raw.json（卷一~卷三）
python parse_docx.py    # D:\口腔种植学001~003.docx -> questions_docx.json（卷四~卷六）
python build_app.py     # 注入模板 -> dist/口腔种植学600题.html
```

- 卷一~卷三依赖 `ocr_out/page_*.json`（RapidOCR 输出）与 `answer_override.json`
  （个别截图答案行被裁切、改用答案标记绿色圆圈恢复的题目答案）。
- 卷四~卷六由 `parse_docx.py` 直接读取 docx 文本，按「共用题干 / 共用备选答案」
  标记推断 A3 / B1 型，多选答案推断为 X 型。

## 说明

- 题目与解析版权归原出版方所有，仅供个人学习使用。
- 卷一~卷三文本来自截图 OCR，已修正常见误识（颌/颏/嵴等），仍可能存在个别错字。
- 卷四~卷六为 docx 原文，未做 OCR 纠错。
