"""Microsoft Table Transformer (TATR) v1.1, structure recognition (MIT).

Trained on PubTables-1M and FinTabNet.c. Looks at the image of one table
and finds its rows, columns, column-header rows, projected row headers and
spanning cells. Runs on the GPU when available; torch and transformers are
imported only when the detector is created.

The backbone of the published checkpoints comes from ``timm``
(``pip install timm`` if loading fails with a timm error).
"""

import time
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium  # pyright: ignore[reportMissingTypeStubs]

from src.udm.geometry import BoundingBox

from .structure import StructureObject, TableStructure

DEFAULT_MODEL = "microsoft/table-transformer-structure-recognition-v1.1-all"
RENDER_SCALE = 2.0  # 1 pt -> 2 px (144 dpi)
MAX_SIZE = 1000  # longest side of the image given to the model (as in TATR's own inference code)


class TatrDetector:
    def __init__(
        self,
        *,
        model_id: str = DEFAULT_MODEL,
        revision: str | None = None,
        threshold: float = 0.3,
        padding: float = 10.0,
        device: str | None = None,
    ) -> None:
        import torch
        import transformers

        library: Any = transformers  # see heron.py: transformers' hints confuse strict Pyright
        self._torch: Any = torch
        self._model_id = model_id
        self.threshold = threshold
        self.padding = padding  # pt of page around the placement (the model was trained on padded crops)
        self.device: str = device or ("cuda" if self._torch.cuda.is_available() else "cpu")

        started = time.perf_counter()
        self._processor: Any = library.AutoImageProcessor.from_pretrained(model_id, revision=revision)
        model: Any = library.TableTransformerForObjectDetection.from_pretrained(model_id, revision=revision)
        self._model: Any = model.to(self.device).eval()
        self.load_seconds = time.perf_counter() - started
        self._labels: dict[int, str] = {int(k): str(v) for k, v in self._model.config.id2label.items()}

    @property
    def name(self) -> str:
        return "tatr"

    @property
    def model_id(self) -> str:
        return self._model_id

    def detect(self, pdf: Path, areas: dict[int, list[BoundingBox]]) -> list[TableStructure]:
        """Run the model on every area (page number -> table placements)."""

        document: Any = pdfium.PdfDocument(str(pdf))
        found: list[TableStructure] = []
        try:
            for number in sorted(areas):
                page: Any = document[number - 1]
                try:
                    width, height = page.get_size()
                    image: Any = page.render(scale=RENDER_SCALE).to_pil().convert("RGB")
                finally:
                    page.close()
                for area in areas[number]:
                    x0 = max(0.0, area.x0 - self.padding)
                    y0 = max(0.0, area.y0 - self.padding)
                    x1 = min(float(width), area.x1 + self.padding)
                    y1 = min(float(height), area.y1 + self.padding)
                    if x1 - x0 < 5 or y1 - y0 < 5:
                        continue
                    crop: Any = image.crop((int(x0 * RENDER_SCALE), int(y0 * RENDER_SCALE),
                                            int(x1 * RENDER_SCALE), int(y1 * RENDER_SCALE)))
                    found.append(TableStructure(number, area, self._detect_crop(crop, x0, y0)))
        finally:
            document.close()
        return found

    def _detect_crop(self, crop: Any, x0: float, y0: float) -> list[StructureObject]:
        torch = self._torch
        factor = MAX_SIZE / max(crop.width, crop.height)
        resized: Any = crop.resize((max(1, round(crop.width * factor)), max(1, round(crop.height * factor))))
        inputs = self._processor(images=[resized], return_tensors="pt", do_resize=False).to(self.device)
        with torch.no_grad():
            outputs = self._model(**inputs)
        result = self._processor.post_process_object_detection(
            outputs,
            threshold=self.threshold,
            target_sizes=torch.tensor([[resized.height, resized.width]]),
        )[0]

        scale = RENDER_SCALE * factor  # model pixels per pt
        objects: list[StructureObject] = []
        for score, label, box in zip(result["scores"], result["labels"], result["boxes"], strict=True):
            bx0, by0, bx1, by1 = (float(v) / scale for v in box.tolist())
            objects.append(
                StructureObject(
                    label=self._labels.get(int(label), str(int(label))),
                    confidence=float(score),
                    bbox=BoundingBox(x0 + min(bx0, bx1), y0 + min(by0, by1), x0 + max(bx0, bx1), y0 + max(by0, by1)),
                )
            )
        return objects
