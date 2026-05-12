import re
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ExifTags
from paddleocr import PaddleOCR

def get_app_dir():
    """
    获取程序所在目录。

    普通 Python 运行时：使用 main.py 所在目录。
    打包成 exe 后：使用 exe 所在目录。
    这样你可以把 exe 文件夹复制到另一台电脑，照片直接放在 exe 旁边处理。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = get_app_dir()
PROJECT_DIR = APP_DIR
MODELS_DIR = APP_DIR / "models"
DEBUG_DIR = PROJECT_DIR / "debug_images"
ORIGINAL_BACKUP_DIR = PROJECT_DIR / "original_backup"
MAX_DEBUG_IMAGE_SIDE = 1800
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
TAIL_ONLY = False
TAIL_CROP_LEFT_RATIO = 0.55
TAIL_CROP_TOP_RATIO = 0.00
TAIL_CROP_RIGHT_RATIO = 1.00
TAIL_CROP_BOTTOM_RATIO = 0.85

REGISTRATION_PATTERNS = [
    r"\bB[-\s]?[0-9A-Z]{4,5}\b",
    r"\bN[0-9]{1,5}[A-Z]{0,2}\b",
    r"\bJA[0-9]{3,4}[A-Z]?\b",
    r"\bHL[0-9]{4}\b",
]


def init_ocr():
    """
    初始化 PaddleOCR。

    如果 exe 旁边有 models 文件夹，就优先使用里面的离线模型；
    否则使用 PaddleOCR 默认模型，第一次运行时可能需要联网下载。
    """
    # 减少 Windows CPU 环境下 oneDNN/PIR 兼容问题的概率。
    os.environ.setdefault("FLAGS_enable_pir_api", "0")

    ocr_args = {
        "lang": "en",
        "text_det_limit_side_len": 1800,
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
    }

    det_model_dir = MODELS_DIR / "PP-OCRv5_server_det"
    rec_model_dir = MODELS_DIR / "en_PP-OCRv5_mobile_rec"

    if det_model_dir.exists() and rec_model_dir.exists():
        ocr_args["text_detection_model_name"] = "PP-OCRv5_server_det"
        ocr_args["text_recognition_model_name"] = "en_PP-OCRv5_mobile_rec"
        ocr_args["text_detection_model_dir"] = str(det_model_dir)
        ocr_args["text_recognition_model_dir"] = str(rec_model_dir)

    try:
        return PaddleOCR(**ocr_args)
    except TypeError:
        return PaddleOCR(lang="en", use_angle_cls=True)


def find_images():
    images = []
    for path in PROJECT_DIR.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            images.append(path)
    return images


def crop_tail_region(image):
    if not TAIL_ONLY:
        return image
    height, width = image.shape[:2]
    left = int(width * TAIL_CROP_LEFT_RATIO)
    top = int(height * TAIL_CROP_TOP_RATIO)
    right = int(width * TAIL_CROP_RIGHT_RATIO)
    bottom = int(height * TAIL_CROP_BOTTOM_RATIO)
    return image[top:bottom, left:right]


def preprocess_image(image_path):
    DEBUG_DIR.mkdir(exist_ok=True)
    image = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        print(f"[跳过] 无法读取图片：{image_path}")
        return None
    image = crop_tail_region(image)

    # 根据原图尺寸决定放大比例，并限制最大边长。
    # 飞机注册号通常很小，适度放大有帮助；但图片过大时 PaddleOCR 在 Windows CPU 上可能不稳定。
    height, width = image.shape[:2]
    longest_side = max(height, width)
    scale = 2.0 if longest_side <= 1800 else 1.0
    new_longest_side = int(longest_side * scale)

    if new_longest_side > MAX_DEBUG_IMAGE_SIDE:
        scale = MAX_DEBUG_IMAGE_SIDE / longest_side

    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    blur = cv2.GaussianBlur(enhanced, (0, 0), 1.0)
    sharpened = cv2.addWeighted(enhanced, 1.6, blur, -0.6, 0)
    debug_path = DEBUG_DIR / f"{image_path.stem}_debug.jpg"
    cv2.imencode(".jpg", sharpened)[1].tofile(str(debug_path))
    return debug_path


def extract_texts_from_result(result):
    texts = []
    try:
        for item in result:
            data = item.json
            if "res" in data and "rec_texts" in data["res"]:
                texts.extend(data["res"]["rec_texts"])
        if texts:
            return texts
    except Exception:
        pass
    try:
        for page in result:
            if not page:
                continue
            for line in page:
                text = line[1][0]
                texts.append(text)
        return texts
    except Exception:
        pass
    return texts


def run_ocr(ocr, image_path):
    try:
        result = ocr.predict(str(image_path))
        return extract_texts_from_result(result)
    except AttributeError:
        result = ocr.ocr(str(image_path), cls=True)
        return extract_texts_from_result(result)


def normalize_text(text):
    text = text.upper()
    text = text.replace(" ", "")
    text = text.replace("_", "-")
    text = text.replace("—", "-")
    text = text.replace("–", "-")
    return text


def find_registration_number(texts):
    candidates = []
    for text in texts:
        cleaned = normalize_text(text)
        for pattern in REGISTRATION_PATTERNS:
            matches = re.findall(pattern, cleaned)
            candidates.extend(matches)
    if not candidates:
        return None
    reg = candidates[0].upper().replace(" ", "")
    if re.match(r"^B[0-9A-Z]{4,5}$", reg):
        reg = "B-" + reg[1:]
    return reg


def get_photo_date(image_path):
    try:
        image = Image.open(image_path)
        exif = image.getexif()
        if exif:
            tag_map = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
            date_text = tag_map.get("DateTimeOriginal") or tag_map.get("DateTimeDigitized") or tag_map.get("DateTime")
            if date_text:
                dt = datetime.strptime(date_text, "%Y:%m:%d %H:%M:%S")
                return dt.strftime("%Y-%m-%d")
    except Exception as e:
        print(f"[提示] EXIF 日期读取失败，将使用文件创建日期：{image_path.name}")
        print(f"       原因：{e}")
    created_time = image_path.stat().st_ctime
    return datetime.fromtimestamp(created_time).strftime("%Y-%m-%d")


def build_unique_path(registration, date_text):
    base_name = f"{registration}_{date_text}"
    target = PROJECT_DIR / f"{base_name}.jpg"
    if not target.exists():
        return target
    counter = 2
    while True:
        target = PROJECT_DIR / f"{base_name}_{counter}.jpg"
        if not target.exists():
            return target
        counter += 1


def rename_or_convert_image(original_path, target_path):
    suffix = original_path.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        original_path.rename(target_path)
        return
    if suffix == ".png":
        ORIGINAL_BACKUP_DIR.mkdir(exist_ok=True)
        image = Image.open(original_path).convert("RGB")
        image.save(target_path, "JPEG", quality=95)
        backup_path = ORIGINAL_BACKUP_DIR / original_path.name
        if backup_path.exists():
            backup_path = ORIGINAL_BACKUP_DIR / f"{original_path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{original_path.suffix}"
        shutil.move(str(original_path), str(backup_path))
        return


def process_one_image(ocr, image_path):
    print("=" * 80)
    print(f"正在处理：{image_path.name}")
    debug_path = preprocess_image(image_path)
    if debug_path is None:
        return
    print(f"调试图片已保存：{debug_path}")
    texts = run_ocr(ocr, debug_path)
    print("OCR 原始结果：")
    if texts:
        for index, text in enumerate(texts, start=1):
            print(f"  {index}. {text}")
    else:
        print("  没有识别到任何文字")
    registration = find_registration_number(texts)
    if not registration:
        print("[未识别到注册号] 请查看上面的 OCR 原始结果和 debug_images 调试图片。")
        return
    date_text = get_photo_date(image_path)
    target_path = build_unique_path(registration, date_text)
    rename_or_convert_image(image_path, target_path)
    print(f"[成功] {image_path.name} -> {target_path.name}")


def main():
    print("飞机注册号 OCR 自动重命名程序启动")
    print(f"项目目录：{PROJECT_DIR}")
    images = find_images()
    if not images:
        print("没有找到 jpg/jpeg/png 图片。请把飞机照片放到 D:\\plane_ocr 后再运行。")
        return
    print(f"找到 {len(images)} 张图片")
    print("正在初始化 PaddleOCR。第一次运行可能会下载模型，请耐心等待。")
    ocr = init_ocr()
    for image_path in images:
        try:
            process_one_image(ocr, image_path)
        except Exception as e:
            print("=" * 80)
            print(f"[错误] 处理失败：{image_path.name}")
            print(f"原因：{e}")
    print("=" * 80)
    print("全部处理完成")


if __name__ == "__main__":
    main()







