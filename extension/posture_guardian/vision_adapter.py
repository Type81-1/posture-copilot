"""MediaPipe adapter for posture, fall and six-class gesture inference."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class FrameInference:
    posture_state: str
    posture_confidence: float
    posture_metrics: dict
    fall_state: str
    fall_confidence: float
    fall_motion_score: float | None
    fall_metrics: dict
    gesture: str
    gesture_confidence: float


def _distance(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _midpoint(a, b) -> tuple[float, float]:
    return ((a.x + b.x) / 2.0, (a.y + b.y) / 2.0)


class MediaPipeVisionAdapter:
    """Extract landmarks once per frame and derive the three raw model outputs."""

    def __init__(self) -> None:
        try:
            import mediapipe as mp
        except ImportError as exc:
            raise RuntimeError(
                "MediaPipe is not installed. Run: pip install -r "
                "extension/posture_guardian/requirements.txt"
            ) from exc
        self.mp = mp
        self.pose = mp.solutions.pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            enable_segmentation=False,
            min_detection_confidence=0.55,
            min_tracking_confidence=0.55,
        )
        self.hands = mp.solutions.hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            model_complexity=0,
            min_detection_confidence=0.6,
            min_tracking_confidence=0.55,
        )
        self._previous_pose: list[tuple[float, float]] | None = None

    def close(self) -> None:
        self.pose.close()
        self.hands.close()

    def infer(self, frame) -> FrameInference:
        import cv2

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pose_result = self.pose.process(rgb)
        hand_result = self.hands.process(rgb)
        posture_state, posture_confidence, posture_metrics = self._posture(pose_result)
        fall_state, fall_confidence, motion_score, fall_metrics = self._fall(pose_result)
        gesture, gesture_confidence = self._gesture(hand_result)
        return FrameInference(
            posture_state,
            posture_confidence,
            posture_metrics,
            fall_state,
            fall_confidence,
            motion_score,
            fall_metrics,
            gesture,
            gesture_confidence,
        )

    def _visible_pose(self, pose_result):
        if not pose_result.pose_landmarks:
            self._previous_pose = None
            return None
        landmarks = pose_result.pose_landmarks.landmark
        required = [0, 7, 8, 11, 12, 23, 24, 25, 26, 27, 28]
        confidence = sum(float(landmarks[index].visibility) for index in required) / len(required)
        if confidence < 0.45:
            return None
        return landmarks, confidence

    def _posture(self, pose_result) -> tuple[str, float, dict]:
        visible = self._visible_pose(pose_result)
        if visible is None:
            return "unknown", 0.0, {"landmarks_visible": 0.0}
        landmarks, confidence = visible
        nose = landmarks[0]
        left_shoulder, right_shoulder = landmarks[11], landmarks[12]
        left_hip, right_hip = landmarks[23], landmarks[24]
        shoulder_x, shoulder_y = _midpoint(left_shoulder, right_shoulder)
        hip_x, hip_y = _midpoint(left_hip, right_hip)
        torso_length = max(0.04, math.hypot(hip_x - shoulder_x, hip_y - shoulder_y))
        head_height_ratio = (shoulder_y - nose.y) / torso_length
        torso_angle = math.degrees(math.atan2(abs(hip_x - shoulder_x), abs(hip_y - shoulder_y)))
        visible_points = [point for point in landmarks if getattr(point, "visibility", 0.0) >= 0.45]
        xs = [point.x for point in visible_points]
        ys = [point.y for point in visible_points]
        person_scale = max(ys) - min(ys) if ys else 0.0
        metrics = {
            "head_height_ratio": round(head_height_ratio, 3),
            "torso_angle_deg": round(torso_angle, 2),
            "person_scale": round(person_scale, 3),
            "landmarks_visible": round(confidence, 3),
        }
        if person_scale >= 0.82:
            state = "too_close"
        elif head_height_ratio < 0.32 or torso_angle > 28.0:
            state = "head_down"
        else:
            state = "normal"
        return state, confidence, metrics

    def _fall(self, pose_result) -> tuple[str, float, float | None, dict]:
        visible = self._visible_pose(pose_result)
        if visible is None:
            return "unknown", 0.0, None, {"landmarks_visible": 0.0}
        landmarks, confidence = visible
        left_shoulder, right_shoulder = landmarks[11], landmarks[12]
        left_hip, right_hip = landmarks[23], landmarks[24]
        shoulder_x, shoulder_y = _midpoint(left_shoulder, right_shoulder)
        hip_x, hip_y = _midpoint(left_hip, right_hip)
        body_angle = math.degrees(math.atan2(abs(hip_x - shoulder_x), abs(hip_y - shoulder_y)))
        visible_points = [point for point in landmarks if getattr(point, "visibility", 0.0) >= 0.45]
        xs = [point.x for point in visible_points]
        ys = [point.y for point in visible_points]
        width = max(xs) - min(xs) if xs else 0.0
        height = max(ys) - min(ys) if ys else 0.0
        aspect_ratio = width / max(height, 0.01)
        current_pose = [(point.x, point.y) for point in landmarks]
        motion_score = None
        if self._previous_pose and len(self._previous_pose) == len(current_pose):
            mean_delta = sum(
                math.hypot(x - old_x, y - old_y)
                for (x, y), (old_x, old_y) in zip(current_pose, self._previous_pose)
            ) / len(current_pose)
            motion_score = min(1.0, mean_delta / 0.08)
        self._previous_pose = current_pose
        metrics = {
            "body_angle_deg": round(body_angle, 2),
            "body_aspect_ratio": round(aspect_ratio, 3),
            "landmarks_visible": round(confidence, 3),
        }
        state = "fallen" if body_angle >= 58.0 or aspect_ratio >= 1.15 else "upright"
        return state, confidence, motion_score, metrics

    def _gesture(self, hand_result) -> tuple[str, float]:
        if not hand_result.multi_hand_landmarks:
            return "", 0.0
        best_gesture = ""
        best_confidence = 0.0
        for hand in hand_result.multi_hand_landmarks:
            gesture = self._classify_hand(hand.landmark)
            if gesture:
                best_gesture = gesture
                best_confidence = 0.82
                break
        return best_gesture, best_confidence

    @staticmethod
    def _classify_hand(points) -> str:
        wrist = points[0]
        finger_pairs = ((8, 6), (12, 10), (16, 14), (20, 18))
        extended = [
            _distance(points[tip], wrist) > _distance(points[pip], wrist) * 1.18
            for tip, pip in finger_pairs
        ]
        thumb_extended = _distance(points[4], wrist) > _distance(points[3], wrist) * 1.12
        index, middle, ring, pinky = extended
        if all(extended) and thumb_extended:
            return "hello"
        if index and middle and not ring and not pinky:
            return "thanks"
        if thumb_extended and not any(extended):
            return "yes" if points[4].y < wrist.y else "no"
        if index and not middle and not ring and not pinky:
            return "help"
        if not any(extended) and not thumb_extended:
            return "stop"
        return ""
