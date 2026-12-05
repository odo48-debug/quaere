"""PresidioService: motor core de detección + pseudonimización reversible.

Tres modos de funcionamiento (se eligen automáticamente al arrancar):

1. `presidio`          — AnalyzerEngine completo con spaCy es/en (PERSON,
                         LOCATION) + reconocedores personalizados con
                         validación de dígito de control + built-ins.
2. `presidio-manual`   — sin modelos spaCy: ejecuta manualmente los
                         reconocedores de patrón (IDs, IBAN, email, tarjetas).
3. `regex`             — contingencia total sin Presidio (RegexEngine).

Tokenización determinista por sesión:
- Cada valor normalizado obtiene un marcador limpio y corto: `[DNI_1]`,
  `[PERSON_1]`, `[IBAN_1]`... (nada de base64: el LLM lo entiende y gasta
  pocos tokens).
- La misma entidad repetida 3 veces recibe exactamente el mismo token.
- El mapa `{token: valor_original}` se guarda cifrado en el Vault con TTL.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from ..core.config import Settings
from ..core.logging import get_logger
from ..recognizers.regex_engine import RegexEngine

logger = get_logger(__name__)

# Entidades que se anonimizan por defecto si el cliente no las filtra.
DEFAULT_ENTITIES: List[str] = [
    "PERSON",
    "LOCATION",
    "EMAIL",
    "PHONE_NUMBER",
    "ES_PHONE",
    "US_PHONE",
    "CREDIT_CARD",
    "ES_DNI",
    "ES_NIE",
    "ES_CIF",
    "EU_IBAN",
    "IBAN_CODE",
    "ES_CCC",
    "US_SSN",
    "US_ITIN",
    "US_EIN",
    "US_ABA_ROUTING",
]

# Alias aceptados en el campo `entities` de la API.
ENTITY_ALIASES: Dict[str, str] = {
    "DNI": "ES_DNI",
    "NIE": "ES_NIE",
    "CIF": "ES_CIF",
    "IBAN": "EU_IBAN",
    "CCC": "ES_CCC",
    "CUENTA": "ES_CCC",
    "CUENTA_BANCARIA": "ES_CCC",
    "SSN": "US_SSN",
    "ITIN": "US_ITIN",
    "EIN": "US_EIN",
    "TIN": "US_SSN",
    "ROUTING": "US_ABA_ROUTING",
    "ABA": "US_ABA_ROUTING",
    "ABA_ROUTING": "US_ABA_ROUTING",
    "PHONE": "PHONE_NUMBER",
    "TELEFONO": "PHONE_NUMBER",
    "TARJETA": "CREDIT_CARD",
    "PERSONA": "PERSON",
    "LUGAR": "LOCATION",
}

# Etiqueta corta usada dentro del token: [DNI_1], [IBAN_2], [SSN_1]...
TOKEN_LABELS: Dict[str, str] = {
    "PERSON": "PERSON",
    "LOCATION": "LOC",
    "EMAIL": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "ES_PHONE": "PHONE",
    "US_PHONE": "PHONE",
    "CREDIT_CARD": "CARD",
    "ES_DNI": "DNI",
    "ES_NIE": "NIE",
    "ES_CIF": "CIF",
    "EU_IBAN": "IBAN",
    "IBAN_CODE": "IBAN",
    "ES_CCC": "CCC",
    "US_SSN": "SSN",
    "US_ITIN": "ITIN",
    "US_EIN": "EIN",
    "US_ABA_ROUTING": "ROUTING",
    "URL": "URL",
}

TOKEN_RE = re.compile(r"\[[A-Z]+_\d+\]")

_WHITESPACE_RE = re.compile(r"\s+")
_STRIP_CHARS_RE = re.compile(r"[\s\-().]")
# Tipos cuyo valor se normaliza eliminando separadores (IDs, IBAN, tarjeta, teléfono).
_COMPACT_TYPES = {
    "ES_DNI",
    "ES_NIE",
    "ES_CIF",
    "EU_IBAN",
    "IBAN_CODE",
    "ES_CCC",
    "US_SSN",
    "US_ITIN",
    "US_EIN",
    "US_ABA_ROUTING",
    "CREDIT_CARD",
    "PHONE_NUMBER",
    "ES_PHONE",
    "US_PHONE",
}


@dataclass
class AnalyzerHit:
    start: int
    end: int
    entity_type: str
    score: float


@dataclass
class RedactResult:
    redacted_text: str
    mapping: Dict[str, str]  # token -> original (SOLO para el vault cifrado)
    entities_found: Dict[str, Dict[str, Any]]  # token -> info de auditoría
    hits: int = 0
    engine: str = ""
    tokens_used: int = 0


def normalize_entity_value(entity_type: str, value: str) -> str:
    """Normaliza para que la misma entidad real -> mismo token.

    "ES91 2100 0413 ..." y "ES9121000413..." deben dar el mismo token;
    "Juan Pérez" y "JUAN PÉREZ" también.
    """
    collapsed = _WHITESPACE_RE.sub(" ", value).strip()
    if entity_type in _COMPACT_TYPES:
        collapsed = _STRIP_CHARS_RE.sub("", collapsed)
        if entity_type == "US_PHONE":
            if collapsed.startswith("+1") and len(collapsed) == 12:
                collapsed = collapsed[2:]
            elif collapsed.startswith("1") and len(collapsed) == 11:
                collapsed = collapsed[1:]
    return collapsed.upper()


def normalize_entities_filter(entities: Optional[List[str]]) -> Optional[List[str]]:
    if not entities:
        return None
    normalized: List[str] = []
    for entity in entities:
        key = entity.strip().upper()
        normalized.append(ENTITY_ALIASES.get(key, key))
    return normalized or None


def _token_sort_key(token: str) -> Tuple[str, int]:
    match = re.match(r"^\[([A-Z]+)_(\d+)\]$", token)
    if not match:
        return (token, 0)
    return (match.group(1), int(match.group(2)))


class PresidioService:
    def __init__(
        self,
        settings: Settings,
        *,
        engine_kind: str = "regex",
        analyzer_engine: Any = None,
        manual_recognizers: Optional[List[Any]] = None,
        loaded_models: Optional[List[str]] = None,
        regex_engine: Optional[RegexEngine] = None,
        fallback_reason: Optional[str] = None,
    ) -> None:
        self.settings = settings
        self.engine_kind = engine_kind
        self.analyzer_engine = analyzer_engine
        self.manual_recognizers = manual_recognizers or []
        self.loaded_models = loaded_models or []
        self.regex_engine = regex_engine or RegexEngine()
        self.fallback_reason = fallback_reason

    # ------------------------------------------------------------------ build
    @classmethod
    def build(cls, settings: Settings) -> "PresidioService":
        try:
            import presidio_analyzer  # noqa: F401

            presidio_available = True
        except ImportError:
            presidio_available = False

        fallback_reason: Optional[str] = None
        if presidio_available:
            # 1) Intentar el engine completo (spaCy es/en + Presidio)
            try:
                engine, models = cls._try_build_engine(settings)
                logger.info(
                    "presidio.engine_ready",
                    extra={"event_data": {"engine": "presidio", "models": models}},
                )
                return cls(
                    settings,
                    engine_kind="presidio",
                    analyzer_engine=engine,
                    loaded_models=models,
                )
            except Exception as exc:
                fallback_reason = f"presidio: {exc}"
                logger.warning(
                    "presidio.engine_failed_fallback",
                    extra={"event_data": {"reason": str(exc)}},
                )
            # 2) Recognizers de patrón ejecutados manualmente (sin spaCy)
            try:
                recognizers = cls._build_manual_recognizers(settings)
                if recognizers:
                    logger.info(
                        "presidio.manual_ready",
                        extra={"event_data": {"recognizers": len(recognizers)}},
                    )
                    return cls(
                        settings,
                        engine_kind="presidio-manual",
                        manual_recognizers=recognizers,
                        fallback_reason=fallback_reason,
                    )
            except Exception as exc:
                fallback_reason = f"{fallback_reason}; manual: {exc}" if fallback_reason else f"manual: {exc}"
                logger.warning(
                    "presidio.manual_failed_fallback",
                    extra={"event_data": {"reason": str(exc)}},
                )
        else:
            fallback_reason = "presidio_analyzer not installed"

        # 3) Contingencia regex pura
        logger.info("presidio.regex_engine", extra={"event_data": {"reason": fallback_reason}})
        return cls(settings, engine_kind="regex", fallback_reason=fallback_reason)

    @staticmethod
    def _import_builtin_recognizers() -> Tuple[Any, Any]:
        try:
            from presidio_analyzer.predefined_recognizers import (
                CreditCardRecognizer,
                EmailRecognizer,
            )
        except ImportError:
            from presidio_analyzer.recognizers import (  # type: ignore[no-redef]
                CreditCardRecognizer,
                EmailRecognizer,
            )
        return CreditCardRecognizer, EmailRecognizer

    @staticmethod
    def _try_build_engine(settings: Settings) -> Tuple[Any, List[str]]:
        import logging

        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider

        from ..recognizers.es_recognizers import build_custom_recognizers

        CreditCardRecognizer, EmailRecognizer = PresidioService._import_builtin_recognizers()
        logging.getLogger("presidio-analyzer").setLevel(logging.ERROR)

        languages = settings.supported_language_list
        nlp_configuration = {
            "nlp_engine_name": "spacy",
            "models": [
                {"lang_code": "es", "model_name": settings.spacy_model_es},
                {"lang_code": "en", "model_name": settings.spacy_model_en},
            ],
        }
        nlp_engine = NlpEngineProvider(nlp_configuration=nlp_configuration).create_engine()
        engine = AnalyzerEngine(
            nlp_engine=nlp_engine,
            supported_languages=languages,
        )
        # Reconocedores personalizados (DNI/NIE, CIF, IBAN, teléfono ES, SSN, EIN, ITIN, ABA, teléfono US)
        for recognizer in build_custom_recognizers(tuple(languages)):
            engine.registry.add_recognizer(recognizer)
        # Built-ins de patrón garantizados para español e inglés
        for lang in languages:
            engine.registry.add_recognizer(EmailRecognizer(supported_language=lang))
            engine.registry.add_recognizer(CreditCardRecognizer(supported_language=lang))
        return engine, settings.spacy_models

    @staticmethod
    def _build_manual_recognizers(settings: Settings) -> List[Any]:
        from ..recognizers.es_recognizers import build_custom_recognizers

        CreditCardRecognizer, EmailRecognizer = PresidioService._import_builtin_recognizers()
        languages = tuple(settings.supported_language_list)
        recognizers: List[Any] = list(build_custom_recognizers(languages))
        for lang in languages:
            recognizers.append(EmailRecognizer(supported_language=lang))
            recognizers.append(CreditCardRecognizer(supported_language=lang))
        return recognizers

    # ---------------------------------------------------------------- analyze
    def analyze(
        self,
        text: str,
        language: str = "es",
        entities: Optional[List[str]] = None,
    ) -> List[AnalyzerHit]:
        wanted = normalize_entities_filter(entities) or DEFAULT_ENTITIES

        if self.engine_kind == "presidio" and self.analyzer_engine is not None:
            results = self.analyzer_engine.analyze(
                text=text,
                language=(
                    language
                    if language in self.settings.supported_language_list
                    else "es"
                ),
                entities=wanted,
                score_threshold=0.35,
                correlation_id="privacy-proxy",
            )
            hits = [
                AnalyzerHit(r.start, r.end, r.entity_type, float(r.score))
                for r in results
            ]
            # Complementar spaCy con nuestras heurísticas exactas de direcciones/cabeceras
            # (p. ej. "Avd. Florida, 125 7ºA", "36450 Salvaterra de Miño-Pontevedra",
            # "APELLIDO1 APELLIDO2, NOMBRE").
            extra_wanted = [e for e in wanted if e in {"PERSON", "LOCATION"}]
            if extra_wanted:
                for m in self.regex_engine.analyze(text, language, extra_wanted):
                    hits.append(AnalyzerHit(m.start, m.end, m.entity_type, m.score))
        elif self.engine_kind == "presidio-manual":
            hits = self._analyze_manual(text, language, wanted)
            ner_wanted = [e for e in wanted if e in {"PERSON", "LOCATION"}]
            if ner_wanted:
                for m in self.regex_engine.analyze(text, language, ner_wanted):
                    hits.append(AnalyzerHit(m.start, m.end, m.entity_type, m.score))
        else:
            matches = self.regex_engine.analyze(text, language, wanted)
            hits = [AnalyzerHit(m.start, m.end, m.entity_type, m.score) for m in matches]

        return self._resolve_overlaps(hits)

    def _analyze_manual(
        self, text: str, language: str, wanted: List[str]
    ) -> List[AnalyzerHit]:
        hits: List[AnalyzerHit] = []
        seen = set()
        for recognizer in self.manual_recognizers:
            try:
                try:
                    results = recognizer.analyze(
                        text=text, language=language, entities=wanted
                    )
                except TypeError:
                    results = recognizer.analyze(text=text, language=language)
            except Exception as exc:
                logger.warning(
                    "presidio.recognizer_failed",
                    extra={
                        "event_data": {
                            "recognizer": getattr(recognizer, "name", "?"),
                            "reason": str(exc),
                        }
                    },
                )
                continue
            for result in results:
                key = (result.entity_type, result.start, result.end)
                if key in seen or result.entity_type not in wanted:
                    continue
                seen.add(key)
                hits.append(
                    AnalyzerHit(
                        result.start, result.end, result.entity_type, float(result.score)
                    )
                )
        return hits

    @staticmethod
    def _resolve_overlaps(hits: List[AnalyzerHit]) -> List[AnalyzerHit]:
        ordered = sorted(hits, key=lambda h: (h.start, -h.score, -(h.end - h.start)))
        kept: List[AnalyzerHit] = []
        last_end = -1
        for hit in ordered:
            if hit.start >= last_end:
                kept.append(hit)
                last_end = hit.end
        return kept

    # ----------------------------------------------------------------- redact
    def redact(
        self,
        text: str,
        language: str = "es",
        entities: Optional[List[str]] = None,
        initial_mapping: Optional[Dict[str, str]] = None,
    ) -> RedactResult:
        """Detecta PII y devuelve el texto con tokens limpios `[TIPO_n]`.

        Determinista por sesión: un mismo valor normalizado siempre recibe el
        mismo token, aparezca una o 100 veces. Si se pasa `initial_mapping`,
        reutiliza los tokens previos y continúa la numeración sin colisiones.
        """
        hits = self.analyze(text, language=language, entities=entities)

        # --- Pase 1 (forward): asignar token determinista por entidad ---
        key_to_token: Dict[Tuple[str, str], str] = {}
        token_to_key: Dict[str, Tuple[str, str]] = {}
        counters: Dict[str, int] = {}
        occurrences: Dict[Tuple[str, str], int] = {}
        best_scores: Dict[Tuple[str, str], float] = {}
        first_values: Dict[Tuple[str, str], str] = {}

        if initial_mapping:
            for token, original_val in initial_mapping.items():
                match = re.match(r"^\[([A-Z]+)_(\d+)\]$", token)
                if not match:
                    continue
                label, num = match.group(1), int(match.group(2))
                counters[label] = max(counters.get(label, 0), num)
                # Buscar el entity_type canónico para normalizar igual
                inferred_type = next(
                    (etype for etype, lbl in TOKEN_LABELS.items() if lbl == label),
                    label,
                )
                normalized = normalize_entity_value(inferred_type, original_val)
                key = (label, normalized)
                key_to_token[key] = token
                token_to_key[token] = key
                first_values[key] = original_val

        def _lookup_existing(entity_type: str, normalized: str) -> Optional[str]:
            direct = key_to_token.get((entity_type, normalized))
            if direct:
                return direct
            label = TOKEN_LABELS.get(entity_type, entity_type.replace("_", ""))
            return key_to_token.get((label, normalized))

        new_tokens = 0
        for hit in sorted(hits, key=lambda h: h.start):
            value = text[hit.start : hit.end]
            normalized = normalize_entity_value(hit.entity_type, value)
            label = TOKEN_LABELS.get(hit.entity_type, hit.entity_type.replace("_", ""))
            existing_token = _lookup_existing(hit.entity_type, normalized)
            if existing_token:
                key = token_to_key[existing_token]
                occurrences[key] = occurrences.get(key, 0) + 1
                best_scores[key] = max(best_scores.get(key, 0.0), hit.score)
                continue

            key = (hit.entity_type, normalized)
            occurrences[key] = occurrences.get(key, 0) + 1
            best_scores[key] = max(best_scores.get(key, 0.0), hit.score)
            if key not in key_to_token:
                counters[label] = counters.get(label, 0) + 1
                token = f"[{label}_{counters[label]}]"
                key_to_token[key] = token
                token_to_key[token] = key
                first_values[key] = value
                new_tokens += 1

        # --- Pase 2 (reverse): sustituir spans sin invalidar offsets ---
        redacted = text
        for hit in sorted(hits, key=lambda h: h.start, reverse=True):
            value = text[hit.start : hit.end]
            normalized = normalize_entity_value(hit.entity_type, value)
            existing_token = _lookup_existing(hit.entity_type, normalized)
            token = existing_token or key_to_token[(hit.entity_type, normalized)]
            redacted = redacted[: hit.start] + token + redacted[hit.end :]

        # --- Auditoría (sin filtrar valores originales) ---
        entities_found: Dict[str, Dict[str, Any]] = {}
        for token, key in token_to_key.items():
            if key not in occurrences:
                continue
            value = first_values[key]
            entities_found[token] = {
                "entity_type": key[0] if key[0] in TOKEN_LABELS else next(
                    (et for et, lbl in TOKEN_LABELS.items() if lbl == key[0]), key[0]
                ),
                "score": round(best_scores.get(key, 0.0), 3),
                "occurrences": occurrences.get(key, 1),
                "length": len(value),
            }
        ordered_found = dict(
            sorted(entities_found.items(), key=lambda item: _token_sort_key(item[0]))
        )

        mapping = {token: first_values[key] for token, key in token_to_key.items()}

        return RedactResult(
            redacted_text=redacted,
            mapping=mapping,
            entities_found=ordered_found,
            hits=len(hits),
            engine=self.engine_kind,
            tokens_used=new_tokens if initial_mapping else len(mapping),
        )

    # -------------------------------------------------------------- rehydrate
    @staticmethod
    def rehydrate(text: str, mapping: Dict[str, str]) -> Tuple[str, int]:
        """Sustituye todos los tokens `[TIPO_n]` por sus valores originales."""
        replaced = 0

        def _swap(match: "re.Match[str]") -> str:
            nonlocal replaced
            token = match.group(0)
            if token in mapping:
                replaced += 1
                return mapping[token]
            return token

        result = TOKEN_RE.sub(_swap, text)
        return result, replaced

    @classmethod
    def rehydrate_json(cls, data: Any, mapping: Dict[str, str]) -> Tuple[Any, int]:
        """Rehidrata recursivamente cualquier objeto JSON (dict/list/str) sin romper escapes.

        Conserva intactos los tipos primitivos (int, float, bool, None) para que
        las columnas numéricas o booleanas de base de datos no se alteren y evita
        que comillas o saltos de línea dentro de un valor PII corrompan el JSON.
        """
        total_replaced = 0

        def _walk(node: Any) -> Any:
            nonlocal total_replaced
            if isinstance(node, str):
                restored, count = cls.rehydrate(node, mapping)
                total_replaced += count
                return restored
            if isinstance(node, list):
                return [_walk(item) for item in node]
            if isinstance(node, dict):
                return {key: _walk(val) for key, val in node.items()}
            return node

        return _walk(data), total_replaced