#!/usr/bin/env python3
import asyncio
import base64
import hashlib
import json
import logging
import os
import struct
import threading
from datetime import datetime

from PIL import Image

from msgq.visionipc import VisionIpcClient
from openpilot.cereal import messaging
from openpilot.cereal.visionipc import VisionStreamType
from openpilot.system.camerad.snapshot import extract_image

logging.basicConfig(
  level=logging.INFO,
  format="%(asctime)s traffic_light_collect %(levelname)s %(message)s",
)
log = logging.getLogger("traffic_light_collect")

HOST = "0.0.0.0"
PORT = 7767
COLLECT_DIR = "/data/tl_collect"
PUBLISH_INTERVAL_S = 1.0
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def count_saved_images() -> int:
  if not os.path.isdir(COLLECT_DIR):
    return 0
  return sum(name.endswith(".jpg") for name in os.listdir(COLLECT_DIR))


def websocket_accept(key: str) -> str:
  digest = hashlib.sha1((key + WS_GUID).encode()).digest()
  return base64.b64encode(digest).decode()


async def read_http_headers(reader: asyncio.StreamReader) -> tuple[str, dict[str, str]] | None:
  try:
    request = await reader.readuntil(b"\r\n\r\n")
  except (asyncio.IncompleteReadError, asyncio.LimitOverrunError):
    return None
  lines = request.decode("latin-1").split("\r\n")
  if not lines or len(lines[0].split()) < 2:
    return None
  headers: dict[str, str] = {}
  for line in lines[1:]:
    if ":" not in line:
      continue
    name, value = line.split(":", 1)
    headers[name.strip().lower()] = value.strip()
  return lines[0].split()[1], headers


async def write_http_error(writer: asyncio.StreamWriter, status: str) -> None:
  body = f"{status}\n".encode()
  writer.write(
    f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body
  )
  await writer.drain()


async def read_frame(reader: asyncio.StreamReader) -> tuple[bool, int, bytes]:
  header = await reader.readexactly(2)
  final = bool(header[0] & 0x80)
  opcode = header[0] & 0x0F
  masked = bool(header[1] & 0x80)
  length = header[1] & 0x7F
  if length == 126:
    length = struct.unpack("!H", await reader.readexactly(2))[0]
  elif length == 127:
    length = struct.unpack("!Q", await reader.readexactly(8))[0]

  mask = await reader.readexactly(4) if masked else b""
  payload = await reader.readexactly(length)
  if masked:
    payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
  return final, opcode, payload


def frame(payload: bytes = b"", opcode: int = 0x1) -> bytes:
  header = bytes((0x80 | opcode,))
  length = len(payload)
  if length < 126:
    return header + bytes((length,)) + payload
  if length < (1 << 16):
    return header + b"\x7e" + struct.pack("!H", length) + payload
  return header + b"\x7f" + struct.pack("!Q", length) + payload


class TrafficLightCollect:
  def __init__(self) -> None:
    self.pm = messaging.PubMaster(["trafficLightCollect"])
    self.saved_count = count_saved_images()
    self._save_lock = threading.Lock()
    self._loop: asyncio.AbstractEventLoop | None = None
    log.info("saved images %d", self.saved_count)

  def publish(self) -> None:
    msg = messaging.new_message("trafficLightCollect", valid=True)
    msg.trafficLightCollect.savedCount = self.saved_count
    self.pm.send("trafficLightCollect", msg)

  def save(self) -> None:
    if not self._save_lock.acquire(blocking=False):
      log.info("traffic light collect skipped, save in progress")
      return
    try:
      stream = VisionStreamType.VISION_STREAM_NARROW_ROAD
      if stream not in VisionIpcClient.available_streams("camerad", block=False):
        log.info("traffic light collect skipped, road camera not available")
        return
      client = VisionIpcClient("camerad", stream, True)
      if not client.connect(False):
        log.info("traffic light collect skipped, camera connect failed")
        return
      buf = client.recv()
      if buf is None:
        log.info("traffic light collect skipped, no frame")
        return
      os.makedirs(COLLECT_DIR, exist_ok=True)
      stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
      image_path = os.path.join(COLLECT_DIR, f"{stamp}.jpg")
      Image.fromarray(extract_image(buf)).save(image_path, format="JPEG", quality=90)
      self.saved_count += 1
      log.info("traffic light collect saved %s count %d", image_path, self.saved_count)
      loop = self._loop
      if loop is not None:
        loop.call_soon_threadsafe(self.publish)
    except Exception as exc:  # A camera or disk failure must not kill the listener.
      log.warning("traffic light collect save failed: %s", exc)
    finally:
      self._save_lock.release()

  async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    peer = writer.get_extra_info("peername")
    request = await read_http_headers(reader)
    if request is None:
      writer.close()
      return
    path, headers = request
    key = headers.get("sec-websocket-key")
    if (headers.get("upgrade", "").lower() != "websocket" or not key or path.split("?", 1)[0] != "/"):
      await write_http_error(writer, "400 Bad Request")
      writer.close()
      return

    writer.write(
      (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {websocket_accept(key)}\r\n\r\n"
      ).encode()
    )
    await writer.drain()
    log.info("capture client connected peer=%s", peer)
    fragments = bytearray()
    try:
      while True:
        final, opcode, payload = await read_frame(reader)
        if opcode == 0x8:
          writer.write(frame(payload, opcode=0x8))
          await writer.drain()
          break
        if opcode == 0x9:
          writer.write(frame(payload, opcode=0xA))
          await writer.drain()
          continue
        if opcode == 0xA:
          continue
        if opcode not in (0x0, 0x1, 0x2):
          continue
        fragments.extend(payload)
        if not final:
          continue
        try:
          document = json.loads(fragments.decode())
        except (UnicodeDecodeError, json.JSONDecodeError):
          fragments.clear()
          continue
        fragments.clear()
        if isinstance(document, dict) and document.get("traffic_light_capture") is True:
          threading.Thread(target=self.save, daemon=True).start()
    except (asyncio.IncompleteReadError, ConnectionResetError):
      pass
    finally:
      log.info("capture client disconnected peer=%s", peer)
      writer.close()
      await writer.wait_closed()


async def run_server() -> None:
  collector = TrafficLightCollect()
  collector._loop = asyncio.get_running_loop()

  async def publish_saved_count() -> None:
    collector.publish()
    while True:
      await asyncio.sleep(PUBLISH_INTERVAL_S)
      collector.publish()

  server = await asyncio.start_server(collector.handle_client, HOST, PORT)
  addresses = ", ".join(str(sock.getsockname()) for sock in server.sockets or ())
  log.info("listening on ws://%s", addresses)
  publish_task = asyncio.create_task(publish_saved_count())
  try:
    async with server:
      await server.serve_forever()
  finally:
    publish_task.cancel()
    await server.wait_closed()


def main() -> None:
  asyncio.run(run_server())


if __name__ == "__main__":
  main()
