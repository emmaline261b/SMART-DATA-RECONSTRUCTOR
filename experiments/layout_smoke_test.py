"""Smoke test of the Docling "heron" layout model on selected PDF pages.

Renders pages, runs the model, and writes for every page (default
``<out>`` = ``outputs/layout_smoke``, ignored by git):

* ``<out>/<pdf>_p<N>.png``  – the page with coloured, labelled regions
* ``<out>/<pdf>_p<N>.json`` – regions in PDF points (top-left origin)

Usage::

    python experiments/layout_smoke_test.py data/reports/VG.pdf --pages 11 12
    python experiments/layout_smoke_test.py data/reports/*.pdf --pages 1 2 3 --threshold 0.5

``--dry-run`` skips the model (checks rendering and drawing only).

Model: docling-project/docling-layout-heron (Apache-2.0, RT-DETRv2).
Requires: torch, transformers, pypdfium2, pillow.
"""

import argparse
import json
import time
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]
from PIL import Image, ImageDraw

MODEL_NAME = "docling-project/docling-layout-heron"
RENDER_SCALE = 2.0  # 1 pt -> 2 px (144 dpi)

# Keys are normalised labels (lower case, "_" separators): the model reports
# e.g. "section_header" while its model card writes "Section-header".
COLORS = {
    "title": (220, 20, 60),
    "section_header": (255, 140, 0),
    "page_header": (128, 0, 128),
    "page_footer": (128, 0, 128),
    "table": (0, 128, 0),
    "text": (30, 144, 255),
    "list_item": (0, 191, 191),
    "footnote": (139, 69, 19),
    "caption": (199, 21, 133),
    "picture": (128, 128, 128),
    "document_index": (184, 134, 11),
    "key_value_region": (85, 107, 47),
}


def _color(label: str) -> tuple[int, int, int]:
    return COLORS.get(label.strip().lower().replace("-", "_").replace(" ", "_"), (0, 0, 0))


def render(pdf: Any, page_number: int) -> Image.Image:
    page = pdf[page_number - 1]
    try:
        return page.render(scale=RENDER_SCALE).to_pil().convert("RGB")
    finally:
        page.close()


class HeronDetector:
    def __init__(self, threshold: float) -> None:
        import torch
        from transformers import RTDetrImageProcessor, RTDetrV2ForObjectDetection

        self.torch = torch
        self.threshold = threshold
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        started = time.perf_counter()
        self.processor: Any = RTDetrImageProcessor.from_pretrained(MODEL_NAME)
        self.model: Any = RTDetrV2ForObjectDetection.from_pretrained(MODEL_NAME).to(self.device).eval()
        self.load_seconds = time.perf_counter() - started
        self.labels: dict[int, str] = dict(self.model.config.id2label)

    def detect(self, image: Image.Image) -> list[dict[str, Any]]:
        inputs = self.processor(images=[image], return_tensors="pt").to(self.device)
        with self.torch.no_grad():
            outputs = self.model(**inputs)
        result = self.processor.post_process_object_detection(
            outputs,
            target_sizes=self.torch.tensor([image.size[::-1]]),
            threshold=self.threshold,
        )[0]
        regions: list[dict[str, Any]] = []
        for score, label, box in zip(result["scores"], result["labels"], result["boxes"], strict=True):
            x0, y0, x1, y1 = (float(v) / RENDER_SCALE for v in box.tolist())
            regions.append(
                {
                    "label": self.labels.get(int(label), str(int(label))),
                    "score": round(float(score), 3),
                    "bbox_pt": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
                }
            )
        regions.sort(key=lambda r: (r["bbox_pt"][1], r["bbox_pt"][0]))
        return regions


def draw(image: Image.Image, regions: list[dict[str, Any]]) -> Image.Image:
    canvas = image.copy()
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    pen = ImageDraw.Draw(overlay)
    for region in regions:
        color = _color(region["label"])
        x0, y0, x1, y1 = (v * RENDER_SCALE for v in region["bbox_pt"])
        pen.rectangle((x0, y0, x1, y1), outline=(*color, 255), width=3, fill=(*color, 40))
        caption = f"{region['label']} {region['score']:.2f}"
        pen.rectangle((x0, y0 - 18, x0 + 8 * len(caption), y0), fill=(*color, 220))
        pen.text((x0 + 3, y0 - 16), caption, fill=(255, 255, 255, 255))
    return Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdfs", nargs="+", type=Path)
    parser.add_argument("--pages", nargs="+", type=int, default=[1])
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--out", type=Path, default=Path("outputs/layout_smoke"))
    parser.add_argument("--dry-run", action="store_true", help="skip the model")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)

    detector = None if args.dry_run else HeronDetector(args.threshold)
    if detector is not None:
        gpu = detector.torch.cuda.get_device_name(0) if detector.device == "cuda" else "CPU"
        print(f"model loaded in {detector.load_seconds:.1f}s on {gpu}")

    timings: list[float] = []
    for path in args.pdfs:
        pdf = pdfium.PdfDocument(str(path))
        try:
            for number in args.pages:
                if not 1 <= number <= len(pdf):
                    print(f"{path.name}: page {number} out of range (1..{len(pdf)})")
                    continue
                image = render(pdf, number)
                started = time.perf_counter()
                regions = detector.detect(image) if detector is not None else []
                elapsed = time.perf_counter() - started
                timings.append(elapsed)

                stem = f"{path.stem}_p{number}"
                draw(image, regions).save(args.out / f"{stem}.png")
                (args.out / f"{stem}.json").write_text(
                    json.dumps({"pdf": path.name, "page": number, "model": MODEL_NAME, "regions": regions}, indent=1),
                    encoding="utf-8",
                )
                counts: dict[str, int] = {}
                for region in regions:
                    counts[region["label"]] = counts.get(region["label"], 0) + 1
                print(f"{path.name} p{number}: {elapsed * 1000:.0f} ms  {counts}")
        finally:
            pdf.close()

    if detector is not None and detector.device == "cuda":
        peak = detector.torch.cuda.max_memory_allocated() / 2**20
        print(f"peak GPU memory: {peak:.0f} MiB")
    if len(timings) > 1:
        warm = timings[1:]  # first call includes CUDA warm-up
        print(f"mean time per page (after warm-up): {sum(warm) / len(warm) * 1000:.0f} ms")
    print(f"output: {args.out}")


if __name__ == "__main__":
    main()
