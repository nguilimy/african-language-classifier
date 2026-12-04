# Code tour

How the project fits together, in the order you would explain it.

## The idea in one picture

```
 labelled news / SMS            multilingual model             LoRA adapter (~3 MB)
 in ONE language        ──►     (AfriBERTa or XLM-R)    ──►    trained on that language
 e.g. Kirundi                    frozen, not changed            + a classification head
                                                                        │
                                                                        ▼
 new text in ANOTHER language  ─────────────────────────────►  label: Politics, Sport, Health …
 e.g. Kinyarwanda (zero-shot)                                   + language + English meaning
```

* **Zero-shot**: the adapter never saw labelled data in the target language.
* **Few-shot**: it saw only *k* labelled examples per class (k = 5, 10, 20, 50).
* **Baseline**: TF-IDF on character n-grams + logistic regression, trained on the same examples.

## The files, in the order the data flows

| Step | File | What it does |
|---|---|---|
| 1. Data | `src/lrlc/data.py` | Loads the five datasets into one shape (`Split`: texts, labels, label names). Samples *k* examples per class. |
| 2. Model | `src/lrlc/modeling.py` | Loads AfriBERTa / XLM-R and adds a LoRA adapter (see below). |
| 3. Training | `src/lrlc/train.py` | A plain PyTorch loop: forward, loss, backward, optimiser step. Then evaluates with macro-F1. |
| 4. Baseline | `src/lrlc/baseline.py` | TF-IDF + logistic regression in 10 lines, for comparison. |
| 5. Experiments | `scripts/run.py` | The command line: `zero-shot`, `few-shot`, `baseline`, `report`. Writes every result to `results/results.jsonl` and saves adapters to `adapters/`. |
| 6. Using a model | `src/lrlc/inference.py` | `Classifier`: loads a saved adapter and returns a probability for every label. |
| 7. English meaning | `src/lrlc/translate.py` | Detects the language (Naive Bayes on character n-grams) and translates to English (NLLB-200). |
| 7b. Any label | `src/lrlc/open_labels.py` | Labels no adapter knows (crime, threat, joke, your own): translate to English, then a zero-shot NLI model scores each label. |
| 8. Names | `src/lrlc/catalog.py` | Plain-English names for languages, datasets, models and labels (`pay_bill` → "Pay a bill"). |
| 9. Web app | `webapp/server.py` + `webapp/static/` | The Python server answers JSON requests; the JavaScript pages draw the interface. |

## LoRA in five lines (`modeling.py`)

```python
base = AutoModelForSequenceClassification.from_pretrained("castorini/afriberta_base", num_labels=14)
cfg = LoraConfig(task_type=TaskType.SEQ_CLS,      # also trains the classification head
                 r=8, lora_alpha=16,              # rank-8 update matrices
                 target_modules=["query", "value"])  # added to the attention layers
model = get_peft_model(base, cfg)                 # the 111M original weights stay frozen
```

Only about 0.3–0.8 % of the weights are trained, so an adapter is a few MB and one base model can
serve many languages.

## Why the label space is shared

An adapter trained on Kirundi must output the same list of labels as the Kinyarwanda test set.
Each dataset therefore has **one label list for all its languages**. If a language lacks a label
(English MasakhaNEWS has no *religion*), the model is only allowed to choose among labels it was
trained on and the language has (`masked_argmax` in `train.py`), and test items with a label the
model never saw are left out (`restrict_to_labels` in `data.py`).

## What happens when you click "Classify"

```
browser (js/pages/classify.js)
   │  POST /api/classify  {"texts": [...], "adapter": "afriberta_kir_s42"}
   ▼
webapp/server.py  classify()
   1. Classifier.predict_proba(texts)     → probability for every label     (inference.py)
   2. LanguageDetector.detect(text)       → "kin" 97 %                       (translate.py)
   3. Translator.to_english(text, "kin")  → "President Kagame received …"   (translate.py)
   4. label_info(label)                   → "Politics: government, elections…" (catalog.py)
   ▼
JSON back to the browser, which draws the result card and the probability bars
```

Models are loaded the first time they are needed and then kept in memory.

## Two ways to classify, and why

| | Trained adapter (LoRA) | Any label (zero-shot NLI) |
|---|---|---|
| Labels | fixed: the dataset's (e.g. 7 news topics) | anything: crime, joke, threat, your own words |
| How | the model learned the labels from examples | the English translation is compared with a sentence per label |
| Strength | accurate on its labels, works directly on the African-language text | flexible, no training needed |
| Weakness | can't output a label it never saw: a crime text becomes "Business" | depends on the translation; slower |

The research part of the project is the adapters (how well they transfer across languages); the
open labels make the system useful for any question you want to ask about a text.

## The web interface (`webapp/static/`)

Plain HTML, CSS and JavaScript, no framework and no build step:

* `index.html`: the page shell (top bar, an empty `<main>`).
* `style.css`: all colours and shapes; light and dark themes only swap the variables at the top.
* `js/main.js`: reads the address (`#/classify`) and asks that page to draw itself.
* `js/api.js`: `get()` and `post()` to the server.
* `js/ui.js`: shared pieces: icons, bars, the learning-curve chart, the map, tooltips.
* `js/pages/*.js`: one file per page, each exporting `render(element)`.

## A five-minute demo

1. **Home**: 52 African languages and 9 Arabic varieties, five datasets, the map.
2. **Classify** → adapter *KINNEWS · AfriBERTa · trained on Kirundi* → *Kinyarwanda example* →
   **Classify**: the label in English, the confidence, the detected language and the English meaning.
   Then *Random real example*, which shows the true label so the audience can check the answer.
3. **Classify → Test on real data**: accuracy on 100 real Kinyarwanda test articles, correct answers per label.
4. **Results**: zero-shot macro-F1 for 13 MasakhaNEWS languages (up to 92.5) and the learning curves.
5. **Datasets**: real examples with their English meaning.
6. **Train**: the exact command a run uses, and how to start one.
