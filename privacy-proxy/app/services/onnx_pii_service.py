"""Motor NER de PII multilingüe sobre ONNX Runtime (Piiranha-v1 INT8).

Ejecuta `onnx-community/piiranha-v1-detect-personal-information-ONNX`
directamente con `onnxruntime` + `tokenizers` (sin PyTorch ni spaCy),
especializado en detectar `PERSON` y `LOCATION` en español, inglés,
francés, alemán, italiano y neerlandés.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.logging import get_logger

logger = get_logger("privacy_proxy.onnx_pii")

# Mapeo de etiquetas Piiranha-v1 -> tipos canónicos de Quaere.
# Los identificadores estructurados (DNI, IBAN, SSN, EIN, tarjetas, emails...)
# los manejan nuestros validadores matemáticos exactos (0 falsos positivos).
PIIRANHA_LABEL_MAP: Dict[str, str] = {
    "I-GIVENNAME": "PERSON",
    "I-SURNAME": "PERSON",
    "I-STREET": "LOCATION",
    "I-BUILDINGNUM": "LOCATION",
    "I-ZIPCODE": "LOCATION",
    "I-CITY": "LOCATION",
}

_MERGEABLE_GAP_RE = re.compile(r"^[ \t,.-]{0,3}$")
_TRIM_EDGE_CHARS = " \t\r\n:;•·"


@dataclass(frozen=True)
class NerSpan:
    start: int
    end: int
    entity_type: str
    score: float


def chunk_text_preserving_lines(text: str, max_chars: int = 700) -> List[Tuple[int, str]]:
    """Divide texto largo en bloques <= `max_chars` respetando saltos de línea.

    Devuelve pares `(offset_en_texto_original, fragmento)` para mantener índices
    exactos sin partir nombres ni direcciones a mitad de línea.
    """
    if len(text) <= max_chars:
        return [(0, text)]

    chunks: List[Tuple[int, str]] = []
    pos = 0
    length = len(text)
    while pos < length:
        end = min(pos + max_chars, length)
        if end < length:
            nl = text.rfind("\n", pos, end)
            if nl > pos:
                end = nl + 1
            else:
                sp = text.rfind(" ", pos, end)
                if sp > pos:
                    end = sp + 1
        chunks.append((pos, text[pos:end]))
        pos = end
    return chunks


def merge_ner_spans(text: str, raw_spans: Sequence[NerSpan]) -> List[NerSpan]:
    """Fusiona tokens contiguos del mismo tipo dentro de la misma celda/línea.

    Ejemplos:
    - `I-GIVENNAME` ("José Antonio") + `I-SURNAME` ("Fernández Davila") -> un único `PERSON`
    - `I-STREET` ("Avd. Florida,") + `I-BUILDINGNUM` ("125 7ºA") -> un único `LOCATION`
    Nunca fusiona cruzando saltos de línea ni huecos de columna (`  ` 2+ espacios).
    """
    if not raw_spans:
        return []

    ordered = sorted(raw_spans, key=lambda s: (s.start, s.end))
    merged: List[NerSpan] = []

    for span in ordered:
        if not merged:
            merged.append(span)
            continue

        prev = merged[-1]
        if prev.entity_type == span.entity_type and span.start >= prev.start:
            gap = text[prev.end : span.start] if span.start >= prev.end else ""
            if (
                span.start <= prev.end
                or (
                    "\n" not in gap
                    and "  " not in gap
                    and _MERGEABLE_GAP_RE.match(gap) is not None
                )
            ):
                merged[-1] = NerSpan(
                    start=prev.start,
                    end=max(prev.end, span.end),
                    entity_type=prev.entity_type,
                    score=max(prev.score, span.score),
                )
                continue
        merged.append(span)

    cleaned: List[NerSpan] = []
    for span in merged:
        s, e = span.start, span.end
        while s < e and text[s] in _TRIM_EDGE_CHARS:
            s += 1
        while e > s and text[e - 1] in _TRIM_EDGE_CHARS:
            e -= 1
        if e - s >= 2:
            cleaned.append(NerSpan(s, e, span.entity_type, span.score))
    return cleaned


class OnnxPiiEngine:
    """Ejecutor ligero de Piiranha-v1 INT8 sobre ONNX Runtime + HuggingFace tokenizers."""

    def __init__(
        self,
        *,
        session: Any,
        tokenizer: Any,
        id2label: Dict[int, str],
        model_name: str = "piiranha-v1-int8",
        score_threshold: float = 0.65,
        max_tokens: int = 256,
    ) -> None:
        self._session = session
        self._tokenizer = tokenizer
        self._id2label = id2label
        self.model_name = model_name
        self.score_threshold = score_threshold
        self.max_tokens = max_tokens
        self._input_names = {inp.name for inp in session.get_inputs()}

    @classmethod
    def load(
        cls,
        model_dir: str | Path,
        *,
        score_threshold: float = 0.65,
    ) -> "OnnxPiiEngine":
        import onnxruntime as ort
        from tokenizers import Tokenizer

        base = Path(model_dir)
        model_path = base / "model_int8.onnx"
        tokenizer_path = base / "tokenizer.json"
        config_path = base / "config.json"

        for required in (model_path, tokenizer_path, config_path):
            if not required.is_file():
                raise FileNotFoundError(f"Falta archivo del modelo ONNX: {required}")

        config_data = json.loads(config_path.read_text(encoding="utf-8"))
        raw_map = config_data.get("id2label") or {}
        id2label = {int(k): str(v) for k, v in raw_map.items()}

        tokenizer = Tokenizer.from_file(str(tokenizer_path))
        tokenizer.enable_truncation(max_length=256)

        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = 2
        sess_opts.inter_op_num_threads = 1
        sess_opts.enable_cpu_mem_arena = False  # reduce picos de RAM en contenedores pequeños
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC

        session = ort.InferenceSession(
            str(model_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )

        logger.info(
            "onnx_pii.loaded",
            extra={"event_data": {"model_dir": str(base), "labels": len(id2label)}},
        )
        return cls(
            session=session,
            tokenizer=tokenizer,
            id2label=id2label,
            score_threshold=score_threshold,
        )

    def analyze(
        self,
        text: str,
        entities: Optional[List[str]] = None,
    ) -> List[NerSpan]:
        import numpy as np

        wanted = set(entities) if entities else {"PERSON", "LOCATION"}
        if not (wanted & {"PERSON", "LOCATION"}) or not text.strip():
            return []

        raw_spans: List[NerSpan] = []
        for chunk_offset, chunk in chunk_text_preserving_lines(text, max_chars=700):
            if not chunk.strip():
                continue
            encoding = self._tokenizer.encode(chunk)
            if not encoding.ids:
                continue

            input_ids = np.array([encoding.ids], dtype=np.int64)
            attention_mask = np.array([encoding.attention_mask], dtype=np.int64)
            feeds: Dict[str, Any] = {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
            }
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

            logits = self._session.run(None, feeds)[0][0]  # [seq_len, num_labels]
            # Softmax estable por fila
            shifted = logits - np.max(logits, axis=-1, keepdims=True)
            exp_vals = np.exp(shifted)
            probs = exp_vals / np.sum(exp_vals, axis=-1, keepdims=True)
            pred_ids = np.argmax(probs, axis=-1)
            pred_scores = np.max(probs, axis=-1)

            for idx, (start, end) in enumerate(encoding.offsets):
                if start == end:
                    continue
                label = self._id2label.get(int(pred_ids[idx]), "O")
                mapped = PIIRANHA_LABEL_MAP.get(label)
                if mapped is None or mapped not in wanted:
                    continue
                score = float(pred_scores[idx])
                if score < self.score_threshold:
                    continue
                raw_spans.append(
                    NerSpan(
                        start=chunk_offset + start,
                        end=chunk_offset + end,
                        entity_type=mapped,
                        score=score,
                    )
                )

        return merge_ner_spans(text, raw_spans)
