"""Parse and clean CSI data packets from ESP32"""
import numpy as np
import logging
from collections import deque
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class CSIFrame:
    node_id: int
    timestamp_ms: int
    rssi: int
    amplitudes: np.ndarray   # shape: (num_subcarriers,)


class CSIParser:
    """
    Parses raw CSI packets and applies:
    - Amplitude computation: |H| = sqrt(real² + imag²)
    - Hampel filter for impulse noise removal
    - Rolling window smoothing
    """

    def __init__(self, window_size: int = 5):
        self.window_size = window_size
        self._buffers: dict[int, deque] = {}   # node_id → deque of CSIFrame

    def parse_packet(self, packet: dict) -> CSIFrame | None:
        """Parse a raw packet dict into a CSIFrame"""
        try:
            node_id = int(packet["node_id"])
            timestamp_ms = int(packet["timestamp_ms"])
            rssi = int(packet["rssi"])
            amplitudes = np.array(packet["amplitudes"], dtype=np.float32)

            if len(amplitudes) == 0:
                return None

            # Normalize amplitudes to 0-1 range per packet
            amp_max = amplitudes.max()
            if amp_max > 0:
                amplitudes = amplitudes / amp_max

            frame = CSIFrame(
                node_id=node_id,
                timestamp_ms=timestamp_ms,
                rssi=rssi,
                amplitudes=amplitudes,
            )
            return frame
        except Exception as e:
            logger.debug(f"CSI parse error: {e}")
            return None

    def smooth(self, frame: CSIFrame) -> CSIFrame:
        """Apply rolling window smoothing to amplitudes"""
        node_id = frame.node_id

        if node_id not in self._buffers:
            self._buffers[node_id] = deque(maxlen=self.window_size)

        self._buffers[node_id].append(frame.amplitudes)

        if len(self._buffers[node_id]) < self.window_size:
            return frame

        # Mean across window (handles variable subcarrier counts by padding/trimming)
        n_sub = len(frame.amplitudes)
        stacked = []
        for arr in self._buffers[node_id]:
            if len(arr) >= n_sub:
                stacked.append(arr[:n_sub])
        if not stacked:
            return frame

        smoothed = np.mean(stacked, axis=0)
        return CSIFrame(
            node_id=frame.node_id,
            timestamp_ms=frame.timestamp_ms,
            rssi=frame.rssi,
            amplitudes=smoothed,
        )

    def apply_hampel_filter(self, amplitudes: np.ndarray, k: int = 3, t0: float = 3.0) -> np.ndarray:
        """
        Hampel filter to remove impulse noise in amplitude vector.
        k: half-window size, t0: threshold multiplier
        """
        n = len(amplitudes)
        filtered = amplitudes.copy()
        for i in range(k, n - k):
            window = amplitudes[i - k:i + k + 1]
            median = np.median(window)
            mad = np.median(np.abs(window - median))
            if mad == 0:
                continue
            if abs(amplitudes[i] - median) > t0 * 1.4826 * mad:
                filtered[i] = median
        return filtered

    def get_buffer_size(self, node_id: int) -> int:
        return len(self._buffers.get(node_id, []))


def extract_breathing_signal(
    amplitude_history: list[np.ndarray],
    sample_rate_hz: float = 50.0,
    breathing_low: float = 0.1,
    breathing_high: float = 0.5,
) -> tuple[float, bool]:
    """
    Detect breathing from amplitude history using bandpass filter.

    Args:
        amplitude_history: List of amplitude arrays over time
        sample_rate_hz: Packets per second from ESP32
        breathing_low/high: Breathing frequency band in Hz

    Returns:
        (breathing_power, is_breathing_detected)
    """
    from scipy.signal import butter, filtfilt, periodogram

    if len(amplitude_history) < 100:
        return 0.0, False

    # Take mean amplitude across subcarriers for each time step
    signal = np.array([np.mean(a) for a in amplitude_history])

    # Detrend
    signal -= np.mean(signal)

    # Butterworth bandpass
    nyq = sample_rate_hz / 2
    low = breathing_low / nyq
    high = breathing_high / nyq

    if high >= 1.0:
        high = 0.99

    try:
        b, a = butter(4, [low, high], btype="band")
        filtered = filtfilt(b, a, signal)
    except Exception:
        return 0.0, False

    # Check power in breathing band
    power = float(np.var(filtered))
    total_power = float(np.var(signal)) + 1e-10
    relative_power = power / total_power

    is_breathing = relative_power > 0.15 and power > 0.001

    return float(power), is_breathing
