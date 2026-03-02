import cv2
import os
from app.ocr import preprocess_image, _run_paddle_ocr, _run_easyocr

img_path = 'C:/Users/shaik/Downloads/WhatsApp Image 2026-03-01 at 12.52.37.jpeg'

# Test 1: can OpenCV read the image?
img = cv2.imread(img_path)
print("Image loaded:", img is not None)
if img is not None:
    print("Image shape:", img.shape)

# Test 2: copy to local folder first
import shutil
local_path = './data/samples/my_pan.jpg'
shutil.copy(img_path, local_path)
print("Copied to:", local_path)

# Test 3: try preprocessing
try:
    result = preprocess_image(local_path)
    print("Preprocess result:", result)
except Exception as e:
    print("Preprocess ERROR:", e)

# Test 4: try EasyOCR directly on original
try:
    r = _run_easyocr(local_path)
    print("EasyOCR confidence:", r['confidence'])
    print("EasyOCR text:", r['text'][:200])
except Exception as e:
    print("EasyOCR ERROR:", e)

# Test 5: try PaddleOCR directly
try:
    r = _run_paddle_ocr(local_path)
    print("Paddle confidence:", r['confidence'])
    print("Paddle text:", r['text'][:200])
except Exception as e:
    print("Paddle ERROR:", e)

# Add at bottom of test_ocr.py
import numpy as np

# Check what preprocessing produced
for suffix in ['pre_a_my_pan.jpg', 'pre_b_my_pan.jpg', 'pre_c_my_pan.jpg']:
    path = f'./data/samples/{suffix}'
    img = cv2.imread(path)
    if img is not None:
        white_pixels = np.sum(img > 200)
        black_pixels = np.sum(img < 50)
        total = img.size
        print(f"{suffix}: white={white_pixels/total:.1%} black={black_pixels/total:.1%}")
    else:
        print(f"{suffix}: FAILED TO LOAD")

# Try EasyOCR on RAW original (no preprocessing at all)
import easyocr
reader = easyocr.Reader(['en'], gpu=False)
raw_result = reader.readtext('./data/samples/my_pan.jpg', detail=1)
print("\n=== RAW EASYOCR (no preprocessing) ===")
for bbox, text, conf in raw_result:
    print(round(conf, 2), '|', text)

reader = easyocr.Reader(['en'], gpu=False)

# Try on the ORIGINAL file directly - no preprocessing
raw = reader.readtext('C:/Users/shaik/Downloads/WhatsApp Image 2026-03-01 at 12.52.37.jpeg', detail=1)
print("=== RAW on original ===")
for bbox, text, conf in raw:
    print(round(conf,2), '|', text)

# Also check preprocessed pixel stats
import cv2, numpy as np
for suffix in ['pre_a_my_pan.jpg','pre_b_my_pan.jpg','pre_c_my_pan.jpg']:
    path = f'./data/samples/{suffix}'
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is not None:
        white = np.sum(img > 200) / img.size
        black = np.sum(img < 50) / img.size
        print(f"{suffix}: white={white:.1%} black={black:.1%}")
