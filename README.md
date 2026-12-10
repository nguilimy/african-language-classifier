# Zero-Shot & Few-Shot Low-Resource Language Classifier

Classify news (or SMS) texts in under-represented African languages, including
**Kinyarwanda**, Kirundi, Hausa, Yoruba, Amharic and **Setswana**, plus **Arabic**
(Modern Standard and 9 dialects). In total it covers about 60 African languages and
10 Arabic varieties. It works by adapting
multilingual transformers (**XLM-RoBERTa**, **AfriBERTa**, and DSFSI's Setswana
**PuoBERTa**) with **LoRA adapters**. A FastAPI service and Dockerfile deploy a
trained adapter to AWS (live: https://african-language-classifier.duckdns.org).
Only about 0.3–0.8 % of the parameters are trained: the LoRA matrices in the attention
`query`/`value` projections and the classification head. The encoder stays frozen.

## Research questions

1. **Zero-shot (cross-lingual transfer).** If an adapter is trained only on a
   higher-resource language (English or Swahili), how well does it classify
   languages it never saw labelled data for?
2. **Few-shot.** How much do *k* = 5 / 10 / 20 / 50 labelled examples per class in
   the target language help?
3. **Zero → few.** Does starting from the source-language adapter beat training a
   fresh adapter on the same *k* examples?
4. **Model choice.** Does AfriBERTa (pre-trained on 11 African languages) beat
   XLM-R (100 languages, mostly high-resource) in this regime?
5. **Monolingual vs. multilingual (Setswana).** Does a model pre-trained only on
   Setswana (PuoBERTa) beat the multilingual ones with few labels?
6. **How far does transfer reach?** On SIB-200, one adapter trained on English (or
   Swahili) is evaluated on ~53 African languages and 10 Arabic varieties. Which language
   families, scripts (Latin, Ge'ez, Arabic, Tifinagh) and pre-training coverage predict success?
7. **News vs. short messages.** Do the findings hold for SMS-like intent messages
   (InjongoIntent: banking, travel, food), not just news articles?
8. **Is the transformer worth it?** How does a character n-gram TF-IDF + logistic
   regression baseline do on the same samples?

## Data

| Dataset | Languages | Classes | Used for |
|---|---|---|---|
| [MasakhaNEWS](https://huggingface.co/datasets/masakhane/masakhanews) (Masakhane) | 16 African languages + English/French | 7 (shared) | zero-shot from English/Swahili; few-shot |
| [KINNEWS / KIRNEWS](https://huggingface.co/datasets/andreniyongabo/kinnews_kirnews) | Kinyarwanda (17k train), Kirundi (3.7k) | 14 (shared) | **zero-shot Kirundi → Kinyarwanda**; few-shot Kinyarwanda |
| [Daily News – Dikgang](https://huggingface.co/datasets/dsfsi/daily-news-dikgang) ([DSFSI](https://dsfsi.co.za), U. Pretoria) | Setswana | 10 | few-shot; PuoBERTa vs. AfriBERTa vs. XLM-R |

| [SIB-200](https://huggingface.co/datasets/Davlan/sib200) | 205 languages; used here: **53 African + 10 Arabic varieties** (`@africa+arabic`) | 7 | zero-shot to every language; few-shot Kinyarwanda, isiZulu, Wolof, Moroccan Arabic, MSA |
| [InjongoIntent](https://huggingface.co/datasets/masakhane/InjongoIntent) (Masakhane) | 16 African languages + English | 40 intents | **SMS-like short messages**: zero-shot from English/Swahili; few-shot |

All of them download automatically: `--dataset masakhanews | kinnews | dikgang | sib200 | injongo`.
Language groups expand on the command line: `--targets @africa`, `@arabic`, `@africa+arabic`.
SIB-200 uses FLORES codes, e.g. `kin_Latn`, `arb_Arab` (Modern Standard Arabic), `ary_Arab` (Moroccan),
`arz_Arab` (Egyptian), `aeb_Arab` (Tunisian), `tzm_Tfng` (Central Atlas Tamazight).

Caveats: SIB-200 sentences are translations of the same English sentences, so the dataset
is ideal for comparing languages but isn't native text. On InjongoIntent, a TF-IDF baseline is
already strong (≈ 82–93 macro-F1 with 10 examples per intent), because intents carry keyword cues. KINNEWS
label names come from the `en_label` column of the original raw release.

### Why not every dataset has every language

Each dataset was built by a different team for its own set of languages, and labelled data only exists for
the languages they annotated. SIB-200 is the broadest because it translated one set of sentences into
205 languages. The native-news datasets cover fewer languages, but their text is authentic. Together they
cover **52 African languages and 9 Arabic varieties**. The web app's Languages page shows the full matrix.

### MasakhaNEWS label handling

[MasakhaNEWS](https://huggingface.co/datasets/masakhane/masakhanews) (Adelani et al., 2023)
covers news topic classification in 16 African languages, and it downloads automatically.
All languages are mapped onto a shared 7-topic label space: business,
entertainment, health, politics, religion, sports and technology. Not every
language has every topic. English has no *religion*, and Amharic has only four
topics. Evaluation therefore uses the topics the classifier was trained on and the
target language has: logits of other classes are masked, and test items with an
unseen gold label are dropped. Every result row records how many were dropped
(`dropped_unseen_label`).

**Your own data (e.g. SMS).** Put files named `<lang>_train.csv` and `<lang>_test.csv`
in a folder, each with a `text` and a `label` column, and add
`--dataset csv --csv-dir path/to/folder`. Use `--text-col` and `--label-col` if your
columns have other names.

## Setup

Everything runs inside the project's own virtual environment, `.venv`. Every library the project
uses is installed there and nowhere else: `requirements.txt` lists what is needed and why;
`requirements-lock.txt` pins the exact versions installed in `.venv` (Python 3.14, PyTorch 2.14,
Transformers 5.25, PEFT 0.22, FastAPI 0.141).

**Windows**: double-click `start_app.bat`. The first time, it creates `.venv` and installs everything,
then opens the app in your browser. Or, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1     # once: create .venv, install pinned packages, run tests
.\start_app.ps1                                        # start the web app -> http://localhost:8000
.\.venv\Scripts\Activate.ps1                           # or activate .venv to use the command-line scripts
```

**macOS / Linux / Colab**: `bash setup.sh`, then `.venv/bin/python -m uvicorn webapp.server:app --port 8000`.

```bash
python -m pytest -q          # unit tests, API tests and dashboard smoke tests
```

The first time you ask for an English meaning, the app downloads the NLLB-200 translation model
(about 2.5 GB, once). The language detector is trained automatically the first time (about 20 s).

On a CPU, AfriBERTa-base runs about 3 s and XLM-R-base about 4 s per training step
(batch 8, 128 tokens, 12 cores). A GPU makes the full grid practical.

## Web app

`start_app.ps1` starts a small Python server (`webapp/server.py`, FastAPI) and opens the interface
(`webapp/static/`, plain HTML, CSS and JavaScript with no build step) at http://localhost:8000.

| Page | What you can do |
|---|---|
| **Home** | What the project does, headline numbers, a map of where every language is spoken, best zero-shot results. |
| **Classify** | Type, paste or **speak** a message (or upload a recording). **Any label**: score a text in any language against labels no adapter was trained on (crime / violence, threat, joke, hate speech, sensitive content, … or labels you type, or the labels of your own CSV), with sensitive content flagged. Or pick a trained adapter, then: **type a message** (one per line for several), and get the label in English with its meaning, the confidence, the probability of every label, the detected language and the **English translation** of the text; **test on real data** (accuracy, macro-F1, correct answers per label, examples); **all languages** (test the adapter on every language of its dataset); **upload a CSV** and download the predictions. A **PDF or Word (.docx) document** can be uploaded in both modes: its text is read (PDFs with selectable text, not scans), every paragraph is classified, and the whole document gets an overall label (each label's score averaged over the paragraphs). |
| **Voice** | **Voice translator**: speak (or type) in one of the project's languages; the spoken language is detected, the words are written in its own script for you to check and correct, then translated into any other project language. Listen to the original and the translation. A table shows what works in each language. |
| **Languages** | All 63 languages in one table with the datasets that have each one and its best zero-shot score; click a language (or its dot on the map) for its details and usable adapters. |
| **Results** | Zero-shot macro-F1 for every language, few-shot learning curves (mean ± std over seeds, zero-shot reference lines), every run as a table and CSV. |
| **Datasets** | Browse the labelled examples of every dataset and language, filter by label or word; each example shows its label in English and **its meaning in English** (exact English sentence for SIB-200, NLLB translation otherwise). |
| **Train** | Start a zero-shot, few-shot or baseline run, see the exact command, follow the log and results live, stop it. |

**How a text gets its English meaning** (`src/lrlc/translate.py`):
1. *Which language is it?* A character n-gram Naive Bayes classifier trained on SIB-200 (every language
   in the project). 86 % correct on SMS-style messages it never saw; its mistakes are between closely
   related languages (Twi/Akan, Kinyarwanda/Kirundi, isiZulu/isiXhosa). You can also choose the language.
2. *What does it mean?* Meta's NLLB-200 (distilled 600M) translates it into English. Long articles:
   the first four sentences. Translations are cached in `cache/`.

**Speech** (`src/lrlc/speech.py`, `webapp/static/js/voice.js`): on the Classify page, **Speak** records the
microphone and **Audio file** takes a recording (MP3, WAV, M4A, OGG; up to 60 s). The browser converts it to
16 kHz WAV and OpenAI's Whisper (small) writes it out; the text goes into the text box and is classified exactly
like typed text (language, English meaning, labels). Whisper understands about 99 languages, among them Swahili,
Hausa, Yoruba, Somali, Amharic, Lingala, Shona, Afrikaans, Malagasy, Arabic, French and English, but not
Kinyarwanda or Kirundi. On the server it takes a few seconds per short recording.

**Voice translator** (`src/lrlc/asr.py`, `tts.py`, `voice_langs.py`, `webapp/static/js/pages/voice.js`;
details, measured accuracy and every unsupported language in [docs/VOICE.md](docs/VOICE.md)): a pipeline of its own
next to classification, which it never changes.
1. *Which language is spoken?* Meta's MMS-LID-1024, limited to the project's languages (62 of 63), with the top three
   and a warning when it is unsure (you can pick another).
2. *What was said?* MMS-1b-all with the language's adapter writes it in the language's own script (53 of 63
   languages). Both models are stored with 8-bit weights in `models/voice/` (about 1 GB each, built by
   `lrlc.asr.prepare()`; the Docker image does it at build time).
3. *Translation:* the same NLLB-200 model, now from any project language into any other (62 of 63; Nigerian
   Pidgin is read as English and cannot be a target).
4. *Listening:* MMS-TTS voices (42 languages), else the browser's own voice for the language if it has one.

`scripts/eval_voice.py` measures it (FLEURS: language ID accuracy, WER / CER; FLORES and ManyThings/Tatoeba:
chrF / BLEU; voices: round-trip CER); results in `results/voice/`. `scripts/prepare_manythings.py` cleans the
ManyThings/Tatoeba pairs (Afrikaans, Arabic, Kabyle, Nuer, French) into `data/manythings/` for evaluation only:
they are not added to any training data.

**Any label (open labels)** (`src/lrlc/open_labels.py`): a trained adapter can only choose among the
labels of its dataset (MasakhaNEWS has no "crime"). For other labels the text is translated to English
and a zero-shot NLI model (`MoritzLaurer/deberta-v3-base-zeroshot-v2.0`) checks each label's sentence
("This text threatens to hurt or kill someone.") against it. Each label gets its own 0–100 % score,
and the tone (positive / negative / neutral) is scored separately. This is the default on the Classify
page ("Classify by meaning"); when an adapter is used, the same meaning check is shown next to its answer,
so a threat is never reported only as the closest news topic. Default labels: crime / violence, threat,
hate speech, sensitive / harmful, scam / fraud, joke / funny, advertisement, request, greeting and ten topics.

Every label also has a plain-English name and meaning (`src/lrlc/catalog.py`), e.g. `pay_bill` →
"Pay a bill" (Banking), `sports` → "Sport: football, athletics, matches and players".


## Usage

```bash
# Zero-shot: train on Swahili, test on Hausa / Yoruba / Amharic
python scripts/run.py zero-shot --model afriberta --source swa --targets hau yor amh

# Few-shot: k examples per class in the target language, 3 seeds each
python scripts/run.py few-shot --model xlmr --targets hau --shots 5 10 20 50 --seeds 1 2 3

# Zero -> few: continue from the source adapter saved by the zero-shot run
python scripts/run.py few-shot --model afriberta --targets hau --shots 5 20 \
    --init-adapter adapters/afriberta_swa_s42

# Baseline on the same few-shot samples
python scripts/run.py baseline --targets hau yor --shots 5 20 50 all

# Tables (results/summary.md, .csv) and learning-curve plots (results/*.png)
python scripts/run.py report

# Classify new text with a saved adapter
python scripts/predict.py --adapter adapters/afriberta_swa_s42 "Kungiyar kwallon kafa ta lashe wasan"

# Kinyarwanda: zero-shot from Kirundi, then few-shot
python scripts/run.py zero-shot --dataset kinnews --model afriberta --source kir --targets kin --max-test 1000
python scripts/run.py few-shot  --dataset kinnews --model afriberta --targets kin --shots 5 20 50     --init-adapter adapters/afriberta_kir_s42

# Setswana (DSFSI) with the monolingual PuoBERTa
python scripts/run.py few-shot --dataset dikgang --model puoberta --targets tsn --shots 5 20 50

# Zero-shot from English to every African language and Arabic variety in SIB-200
python scripts/run.py zero-shot --dataset sib200 --model xlmr --source eng_Latn --targets @africa+arabic --epochs 5

# SMS-like intents: English -> 16 African languages
python scripts/run.py zero-shot --dataset injongo --model xlmr --source eng --targets @africa

# Whole grid in one go
python scripts/experiments.py --profile quick    # CPU-sized: 2 targets, k=5/20/50, 2 seeds, step caps
python scripts/experiments.py --profile full     # 13 zero-shot targets, 6 few-shot targets, 3 seeds (GPU)
python scripts/experiments.py --profile kinyarwanda   # Kirundi -> Kinyarwanda, AfriBERTa vs XLM-R
python scripts/experiments.py --profile setswana      # PuoBERTa vs AfriBERTa vs XLM-R on Setswana
python scripts/experiments.py --profile sib200        # ~63 languages, sources English + Swahili
python scripts/experiments.py --profile injongo       # short messages, 16 African languages
bash scripts/queue_all.sh                             # all profiles, most important first
```

Models: `xlmr`, `xlmr-large`, `afriberta-small`, `afriberta`, `afriberta-large`, `puoberta`, or any
Hugging Face model id. LoRA settings: `--lora-r 8 --lora-alpha 16 --lora-dropout 0.1
--lora-targets query value`. Use `--max-train`, `--max-test` and `--max-steps` to cap the
cost of a run.

## Deployment

Live at **https://african-language-classifier.duckdns.org** (AWS EC2, Stockholm). The `Dockerfile` packages the whole
web app (interface, API, adapters, base models and the translation model) into one image, and
`.\scripts\deploy_aws.ps1` builds it on an AWS server with a fixed address and HTTPS. Every push to `main` that
changes the app redeploys automatically (GitHub Actions). See [docs/DEPLOY.md](docs/DEPLOY.md).

```bash
docker build -t lrl-classifier . && docker run -p 7860:7860 lrl-classifier   # run the same image locally: localhost:7860
```

## Design choices

| Choice | Why |
|---|---|
| LoRA r=8 on `query`,`value`, full head | Standard, cheap. One adapter is ~3 MB, so one base model can hold an adapter per language. |
| Kirundi → Kinyarwanda | The two are mutually intelligible and share one label scheme in KINNEWS/KIRNEWS: realistic transfer from a slightly better-resourced neighbour. |
| Source = Swahili for AfriBERTa, English for XLM-R (MasakhaNEWS) | AfriBERTa saw no English in pre-training, so English→X transfer would mostly measure tokenisation. Swahili is its largest language and has all 7 topics. |
| Few-shot LR 1e-3, ≥ 60 steps | With 35 examples an epoch is 5 steps. A floor on steps stops tiny-*k* runs from undertraining. |
| No dev set for few-shot | In a real few-shot setting a large dev set doesn't exist, so hyperparameters are fixed in advance. |
| Same test subset across seeds | Variance then reflects which *k* examples were sampled, not which test items were scored. |
| Macro-F1 as the main metric | Topic classes are imbalanced (e.g. Swahili: 68 entertainment vs 350 politics). |

## Layout

```
src/lrlc/              the project's Python package
  data.py              loading the five datasets, k-shot sampling, label restriction
  modeling.py          multilingual encoder + LoRA adapter (PEFT)
  train.py             training loop, masked evaluation, metrics
  baseline.py          character n-gram TF-IDF + logistic regression
  inference.py         Classifier: a saved adapter -> probabilities (used by web app and CLI)
  translate.py         language detection + NLLB translation to English
  documents.py         text of an uploaded PDF / Word document, cut into paragraphs to classify
  speech.py            speech to text with Whisper (voice input on the Classify page)
  voice_langs.py       voice translator: language codes of each model, what works in each language
  asr.py               voice translator: spoken-language ID + speech recognition (MMS, 8-bit weights)
  tts.py               voice translator: text to speech (MMS-TTS)
  open_labels.py       any label (crime, joke, threat, your own) with a zero-shot NLI model
  catalog.py           names: languages, datasets, models, labels in plain English
  geography.py         which languages are spoken in which countries (Unicode CLDR + national laws)
  report.py            summary tables and plots
scripts/run.py         command line: zero-shot | few-shot | baseline | report
scripts/experiments.py runs whole experiment grids (profiles)
scripts/predict.py     classify text from the command line
scripts/deploy_aws.ps1 publish the web app on AWS (one EC2 server); .github/workflows runs it on every push
scripts/eval_voice.py  evaluate the voice translator (results/voice/)
scripts/prepare_manythings.py clean ManyThings/Tatoeba sentence pairs into data/manythings/ (evaluation only)
scripts/make_og_image.py draw the link-preview image and app icons
scripts/make_colab_zip.py build dist/lrlc_project.zip for colab_run.ipynb
webapp/server.py       web app backend (FastAPI JSON endpoints)
webapp/static/         web app interface: index.html, style.css, js/main.js, js/pages/*.js (voice.js = voice translator), js/map.js, js/voice.js
docs/CODE_TOUR.md      how the code fits together, for presenting
docs/DEPLOY.md         deployment guide
docs/VOICE.md          voice translator: compatibility report, evaluation, unsupported languages, licences
tests/                 unit and API tests
results/               results.jsonl, summary tables, plots
adapters/              saved LoRA adapters
models/voice/          voice translator models (8-bit MMS, built by lrlc.asr.prepare(); not in git)
```

## Results

See `results/summary.md` and `results/learning_curve_*.png`, which `report`
regenerates from `results/results.jsonl`.

## References

- Adelani et al. (2023). *MasakhaNEWS: News Topic Classification for African Languages.* IJCNLP-AACL.
- Ogueji, Zhu & Lin (2021). *Small Data? No Problem! Exploring the Viability of Pretrained Multilingual Language Models for Low-resourced Languages* (AfriBERTa). MRL Workshop.
- Conneau et al. (2020). *Unsupervised Cross-lingual Representation Learning at Scale* (XLM-R). ACL.
- Niyongabo et al. (2020). *KINNEWS and KIRNEWS: Benchmarking Cross-Lingual Text Classification for Kinyarwanda and Kirundi.* COLING.
- Marivate et al. (2023). *PuoBERTa: Training and Evaluation of a Curated Language Model for Setswana.* (introduces Daily News – Dikgang; DSFSI)
- Adelani et al. (2024). *SIB-200: A Simple, Inclusive, and Big Evaluation Dataset for Topic Classification in 200+ Languages and Dialects.* EACL.
- Yu et al. (2025). *INJONGO: A Multicultural Intent Detection and Slot-filling Dataset for 16 African Languages.* ACL.
- Hu et al. (2022). *LoRA: Low-Rank Adaptation of Large Language Models.* ICLR.
