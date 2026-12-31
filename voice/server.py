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
from conference import rooms


class Model:
    def __init__(self, language="fr"):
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
        self.finish = bind("session_finish", string, ptr)
        self.free = bind("session_free", None, ptr)
        error = c.create_string_buffer(512)
        self.lang = language.encode()
        path = b"fr-de.tzf" if language == "fr" else b"en-ru-uk.tzf"
        self.obj = load(path, b"silero_vad.onnx", error, len(error))
        if not self.obj:
            raise RuntimeError(error.value)

    def listen(self, frames, *, menu=False):
        error = c.create_string_buffer(512)
        session = self.new(self.obj, self.lang, None, 4, 1, error, len(error))
        if not session:
            raise RuntimeError(error.value)
        state, words = None, []
        try:
            if menu:
                self.context(session, "Élise chasse au trésor sas radio fantôme musée code secret conférence traduction".encode(),
                             "Je choisis le numéro un deux trois quatre cinq six sept".encode(), None, 1.5)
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
            for event in json.loads(self.finish(session)):
                if event["type"] == "commit":
                    words.extend(w["text"] for w in event["words"])
            return " ".join(words)
        finally:
            self.free(session)


speech_lock = threading.Lock()


@functools.lru_cache(maxsize=1)
def english():
    return Model("en")


@functools.lru_cache(maxsize=2)
def voice(lang):
    import onnxruntime
    onnxruntime.disable_telemetry_events()
    from piper import PiperVoice
    return PiperVoice.load("siwis.onnx" if lang == "fr" else "en.onnx")


@functools.lru_cache(maxsize=48)
def synth(text):
    return render(text)


def render(text, lang="fr"):
    with speech_lock:
        audio = bytearray()
        for chunk in voice(lang).synthesize(text):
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
                if kind == 3 and len(data) == 1 and data.isdigit():
                    self.keys.put_nowait(data.decode("ascii"))
                if self.listening.is_set() and kind == 16 and data and len(data) % 2 == 0:
                    self.frames.put_nowait(data)
        except (EOFError, OSError, queue.Full):
            self.closed.set()

    def incoming(self, seconds, inbox=None):
        quiet_since = 0
        yield bytes(8000)  # quiet lead-in for Silero
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not self.closed.is_set():
            try:
                if not self.keys.empty():
                    yield self.keys.get_nowait()
                    return
                if inbox is not None and not inbox.empty() and time.monotonic() - quiet_since > 1.5:
                    return
                frame = self.frames.get(timeout=0.1)
                if audioop.rms(frame, 2) > 400:
                    quiet_since = time.monotonic()
                yield frame
            except queue.Empty:
                yield bytes(1600)  # advance pause detection during silence suppression

    def keepalive(self):
        # Asterisk ends an idle AudioSocket after two seconds, even during TTS.
        try:
            while not self.closed.wait(0.7):
                with self.send_lock:
                    if not self.playing:
                        self.request.sendall(b"\x10\x01\x40" + bytes(320))
        except OSError:
            self.closed.set()

    def say(self, text, lang="fr", private=False):
        if not self.keys.empty():
            return
        audio = render(text, lang) if private or lang != "fr" else synth(text)
        with self.send_lock:
            self.playing = True
        start = time.monotonic()
        for i in range(0, len(audio), 320):
            if self.closed.wait(max(0, start + i / 16000 - time.monotonic())):
                raise EOFError
            if not self.keys.empty():
                break
            self.request.sendall(b"\x10\x01\x40" + audio[i:i+320].ljust(320, b"\0"))

        with self.send_lock:
            self.playing = False

    def digit(self):
        end = time.monotonic() + 30
        while not self.closed.is_set() and time.monotonic() < end:
            try:
                return self.keys.get(timeout=0.25)
            except queue.Empty:
                pass
        raise EOFError

    def listen(self, model, seconds, menu=False, inbox=None):
        if not self.keys.empty():
            return self.keys.get_nowait()
        while not self.frames.empty():
            self.frames.get_nowait()
        self.listening.set()
        try:
            return model.listen(self.incoming(seconds, inbox), menu=menu)
        finally:
            self.listening.clear()

    def conference(self, deadline):
        self.say("For English, press two.", "en")
        choice = self.digit()
        if choice not in ("1", "2"):
            return
        fr = choice == "1"
        lang = "fr" if fr else "en"
        self.say("Tape les quatre chiffres de la salle." if fr else
                 "Enter the four digit room number.", lang)
        code = "".join(self.digit() for _ in range(4))
        model = self.server.model if fr else english()
        with rooms.join(code, lang) as inbox:
            self.say("Tu es dans la salle. Parlez à tour de rôle. Zéro pour sortir." if fr else
                     "You joined the room. Take turns speaking. Press zero to leave.", lang)
            while time.monotonic() < deadline and not self.closed.is_set():
                if not self.keys.empty():
                    if self.keys.get_nowait() == "0":
                        return
                    continue
                if not inbox.empty():
                    self.say(inbox.get_nowait(), lang, private=True)
                    continue
                text = self.listen(model, 20, inbox=inbox)
                if text == "0" or self.closed.is_set():
                    return
                if text and not (len(text) == 1 and text.isdigit()):
                    rooms.publish(code, inbox, text)

    def handle(self):
        self.request.settimeout(90)
        self.closed, self.listening = threading.Event(), threading.Event()
        self.frames = queue.Queue(250)
        self.keys = queue.Queue(32)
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
                text = self.listen(self.server.model, 60 if call.mode == 2 else 20, menu=call.mode == 0)
                if self.closed.is_set():
                    break
                misses = 0 if text else misses + 1
                if misses >= 3:
                    break
                response = call.reply(text) if text else "Je ne t'entends pas. Réessaie après le message."
                if call.mode == 1 and call.step:
                    self.say(response, private=True)
                else:
                    self.say(response)
                if call.mode == 7:
                    self.conference(deadline)
                    if self.closed.is_set():
                        break
                    self.say(call.reply("menu"))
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
