"""原项目单帧颜色掩膜与投票，去除跟踪状态和外部依赖。"""
from __future__ import annotations
from typing import Optional, Dict, Tuple
import cv2
import numpy as np

def features(crop: np.ndarray) -> Tuple[Optional[Dict[str, float]], int]:
    """从球衣裁剪图中提取颜色、条纹和边缘特征。"""
    if crop.size == 0:
        return None, 0

    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    ycrcb = cv2.cvtColor(crop, cv2.COLOR_BGR2YCrCb)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)

    grass_mask = cv2.inRange(hsv, np.array([35, 25, 25]), np.array([90, 255, 255]))
    skin_mask_hsv = cv2.inRange(hsv, np.array([0, 15, 50]), np.array([25, 190, 255]))
    skin_mask_ycrcb = cv2.inRange(ycrcb, np.array([0, 133, 77]), np.array([255, 173, 127]))
    skin_mask = cv2.bitwise_and(skin_mask_hsv, skin_mask_ycrcb)
    invalid_mask = cv2.bitwise_or(grass_mask, skin_mask)
    valid_mask = cv2.bitwise_not(invalid_mask)
    valid_mask = cv2.morphologyEx(valid_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    # 只保留最像球衣主体的连通区域，降低草地、手臂和背景颜色干扰。
    component_count, component_labels, stats, centroids = cv2.connectedComponentsWithStats(valid_mask, 8)
    if component_count > 1:
        center_x = crop.shape[1] / 2.0
        center_y = crop.shape[0] / 2.0
        best_component = None
        best_score = -1e9
        for component_id in range(1, component_count):
            area = int(stats[component_id, cv2.CC_STAT_AREA])
            if area < 18:
                continue
            cx, cy = centroids[component_id]
            center_penalty = abs(cx - center_x) * 0.35 + abs(cy - center_y) * 0.20
            score = area - center_penalty
            if score > best_score:
                best_score = score
                best_component = component_id
        if best_component is not None:
            valid_mask = np.where(component_labels == best_component, 255, 0).astype(np.uint8)
            valid_mask = cv2.dilate(valid_mask, np.ones((3, 3), np.uint8), iterations=1)

    valid_pixels = cv2.countNonZero(valid_mask)
    if valid_pixels < 40:
        return None, 0

    def masked_ratio(mask: np.ndarray) -> float:
        return cv2.countNonZero(cv2.bitwise_and(mask, valid_mask)) / float(valid_pixels)

    red1 = cv2.inRange(hsv, np.array([0, 80, 40]), np.array([12, 255, 255]))
    red2 = cv2.inRange(hsv, np.array([168, 80, 40]), np.array([180, 255, 255]))
    red = cv2.bitwise_or(red1, red2)
    blue = cv2.inRange(hsv, np.array([96, 65, 35]), np.array([132, 255, 255]))
    yellow = cv2.inRange(hsv, np.array([15, 45, 55]), np.array([38, 255, 255]))
    light_blue = cv2.inRange(hsv, np.array([82, 20, 70]), np.array([125, 150, 215]))
    dark = cv2.inRange(hsv, np.array([0, 0, 0]), np.array([180, 110, 85]))
    white = cv2.inRange(hsv, np.array([0, 0, 170]), np.array([180, 50, 255]))

    edges = cv2.Canny(gray, 45, 135)
    edge_density = cv2.countNonZero(cv2.bitwise_and(edges, valid_mask)) / float(valid_pixels)

    sat_values = hsv[:, :, 1][valid_mask > 0]
    val_values = hsv[:, :, 2][valid_mask > 0]
    hue_values = hsv[:, :, 0][valid_mask > 0]
    hue_hist, _ = np.histogram(hue_values, bins=12, range=(0, 180))
    hue_hist = hue_hist.astype(np.float32)
    hue_hist /= max(float(np.sum(hue_hist)), 1.0)

    vertical_bins = 5
    # 横向分桶统计红蓝/黄色分布，用于判断巴萨条纹和黄队纯色球衣。
    bin_edges = np.linspace(0, crop.shape[1], vertical_bins + 1, dtype=np.int32)
    rb_transitions = 0
    prev_rb = None
    yellow_bins = 0
    rb_bins = 0
    for idx in range(vertical_bins):
        bx1, bx2 = int(bin_edges[idx]), int(bin_edges[idx + 1])
        if bx2 <= bx1:
            continue
        bin_valid = valid_mask[:, bx1:bx2]
        bin_valid_pixels = cv2.countNonZero(bin_valid)
        if bin_valid_pixels < 8:
            continue
        bin_red = cv2.countNonZero(cv2.bitwise_and(red[:, bx1:bx2], bin_valid)) / float(bin_valid_pixels)
        bin_blue = cv2.countNonZero(cv2.bitwise_and(blue[:, bx1:bx2], bin_valid)) / float(bin_valid_pixels)
        bin_yellow = cv2.countNonZero(cv2.bitwise_and(yellow[:, bx1:bx2], bin_valid)) / float(bin_valid_pixels)
        if max(bin_red, bin_blue, bin_yellow) < 0.08:
            continue
        if bin_yellow >= max(bin_red, bin_blue) + 0.03:
            yellow_bins += 1
            continue
        rb_bins += 1
        current_rb = "R" if bin_red > bin_blue else "B"
        if prev_rb is not None and prev_rb != current_rb:
            rb_transitions += 1
        prev_rb = current_rb

    red_ratio = masked_ratio(red)
    blue_ratio = masked_ratio(blue)
    yellow_ratio = masked_ratio(yellow)
    features = {
        "red": red_ratio,
        "blue": blue_ratio,
        "yellow": yellow_ratio,
        "light_blue": masked_ratio(light_blue),
        "dark": masked_ratio(dark),
        "white": masked_ratio(white),
        "sat": float(np.mean(sat_values) / 255.0),
        "val": float(np.mean(val_values) / 255.0),
        "rb_balance": 1.0 - abs(red_ratio - blue_ratio) / max(red_ratio + blue_ratio, 1e-6),
        "rb_transitions": rb_transitions / max(vertical_bins - 1, 1),
        "yellow_uniform": yellow_bins / float(vertical_bins),
        "rb_bins": rb_bins / float(vertical_bins),
        "edge_density": edge_density,
        "valid_ratio": valid_pixels / float(crop.shape[0] * crop.shape[1]),
    }
    for idx, value in enumerate(hue_hist):
        features[f"h{idx}"] = float(value)
    return features, int(valid_pixels)

def vote(features: Dict[str, float]) -> Dict[str, float]:
    """轻量颜色投票，用于快速判断明显球衣并减少重模型调用。"""
    bar_raw = max(
        0.0,
        1.40 * (features["red"] + features["blue"])
        + 0.65 * features["dark"]
        + 0.55 * features["rb_bins"]
        - 0.90 * features["yellow"]
        - 0.18 * features["light_blue"],
    )
    vil_raw = max(
        0.0,
        1.65 * features["yellow"]
        + 1.15 * features["yellow_uniform"]
        + 0.22 * features["sat"]
        - 0.92 * (features["red"] + features["blue"])
        - 0.24 * features["dark"],
    )
    ref_raw = max(
        0.0,
        1.25 * features["light_blue"]
        + 0.82 * features["dark"]
        + 0.26 * features["white"]
        - 0.58 * features["yellow"]
        - 0.58 * (features["red"] + features["blue"]),
    )
    total = bar_raw + vil_raw + ref_raw
    if total <= 1e-6:
        return {"stripe": 0.0, "yellow": 0.0, "REF": 0.0}
    return {
        "stripe": bar_raw / total,
        "yellow": vil_raw / total,
        "REF": ref_raw / total,
    }

