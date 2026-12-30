"""French speech loopback inside the isolated voice container."""
from games import Call
from server import Model, synth

model = Model()
passed = 0
for i, word in enumerate("un deux trois quatre cinq six".split(), 1):
    audio = bytes(8000) + synth("Je choisis " + word) + bytes(64000)
    words = model.listen(audio[j:j+320] for j in range(0, len(audio), 320))
    call = Call()
    call.reply(words)
    passed += call.mode == i
    print(i, "=>", words, "=>", call.mode)
if passed < 5:
    raise RuntimeError(f"Only {passed}/6 synthetic menu choices routed correctly")
