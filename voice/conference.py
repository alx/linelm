"""Private in-process rooms. Only current peers receive each completed turn."""
import functools
import queue
import threading
from contextlib import contextmanager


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
        inbox = queue.Queue(maxsize=8)
        with self.lock:
            self.rooms.setdefault(code, {})[inbox] = language
        try:
            yield inbox
        finally:
            with self.lock:
                del self.rooms[code][inbox]
                if not self.rooms[code]:
                    del self.rooms[code]

    def publish(self, code, sender, text):
        with self.lock:
            peers = self.rooms[code].copy()
        source = peers.pop(sender)
        for target in set(peers.values()):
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
