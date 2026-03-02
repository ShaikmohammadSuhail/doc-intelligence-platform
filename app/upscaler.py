import cv2
import numpy as np
import os
import torch
from PIL import Image

def get_device():
    return "cuda" if torch.cuda.is_available() else "cpu"

def needs_upscaling(image_path: str) -> tuple[bool, str]:
    """
    Check if image needs upscaling for better OCR.
    PAN card needs minimum 300 DPI equivalent.
    At standard card size (85.6mm), 300 DPI = ~1011 pixels wide minimum.
    We target 1800px wide for best OCR results.
    """
    img = cv2.imread(image_path)
    if img is None:
        return False, "load_failed"
    
    h, w = img.shape[:2]
    
    if w < 800:
        return True, f"too_small_{w}x{h}"
    if w < 1200:
        return True, f"low_resolution_{w}x{h}"
    
    # Check blur level - blurry images benefit from upscaling
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
    if blur_score < 80:
        return True, f"blurry_score_{blur_score:.1f}"
    
    return False, f"sufficient_{w}x{h}_blur_{blur_score:.1f}"

def upscale_with_realesrgan(image_path: str, scale: int = 2) -> str:
    """
    Upscale using Real-ESRGAN RealESRGAN_x2plus model.
    x2 model fits in 6GB VRAM comfortably.
    x4 may cause OOM on 6GB - use x2 then resize.
    """
    try:
        from basicsr.archs.rrdbnet_arch import RRDBNet
        from realesrgan import RealESRGANer
        
        device = get_device()
        
        # Use x2 model - safer for 6GB VRAM
        model = RRDBNet(
            num_in_ch=3, num_out_ch=3,
            num_feat=64, num_block=23,
            num_grow_ch=32, scale=2
        )
        
        # Model will auto-download on first run to ~/.cache
        upsampler = RealESRGANer(
            scale=2,
            model_path='https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth',
            model=model,
            tile=400,        # tile size to prevent OOM on 6GB
            tile_pad=10,
            pre_pad=0,
            half=True if device == "cuda" else False,  # fp16 for GPU
            device=device
        )
        
        img = cv2.imread(image_path, cv2.IMREAD_COLOR)
        if img is None:
            return image_path
        
        output, _ = upsampler.enhance(img, outscale=scale)
        
        base = os.path.splitext(image_path)[0]
        output_path = f"{base}_realesrgan_x{scale}.jpg"
        cv2.imwrite(output_path, output, [cv2.IMWRITE_JPEG_QUALITY, 95])
        
        return output_path
        
    except torch.cuda.OutOfMemoryError:
        torch.cuda.empty_cache()
        # Retry with smaller tile
        return upscale_with_realesrgan_safe(image_path)
    except Exception as e:
        print(f"Real-ESRGAN failed: {e}")
        return upscale_with_edsr(image_path)

def upscale_with_realesrgan_safe(image_path: str) -> str:
    """CPU fallback with smaller tiles when GPU OOM"""
    try:
        from basicsr.archs.rrdbnet_arch import RRDBNet
        from realesrgan import RealESRGANer
        
        model = RRDBNet(
            num_in_ch=3, num_out_ch=3,
            num_feat=64, num_block=23,
            num_grow_ch=32, scale=2
        )
        
        upsampler = RealESRGANer(
            scale=2,
            model_path='https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth',
            model=model,
            tile=200,   # smaller tile for memory safety
            tile_pad=10,
            pre_pad=0,
            half=False,  # fp32 for stability
            device="cpu"
        )
        
        img = cv2.imread(image_path, cv2.IMREAD_COLOR)
        output, _ = upsampler.enhance(img, outscale=2)
        
        base = os.path.splitext(image_path)[0]
        output_path = f"{base}_realesrgan_cpu.jpg"
        cv2.imwrite(output_path, output, [cv2.IMWRITE_JPEG_QUALITY, 95])
        return output_path
        
    except Exception as e:
        print(f"Real-ESRGAN CPU also failed: {e}")
        return upscale_with_edsr(image_path)

