# Voice translator: compatibility report and evaluation

The **Voice** page lets someone speak (or type) in one of the project's 63 languages, see which language was
detected and what was understood, correct the text, translate it into any other project language, and listen
to both sides. This document records what each component can do for each language, how well it does it
(measured, not assumed), what is not supported, and the licences involved.

## 1. Architecture

```
microphone / audio file ──► browser: 16 kHz mono WAV
        │
        ▼
POST /api/voice/recognize ─► MMS-LID-1024 (which language? top 3, limited to the project's languages)
        │                    MMS-1b-all + that language's adapter (the words, in the language's own script)
        │                    Arabic: one MMS model; the dialect is then chosen by the project's text detector
        ▼
editable transcript  ──────► POST /api/voice/translate ─► NLLB-200 distilled 600M (any project language → any other)
        │                                                        │
        ▼                                                        ▼
POST /api/voice/speak ◄──── "Listen" (original)          "Listen" (translation)
   MMS-TTS voice (VITS) → WAV; if none: the browser's own voice for the language; if none: a clear message
```

The voice pipeline is **separate from classification**:

| | Classification (unchanged) | Voice translator (new) |
|---|---|---|
| Code | `inference.py`, `open_labels.py`, `translate.py` (`to_english`) | `voice_langs.py`, `asr.py`, `tts.py`, `Translator.translate` |
| Models | `adapters/` (LoRA), `models/langid.joblib` | `models/voice/` (new folder), MMS-TTS in the Hugging Face cache |
| Endpoints | `/api/classify`, `/api/translate`, `/api/transcribe`, … | `/api/voice/languages`, `/recognize`, `/translate`, `/speak` |
| Page | Classify | Voice |

Nothing in `adapters/`, the datasets, `results/results.jsonl` or the training code was changed. The only shared
pieces are read-only: the text language detector (to pick an Arabic dialect, or the source of typed text) and the
NLLB model, which gained a `translate(text, src, tgt)` method next to the unchanged `to_english`.

## 2. Model choices (and why)

**AfriBERTa and XLM-R are text encoders**: they cannot hear. Speech needs its own models.

| Task | Chosen | Alternatives considered |
|---|---|---|
| Which language is spoken | `facebook/mms-lid-1024` | mms-lid-126 / 256 / 512 cover 25 / 46 / 52 of the project's languages; 1024 covers 53 (adds Tamasheq). Whisper's detector knows only 12 of them. |
| Speech to text | `facebook/mms-1b-all` (1,198 language adapters on the hub) | Whisper-small (already used on the Classify page) covers 12 project languages; MMS covers 44 MMS codes = 53 project languages. Whisper stays on the Classify page. |
| Translation | NLLB-200 distilled 600M (already in the project) | – |
| Text to speech | `facebook/mms-tts-<lang>` (VITS) | gTTS: see below |

**Memory.** Each MMS model is 1 billion parameters (3.9 GB in float32). The server has 8 GB and already holds the
classification models (about 4.3 GB). The large linear layers are stored in int8 with one scale per output row
(`asr.Int8Linear`) and expanded one layer at a time while computing: about 1 GB per model on disk, memory-mapped
(only 0.44 GB resident right after loading). PyTorch's own dynamic int8 quantisation was tried first: it keeps two
copies of every weight (2.2 GB per model) and is deprecated, so it was replaced. The 8-bit model's transcripts were
word-for-word identical to the float32 model's on the test recordings.

**gTTS was evaluated and not used.** It sends text to an unofficial Google Translate endpoint (internet,
rate limits, no guarantee), and its language list contains only 7 of the project's languages (Afrikaans,
Amharic, Arabic, English, French, Hausa, Swahili). MMS-TTS runs on the server, covers 42 project languages, and
covers 6 of those 7. Afrikaans, the only gap, is read by the browser's own voice where one is installed.

## 3. Language compatibility

Regenerate with `python scripts/voice_compat.py --table`, which also checks the hard-coded sets in
`voice_langs.py` against the Hugging Face hub (all were up to date on 2026-12-10).

**Of 63 languages: spoken-language detection 62, speech to text 53, translation 62, MMS voice 42.**

Code mappings that are not one-to-one:

| Project | MMS | Why |
|---|---|---|
| `swa` | `swh` | MMS uses the individual-language code for Swahili |
| `plt` | `mlg` | Plateau Malagasy is read by MMS's Malagasy model |
| `twi` | `aka` | Twi is an Akan language; MMS has Akan |
| `fuv` | `ful` | Nigerian Fulfulde is read by MMS's Fula (macrolanguage) model |
| 9 Arabic varieties | `ara` | MMS has one Arabic model; the dialect is chosen from the transcript by the text detector |
| `orm` | `orm` | NLLB writes Oromo as `gaz_Latn` |

