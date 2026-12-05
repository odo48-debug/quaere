"""Reconstrucción del texto en orden de lectura a partir de cajas posicionadas.

Tanto PyMuPDF (palabras con coordenadas) como el OCR (cajas por fragmento)
devuelven piezas de texto con su posición en la página, pero no siempre en el
orden en que una persona las leería: el flujo interno del PDF o el detector del
OCR pueden separar una etiqueta ("Titular:") de su valor ("Ana Ruiz") aunque
estén en la misma línea visual.

`join_layout_rows` agrupa las piezas en filas por su centro vertical, ordena
cada fila de izquierda a derecha y separa columnas lejanas con varios espacios,
de forma que el texto resultante respeta la maquetación del documento.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Iterable, List

COLUMN_GAP = "    "  # separador para huecos horizontales grandes (columnas)


@dataclass(frozen=True)
class LayoutItem:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def height(self) -> float:
        return max(self.y1 - self.y0, 0.1)

    @property
    def y_center(self) -> float:
        return (self.y0 + self.y1) / 2


def _char_width(items: List[LayoutItem]) -> float:
    widths = [
        (it.x1 - it.x0) / max(len(it.text), 1)
        for it in items
        if it.text and it.x1 > it.x0
    ]
    return median(widths) if widths else 5.0


def join_layout_rows(raw_items: Iterable[LayoutItem]) -> str:
    """Devuelve el texto ordenado por filas (arriba→abajo, izquierda→derecha)."""
    items = [it for it in raw_items if it.text and it.text.strip()]
    if not items:
        return ""

    median_height = median(it.height for it in items)
    char_width = _char_width(items)

    rows: List[List[LayoutItem]] = []
    row_centers: List[float] = []
    for item in sorted(items, key=lambda it: (it.y_center, it.x0)):
        tolerance = max(1.0, 0.5 * min(item.height, median_height))
        if rows and abs(item.y_center - row_centers[-1]) <= tolerance:
            rows[-1].append(item)
            count = len(rows[-1])
            row_centers[-1] = row_centers[-1] + (item.y_center - row_centers[-1]) / count
        else:
            rows.append([item])
            row_centers.append(item.y_center)

    lines: List[str] = []
    previous_bottom: float | None = None
    for row in rows:
        row.sort(key=lambda it: it.x0)
        parts: List[str] = []
        prev: LayoutItem | None = None
        for item in row:
            if prev is not None:
                gap = item.x0 - prev.x1
                parts.append(COLUMN_GAP if gap > 2.5 * char_width else " ")
            parts.append(item.text.strip())
            prev = item

        top = min(it.y0 for it in row)
        if previous_bottom is not None and top - previous_bottom > 1.2 * median_height:
            lines.append("")  # separación de párrafo / bloque
        lines.append("".join(parts))
        previous_bottom = max(it.y1 for it in row)

    return "\n".join(lines)

