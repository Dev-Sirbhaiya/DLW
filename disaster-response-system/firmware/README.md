# ESP32 CSI Collector Firmware

## Requirements
- ESP-IDF v5.x (install from https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/get-started/)
- ESP32-S3 DevKit or ESP32-C3 (CSI-capable, dual-antenna preferred)
- All ESP32 nodes on the same WiFi network as the backend PC

## Setup

### 1. Install ESP-IDF (Windows)
```
winget install Espressif.EspIdf
# or download installer from https://dl.espressif.com/dl/esp-idf/
```

### 2. Configure each node
```bash
cd firmware/csi_collector
idf.py menuconfig
```
Navigate to "CSI Collector Configuration" and set:
- **Node ID**: 0 for first node, 1 for second, 2 for third
- **Server IP**: IP address of your backend PC (find with `ipconfig`)
- **Server Port**: 9000 (default)
- **WiFi SSID**: Your WiFi network name
- **WiFi Password**: Your WiFi password

### 3. Flash and monitor
```bash
idf.py -p COM3 flash monitor
# Replace COM3 with your ESP32's COM port (check Device Manager)
```

### 4. Verify connection
After flashing, you should see in the monitor:
```
Got IP: 192.168.x.x
Connected to 192.168.1.100:9000
CSI collection started. Node ID: 0
```

And in the web UI, the node will appear as connected.

## Hardware Setup

### Node placement for RTI
For 2 nodes (minimum):
- Place on opposite sides of the room (~3-5 meters apart)
- At height ~1-1.5m (waist/chest level)
- Clear line-of-sight between nodes

For 3 nodes (recommended):
- Triangle formation covering the room
- ~3-5m between each pair

After connecting, set each node's position in the ESP32 Panel (sidebar → Node → Position).

## Calibration
After nodes connect:
1. **Clear the room** of people
2. Click "Calibrate All Nodes" in the UI
3. Wait 30 seconds
4. Calibration complete — system now detects changes from baseline

## Data Format (TCP binary)
```
[1B: node_id] [8B: timestamp_ms uint64 LE] [1B: rssi+128]
[2B: num_subcarriers uint16 LE] [N*2B: int8 real+imag pairs]
```
Each packet: ~150-250 bytes, transmitted at ~50 packets/second.
