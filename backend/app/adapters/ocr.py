"""OCR Engine Adapters: RapidOCR (PaddleOCR ONNX), PaddleOCR, Tesseract, OCRmyPDF.

Rule: NEVER fabricate OCR confidence values when an engine does not provide them.
"""

import io
import shutil
import subprocess
import tempfile
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


@dataclass
class OCRPageResult:
    text: str
    confidence: float | None  # Strictly None if engine does not provide confidence
    bounding_boxes: list[dict[str, Any]] = field(default_factory=list)
    duration_ms: int = 0
    engine: str = "rapidocr"
    warnings: list[str] = field(default_factory=list)


def preprocess_image(image: Image.Image, config: dict[str, Any]) -> Image.Image:
    """Apply optional OCR image preprocessing (rotation, grayscale, contrast, denoise)."""
    img = ImageOps.exif_transpose(image)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    if config.get("denoise"):
        img = img.filter(ImageFilter.MedianFilter(size=3))
    if config.get("contrast"):
        img = ImageEnhance.Contrast(img).enhance(1.5)
    return img


class OCRAdapter(ABC):
    engine_name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def run_on_image_bytes(self, image_bytes: bytes, config: dict[str, Any] | None = None) -> OCRPageResult:
        raise NotImplementedError


class RapidOCRAdapter(OCRAdapter):
    """Real local PaddleOCR-based ONNX engine via rapidocr-onnxruntime (works offline on CPU)."""

    engine_name = "rapidocr"
    _engine_singleton: Any = None

    def is_available(self) -> bool:
        try:
            import rapidocr_onnxruntime  # noqa: F401

            return True
        except ImportError:
            return False

    def _get_engine(self) -> Any:
        if RapidOCRAdapter._engine_singleton is None:
            from rapidocr_onnxruntime import RapidOCR

            RapidOCRAdapter._engine_singleton = RapidOCR()
        return RapidOCRAdapter._engine_singleton

    def run_on_image_bytes(self, image_bytes: bytes, config: dict[str, Any] | None = None) -> OCRPageResult:
        cfg = config or {}
        t0 = time.perf_counter()
        if not self.is_available():
            return OCRPageResult(
                text="",
                confidence=None,
                engine=self.engine_name,
                warnings=["rapidocr-onnxruntime package is not installed"],
            )
        img = Image.open(io.BytesIO(image_bytes))
        img = preprocess_image(img, cfg)
        arr = np.array(img.convert("RGB"))
        engine = self._get_engine()
        result, _elapse = engine(arr)
        duration_ms = int((time.perf_counter() - t0) * 1000)

        if not result:
            return OCRPageResult(
                text="",
                confidence=None,
                bounding_boxes=[],
                duration_ms=duration_ms,
                engine=self.engine_name,
                warnings=["No text detected on page"],
            )

        lines: list[str] = []
        confidences: list[float] = []
        boxes: list[dict[str, Any]] = []
        for item in result:
            box_pts, text_str, score = item[0], str(item[1]), item[2]
            lines.append(text_str)
            conf_val: float | None = None
            if score is not None:
                try:
                    conf_val = float(score)
                    confidences.append(conf_val)
                except (TypeError, ValueError):
                    conf_val = None
            boxes.append({"box": box_pts, "text": text_str, "confidence": conf_val})

        mean_conf = round(sum(confidences) / len(confidences), 4) if confidences else None
        warnings: list[str] = []
        if mean_conf is not None and mean_conf < 0.70:
            warnings.append(f"Low OCR confidence ({mean_conf:.2f})")

        return OCRPageResult(
            text="\n".join(lines),
            confidence=mean_conf,
            bounding_boxes=boxes,
            duration_ms=duration_ms,
            engine=self.engine_name,
            warnings=warnings,
        )


class TesseractAdapter(OCRAdapter):
    engine_name = "tesseract"

    def is_available(self) -> bool:
        if shutil.which("tesseract") is None:
            return False
        try:
            import pytesseract  # noqa: F401

            return True
        except ImportError:
            return False

    def run_on_image_bytes(self, image_bytes: bytes, config: dict[str, Any] | None = None) -> OCRPageResult:
        cfg = config or {}
        t0 = time.perf_counter()
        if not self.is_available():
            return OCRPageResult(
                text="",
                confidence=None,
                engine=self.engine_name,
                warnings=["Tesseract binary or pytesseract is not installed on this host"],
            )
        import pytesseract

        img = preprocess_image(Image.open(io.BytesIO(image_bytes)), cfg)
        langs = cfg.get("languages") or ["ind", "eng"]
        lang_map = {"id": "ind", "en": "eng"}
        tess_lang = "+".join(lang_map.get(lang, lang) for lang in langs)
        try:
            data = pytesseract.image_to_data(img, lang=tess_lang, output_type=pytesseract.Output.DICT)
        except Exception:
            data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)

        words: list[str] = []
        confs: list[float] = []
        boxes: list[dict[str, Any]] = []
        n = len(data.get("text", []))
        for i in range(n):
            txt = (data["text"][i] or "").strip()
            if not txt:
                continue
            words.append(txt)
            raw_conf = data["conf"][i]
            conf_val: float | None = None
            try:
                c = float(raw_conf)
                if c >= 0:
                    conf_val = c / 100.0
                    confs.append(conf_val)
            except (TypeError, ValueError):
                pass
            boxes.append(
                {
                    "box": [data["left"][i], data["top"][i], data["width"][i], data["height"][i]],
                    "text": txt,
                    "confidence": conf_val,
                }
            )
        duration_ms = int((time.perf_counter() - t0) * 1000)
        mean_conf = round(sum(confs) / len(confs), 4) if confs else None
        return OCRPageResult(
            text=" ".join(words),
            confidence=mean_conf,
            bounding_boxes=boxes,
            duration_ms=duration_ms,
            engine=self.engine_name,
        )


