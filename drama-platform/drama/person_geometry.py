"""Local person detections for scene registration and cut review."""

import json
from pathlib import Path

import numpy as np

from .geometry_review import cv2, distinct_boxes


def person_detector(checkpoint):
    from transformers import AutoModelForObjectDetection, AutoProcessor

    settings = json.loads((Path(checkpoint) / "config.json").read_text())
    if settings["model_type"] == "grounding-dino":
        from transformers import AutoModelForZeroShotObjectDetection

        model_type = AutoModelForZeroShotObjectDetection
    else:
        model_type = AutoModelForObjectDetection
    processor = AutoProcessor.from_pretrained(checkpoint, local_files_only=True)
    model = model_type.from_pretrained(checkpoint, local_files_only=True).to("cuda").eval()
    return processor, model


def person_boxes(images, checkpoint, *, detector=None, regions=(), expected_count=None):
    from PIL import Image
    import torch

    processor, model = detector if detector is not None else person_detector(checkpoint)
    results = []

    def detect(image):
        frame = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        sizes = torch.tensor([image.shape[:2]], device="cuda")
        if model.config.model_type == "grounding-dino":
            encoded = processor(images=frame, text="person.", return_tensors="pt").to("cuda")
            rows = processor.post_process_grounded_object_detection(
                model(**encoded), encoded["input_ids"], threshold=.55, text_threshold=.30, target_sizes=sizes,
            )[0]
            indices = [i for i, label in enumerate(rows["text_labels"]) if label == "person"]
        else:
            encoded = processor(images=frame, return_tensors="pt").to("cuda")
            rows = processor.post_process_object_detection(model(**encoded), threshold=.55, target_sizes=sizes)[0]
            indices = [i for i, value in enumerate(rows["labels"].tolist()) if model.config.id2label[value] == "person"]
        scores = rows["scores"].tolist()
        ordered = sorted(indices, key=scores.__getitem__, reverse=True)
        return rows["boxes"][ordered].cpu().numpy()

    with torch.inference_mode():
        for image in images:
            boxes = distinct_boxes(detect(image))
            if expected_count is not None and len(boxes) < expected_count and regions:
                height, width = image.shape[:2]
                additions = []
                for left, top, right, bottom in regions:
                    x1, y1, x2, y2 = [round(bound * extent) for bound, extent in
                                      zip((left, top, right, bottom), (width, height, width, height), strict=True)]
                    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                        raise ValueError("Cast search region falls outside the frame")
                    additions.extend(detect(image[y1:y2, x1:x2]) + [x1, y1, x1, y1])
                boxes = distinct_boxes(np.asarray([*boxes, *additions]).reshape(-1, 4))
            results.append(boxes)
    return results
