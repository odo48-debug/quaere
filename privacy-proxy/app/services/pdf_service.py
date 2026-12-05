"""PDF Service: extracción rápida de texto con fallback a OCR local por página.

Usa PyMuPDF (`fitz`). Si una página no contiene texto embebido suficiente
(PDF escaneado o imagen incrustada), la renderiza localmente y aplica OCR
sin enviar imágenes sin anonimizar a LLMs externos.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, List, Tuple

from ..core.logging import get_logger
from .layout import LayoutItem, join_layout_rows

if TYPE_CHECKING:
    from .ocr_service import OCRService

logger = get_logger("privacy_proxy.pdf")


class PDFError(Exception):
    """Error de extracción PDF (archivo inválido, cifrado, PyMuPDF ausente)."""


def page_text_in_reading_order(page) -> str:  # type: ignore[no-untyped-def]
    """Texto embebido de una página reconstruido por filas visuales.

    `get_text("text")` sigue el orden interno del PDF, que en notas simples,
    facturas o formularios suele separar etiquetas y valores. Aquí se usan las
    coordenadas de cada palabra para respetar la maquetación.
    """
    try:
        words = page.get_text("words") or []
    except Exception:
        words = []
    items = [
        LayoutItem(float(w[0]), float(w[1]), float(w[2]), float(w[3]), str(w[4]))
        for w in words
        if len(w) >= 5 and str(w[4]).strip()
    ]
    if items:
        return join_layout_rows(items)
    return page.get_text("text") or ""


class PDFService:
    @staticmethod
    def extract_pages(data: bytes) -> List[str]:
        """Devuelve el texto embebido de cada página en orden."""
        pages, _ = PDFService.extract_pages_hybrid(data, ocr_service=None)
        return pages

    @staticmethod
    def extract_pages_hybrid(
        data: bytes,
        *,
        ocr_service: "OCRService | None" = None,
        min_text_chars: int = 25,
        dpi: int = 200,
    ) -> Tuple[List[str], int]:
        """Extrae texto por página; aplica OCR local a páginas escaneadas.

        Devuelve `(pages, ocr_pages_count)`.
        """
        try:
            import fitz  # PyMuPDF
        except ImportError as exc:  # pragma: no cover
            raise PDFError("PyMuPDF no está instalado (pip install PyMuPDF)") from exc

        if not data:
            raise PDFError("El PDF está vacío")

        try:
            document = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise PDFError(f"No se pudo abrir el PDF: {exc}") from exc

        pages: List[str] = []
        ocr_pages = 0
        try:
            if document.needs_pass:
                raise PDFError("Los PDFs cifrados con contraseña no están soportados")
            for page in document:
                text = page_text_in_reading_order(page)
                if (
                    len(text.strip()) < min_text_chars
                    and ocr_service is not None
                    and ocr_service.engine_kind != "none"
                ):
                    pix = page.get_pixmap(dpi=dpi)
                    png_bytes = pix.tobytes("png")
                    ocr_text = ocr_service.extract_text(png_bytes)
                    if ocr_text.strip():
                        text = ocr_text
                        ocr_pages += 1
                pages.append(text)
        finally:
            document.close()

        if not pages:
            raise PDFError("El PDF no contiene páginas")

        logger.info(
            "pdf.extracted",
            extra={
                "event_data": {
                    "pages": len(pages),
                    "ocr_pages": ocr_pages,
                    "bytes": len(data),
                }
            },
        )
        return pages, ocr_pages

    @staticmethod
    def count_pages(data: bytes) -> int:
        pages = PDFService.extract_pages(data)
        return len(pages)
