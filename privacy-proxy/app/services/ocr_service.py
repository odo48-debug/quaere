"""OCR Service: extracción local de texto desde imágenes y PDFs escaneados.

Cascada automática sin enviar imágenes en claro a LLMs externos:
1. `rapidocr_onnxruntime` (rápido en CPU, sin depender de binarios externos).
2. `easyocr` (fallback multilingüe es/en).
3. `pytesseract` (si el binario `tesseract` está disponible en el sistema).
"""

from __future__ import annotations

import io
from typing import Any, List, Optional, Tuple

from ..core.logging import get_logger
from .layout import LayoutItem, join_layout_rows

logger = get_logger("privacy_proxy.ocr")

SUPPORTED_IMAGE_CONTENT_TYPES = {
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/webp",
    "image/tiff",
    "image/bmp",
}


def rapidocr_result_to_text(result: Any) -> str:
    """Convierte las cajas de RapidOCR en texto ordenado por filas visuales.

    Cada elemento es `[caja_4_puntos, texto, confianza]`. RapidOCR devuelve una
    caja por fragmento, así que una etiqueta y su valor en la misma línea
    llegarían como líneas separadas sin esta reconstrucción.
    """
    items: List[LayoutItem] = []
    fallback: List[str] = []
    for entry in result or []:
        if len(entry) < 2 or not entry[1]:
            continue
        text = str(entry[1]).strip()
        if not text:
            continue
        fallback.append(text)
        try:
            xs = [float(point[0]) for point in entry[0]]
            ys = [float(point[1]) for point in entry[0]]
            items.append(LayoutItem(min(xs), min(ys), max(xs), max(ys), text))
        except (TypeError, ValueError, IndexError):
            continue
    if items and len(items) == len(fallback):
        return join_layout_rows(items)
    return "\n".join(fallback)


class OCRError(Exception):
    """Error al procesar una imagen o falta de motor OCR."""


class OCRService:
    def __init__(self, *, engine_kind: str = "none", engine: Any = None) -> None:
        self.engine_kind = engine_kind
        self._engine = engine

    @classmethod
    def build(cls) -> "OCRService":
        try:
            from rapidocr_onnxruntime import RapidOCR

            return cls(engine_kind="rapidocr", engine=RapidOCR())
        except Exception as exc:
            logger.debug("ocr.rapidocr_unavailable", extra={"event_data": {"reason": str(exc)}})

        try:
            import easyocr

            return cls(
                engine_kind="easyocr",
                engine=easyocr.Reader(["es", "en"], gpu=False, verbose=False),
            )
        except Exception as exc:
            logger.debug("ocr.easyocr_unavailable", extra={"event_data": {"reason": str(exc)}})

        try:
            import pytesseract

            pytesseract.get_tesseract_version()
            return cls(engine_kind="tesseract", engine=pytesseract)
        except Exception as exc:
            logger.debug("ocr.tesseract_unavailable", extra={"event_data": {"reason": str(exc)}})

        return cls(engine_kind="none", engine=None)

    def extract_text(self, image_bytes: bytes) -> str:
        if not image_bytes:
            raise OCRError("La imagen está vacía.")
        if self.engine_kind == "none" or self._engine is None:
            raise OCRError(
                "No hay ningún motor OCR instalado (rapidocr-onnxruntime, easyocr o tesseract)."
            )

        try:
            import numpy as np
            from PIL import Image, ImageOps
        except ImportError as exc:  # pragma: no cover
            raise OCRError("Faltan Pillow/numpy para procesar imágenes.") from exc

        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                normalized = ImageOps.exif_transpose(img).convert("RGB")
                rgb_array = np.array(normalized)
        except Exception as exc:
            raise OCRError(f"No se pudo abrir la imagen: {exc}") from exc

        if self.engine_kind == "rapidocr":
            result, _ = self._engine(rgb_array)
            if not result:
                return ""
            return rapidocr_result_to_text(result)

        if self.engine_kind == "easyocr":
            lines = self._engine.readtext(rgb_array, detail=0, paragraph=True)
            return "\n".join(str(line).strip() for line in lines if str(line).strip())

        if self.engine_kind == "tesseract":
            from PIL import Image

            pil_img = Image.fromarray(rgb_array)
            return str(self._engine.image_to_string(pil_img, lang="spa+eng")).strip()

        raise OCRError(f"Motor OCR no soportado: {self.engine_kind}")

    def extract_with_info(self, image_bytes: bytes) -> Tuple[str, str]:
        text = self.extract_text(image_bytes)
        return text, self.engine_kind

