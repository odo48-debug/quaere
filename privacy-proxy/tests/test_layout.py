"""Tests de reconstrucción del texto en orden de lectura (PDF + OCR)."""

from __future__ import annotations

import pytest

from app.services.layout import COLUMN_GAP, LayoutItem, join_layout_rows
from app.services.ocr_service import rapidocr_result_to_text
from app.services.pdf_service import PDFService


class TestJoinLayoutRows:
    def test_same_row_is_joined_left_to_right(self) -> None:
        items = [
            LayoutItem(80, 10, 160, 22, "Ana Ruiz"),  # valor (llega primero)
            LayoutItem(10, 11, 70, 23, "Titular:"),  # etiqueta
        ]
        assert join_layout_rows(items) == "Titular: Ana Ruiz"

    def test_rows_are_ordered_top_to_bottom(self) -> None:
        items = [
            LayoutItem(10, 50, 80, 62, "DNI: 12345678Z"),
            LayoutItem(10, 10, 80, 22, "Titular: Ana"),
        ]
        lines = [line for line in join_layout_rows(items).splitlines() if line.strip()]
        assert lines == ["Titular: Ana", "DNI: 12345678Z"]

    def test_large_gap_becomes_column_separator(self) -> None:
        items = [
            LayoutItem(10, 10, 60, 22, "Fecha:"),
            LayoutItem(400, 10, 470, 22, "18/11/2026"),
        ]
        assert join_layout_rows(items) == f"Fecha:{COLUMN_GAP}18/11/2026"

    def test_small_gap_is_single_space(self) -> None:
        items = [
            LayoutItem(10, 10, 40, 22, "Juan"),
            LayoutItem(45, 10, 80, 22, "Pérez"),
        ]
        assert join_layout_rows(items) == "Juan Pérez"

    def test_empty_input(self) -> None:
        assert join_layout_rows([]) == ""


class TestRapidOcrOrdering:
    def test_label_and_value_boxes_merge_into_one_line(self) -> None:
        # RapidOCR devuelve una caja por fragmento; aquí el valor llega antes.
        result = [
            [[[150, 10], [260, 10], [260, 30], [150, 30]], "12345678Z", 0.98],
            [[[10, 12], [60, 12], [60, 30], [10, 30]], "DNI:", 0.99],
            [[[10, 60], [120, 60], [120, 80], [10, 80]], "Total: 2.904 €", 0.97],
        ]
        text = rapidocr_result_to_text(result)
        lines = text.splitlines()
        assert lines[0].startswith("DNI:")
        assert lines[0].endswith("12345678Z")
        assert lines[-1] == "Total: 2.904 €"


class TestPdfReadingOrder:
    def test_pdf_words_written_out_of_order_are_reordered(self) -> None:
        fitz = pytest.importorskip("fitz")
        document = fitz.open()
        page = document.new_page()
        # Se escribe primero el valor (derecha) y después la etiqueta (izquierda).
        page.insert_text((160, 100), "Ana Ejemplo Ruiz", fontsize=11)
        page.insert_text((72, 140), "DNI: 12345678Z", fontsize=11)
        page.insert_text((72, 100), "Titular:", fontsize=11)
        data = document.tobytes()
        document.close()

        pages = PDFService.extract_pages(data)
        lines = [line for line in pages[0].splitlines() if line.strip()]
        assert lines[0].startswith("Titular:")
        assert lines[0].endswith("Ana Ejemplo Ruiz")
        assert lines[1] == "DNI: 12345678Z"
