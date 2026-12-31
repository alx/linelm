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

if "--strict" in sys.argv:
    from conference import translate
    from server import english, render
    import audioop

    for source, target, recognizer, phrase, keyword in [
        ("fr", "en", model, "Je voudrais prendre le train pour Paris.", "paris"),
        ("en", "fr", english(), "I would like to take the train to Paris.", "paris"),
    ]:
        pcm = render(phrase, source)
        # Simulate SIP G.711 rather than feeding studio PCM to the recognizer.
        pcm = audioop.ulaw2lin(audioop.lin2ulaw(pcm, 2), 2)
        pcm = bytes(8000) + pcm + bytes(64000)
        heard = recognizer.listen(pcm[i:i+320] for i in range(0, len(pcm), 320))
        if not heard:
            raise RuntimeError("Empty telephone transcription " + source)
        if source == "fr":
            elise = Call()
            elise.reply("1")
            assert heard.strip(" .!?") in elise.reply(heard)
        spoken = translate(heard, source, target)
        print(source, heard, target, spoken)
        if not spoken or "▁" in spoken or spoken == heard or not render(spoken, target):
            raise RuntimeError("Speech translation failed")
        if keyword not in translate(phrase, source, target).lower():
            raise RuntimeError("Lost destination in translation")
