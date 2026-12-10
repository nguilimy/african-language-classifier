# CPU image of the web app: JavaScript interface + API, trained adapters, language detector and all models.
#   docker build -t lrl-classifier .
#   docker run -p 7860:7860 lrl-classifier          then open http://localhost:7860
# scripts/deploy_aws.ps1 builds this image on an AWS server straight from a GitHub clone.
FROM python:3.11-slim

RUN useradd -m -u 1000 user
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 TOKENIZERS_PARALLELISM=false \
    HOME=/home/user HF_HOME=/home/user/hf-cache PORT=7860
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch \
 && pip install -r requirements.txt \
 && chown user /home/user/app
# (WORKDIR makes the folder as root: the app must own it to keep its translation cache in cache/.)

USER user
COPY --chown=user src/ src/
COPY --chown=user webapp/ webapp/
COPY --chown=user adapters/ adapters/
COPY --chown=user models/ models/
COPY --chown=user results/results.jsonl results/results.jsonl

# Bake every model into the image so the site answers without downloading anything at start-up:
# the two base encoders, the NLLB translator and the zero-shot NLI model ("classify by meaning").
RUN python -c "from transformers import AutoModelForSequenceClassification as M, AutoTokenizer as T, AutoModelForSeq2SeqLM as S; \
[ (T.from_pretrained(p), M.from_pretrained(p)) for p in ('castorini/afriberta_base', 'FacebookAI/xlm-roberta-base', 'MoritzLaurer/deberta-v3-base-zeroshot-v2.0') ]; \
T.from_pretrained('facebook/nllb-200-distilled-600M'); S.from_pretrained('facebook/nllb-200-distilled-600M')"

# Whisper (small) turns speech into text for the voice input (src/lrlc/speech.py).
RUN python -c "from transformers import WhisperForConditionalGeneration as W, WhisperProcessor as P; \
P.from_pretrained('openai/whisper-small'); W.from_pretrained('openai/whisper-small')"

# Voice translator (src/lrlc/asr.py, tts.py): Meta MMS spoken-language ID + speech recognition, stored with 8-bit
# weights in models/voice/ (about 2.4 GB with the 44 language adapters). The 8 GB of full-precision downloads are
# deleted in the same step so they never reach the image. A few common MMS-TTS voices are baked in too; the other
# voices download on first use.
RUN PYTHONPATH=src python -c "from lrlc.asr import prepare; prepare()" \
 && rm -rf "$HF_HOME/hub/models--facebook--mms-1b-all" "$HF_HOME/hub/models--facebook--mms-lid-1024" \
 && python -c "from transformers import AutoTokenizer as T, VitsModel as V; \
[ (T.from_pretrained(f'facebook/mms-tts-{c}'), V.from_pretrained(f'facebook/mms-tts-{c}')) for c in ('swh', 'hau', 'yor', 'amh', 'eng', 'fra') ]"

# The language detector (models/langid.joblib) is not in git: when the image is built from a fresh clone
# (scripts/deploy_aws.ps1 does that), train it here from SIB-200, then drop the downloaded datasets.
RUN PYTHONPATH=src python -c "from lrlc.translate import LANGID_PATH as p, build_language_detector as b; p.exists() or b()" \
 && rm -rf "$HF_HOME/datasets"

EXPOSE 7860
CMD ["sh", "-c", "uvicorn webapp.server:app --host 0.0.0.0 --port ${PORT:-7860}"]
