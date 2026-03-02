import json
import os

import cv2
import imagehash
import numpy as np
import piexif
from PIL import Image

HASH_STORE = "./data/doc_hashes.json"


def _default_visual_authenticity() -> dict:
    return {
        "blur": {"blur_score": 0.0, "is_blurry": True, "verdict": "IMAGE_LOAD_FAILED"},
        "ela": {
            "ela_max_diff": 0.0,
            "ela_mean_diff": 0.0,
            "tampering_suspected": False,
            "verdict": "IMAGE_LOAD_FAILED",
        },
        "hologram": {
            "reflection_detected": False,
            "bright_pixel_ratio": 0.0,
            "verdict": "IMAGE_LOAD_FAILED",
        },
        "moire": {"moire_detected": False, "frequency_ratio": 0.0, "verdict": "IMAGE_LOAD_FAILED"},
        "overall_authentic": False,
    }


def _default_alteration_check() -> dict:
    return {
        "altered_regions_detected": False,
        "suspicious_blocks": [],
        "inconsistency_score": 0.0,
    }


def detect_blur(image_path: str) -> dict:
    try:
        img = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return {"blur_score": 0.0, "is_blurry": True, "verdict": "IMAGE_LOAD_FAILED"}
        score = float(cv2.Laplacian(img, cv2.CV_64F).var())
        is_blurry = score < 100
        return {
            "blur_score": round(score, 2),
            "is_blurry": is_blurry,
            "verdict": "BLURRY" if is_blurry else "SHARP_ENOUGH",
        }
    except Exception:
        return {"blur_score": 0.0, "is_blurry": True, "verdict": "ANALYSIS_FAILED"}


def ela_analysis(image_path: str) -> dict:
    try:
        import io

        original = Image.open(image_path).convert("RGB")
        buffer = io.BytesIO()
        original.save(buffer, format="JPEG", quality=95)
        buffer.seek(0)
        recompressed = Image.open(buffer).convert("RGB")
        original_array = np.array(original).astype(np.float32)
        compressed_array = np.array(recompressed).astype(np.float32)
        diff = np.abs(original_array - compressed_array)
        mean_diff = float(np.mean(diff))
        max_diff = float(np.max(diff))
        tampering_suspected = mean_diff > 8.0
        return {
            "ela_max_diff": round(max_diff, 2),
            "ela_mean_diff": round(mean_diff, 2),
            "tampering_suspected": tampering_suspected,
            "verdict": "TAMPERING_SUSPECTED" if tampering_suspected else "NO_STRONG_ELA_SIGNAL",
        }
    except Exception:
        return {
            "ela_max_diff": 0.0,
            "ela_mean_diff": 0.0,
            "tampering_suspected": False,
            "verdict": "ANALYSIS_FAILED",
        }


def detect_hologram_reflection(image_path: str) -> dict:
    try:
        img = cv2.imread(image_path)
        if img is None:
            return {
                "reflection_detected": False,
                "bright_pixel_ratio": 0.0,
                "verdict": "IMAGE_LOAD_FAILED",
            }
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        v_channel = hsv[:, :, 2]
        bright_count = int(np.count_nonzero(v_channel > 240))
        total = int(v_channel.size) if v_channel.size > 0 else 1
        ratio = float(bright_count / total)
        detected = ratio > 0.02
        return {
            "reflection_detected": detected,
            "bright_pixel_ratio": round(ratio, 4),
            "verdict": "REFLECTION_PRESENT" if detected else "NO_STRONG_REFLECTION",
        }
    except Exception:
        return {"reflection_detected": False, "bright_pixel_ratio": 0.0, "verdict": "ANALYSIS_FAILED"}


