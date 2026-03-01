"""Human presence detection from WiFi CSI data"""
import numpy as np
import logging
from collections import deque
from pathlib import Path

logger = logging.getLogger(__name__)

_model = None
_model_type = None  # "lstm" | "threshold"


def _load_model():
    """Load pre-trained LSTM model for CSI human detection, or fallback to threshold"""
    global _model, _model_type

    from backend.config import MODELS_DIR
    import torch

    model_path = MODELS_DIR / "csi_human_detector.pth"

    if model_path.exists():
        try:
            import torch.nn as nn

            class CSIHumanLSTM(nn.Module):
                def __init__(self, input_size=64, hidden_size=64, num_layers=2):
                    super().__init__()
                    self.lstm = nn.LSTM(input_size, hidden_size, num_layers,
                                        batch_first=True, dropout=0.3)
                    self.fc = nn.Linear(hidden_size, 4)  # 4 classes: none/breathing/moving/stationary

                def forward(self, x):
                    out, _ = self.lstm(x)
                    return self.fc(out[:, -1, :])

            model = CSIHumanLSTM()
            state = torch.load(model_path, map_location="cpu")
            model.load_state_dict(state)
            model.eval()
            _model = model
            _model_type = "lstm"
            logger.info("Loaded pre-trained CSI LSTM human detector")
        except Exception as e:
            logger.warning(f"Failed to load LSTM model: {e}. Using threshold fallback.")
            _model_type = "threshold"
    else:
        logger.info("No CSI LSTM model found. Using threshold-based human detection.")
        _model_type = "threshold"

    return _model


class HumanDetector:
    """
    Detects human presence and activity from CSI amplitude time series.

    Uses sliding window of CSI frames → LSTM classification or threshold fallback.
    """

    WINDOW_SIZE = 200  # CSI frames (~4 seconds at 50Hz)
    ACTIVITIES = ["none", "breathing", "moving", "stationary"]

    def __init__(self):
        self._buffers: dict[int, deque] = {}
        self._rssi_buffers: dict[int, deque] = {}
        _load_model()

    def ingest(self, node_id: int, amplitudes: np.ndarray, rssi: int):
        """Add new CSI frame to node's buffer"""
        if node_id not in self._buffers:
            self._buffers[node_id] = deque(maxlen=self.WINDOW_SIZE)
            self._rssi_buffers[node_id] = deque(maxlen=self.WINDOW_SIZE)
        self._buffers[node_id].append(amplitudes)
        self._rssi_buffers[node_id].append(rssi)

    def detect(self, node_id: int) -> dict:
        """
        Run detection on current buffer for node.
        Returns: {node_id, probability, activity, method}
        """
        if node_id not in self._buffers or len(self._buffers[node_id]) < 50:
            return {
                "node_id": node_id,
                "probability": 0.0,
                "activity": "none",
                "method": "insufficient_data",
            }

        buffer = list(self._buffers[node_id])
        rssi_buffer = list(self._rssi_buffers[node_id])

        if _model_type == "lstm":
            return self._detect_lstm(node_id, buffer)
        else:
            return self._detect_threshold(node_id, buffer, rssi_buffer)

    def _detect_lstm(self, node_id: int, buffer: list) -> dict:
        import torch
        model = _model

        # Pad/trim to standard subcarrier count
        TARGET_SUBS = 64
        normalized = []
        for frame in buffer[-self.WINDOW_SIZE:]:
            if len(frame) >= TARGET_SUBS:
                normalized.append(frame[:TARGET_SUBS])
            else:
                padded = np.zeros(TARGET_SUBS)
                padded[:len(frame)] = frame
                normalized.append(padded)

        x = torch.tensor(np.array(normalized), dtype=torch.float32).unsqueeze(0)  # (1, T, F)

        with torch.no_grad():
            logits = model(x)
            probs = torch.softmax(logits, dim=1)[0].numpy()

        activity_idx = int(np.argmax(probs))
        activity = self.ACTIVITIES[activity_idx]
        probability = float(probs[activity_idx])

        return {
            "node_id": node_id,
            "probability": probability if activity != "none" else 0.0,
            "activity": activity,
            "method": "lstm",
            "class_probs": probs.tolist(),
        }

    def _detect_threshold(self, node_id: int, buffer: list, rssi_buffer: list) -> dict:
        """
        Threshold-based fallback detection using:
        - RSSI variance for motion detection
        - Bandpass filter for breathing detection
        """
        from backend.phase2.csi_parser import extract_breathing_signal

        # Compute amplitude variance over time (motion indicator)
        mean_amps = np.array([np.mean(f) for f in buffer])
        amp_variance = float(np.var(mean_amps))
        rssi_variance = float(np.var(rssi_buffer))

        # Breathing detection
        _, is_breathing = extract_breathing_signal(
            buffer, sample_rate_hz=50.0
        )

        # Activity classification
        if amp_variance > 0.05 or rssi_variance > 9.0:
            activity = "moving"
            probability = min(0.95, 0.5 + amp_variance * 5)
        elif is_breathing:
            activity = "breathing"
            probability = 0.75
        elif amp_variance > 0.01:
            activity = "stationary"
            probability = 0.55
        else:
            activity = "none"
            probability = 0.0

        return {
            "node_id": node_id,
            "probability": probability,
            "activity": activity,
            "method": "threshold",
            "amp_variance": amp_variance,
            "rssi_variance": rssi_variance,
            "breathing": is_breathing,
        }


# Global instance
human_detector = HumanDetector()
