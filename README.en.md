<p align="center"><img src="docs/images/banner.png" alt="OpenGrade" width="100%"></p>

# OpenGrade

**Scan the answer sheets, let AI mark them twice, and only look at the disagreements.**

OpenGrade is a source-available, noncommercial marking desk for paper exams, built by a classroom teacher and meant to be improved together. It runs on your own computer, works with any vision-capable LLM, and is not tied to a subject or sheet layout. The interface is currently in Chinese. [中文说明](README.md)

![Demo](docs/images/demo.gif)

- 🔵 **Blue pen: the AI's suggestion.** Every question is read twice, independently. Each reading records what the student wrote, a score and a reason.
- 🔴 **Red pen: the teacher's decision.** It always wins. No later AI run can change it.

Answers on which both readings agree are totalled. Disagreements, illegible answers and cases the rubric does not cover go into a review queue. A failed or missing reading is never counted as zero.

## Try it

No API key needed. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then:

```bash
uvx --from git+https://github.com/fade2373/open-grade open-grade --demo
```

## What it does

1. **Rubric**: import from Excel, or let a model draft it from your answer key for you to check.
2. **Answer sheet**: upload a blank sheet and drag one box per question.
3. **Scans**: match papers to students in the way that fits your privacy needs: roster order, filled-in ID bubbles (fully offline), or AI reading of just the ID or name area. The roster itself is never sent. Pages are automatically aligned to the blank sheet, including rotation, scale and upside-down pages. Doubtful ones are flagged.
4. **AI marking**: two independent readings, optional arbitration, resumable. Multiple-choice answers are only transcribed by the model and scored by code.
5. **Review**: keyboard-first. Identical answers can be grouped and scored together.
6. **Results**: Excel, item analysis, and annotated papers. Each mistake is circled where that student actually wrote it: the model points to the answer, and OpenGrade tightens the circle onto the handwriting by subtracting the blank sheet. The red marks can also be printed back onto the original papers.
7. **Teach**: export a single offline HTML deck for going over the test in class. One slide per weak question: the class's real wrong answers first, then the key. Anonymous by default. A model can suggest how to explain each mistake from aggregate data only.

**Models:** any OpenAI-compatible endpoint, Anthropic, or a local model through Ollama. Without an API key, you can export a task package for an agent such as Claude Code or Codex and [import its results](docs/外部Agent阅卷.md).

## Privacy

Papers, rosters, scores and keys stay on your machine. There is no telemetry. If you use a cloud model, the cropped question images are sent to the provider you chose, with the name area masked. The server listens on localhost only; LAN access requires a token.

## Limits

AI makes mistakes, and two readings can agree on the same mistake. Trial it on a few papers and compare with your own marking first. The teacher is responsible for final scores.

## Development

```bash
uv sync && uv run open-grade --demo
uv run pytest && uv run ruff check
```

Python and FastAPI, with plain JavaScript and no build step. Almost everything is a plugin: exports, judges, student matching and model protocols all register the same way as the built-ins, and built-ins can be replaced. Tag your plugin repository `open-grade-plugin`. See [plugin development](docs/插件开发.md) and [AGENTS.md](AGENTS.md).

## License

[PolyForm Noncommercial 1.0.0](LICENSE). Teachers, schools and researchers may use, modify and share it. Commercial use is not permitted.
