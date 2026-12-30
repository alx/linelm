"""Asterisk AudioSocket, 8 kHz mono. Drain caller audio during prompts."""
import audioop
import ctypes as c
import functools
import json
import queue
import socketserver
import struct

import threading
import time


from games import Call, MENU


class Model:
    def __init__(self):
        lib = c.CDLL("./libtinyasr.so")
        ptr, string, size = c.c_void_p, c.c_char_p, c.c_size_t

        def bind(name, result, *args):
            fn = getattr(lib, "tinyasr_" + name)
            fn.argtypes, fn.restype = args, result
            return fn

        load = bind("load_file", ptr, string, string, string, size)
        self.new = bind("session_new", ptr, ptr, string, ptr, c.c_uint32, c.c_int, string, size)
        self.push = bind("session_push", string, ptr, ptr, size)
        self.context = bind("session_set_context", None, ptr, string, string, string, c.c_float)
        self.free = bind("session_free", None, ptr)
        error = c.create_string_buffer(512)
        self.obj = load(b"fr-de.tzf", b"silero_vad.onnx", error, len(error))
        if not self.obj:
            raise RuntimeError(error.value)

    def listen(self, frames, *, menu=False):
        error = c.create_string_buffer(512)
        session = self.new(self.obj, b"fr", None, 4 if menu else 2, 1, error, len(error))
        if not session:
            raise RuntimeError(error.value)
        state, words = None, []
        try:
            if menu:
                self.context(session, "Élise chasse au trésor sas radio fantôme musée code secret".encode(),
                             "Je choisis le numéro un deux trois quatre cinq six".encode(), None, 1.5)
            for frame in frames:
                if isinstance(frame, str):
                    return frame
                raw, state = audioop.ratecv(frame, 2, 1, 8000, 16000, state)
                samples = memoryview(raw).cast("h")
                floats = (c.c_float * len(samples))(*(x / 32768 for x in samples))
                for event in json.loads(self.push(session, floats, len(samples))):
                    if event["type"] == "commit":
                        words.extend(w["text"] for w in event["words"])
                    if words:
                        return " ".join(words)
            return " ".join(words)
        finally:
            self.free(session)


speech_lock = threading.Lock()


@functools.lru_cache(maxsize=1)
def voice():
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    from piper import PiperVoice
    return PiperVoice.load("siwis.onnx")


@functools.lru_cache(maxsize=48)
def synth(text):
    with speech_lock:
        audio = bytearray()
        for chunk in voice().synthesize(text):
            audio.extend(chunk.audio_int16_bytes)
            audio.extend(bytes(6000))
        return audioop.ratecv(bytes(audio), 2, 1, 22050, 8000, None, 1, 1)[0]


def packet(stream):
    header = stream.read(3)
    if len(header) != 3:
        raise EOFError
    kind, length = struct.unpack("!BH", header)
    if kind in (0, 255) or length > 4096:
        raise EOFError
    payload = stream.read(length)
    if len(payload) != length:
        raise EOFError
    return kind, payload


class Phone(socketserver.StreamRequestHandler):
    def read_audio(self):
        try:
            while not self.closed.is_set():
                kind, data = packet(self.rfile)
                if self.listening.is_set() and kind == 3 and data in tuple(bytes([i]) for i in range(48, 58)):
                    self.frames.put_nowait(data.decode("ascii"))
                if self.listening.is_set() and kind == 16 and data and len(data) % 2 == 0:
                    self.frames.put_nowait(data)
        except (EOFError, OSError, queue.Full):
            self.closed.set()

    def incoming(self, seconds):
        yield bytes(8000)  # quiet lead-in for Silero
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not self.closed.is_set():
            try:
                yield self.frames.get(timeout=0.25)
            except queue.Empty:
                yield bytes(4000)  # advance pause detection during silence suppression

    def keepalive(self):
        # Asterisk ends an idle AudioSocket after two seconds, even during TTS.
        try:
            while not self.closed.wait(0.7):
                with self.send_lock:
                    if not self.playing:
                        self.request.sendall(b"\x10\x01\x40" + bytes(320))
        except OSError:
            self.closed.set()

    def say(self, text):
        audio = synth(text)
        with self.send_lock:
            self.playing = True
        start = time.monotonic()
        for i in range(0, len(audio), 320):
            if self.closed.wait(max(0, start + i / 16000 - time.monotonic())):
                raise EOFError
            self.request.sendall(b"\x10\x01\x40" + audio[i:i+320].ljust(320, b"\0"))
        self.closed.wait(0.18)
        with self.send_lock:
            self.playing = False

    def handle(self):
        self.request.settimeout(90)
        self.closed, self.listening = threading.Event(), threading.Event()
        self.frames = queue.Queue(250)
        reader = None
        try:
            kind, uid = packet(self.rfile)
            if kind != 1 or len(uid) != 16:
                return
            reader = threading.Thread(target=self.read_audio, daemon=True)
            self.playing = False
            self.send_lock = threading.Lock()
            reader.start()
            threading.Thread(target=self.keepalive, daemon=True).start()
            call = Call()
            self.say(MENU)
            deadline = time.monotonic() + 900
            misses = 0
            while not self.closed.is_set() and time.monotonic() < deadline:
                while not self.frames.empty():
                    self.frames.get_nowait()
                self.listening.set()
                text = self.server.model.listen(self.incoming(60 if call.mode == 2 else 20), menu=call.mode == 0)
                self.listening.clear()
                if self.closed.is_set():
                    break
                misses = 0 if text else misses + 1
                if misses >= 3:
                    break
                self.say(call.reply(text) if text else "Je ne t'entends pas. " + call.last)
                if call.done:
                    break
            if not self.closed.is_set():
                self.request.sendall(bytes(3))
        except (EOFError, OSError):
            pass
        finally:
            self.closed.set()
            if reader:
                try:
                    self.request.shutdown(2)
                except OSError:
                    pass
                reader.join(timeout=1)


class Line(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Line(("0.0.0.0", 5001), Phone) as server:
        server.model = Model()
        synth(MENU)
        print("French line ready", flush=True)
        server.serve_forever()
