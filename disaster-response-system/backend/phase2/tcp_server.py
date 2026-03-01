"""Async TCP server receiving CSI data packets from ESP32 nodes"""
import asyncio
import struct
import logging
from backend.fusion.state_manager import state_manager

logger = logging.getLogger(__name__)

# Binary packet format:
# [1 byte: node_id] [8 bytes: timestamp_ms uint64]
# [1 byte: rssi_offset (rssi + 128)] [2 bytes: num_subcarriers uint16]
# [N*2 bytes: int8 real, int8 imag per subcarrier]
HEADER_SIZE = 12  # 1+8+1+2


class ESP32Connection:
    def __init__(self, reader, writer, node_id: int):
        self.reader = reader
        self.writer = writer
        self.node_id = node_id
        self.ip = writer.get_extra_info("peername", ("unknown", 0))[0]
        self._buffer = bytearray()

    async def read_packet(self) -> dict | None:
        """Read and parse one CSI packet. Returns None on connection close."""
        try:
            header = await self.reader.readexactly(HEADER_SIZE)
        except (asyncio.IncompleteReadError, ConnectionResetError):
            return None

        node_id = header[0]
        timestamp_ms = struct.unpack_from("<Q", header, 1)[0]
        rssi = header[9] - 128
        num_subcarriers = struct.unpack_from("<H", header, 10)[0]

        if num_subcarriers > 512 or num_subcarriers == 0:
            logger.warning(f"Invalid num_subcarriers: {num_subcarriers}")
            return None

        try:
            csi_bytes = await self.reader.readexactly(num_subcarriers * 2)
        except (asyncio.IncompleteReadError, ConnectionResetError):
            return None

        # Parse int8 real+imag pairs
        csi_data = []
        for i in range(num_subcarriers):
            real = struct.unpack_from("b", csi_bytes, i * 2)[0]
            imag = struct.unpack_from("b", csi_bytes, i * 2 + 1)[0]
            amplitude = (real ** 2 + imag ** 2) ** 0.5
            csi_data.append(amplitude)

        return {
            "node_id": node_id,
            "timestamp_ms": timestamp_ms,
            "rssi": rssi,
            "num_subcarriers": num_subcarriers,
            "amplitudes": csi_data,
        }


class ESP32TCPServer:
    def __init__(self, port: int = 9000):
        self.port = port
        self._server = None
        self._connections: dict[int, ESP32Connection] = {}
        self._packet_handlers = []

    def add_packet_handler(self, handler):
        """Register callback for new CSI packets: handler(packet_dict)"""
        self._packet_handlers.append(handler)

    async def start(self):
        self._server = await asyncio.start_server(
            self._handle_client, "0.0.0.0", self.port
        )
        logger.info(f"ESP32 TCP server listening on port {self.port}")
        async with self._server:
            await self._server.serve_forever()

    async def stop(self):
        if self._server:
            self._server.close()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        peer = writer.get_extra_info("peername")
        logger.info(f"New ESP32 connection from {peer}")

        # First packet gives us node_id
        try:
            header = await asyncio.wait_for(reader.readexactly(HEADER_SIZE), timeout=5.0)
        except (asyncio.TimeoutError, asyncio.IncompleteReadError):
            logger.warning(f"Client {peer} timed out on handshake")
            writer.close()
            return

        node_id = header[0]
        conn = ESP32Connection(reader, writer, node_id)
        self._connections[node_id] = conn

        ip = peer[0] if peer else "unknown"
        await state_manager.register_node(node_id, ip)

        # Process first packet
        first_packet = await self._parse_header_packet(header, reader, node_id)
        if first_packet:
            await self._dispatch(first_packet)

        # Read subsequent packets
        try:
            while True:
                packet = await conn.read_packet()
                if packet is None:
                    break
                await self._dispatch(packet)
        except Exception as e:
            logger.error(f"Node {node_id} error: {e}")
        finally:
            logger.info(f"Node {node_id} disconnected")
            del self._connections[node_id]
            await state_manager.unregister_node(node_id)
            writer.close()

    async def _parse_header_packet(self, header: bytes, reader, node_id: int) -> dict | None:
        timestamp_ms = struct.unpack_from("<Q", header, 1)[0]
        rssi = header[9] - 128
        num_subcarriers = struct.unpack_from("<H", header, 10)[0]

        if num_subcarriers == 0 or num_subcarriers > 512:
            return None

        try:
            csi_bytes = await reader.readexactly(num_subcarriers * 2)
        except asyncio.IncompleteReadError:
            return None

        csi_data = []
        for i in range(num_subcarriers):
            real = struct.unpack_from("b", csi_bytes, i * 2)[0]
            imag = struct.unpack_from("b", csi_bytes, i * 2 + 1)[0]
            csi_data.append((real ** 2 + imag ** 2) ** 0.5)

        return {
            "node_id": node_id,
            "timestamp_ms": timestamp_ms,
            "rssi": rssi,
            "num_subcarriers": num_subcarriers,
            "amplitudes": csi_data,
        }

    async def _dispatch(self, packet: dict):
        """Send packet to all registered handlers"""
        from backend.phase2.csi_pipeline import csi_pipeline
        await csi_pipeline.ingest_packet(packet)


# Global server instance (also accessible from main.py)
esp32_tcp_server: ESP32TCPServer | None = None