`knc` (Central Kanuri) has an MMS adapter `kby`, but for a different Kanuri variety and script, so it is not used.

### Not supported (documented, handled in the interface)

| Missing | Languages | What the page does |
|---|---|---|
| Speech to text | Sesotho, Setswana, Central Atlas Tamazight, Central Kanuri, Chokwe, Kikongo, Kimbundu, Luba-Kasai, Siswati, Tumbuka | The language is marked "typing only"; the microphone is disabled with an explanation; typed text is still translated and (where possible) read aloud |
| Spoken-language detection | Kikongo | Choose it under **From** |
| Translation (as target) | Nigerian Pidgin (NLLB has none; as a source it is read as English) | Not offered as a target |
| MMS voice | 21 languages (e.g. Igbo, Lingala, isiXhosa, isiZulu, Wolof, Afrikaans, Luo, Kamba, Umbundu…) | The browser's own voice is used if it has one for the language (`BCP47` in `voice_langs.py`); otherwise "There is no voice for …" |

Uncertain detection: when MMS-LID's top score is below 50 %, the page says it is not sure and offers the next
two candidates and "Other…"; choosing one re-transcribes the same recording in that language.

## 4. ManyThings / Tatoeba sentence pairs

`scripts/prepare_manythings.py` downloads the ManyThings.org files (built from Tatoeba) for the project's
languages that have one, into `data/manythings/` (a new folder, for **evaluation only**: nothing is added to
training data and nothing is retrained).

| File | Project code | Raw pairs | Clean pairs |
|---|---|---|---|
| afr-eng | afr | 1,084 | 1,083 |
| ara-eng | arb | 12,574 | 12,556 |
| kab-eng | kab | 68,113 | 68,068 |
| nus-eng | nus | 1,860 | 1,858 |
| fra-eng | fra | 240,521 | 240,325 |

Cleaning removes malformed lines, empty or identical sides, pairs with a length ratio above 3, and duplicates;
the attribution column is kept on every pair. ManyThings has no Swahili, Hausa, Yoruba or most other project
languages. `ber-eng` (Berber, Latin script) was left out: the project's Tamazight is Tifinagh. None of the
English sentences occur in FLORES-200/SIB-200 (0 of 1,004), so they are a different domain (short, everyday)
from the project's existing translation data (news and Wikipedia sentences).

## 5. Evaluation

`python scripts/eval_voice.py asr|mt|tts|report` (results in `results/voice/*.json`, tables in
`results/voice/report.md`). Measured on a 12-thread Windows PC (CPU only); the AWS server has 2 vCPUs, so
expect roughly 3× the times there.

- **Speech** (FLEURS test set, first 5 recordings per language, 23 project languages): spoken-language ID top-1 and
  top-3 accuracy, WER and CER of MMS (given the true language, so recognition is measured on its own), and of
  Whisper-small where it also covers the language.
- **Translation** (FLORES-200 devtest sentences via SIB-200, 20 per language, both directions; ManyThings, 20
  random pairs): chrF (sacrebleu) and BLEU (spBLEU with the FLORES-101 SentencePiece tokenizer for non-English
  targets; 13a for English).
- **Speech output**: which voices exist, time per sentence, and a round trip (text → MMS-TTS → MMS speech
  recognition → CER against the text), an automatic measure of how intelligible the voice is.

Small samples: these numbers show where each language stands, not precise scores.

> **Status (2026-12-10):** speech output is measured for every language; speech recognition so far for 4 of the 23 FLEURS languages, and translation is still running. Rerun `scripts/eval_voice.py asr --n 5`, `mt --n 20` and `report` to complete these tables.

### Speech recognition and language identification (FLEURS test, first clips)

| Language | Clips | LID top-1 | LID top-3 | MMS WER | MMS CER | Whisper WER | Whisper CER | s / clip |
|---|---|---|---|---|---|---|---|---|
| Amharic | 5 | 100% | 100% | 28% | 7% | 361% | 181% | 14.83 |
| Modern Standard Arabic | 5 | 100% | 100% | 24% | 6% | 24% | 6% | 13.36 |
| Nigerian Fulfulde | 5 | 40% | 40% | 68% | 19% | – | – | 21.96 |
| Hausa | 5 | 100% | 100% | 33% | 9% | 86% | 31% | 19.16 |

Average over 4 languages: LID top-1 85%, MMS WER 38%, CER 10%.

### Speech output

