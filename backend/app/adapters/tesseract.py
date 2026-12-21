"""Adapter OCR: port OcrEngine zrealizowany przez Tesseract (pytesseract)."""

import shutil

import pytesseract
from PIL import Image

from app.services.ports import OcrError, OcrText


class TesseractOcr:
    def __init__(self, languages: str, cmd: str | None = None) -> None:
        self._languages = languages
        self._cmd = cmd
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd

    def available(self) -> bool:
        return shutil.which(self._cmd or "tesseract") is not None

    def recognize(self, image: Image.Image, timeout_s: float) -> OcrText:
        """Tekst składany z wierszy Tesseracta i średnia pewność rozpoznanych słów."""
        try:
            data = pytesseract.image_to_data(
                image,
                lang=self._languages,
                config="--psm 3",
                output_type=pytesseract.Output.DICT,
                timeout=max(1, int(timeout_s)),
            )
        except (RuntimeError, pytesseract.TesseractError) as exc:  # RuntimeError = timeout
            raise OcrError(type(exc).__name__) from exc
        lines: dict[tuple[int, int, int], list[str]] = {}
        confidences: list[float] = []
        for i, word in enumerate(data["text"]):
            word = word.strip()
            conf = float(data["conf"][i])
            if not word or conf < 0:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(word)
            confidences.append(conf)
        text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
        mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OcrText(text, mean_conf)
