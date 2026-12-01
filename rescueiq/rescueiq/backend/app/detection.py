"""Detection service. YOLO/ByteTrack are optional heavy deps loaded lazily.
Pure-python duplicate suppression is always available and unit-tested."""
from __future__ import annotations


def iou(a, b) -> float:
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
    return inter / ua if ua > 0 else 0.0

def suppress_duplicates(dets: list[dict], iou_thr: float = 0.6) -> list[dict]:
    """Greedy NMS-style suppression over {'bbox','confidence'} dicts."""
    keep: list[dict] = []
    for d in sorted(dets, key=lambda d: d["confidence"], reverse=True):
        if all(iou(d["bbox"], k["bbox"]) < iou_thr for k in keep):
            keep.append(d)
    return keep

def run_yolo_on_image(path: str, conf: float = 0.25, weights: str = "yolov8n.pt") -> list[dict]:
    try:
        from ultralytics import YOLO  # type: ignore
    except ImportError as e:
        raise RuntimeError("ultralytics not installed; pip install -r requirements-cv.txt") from e
    model = YOLO(weights)
    res = model.predict(path, conf=conf, classes=[0], verbose=False)[0]  # class 0 = person (COCO)
    return [{"bbox": tuple(map(float, b.xyxy[0].tolist())), "confidence": float(b.conf[0]),
             "model_version": weights} for b in res.boxes]

def run_yolo_bytetrack_video(path: str, conf: float = 0.25, vid_stride: int = 5,
                             weights: str = "yolov8n.pt"):
    """Yields (frame_idx, tracking_id, bbox, conf). vid_stride = configurable frame sampling."""
    try:
        from ultralytics import YOLO  # type: ignore
    except ImportError as e:
        raise RuntimeError("ultralytics not installed; pip install -r requirements-cv.txt") from e
    model = YOLO(weights)
    for i, r in enumerate(model.track(path, conf=conf, classes=[0], tracker="bytetrack.yaml",
                                      stream=True, vid_stride=vid_stride, verbose=False)):
        if r.boxes.id is None:
            continue
        for b, tid in zip(r.boxes, r.boxes.id.tolist()):
            yield i * vid_stride, int(tid), tuple(map(float, b.xyxy[0].tolist())), float(b.conf[0])