| Language | Voice | s / sentence | Round-trip CER |
|---|---|---|---|
| Amharic | MMS-TTS | 4.11 | 15% |
| Hausa | MMS-TTS | 7.37 | 6% |
| Igbo | browser (ig) if installed | – | – |
| Kinyarwanda | MMS-TTS | 3.64 | 5% |
| Kirundi | MMS-TTS | 3.13 | 10% |
| Lingala | browser (ln) if installed | – | – |
| Luganda | MMS-TTS | 3.55 | 6% |
| Oromo | MMS-TTS | 3.39 | 10% |
| Shona | MMS-TTS | 3.45 | 8% |
| Swahili | MMS-TTS | 3.41 | 4% |
| Yoruba | MMS-TTS | 3.7 | 20% |
| isiXhosa | browser (xh) if installed | – | – |
| Ewe | MMS-TTS | 6.39 | 12% |
| Sesotho | browser (st) if installed | – | – |
| Setswana | browser (tn) if installed | – | – |
| Somali | MMS-TTS | 5.24 | 8% |
| Tigrinya | MMS-TTS | 3.88 | 41% |
| Twi | MMS-TTS | 3.81 | 27% |
| Wolof | browser (wo) if installed | – | – |
| isiZulu | browser (zu) if installed | – | – |
| Afrikaans | browser (af) if installed | – | – |
| Akan | MMS-TTS | 4.14 | 23% |
| Bambara | MMS-TTS | 3.41 | 13% |
| Bemba | MMS-TTS | 5.06 | 5% |
| Central Atlas Tamazight | none | – | – |
| Central Kanuri | none | – | – |
| Chichewa | MMS-TTS | 4.88 | 6% |
| Chokwe | none | – | – |
| Dinka | MMS-TTS | 3.89 | 38% |
| Dyula | MMS-TTS | 3.66 | 32% |
| Fon | MMS-TTS | 3.51 | 34% |
| Kabiyè | MMS-TTS | 3.47 | 15% |
| Kabuverdianu | none | – | – |
| Kabyle | MMS-TTS | 3.46 | 18% |
| Kamba | none | – | – |
| Kikongo | none | – | – |
| Kikuyu | MMS-TTS | 3.58 | 11% |
| Kimbundu | none | – | – |
| Luba-Kasai | none | – | – |
| Luo | none | – | – |
| Malagasy | MMS-TTS | 3.2 | 12% |
| Mossi | MMS-TTS | 4.07 | 17% |
| Nigerian Fulfulde | MMS-TTS | 3.49 | 7% |
| Nigerian Pidgin | MMS-TTS | – | – |
| Nuer | MMS-TTS | 4.36 | 21% |
| Sango | MMS-TTS | 4.6 | 14% |
| Sepedi | browser (nso) if installed | – | – |
| Siswati | none | – | – |
| Tamasheq | MMS-TTS | 4.74 | 29% |
| Tumbuka | none | – | – |
| Umbundu | none | – | – |
| Xitsonga | MMS-TTS | 4.4 | 13% |
| Egyptian Arabic | MMS-TTS | 4.52 | 10% |
| Iraqi Arabic | MMS-TTS | 5.42 | 6% |
| Modern Standard Arabic | MMS-TTS | 4.89 | 7% |
| Moroccan Arabic | MMS-TTS | 4.97 | 15% |
| Najdi Arabic | MMS-TTS | 4.86 | 7% |
| North Levantine Arabic | MMS-TTS | 4.91 | 13% |
| South Levantine Arabic | MMS-TTS | 4.27 | 16% |
| Ta'izzi-Adeni Arabic | MMS-TTS | 4.81 | 8% |
| Tunisian Arabic | MMS-TTS | 4.88 | 8% |
| English | MMS-TTS | 3.07 | 5% |
| French | MMS-TTS | 3.8 | 3% |

On the 4 languages measured so far, Whisper-small was no better than MMS (equal on Arabic, much worse on Hausa and Amharic, where it produced the wrong script).

## 6. Licences and attribution

| Component | Licence |
|---|---|
| MMS (mms-1b-all, mms-lid-1024, mms-tts-*) | CC-BY-NC 4.0: non-commercial use only |
| NLLB-200 | CC-BY-NC 4.0 |
| Whisper | MIT |
| FLEURS | CC-BY 4.0 |
| SIB-200 / FLORES-200 | CC-BY-SA 4.0 |
| ManyThings / Tatoeba | CC-BY 2.0 FR; each pair keeps its Tatoeba attribution |
| uroman | This project uses the universal romanizer software "uroman" written by Ulf Hermjakob, USC Information Sciences Institute (2015-2020). |

Because MMS and NLLB are non-commercial, the voice translator (like the existing translation feature) is for
research and education.

## 7. Deployment

`models/voice/` is not in git. The Docker build runs `lrlc.asr.prepare()`: it downloads the two MMS models,
writes the 8-bit files and the 44 language adapters (about 2.4 GB), and deletes the 8 GB of float32 downloads in
the same step. Six common voices (Swahili, Hausa, Yoruba, Amharic, English, French) are baked in; the others
download the first time they are used (a few seconds on the server). The server loads the speech models in the
background after start-up, after the classification models.
