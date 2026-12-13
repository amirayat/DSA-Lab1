"""
azure_face.py
Azure AI Face Service — WebAPI client (class-based)
Use case: Detect faces, glasses, and mask
Laboratory Work 1, Part 1
Student: Amir Ayat, Internal Code: F3319, Variant: 7 (Face)
"""

import json
import os
import sys
import requests
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any

from config import SUBSCRIPTION_KEY, ENDPOINT


# =============================================================
# 1. DATA CLASSES
# =============================================================

@dataclass
class Face:
    """One detected face and its attributes."""
    rectangle: Dict[str, int] = field(default_factory=dict)
    glasses: str = "NoGlasses"
    mask_type: str = "noMask"
    mask_confidence: float = 0.0
    head_pose: Dict[str, float] = field(default_factory=dict)
    blur_level: str = "unknown"
    exposure_level: str = "unknown"
    quality: str = "unknown"

    @classmethod
    def from_json(cls, data: Dict[str, Any]) -> "Face":
        attrs = data.get("faceAttributes", {}) or {}
        mask = attrs.get("mask", {}) or {}
        return cls(
            rectangle=data.get("faceRectangle", {}) or {},
            glasses=attrs.get("glasses", "NoGlasses"),
            mask_type=mask.get("type", "noMask"),
            mask_confidence=mask.get("confidence", 0.0),
            head_pose=attrs.get("headPose", {}) or {},
            blur_level=(attrs.get("blur", {}) or {}).get("blurLevel", "unknown"),
            exposure_level=(attrs.get("exposure", {}) or {}).get("exposureLevel", "unknown"),
            quality=attrs.get("qualityForRecognition", "unknown"),
        )

    @property
    def has_mask(self) -> bool:
        return self.mask_type in (
            "faceMask", "otherMaskOrPpe", "likelyMask", "possibleMask"
        )

    @property
    def has_glasses(self) -> bool:
        return self.glasses in (
            "ReadingGlasses", "Sunglasses", "SwimmingGoggles"
        )


@dataclass
class FaceResult:
    """Result of a single Azure Face call."""
    status: int
    faces: List[Face] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def is_ok(self) -> bool:
        return self.status == 200 and self.error is None

    @property
    def face_count(self) -> int:
        return len(self.faces)


# =============================================================
# 2. AZURE FACE CLIENT
# =============================================================

class AzureFaceClient:
    """
    Client for Azure Face /face/v1.0/detect.

    Usage:
        client = AzureFaceClient(key, endpoint)
        result = client.detect_faces("images/foo.jpg")
        if result.is_ok:
            for face in result.faces:
                print(face.glasses, face.mask_type)
    """

    # Attributes supported by detection_03
    SUPPORTED_ATTRS = (
        "glasses", "mask", "headpose", "blur",
        "exposure", "qualityforrecognition",
    )

    def __init__(
        self,
        subscription_key: str,
        endpoint: str,
        detection_model: str = "detection_03",
        recognition_model: str = "recognition_04",
        attributes: Optional[List[str]] = None,
        timeout: int = 30,
    ):
        if not subscription_key:
            raise ValueError("subscription_key is required")
        if not endpoint:
            raise ValueError("endpoint is required")

        self.subscription_key = subscription_key
        self.endpoint = endpoint.rstrip("/")
        self.detect_url = f"{self.endpoint}/face/v1.0/detect"
        self.detection_model = detection_model
        self.recognition_model = recognition_model
        self.timeout = timeout

        # Validate attributes against detection_03
        attrs = attributes or list(self.SUPPORTED_ATTRS)
        for a in attrs:
            if a.lower() not in self.SUPPORTED_ATTRS:
                raise ValueError(
                    f"Attribute '{a}' is not supported by {detection_model}. "
                    f"Supported: {self.SUPPORTED_ATTRS}"
                )
        self.attributes = ",".join(a.lower() for a in attrs)

    # ----- Private HTTP helpers -----

    def _headers(self) -> Dict[str, str]:
        return {
            "Ocp-Apim-Subscription-Key": self.subscription_key,
            "Content-Type": "application/octet-stream",
        }

    def _params(self) -> Dict[str, str]:
        return {
            "returnFaceId": "false",
            "returnFaceLandmarks": "false",
            "returnFaceAttributes": self.attributes,
            "recognitionModel": self.recognition_model,
            "detectionModel": self.detection_model,
        }

    def _call(self, image_bytes: bytes) -> FaceResult:
        try:
            response = requests.post(
                self.detect_url,
                headers=self._headers(),
                params=self._params(),
                data=image_bytes,
                timeout=self.timeout,
            )
        except requests.exceptions.RequestException as e:
            return FaceResult(status=0, error=f"Request failed: {e}")

        if response.status_code != 200:
            return FaceResult(status=response.status_code, error=response.text)

        raw = response.json() or []
        return FaceResult(status=200, faces=[Face.from_json(f) for f in raw])

    # ----- Public API -----

    def detect_faces(self, image_path: str) -> FaceResult:
        """Send an image file to Azure Face."""
        if not os.path.isfile(image_path):
            return FaceResult(status=0, error=f"File not found: {image_path}")
        with open(image_path, "rb") as f:
            image_data = f.read()
        return self._call(image_data)

    def detect_faces_bytes(self, image_bytes: bytes) -> FaceResult:
        """Same as detect_faces but accepts raw bytes (for Part 2)."""
        return self._call(image_bytes)


# =============================================================
# 3. REPORTING
# =============================================================

def format_report(image_path: str, result: FaceResult) -> str:
    """Format a FaceResult into a readable string."""
    lines = [
        "=" * 70,
        "AZURE FACE SERVICE — FACE / GLASSES / MASK DETECTION",
        "=" * 70,
        f"Image: {image_path}",
        "-" * 70,
    ]

    if not result.is_ok:
        lines += [
            f"[ERROR] status={result.status}",
            result.error or "",
            "=" * 70,
        ]
        return "\n".join(lines)

    if result.face_count == 0:
        lines += [
            "No face detected in the image.",
            "=" * 70,
        ]
        return "\n".join(lines)

    lines.append(f"Detected {result.face_count} face(s):\n")
    for i, face in enumerate(result.faces, start=1):
        r = face.rectangle
        hp = face.head_pose
        lines += [
            f"  Face {i}:",
            f"    rectangle:  {r.get('width')}×{r.get('height')} "
            f"at ({r.get('left')}, {r.get('top')})",
            f"    head pose:  roll={hp.get('roll', 0):.1f}, "
            f"yaw={hp.get('yaw', 0):.1f}, pitch={hp.get('pitch', 0):.1f}",
            f"    quality:    {face.quality}",
            f"    glasses:    {face.glasses}",
            f"    mask:       {face.mask_type} "
            f"(confidence {face.mask_confidence:.2f})",
            f"    blur:       {face.blur_level}",
            f"    exposure:   {face.exposure_level}",
            "",
        ]

    lines.append("=" * 70)
    return "\n".join(lines)


# =============================================================
# 4. MAIN
# =============================================================

def main():
    if len(sys.argv) < 2:
        print("Usage: python azure_face.py <image_path>")
        sys.exit(1)

    image_path = sys.argv[1]

    client = AzureFaceClient(SUBSCRIPTION_KEY, ENDPOINT)
    result = client.detect_faces(image_path)
    # print(format_report(image_path, result))
    print(result)


if __name__ == "__main__":
    main()