def detect_moire_pattern(image_path: str) -> dict:
    try:
        gray = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
        if gray is None:
            return {"moire_detected": False, "frequency_ratio": 0.0, "verdict": "IMAGE_LOAD_FAILED"}
        fft = np.fft.fftshift(np.fft.fft2(gray))
        magnitude = np.log1p(np.abs(fft))
        h, w = magnitude.shape
        cy, cx = h // 2, w // 2
        center_half = max(min(h, w) // 20, 5)
        center = magnitude[max(cy - center_half, 0) : min(cy + center_half, h), max(cx - center_half, 0) : min(cx + center_half, w)]
        yy, xx = np.ogrid[:h, :w]
        radius = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
        outer_region = magnitude[radius > max(min(h, w) // 8, 10)]
        outer_peak = float(np.max(outer_region)) if outer_region.size else 0.0
        center_mean = float(np.mean(center)) if center.size else 1e-6
        ratio = float(outer_peak / max(center_mean, 1e-6))
        detected = ratio > 3.5
        return {
            "moire_detected": detected,
            "frequency_ratio": round(ratio, 3),
            "verdict": "MOIRE_DETECTED" if detected else "NO_MOIRE_SIGNAL",
        }
    except Exception:
        return {"moire_detected": False, "frequency_ratio": 0.0, "verdict": "ANALYSIS_FAILED"}


def detect_text_alterations(image_path: str) -> dict:
    try:
        img = cv2.imread(image_path)
        if img is None:
            return {"altered_regions_detected": False, "suspicious_blocks": []}

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        block_size = 50
        variances = []
        blocks = []

        for y in range(0, h - block_size, block_size):
            for x in range(0, w - block_size, block_size):
                block = gray[y : y + block_size, x : x + block_size]
                var = float(np.var(block))
                variances.append(var)
                blocks.append((x, y, var))

        if not variances:
            return {"altered_regions_detected": False, "suspicious_blocks": []}

        mean_var = np.mean(variances)
        std_var = np.std(variances)
        threshold = mean_var + 2.5 * std_var

        suspicious = [
            {"bbox": [x, y, block_size, block_size], "variance": round(v, 2)}
            for x, y, v in blocks
            if v > threshold
        ][:5]

        return {
            "altered_regions_detected": len(suspicious) > 0,
            "suspicious_blocks": suspicious,
            "inconsistency_score": round(len(suspicious) / max(len(blocks), 1), 3),
        }
    except Exception:
        return _default_alteration_check()


def check_tamper(file_path: str, doc_id: str) -> dict:
    try:
        flags = []
        try:
            exif_data = piexif.load(file_path)
            software = exif_data.get("0th", {}).get(piexif.ImageIFD.Software, b"")
            text = software.decode(errors="ignore").lower() if software else ""
            if any(s in text for s in ["photoshop", "gimp", "affinity"]):
                flags.append("EXIF_EDITING_SOFTWARE_DETECTED")
        except Exception:
            pass

        img = Image.open(file_path)
        phash = str(imagehash.phash(img))
        is_duplicate = False
        hashes = {}
        if os.path.exists(HASH_STORE):
            with open(HASH_STORE) as f:
                hashes = json.load(f)

        for stored_id, stored_hash in hashes.items():
            if stored_id != doc_id:
                diff = imagehash.hex_to_hash(phash) - imagehash.hex_to_hash(stored_hash)
                if diff < 10:
                    flags.append(f"POSSIBLE_DUPLICATE_OF_{stored_id}")
                    is_duplicate = True
                    break

        hashes[doc_id] = phash
        with open(HASH_STORE, "w") as f:
            json.dump(hashes, f)

        alteration_check = detect_text_alterations(file_path)
        if alteration_check.get("altered_regions_detected"):
            flags.append("POSSIBLE_TEXT_ALTERATION_DETECTED")
        blur = detect_blur(file_path)
        ela = ela_analysis(file_path)
        hologram = detect_hologram_reflection(file_path)
        moire = detect_moire_pattern(file_path)
        overall_authentic = (
            (not blur.get("is_blurry", True))
            and (not ela.get("tampering_suspected", False))
            and hologram.get("reflection_detected", False)
            and (not moire.get("moire_detected", False))
        )
        visual_authenticity = {
            "blur": blur,
            "ela": ela,
            "hologram": hologram,
            "moire": moire,
            "overall_authentic": overall_authentic,
        }

        return {
            "is_suspicious": len(flags) > 0,
            "flags": flags,
            "exif_anomaly": "EXIF_EDITING_SOFTWARE_DETECTED" in flags,
            "is_duplicate": is_duplicate,
            "alteration_check": alteration_check,
            "visual_authenticity": visual_authenticity,
            "error": None,
        }
    except Exception as e:
        return {
            "is_suspicious": True,
            "flags": ["TAMPER_CHECK_FAILED"],
            "exif_anomaly": False,
            "is_duplicate": False,
            "alteration_check": _default_alteration_check(),
            "visual_authenticity": _default_visual_authenticity(),
            "error": str(e),
        }


if __name__ == "__main__":
    print(check_tamper("./data/samples/pan_sample_1.jpg", "test-doc-1"))
