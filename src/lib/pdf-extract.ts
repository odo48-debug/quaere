/**
 * Extracción de texto de PDFs en el navegador con PDF.js.
 *
 * Agrupa los ítems de texto por línea (coordenada Y) para reconstruir el
 * documento con una estructura legible, página a página — igual que el
 * backend Python con PyMuPDF.
 */

export type PdfExtraction = {
  pages: string[];
  text: string;
  pageCount: number;
};

export async function extractPdfText(file: File): Promise<PdfExtraction> {
  const pdfjsLib = await import("pdfjs-dist");
  const workerUrl = (await import("pdfjs-dist/build/pdf.worker.min.mjs?url")).default;
  pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;

  const data = new Uint8Array(await file.arrayBuffer());
  const pdf = await pdfjsLib.getDocument({ data }).promise;

  const pages: string[] = [];
  for (let pageNumber = 1; pageNumber <= pdf.numPages; pageNumber++) {
    const page = await pdf.getPage(pageNumber);
    const textContent = await page.getTextContent();

    const lines = new Map<number, Array<{ x: number; str: string }>>();
    for (const item of textContent.items as Array<Record<string, unknown>>) {
      const str = item.str;
      const transform = item.transform as number[] | undefined;
      if (typeof str !== "string" || str.length === 0 || !transform) continue;
      const y = Math.round(transform[5] / 2) * 2;
      const x = transform[4];
      const bucket = lines.get(y) ?? [];
      bucket.push({ x, str });
      lines.set(y, bucket);
    }

    const pageText = [...lines.keys()]
      .sort((a, b) => b - a)
      .map((y) =>
        (lines.get(y) ?? [])
          .sort((a, b) => a.x - b.x)
          .map((part) => part.str)
          .join(" ")
          .replace(/\s{2,}/g, " ")
          .trim(),
      )
      .filter((line) => line.length > 0)
      .join("\n");

    pages.push(pageText);
  }

  return { pages, text: pages.join("\n\n"), pageCount: pdf.numPages };
}
