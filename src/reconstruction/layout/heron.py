"""Docling "heron" layout model (RT-DETRv2, Apache-2.0).

Runs on the GPU when available. torch and transformers are imported only
when the detector is created, so the rest of SDR works without them.
"""

import time
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]

from src.udm.geometry import BoundingBox

from .base import DetectedPlacement, PageSize, placement_kind

DEFAULT_MODEL = "docling-project/docling-layout-heron"
RENDER_SCALE = 2.0  # 1 pt -> 2 px (144 dpi)


class HeronDetector:
    def __init__(
        self,
        *,
        model_id: str = DEFAULT_MODEL,
        revision: str | None = None,
        threshold: float = 0.5,
        batch_size: int = 8,
        device: str | None = None,
    ) -> None:
        import torch
        import transformers

        # transformers' type hints confuse strict Pyright (e.g. ``.to(device)``
        # is checked as a call of the model), so its objects are handled as Any.
        library: Any = transformers
        self._torch: Any = torch
        self._model_id = model_id
        self.threshold = threshold
        self.batch_size = batch_size
        self.device: str = device or ("cuda" if self._torch.cuda.is_available() else "cpu")

        started = time.perf_counter()
        self._processor: Any = library.RTDetrImageProcessor.from_pretrained(model_id, revision=revision)
        model: Any = library.RTDetrV2ForObjectDetection.from_pretrained(model_id, revision=revision)
        self._model: Any = model.to(self.device).eval()
        self.load_seconds = time.perf_counter() - started
        self._labels: dict[int, str] = {int(k): str(v) for k, v in self._model.config.id2label.items()}

    @property
    def name(self) -> str:
        return "heron"

    @property
    def model_id(self) -> str:
        return self._model_id

    def detect(
        self,
        pdf: Path,
        page_numbers: list[int] | None = None,
    ) -> tuple[list[PageSize], list[DetectedPlacement]]:
        document: Any = pdfium.PdfDocument(str(pdf))
        sizes: list[PageSize] = []
        placements: list[DetectedPlacement] = []
        try:
            numbers = page_numbers or list(range(1, len(document) + 1))
            for start in range(0, len(numbers), self.batch_size):
                batch = numbers[start : start + self.batch_size]
                images: list[Any] = []
                for number in batch:
                    page: Any = document[number - 1]
                    try:
                        width, height = page.get_size()  # displayed size in points
                        sizes.append(PageSize(number, float(width), float(height)))
                        images.append(page.render(scale=RENDER_SCALE).to_pil().convert("RGB"))
                    finally:
                        page.close()
                placements.extend(self._detect_images(batch, images))
        finally:
            document.close()
        return sizes, placements

    def _detect_images(self, numbers: list[int], images: list[Any]) -> list[DetectedPlacement]:
        torch = self._torch
        inputs = self._processor(images=images, return_tensors="pt").to(self.device)
        with torch.no_grad():
            outputs = self._model(**inputs)
        results = self._processor.post_process_object_detection(
            outputs,
            target_sizes=torch.tensor([image.size[::-1] for image in images]),
            threshold=self.threshold,
        )

        placements: list[DetectedPlacement] = []
        for number, result in zip(numbers, results, strict=True):
            for score, label, box in zip(result["scores"], result["labels"], result["boxes"], strict=True):
                x0, y0, x1, y1 = (float(v) / RENDER_SCALE for v in box.tolist())
                source_label = self._labels.get(int(label), str(int(label)))
                placements.append(
                    DetectedPlacement(
                        page_number=number,
                        kind=placement_kind(source_label),
                        bbox=BoundingBox(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)),
                        confidence=float(score),
                        source_label=source_label,
                    )
                )
        return placements
