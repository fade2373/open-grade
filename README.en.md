<p align="center"><img src="src/opengrade/static/logo.svg" width="96" alt=""></p>
<h1 align="center">OpenGrade</h1>
<p align="center"><b>AI marks twice. You only see the disagreements.</b><br>An AI marking desk for handwritten papers that runs on your own computer</p>

<p align="center">
  <a href="https://github.com/fade2373/open-grade/actions/workflows/ci.yml"><img src="https://github.com/fade2373/open-grade/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-2457e6" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20Noncommercial-dc2f24" alt="License: PolyForm Noncommercial"></a>
</p>

<p align="center"><a href="https://fade2373.github.io/open-grade/en/"><b>Try it in the browser</b></a> · <a href="README.md">中文</a> · <a href="#install">Install</a> · <a href="#six-steps">How it works</a> · <a href="#extend-it">Extend it</a> · <a href="#help-build-it">Help build it</a></p>

<a href="https://fade2373.github.io/open-grade/en/#film"><img src="docs/images/en/film.jpg" alt="Watch the 50-second film" width="100%"></a>

Scan a class set of answer sheets. Two independent AI readings mark every part. Where they agree, you are done. Where they differ, you look at the handwriting and press a number key. **The teacher always has the last word.**

## Try it in a minute

No API key needed. The demo exam, its students and their handwriting are all made up.

```bash
uvx --from git+https://github.com/fade2373/open-grade open-grade --demo
```

The interface follows your browser's language. You can switch it at the top right of the home page.

## Install

