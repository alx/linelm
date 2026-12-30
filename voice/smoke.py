"""French speech loopback inside the isolated voice container."""
import sys

from games import Call
from server import Model, synth

model = Model()
passed = 0
for i, word in enumerate("un deux trois quatre cinq six".split(), 1):
    audio = bytes(8000) + synth("Je choisis le numéro " + word) + bytes(64000)
    words = model.listen((audio[j:j+320] for j in range(0, len(audio), 320)), menu=True)
    call = Call()
    call.reply(words)
    passed += call.mode == i
    print(i, "=>", words, "=>", call.mode)
print(f"French synthetic menu accuracy: {passed}/6")
if not passed:
    raise RuntimeError("No synthetic speech reached the correct service")
if passed < 5:
    message = "Low synthetic accuracy. Try service names or keypad selection."
    if "--strict" in sys.argv:
        raise RuntimeError(message)
    print("WARNING:", message)