def upscale_with_edsr(image_path: str) -> str:
    """
    EDSR upscaling using OpenCV DNN super resolution.
    Lighter than Real-ESRGAN, good quality fallback.
    Uses EDSR_x2 model (~38MB).
    """
    try:
        from cv2 import dnn_superres

        if not hasattr(dnn_superres, "DnnSuperResImpl_create"):
            raise ImportError(
                "DnnSuperResImpl_create missing — install opencv-contrib-python instead of opencv-python"
            )

        model_path = "./models/EDSR_x2.pb"

        # Auto-download if not present
        if not os.path.exists(model_path):
            os.makedirs("./models", exist_ok=True)
            import urllib.request
            url = "https://github.com/Saafke/EDSR_Tensorflow/raw/master/models/EDSR_x2.pb"
            urllib.request.urlretrieve(url, model_path)

        # Validate model file is non-trivial (not an HTML redirect page)
        if os.path.getsize(model_path) < 1_000_000:
            os.remove(model_path)
            raise RuntimeError("EDSR model file too small — likely a corrupt download")

        img = cv2.imread(image_path)
        if img is None:
            return image_path

        # Skip EDSR for very large images — output would exceed memory limits
        h, w = img.shape[:2]
        if w * h > 4_000_000:          # > 4MP input → skip EDSR
            raise RuntimeError(f"Image too large for EDSR ({w}x{h}), using fallback")

        # Ensure BGR (3-channel) — EDSR requires exactly 3 channels
        if len(img.shape) == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        elif img.shape[2] == 4:
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        sr = dnn_superres.DnnSuperResImpl_create()
        sr.readModel(model_path)
        sr.setModel("edsr", 2)

        upscaled = sr.upsample(img)

        base = os.path.splitext(image_path)[0]
        output_path = f"{base}_edsr_x2.jpg"
        cv2.imwrite(output_path, upscaled, [cv2.IMWRITE_JPEG_QUALITY, 95])
        return output_path

    except BaseException as e:
        print(f"EDSR failed: {e}, using OpenCV fallback")
        return upscale_with_opencv(image_path)

def upscale_with_opencv(image_path: str) -> str:
    """
    Simple but effective OpenCV upscale.
    INTER_LANCZOS4 is best quality for text.
    Zero dependencies, always works.
    """
    img = cv2.imread(image_path)
    if img is None:
        return image_path
    
    h, w = img.shape[:2]
    target_width = max(1800, w * 2)
    scale = target_width / w
    new_h = int(h * scale)
    
    upscaled = cv2.resize(
        img,
        (target_width, new_h),
        interpolation=cv2.INTER_LANCZOS4
    )
    
    base = os.path.splitext(image_path)[0]
    output_path = f"{base}_opencv_upscaled.jpg"
    cv2.imwrite(output_path, upscaled, [cv2.IMWRITE_JPEG_QUALITY, 95])
    return output_path

def enhance_for_ocr(image_path: str) -> str:
    """
    Fast OCR-specific enhancement: sharpening + CLAHE only.
    fastNlMeansDenoisingColored removed — it cost 20-60s on CPU with
    negligible OCR quality benefit for typical document scans.
    """
    img = cv2.imread(image_path)
    if img is None:
        return image_path

    # Sharpen — improves text edge clarity
    sharpen_kernel = np.array([
        [ 0, -1,  0],
        [-1,  5, -1],
        [ 0, -1,  0]
    ])
    sharpened = cv2.filter2D(img, -1, sharpen_kernel)

    # CLAHE on L channel only (preserves color, improves contrast)
    lab = cv2.cvtColor(sharpened, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l)
    enhanced_lab = cv2.merge([l_enhanced, a, b])
    enhanced = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)

    base = os.path.splitext(image_path)[0]
    output_path = f"{base}_enhanced.jpg"
    cv2.imwrite(output_path, enhanced, [cv2.IMWRITE_JPEG_QUALITY, 95])
    return output_path

def smart_upscale(image_path: str) -> tuple:
    needs_up, reason = needs_upscaling(image_path)
    
    upscale_info = {
        "upscaling_applied": needs_up,
        "reason": reason,
        "method_used": None,
        "original_path": image_path,
        "output_path": image_path
    }
    
    # Skip Real-ESRGAN entirely — use EDSR then OpenCV fallback
    if needs_up:
        try:
            upscaled = upscale_with_edsr(image_path)
            upscale_info["method_used"] = "opencv_lanczos4" if "opencv_upscaled" in upscaled else "edsr_x2"
            upscale_info["output_path"] = upscaled
            enhanced = enhance_for_ocr(upscaled)
            upscale_info["output_path"] = enhanced
            return enhanced, upscale_info
        except BaseException:
            pass
    
    # Always enhance even without upscaling
    enhanced = enhance_for_ocr(image_path)
    upscale_info["method_used"] = "enhance_only"
    upscale_info["output_path"] = enhanced
    return enhanced, upscale_info
