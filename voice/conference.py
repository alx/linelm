"""Live 8 kHz mix-minus audio, plus translated turns for other languages."""
import audioop
import functools
import queue
import threading
from contextlib import contextmanager


FRAME = 320  # 20 ms of signed 16-bit mono at 8 kHz
SILENCE = bytes(FRAME)


class Member(queue.Queue):
    def __init__(self):
        super().__init__(maxsize=8)
        self.sources = {}

    def feed(self, speaker, pcm):
        # Keep at most 120 ms per source. Never delay other calls for a slow socket.
        buf = self.sources.setdefault(speaker, bytearray())
        buf.extend(pcm)
        if len(buf) > 6 * FRAME:
            del buf[:-6 * FRAME]

    def mix(self):
        mixed = SILENCE
        for buf in self.sources.values():
            if buf:
                mixed = audioop.add(mixed, bytes(buf[:FRAME]).ljust(FRAME, b"\0"), 2)
                del buf[:FRAME]
        return mixed


@functools.lru_cache(maxsize=2)
def engine(source, target):
    import ctranslate2
    import sentencepiece
    path = f"translate-{source}_{target}-1_9"
    tokenizer = sentencepiece.SentencePieceProcessor(model_file=path + "/sentencepiece.model")
    translator = ctranslate2.Translator(path + "/model", device="cpu", compute_type="int8",
                                       inter_threads=1, intra_threads=2)
    return tokenizer, translator


def translate(text, source, target):
    if source == target:
        return text
    tokenizer, translator = engine(source, target)
    tokens = tokenizer.encode(text, out_type=str)
    result = translator.translate_batch([tokens], beam_size=2, max_decoding_length=160)
    # OPUS can emit pieces outside the tokenizer vocabulary, including word markers.
    return "".join(result[0].hypotheses[0]).replace("▁", " ").strip()


class Rooms:
    def __init__(self):
        self.lock = threading.Lock()
        self.rooms = {}

    @contextmanager
    def join(self, code, language):
        inbox = Member()
        with self.lock:
            self.rooms.setdefault(code, {})[inbox] = language
        try:
            yield inbox
        finally:
            with self.lock:
                del self.rooms[code][inbox]
                for peer in self.rooms[code]:
                    peer.sources.pop(inbox, None)
                if not self.rooms[code]:
                    del self.rooms[code]

    def relay(self, code, sender, pcm):
        with self.lock:
            peers = self.rooms.get(code, {})
            if sender in peers:
                for peer in peers:
                    if peer is not sender:
                        peer.feed(sender, pcm)

    def mix(self, listener):
        with self.lock:
            return listener.mix()

    def publish(self, code, sender, text):
        with self.lock:
            peers = self.rooms[code].copy()
        source = peers.pop(sender)
        for target in set(peers.values()) - {source}:
            message = translate(text, source, target)
            if not message:
                continue
            for inbox, lang in peers.items():
                if lang == target:
                    try:
                        inbox.put_nowait(message)
                    except queue.Full:
                        continue  # never block another caller on a slow listener


rooms = Rooms()