class PaddleOCRAdapter(OCRAdapter):
    engine_name = "paddleocr"

    def is_available(self) -> bool:
        try:
            import paddleocr  # noqa: F401

            return True
        except ImportError:
            return False

    def run_on_image_bytes(self, image_bytes: bytes, config: dict[str, Any] | None = None) -> OCRPageResult:
        if not self.is_available():
            return OCRPageResult(
                text="",
                confidence=None,
                engine=self.engine_name,
                warnings=["paddleocr package is not installed; use rapidocr (PaddleOCR ONNX) instead"],
            )
        from paddleocr import PaddleOCR

        t0 = time.perf_counter()
        img = preprocess_image(Image.open(io.BytesIO(image_bytes)), config or {})
        ocr = PaddleOCR(use_angle_cls=True, lang="id", show_log=False)
        res = ocr.ocr(np.array(img.convert("RGB")), cls=True)
        duration_ms = int((time.perf_counter() - t0) * 1000)
        lines, confs, boxes = [], [], []
        for page in res or []:
            for line in page or []:
                pts, (txt, sc) = line[0], line[1]
                lines.append(txt)
                conf_val = float(sc) if sc is not None else None
                if conf_val is not None:
                    confs.append(conf_val)
                boxes.append({"box": pts, "text": txt, "confidence": conf_val})
        return OCRPageResult(
            text="\n".join(lines),
            confidence=round(sum(confs) / len(confs), 4) if confs else None,
            bounding_boxes=boxes,
            duration_ms=duration_ms,
            engine=self.engine_name,
        )


class OCRmyPDFAdapter:
    engine_name = "ocrmypdf"

    def is_available(self) -> bool:
        return shutil.which("ocrmypdf") is not None

    def make_searchable_pdf(self, pdf_bytes: bytes, languages: list[str] | None = None) -> bytes | None:
        if not self.is_available():
            return None
        with tempfile.TemporaryDirectory() as tmp:
            in_path = Path(tmp) / "in.pdf"
            out_path = Path(tmp) / "out.pdf"
            in_path.write_bytes(pdf_bytes)
            lang_arg = "+".join(languages or ["eng"])
            proc = subprocess.run(
                ["ocrmypdf", "--skip-text", "-l", lang_arg, str(in_path), str(out_path)],
                capture_output=True,
                timeout=300,
                check=False,
            )
            if proc.returncode == 0 and out_path.exists():
                return out_path.read_bytes()
        return None


def get_ocr_adapter(preferred: str = "rapidocr") -> OCRAdapter:
    adapters: dict[str, OCRAdapter] = {
        "rapidocr": RapidOCRAdapter(),
        "tesseract": TesseractAdapter(),
        "paddleocr": PaddleOCRAdapter(),
    }
    chosen = adapters.get(preferred.lower(), adapters["rapidocr"])
    if chosen.is_available():
        return chosen
    for fallback in (adapters["rapidocr"], adapters["tesseract"], adapters["paddleocr"]):
        if fallback.is_available():
            return fallback
    return chosen


def list_ocr_engines_status() -> list[dict[str, Any]]:
    return [
        {
            "engine": "rapidocr",
            "label": "RapidOCR (PaddleOCR ONNX Local)",
            "available": RapidOCRAdapter().is_available(),
            "provides_confidence": True,
            "provides_bboxes": True,
        },
        {
            "engine": "paddleocr",
            "label": "PaddleOCR (Native)",
            "available": PaddleOCRAdapter().is_available(),
            "provides_confidence": True,
            "provides_bboxes": True,
        },
        {
            "engine": "tesseract",
            "label": "Tesseract OCR",
            "available": TesseractAdapter().is_available(),
            "provides_confidence": True,
            "provides_bboxes": True,
        },
        {
            "engine": "ocrmypdf",
            "label": "OCRmyPDF (Searchable PDF Layer)",
            "available": OCRmyPDFAdapter().is_available(),
            "provides_confidence": False,
            "provides_bboxes": False,
        },
    ]
