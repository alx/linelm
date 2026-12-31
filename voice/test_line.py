import io
import socket
import threading
import unittest
from unittest.mock import patch

from games import Call, MENU
from server import Line, Phone, packet


class Games(unittest.TestCase):
    def setUp(self):
        self.c = Call()

    def test_routes(self):
        for i, name in enumerate(("Élise", "une chasse au trésor", "le sas", "radio", "musée", "code secret"), 1):
            for choice in (name, str(i), ("un", "deux", "trois", "quatre", "cinq", "six")[i-1]):
                self.assertEqual(self.c.reply("menu"), MENU)
                first = self.c.reply(choice)
                self.assertEqual(self.c.mode, i)
                self.assertEqual(self.c.reply("répète"), first)

    def test_phone_transcripts(self):
        for phrase, target in [("Je choisis en.", 1), ("Je choisis Sainte.", 5),
                               ("Je vois ici.", 0), ("en", 0), ("sainte", 0),
                               ("Je choisis le numéro six.", 6)]:
            call = Call()
            call.reply(phrase)
            self.assertEqual(call.mode, target)
        self.c.reply("Je vois ici.")
        self.c.reply("6")
        self.assertEqual(self.c.mode, 6)

    def test_sas(self):
        for text in ("trois", "ouvre", "indice", "sauver la vie", "égaliser la pression",
                     "soleil mer lune", "n'ouvre pas"):
            self.c.reply(text)
            self.assertEqual(self.c.mode, 3)
        self.assertIn("Déclic", self.c.reply("Ouvre le sas"))

    def test_elise(self):
        self.c.reply("parler")
        self.assertIn("souhait", self.c.reply("Je voudrais voyager"))
        self.assertEqual(Call().mode, 0)
        self.c.reply("au revoir")
        self.assertTrue(self.c.done)

    def test_hunt(self):
        self.c.reply("2")
        for _, answers, hint in self.c.items:
            self.assertEqual(self.c.reply("indice"), hint)
            self.c.reply(answers.split("|")[0])
        self.assertEqual(self.c.mode, 0)

    def test_radio(self):
        self.c.reply("4")
        self.assertIn("Parasites", self.c.reply("zut"))
        for n in range(2, 6):
            self.c.reply(" ".join(self.c.signal[:n]))
        self.assertEqual(self.c.mode, 0)

    def test_museum(self):
        self.c.reply("5")
        self.assertIn("deux indices", self.c.reply("j'accuse la peintre"))
        self.c.reply("horloge")
        self.c.reply("gardien")
        self.assertIn("Bravo", self.c.reply("j'accuse la peintre"))

    def test_safe(self):
        self.c.reply("six")
        self.c.secret = 9
        self.assertIn("grand", self.c.reply("huit"))
        self.assertIn("petit", self.c.reply("10"))
        self.assertIn("carte", self.c.reply("neuf"))
        self.c.reply("six")
        self.c.secret = 9
        for _ in range(5):
            self.c.reply("1")
        self.assertEqual(self.c.mode, 0)


class Transport(unittest.TestCase):
    def test_truncated(self):
        with self.assertRaises(EOFError):
            packet(io.BytesIO(b"\x10\x01\x40x"))

    @patch("server.synth", return_value=bytes(320))
    def test_call(self, speak):
        class Fake:
            def listen(self, frames, *, menu=False):
                return "au revoir" if next(frames) else ""

        with Line(("127.0.0.1", 0), Phone) as server:
            server.model = Fake()
            thread = threading.Thread(target=server.handle_request)
            thread.start()
            with socket.create_connection(server.server_address, timeout=3) as sock, sock.makefile("rb") as stream:
                sock.sendall(b"\x01\x00\x10" + bytes(16))
                self.assertEqual(packet(stream), (16, bytes(320)))
                self.assertEqual(packet(stream), (16, bytes(320)))
                self.assertEqual(stream.read(3), bytes(3))
                self.assertIn("bientôt", speak.call_args.args[0])
            thread.join()

    def test_interrupt_running_menu(self):
        def prompt(text):
            return b"M" * 64000 if text == MENU else b"E" * 320

        class Fake:
            def listen(self, frames, **kwargs):
                for frame in frames:
                    if isinstance(frame, str):
                        return frame
                return ""

        with patch("server.synth", side_effect=prompt), Line(("127.0.0.1", 0), Phone) as server:
            server.model = Fake()
            threading.Thread(target=server.handle_request).start()
            with socket.create_connection(server.server_address, timeout=1) as sock, sock.makefile("rb") as stream:
                sock.sendall(b"\x01\x00\x10" + bytes(16))
                self.assertEqual(packet(stream)[1][0:1], b"M")
                sock.sendall(b"\x03\x00\x011")
                for _ in range(10):
                    if packet(stream)[1][:1] == b"E":
                        break
                else:
                    self.fail("Key did not interrupt the four-second menu")
                sock.sendall(bytes(3))