You need [uv](https://docs.astral.sh/uv/) or Python 3.10+.

```bash
git clone https://github.com/fade2373/open-grade && cd open-grade
uv run open-grade
```

On macOS you can double-click `启动.command`, on Windows `启动.bat`. With Docker, run `docker compose up`.

## Six steps

![Review desk](docs/images/en/review.png)

| | You | OpenGrade |
|---|---|---|
| **1 Scheme** | Upload your answer key (Word, PDF or photos) and check the AI's draft, or click it in yourself | Groups multiple choice into one sheet and flags marks that don't match your key |
| **2 Sheet** | Add a blank answer sheet, click “Let AI do it”, and check nothing was missed | Measures positions from the sheet itself, then cuts every paper along the same boxes |
| **3 Papers** | Drop in the scans and choose how to match students | Straightens tilted, scaled or upside-down pages and flags the doubtful ones |
| **4 AI marking** | Try 5 papers, then run the rest | Bubble answers are read by the program. Everything else gets up to three independent readings. Picks up where it stopped |
| **5 You decide** | Look only at the disagreements | Groups identical answers so you can settle them in one go |
| **6 Results** | Finalise and export | Excel, marked papers, and slides for going over the test |

<table><tr>
<td width="50%"><img src="docs/images/en/group.png" alt="Identical answers grouped"><br><b>Same answers together</b>: everyone who wrote “freezes” is settled at once, by the same standard</td>
<td width="50%"><img src="docs/images/en/grade.png" alt="Progress board"><br><b>The whole class at a glance</b>: one row per student. Orange needs you</td></tr><tr>
<td><img src="docs/images/en/marked.jpg" alt="Marked paper"><br><b>Circled where it went wrong</b>: on each student's own handwriting. The red marks can also be printed back onto the original paper</td>
<td><img src="docs/images/en/lesson.png" alt="Class review slides"><br><b>Ready to teach</b>: an offline HTML deck that shows the real mistakes first, then the answer. No names by default</td></tr></table>

## How a score is decided

One set of rules, in [`merge.py`](src/opengrade/merge.py). The first match wins.

| Situation | Result |
|---|---|
| The teacher gave a score | The teacher's score |
| The teacher put it on hold, or took the whole question over | Undecided until the teacher has looked |
| Readings one and two agree (for multiple choice, on the same letter) and neither has doubts | That score |
| They disagree, but both AIs agree on a close-up, and that matches one of the first two | That score |
| Two students wrote exactly the same thing but got different scores | **Undecided.** One of them must be wrong |
| Anything else: still split, unsure, unreadable | **Undecided. Never counted as zero** |

The three readings look at the answer in different ways on purpose. The first marks against the key: good with messy writing, but it tends to see the right answer where there isn't one. The second copies blind, then marks: not misled, but harsh on untidy writing. The third zooms in on the one blank they can't agree on and asks both AIs again.

Use two different providers. Asking the same model again in a fresh context repeats the same mistakes: one misread character came back wrong five times out of five, and another provider got it right at once.

No question type is off limits. If AI turns out to be shaky on a question, the progress page says so and you can take it over with one click.

Multiple choice is scored by code: the model only reads the letters. If you change the mark scheme, readings for that question expire, and the scores you set stay.

## Bubble sheets

If multiple choice is answered by filling bubbles, the program reads them itself: no AI, no tokens, and it works with no AI connected.

There are no templates to set up. Add a blank sheet and it finds the bubbles, then labels them 1A, 1B… on the page so you can check. Before trusting itself it compares two papers with the AI, and hands the whole group to the AI if they don't match. Faint marks, erasures and double marks go to you. Results land in the same review, scores and class slides as every other question.

## Models

Common models are listed for you, with a link to get a key: DeepSeek, Qwen, Doubao, GLM, Kimi, OpenAI, Gemini, Claude, OpenRouter. Any other OpenAI-compatible endpoint works too, and so do local models through Ollama. Two different models for the two readings catch more of each other's mistakes.

**No API key?** Install [`skills/open-grade`](skills/open-grade/SKILL.md) into an agent that can read images, such as Claude Code or Codex, and ask it to mark the papers.

## Privacy

- Papers, class lists, scores and keys stay on your computer. No server of ours, no telemetry.
- With a cloud model, only the cropped question images are sent, to the provider you chose. The name area you box is masked first.
- The class list is never sent. Matching by list order or ID bubbles works fully offline.
- It listens on localhost only. Access from other devices needs a token.

Student work is personal data. Please follow the rules of your school and country.

## Limits

- AI makes mistakes, and two readings can share the same one. Try a few papers and compare them with your own marking first.
- Tried on one real physics test so far: 8 papers, 624 blanks, DeepSeek plus Qwen. 97% were settled without the teacher, leaving 19. Of the settled ones 97% match the marks already on record. We checked every difference: most are about strictness, and about 5 are real mistakes. One test is a small sample; your subject and handwriting will differ.
- Bubble reading has been tried on two real scans and on simulated cards.
- Not yet tested in the field: other models, overprinting on real printers, the Docker image, and double-click start on Windows. Reports are very welcome.

## Extend it

Exports, judges, student matching and model protocols are all plugins, and the built-in ones register the same way as yours. You can add new ones or replace ours without touching this repo.

```python
PLUGIN = {"name": "Score slips", "version": "1.0", "api": 1}

def setup(og):
    @og.exporter("slips.csv", "Score slips", "text/csv")     # a new button on the Results page
    def slips(ctx):
        return "\n".join(f"{r['name']},{r['low']}" for r in ctx.results()["rows"])
```

`open-grade plugin new my-plugin` creates a template and `open-grade plugin check my-plugin.py` tests it. Tag your repo [`open-grade-plugin`](https://github.com/topics/open-grade-plugin) so others can find it. Full guide: [插件开发](docs/插件开发.md) (Chinese).

## Help build it

OpenGrade was started by a physics teacher in China. It is meant as a first brick, not a finished house. You do not need to read Chinese to help:

- **Tell us how you mark.** Different countries mark differently. [Open an issue](https://github.com/fade2373/open-grade/issues/new) in English.
- **Add your language.** Translate [`static/lang/en.json`](src/opengrade/static/lang/en.json) and add one line to `i18n.js`. The tests tell you what is missing.
- **Write a plugin** for your school's report format, or a model we don't support.
- **Send code.** Comments in the code are in Chinese. Issues and pull requests in English are welcome.

```bash
uv sync && uv run open-grade --demo
uv run pytest && uv run ruff check
```

Please never upload real students' papers, names or scores.

## License

[PolyForm Noncommercial 1.0.0](LICENSE). The source is public, and you may use, change and share it for noncommercial purposes, which includes schools. Commercial use is not allowed. Strictly speaking this is “source available”, not OSI open source.