class Conversation(unittest.TestCase):
    def test_reflection(self):
        c = Call()
        c.reply("1")
        self.assertIn("Je voudrais partir à Toulouse", c.reply("Je voudrais partir à Toulouse."))
        self.assertIn("je t’entends", c.reply("Tu m'entends ?"))

    def test_flush_at_deadline(self):
        from server import Model
        model = Model.__new__(Model)
        model.obj = model.lang = None
        model.new = lambda *args: 1
        model.free = lambda _: None
        model.finish = lambda _: '[{"type":"commit","words":[{"text":"Bonjour"}]}]'
        self.assertEqual(model.listen([]), "Bonjour")

    @patch("conference.translate", side_effect=lambda t, s, d: d + "-" + t)
    def test_rooms(self, translator):
        from conference import Rooms
        hub = Rooms()
        with hub.join("1234", "fr") as a, hub.join("1234", "en") as b, hub.join("1234", "en") as c, hub.join("4321", "fr") as other:
            hub.publish("1234", a, "bonjour")
            self.assertTrue(a.empty() and other.empty())
            self.assertEqual(b.get_nowait(), "en-bonjour")
            self.assertEqual(c.get_nowait(), "en-bonjour")
            translator.assert_called_once()
            hub.publish("1234", b, "hello")
            self.assertEqual(a.get_nowait(), "fr-hello")
            self.assertTrue(b.empty())
        self.assertFalse(hub.rooms)

    @patch("conference.engine")
    def test_subword_boundaries(self, engine):
        from conference import translate
        from unittest.mock import Mock
        translator = Mock()
        translator.translate_batch.return_value = [Mock(hypotheses=[["▁Je", "▁voudrais▁prendre", "▁le", "▁train", "."]])]
        engine.return_value = Mock(), translator
        self.assertEqual(translate("sample", "en", "fr"), "Je voudrais prendre le train.")


class LiveConference(unittest.TestCase):
    def test_mix_minus_and_cleanup(self):
        from conference import Rooms, SILENCE
        hub = Rooms()
        with hub.join("0001", "fr") as a, hub.join("0001", "fr") as b, hub.join("0002", "en") as other:
            with hub.join("0001", "en") as c:
                hub.relay("0001", a, b"\x01\x00" * 160)
                hub.relay("0001", b, b"\x02\x00" * 160)
                self.assertEqual(hub.mix(a), b"\x02\x00" * 160)
                self.assertEqual(hub.mix(b), b"\x01\x00" * 160)
                self.assertEqual(hub.mix(c), b"\x03\x00" * 160)
                self.assertEqual(hub.mix(other), SILENCE)
                hub.relay("0001", c, b"C" * 320)
            self.assertEqual(hub.mix(a), SILENCE)
            hub.publish("0001", a, "bonjour")
            self.assertTrue(b.empty())

    @patch("server.synth", return_value=bytes(320))
    @patch("server.render", return_value=bytes(320))
    def test_live_before_recognition(self, render, synth):
        from contextlib import ExitStack
        import time

        class Silent:
            def listen(self, frames, **kwargs):
                for frame in frames:
                    if isinstance(frame, str):
                        return frame
                return ""

        with Line(("127.0.0.1", 0), Phone) as server, ExitStack() as stack:
            server.model = Silent()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            peers = []
            for _ in range(2):
                sock = stack.enter_context(socket.create_connection(server.server_address, timeout=2))
                stream = stack.enter_context(sock.makefile("rb"))
                sock.sendall(b"\x01\x00\x10" + bytes(16))
                sock.sendall(b"".join(b"\x03\x00\x01" + bytes([k]) for k in b"711234"))
                for _ in range(3):
                    packet(stream)
                peers.append((sock, stream))
            pcm = b"\x23\x14" * 160
            start = time.monotonic()
            peers[0][0].sendall(b"\x10\x01\x40" + pcm)
            for _ in range(20):
                if packet(peers[1][1])[1] == pcm:
                    break
            else:
                self.fail("Live frame missing while recognizer waited")
            self.assertLess(time.monotonic() - start, 1)
            for _ in range(4):
                self.assertEqual(packet(peers[0][1])[1], bytes(320))
            for sock, _ in peers:
                sock.sendall(b"\x03\x00\x010" + bytes(3))
