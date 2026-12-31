# LineLM · La ligne des curiosités

Dial **5001** from a registered SIP client. Press a key during the greeting or wait for it to finish and say **« Je choisis le numéro trois »** or press **3**. Each call has its own game state. Say **« menu »** or press **0** to switch, **« répète »** to hear the last prompt and **« au revoir »** to hang up.

| Key | Service | How to play |
|---|---|---|
| 1 | Élise | A scripted conversation partner. Try « Je voudrais partir sur la Lune ». |
| 2 | Chasse au trésor | Spot three household objects. Name each or say « trouvé », « indice » or « passe ». No camera. |
| 3 | Le sas de Nacre | Resolve a ship computer's conflicting rules, repair the pressure balance and pass a reverse-order challenge. Say « indice » if stuck. |
| 4 | Radio fantôme | Reconstruct an increasingly long string of words from a lost station. |
| 5 | Le musée invisible | Check alibis against a stopped clock. Gather two clues and accuse a suspect. |
| 6 | Code secret | Crack a random number from 1 to 16 in five guesses. |
| 7 | Conférence traduite | Enter a private room and hear French or English speech in your chosen language. |

Keypad input interrupts prompts. Élise repeats the transcript before asking a scripted follow-up. Say « répète » to hear it again. Play by speaking between prompts. The line ends after three silent turns or about 15 minutes. A treasure hunt allows 60 seconds per answer. Other turns allow 20 seconds. Conference calls ignore silent turns. Short isolated words can be harder to recognize than a sentence.

## Install on lamai270

Requires x86-64 Linux, Docker Engine with BuildKit and recent Compose v2 with --wait, Python 3, OpenSSL and a connected Tailscale client. The first build downloads source, models and images. No API keys, GPU, cloud inference, subscription or external telephone service are required.

~~~sh
git clone https://github.com/alx/linelm.git
cd linelm
bash deploy.sh
cat private/password
~~~

Keep that password local. On another device on your tailnet, register a SIP softphone with the IPv4 printed by the script as server, TCP port 5060, username and authentication ID 1000, and the generated password. Use G.711 and RFC 4733 keypad tones. Turn off silence suppression if available. Dial 5001. Test « Je choisis deux », « passe », « menu », then « au revoir ». If there is no sound, check tailnet access to UDP 10000–10050 and the advertised IP.

Use a trusted private network only. Tailscale supplies encryption. For a LAN without Tailscale, run LINE_IP=192.168.1.20 bash deploy.sh with the actual private IPv4 of the host. Plain SIP and RTP are unencrypted on that LAN. Do not forward these ports to the internet. This is a private extension. For an existing public number, configure your provider or PBX to route inbound calls to this extension over a private connection. Carrier charges may apply. No public number or outgoing route is provisioned.

## Operations

~~~sh
docker compose --env-file private/compose.env ps
docker compose --env-file private/compose.env logs --tail=60
docker compose --env-file private/compose.env exec voice python smoke.py
docker compose --env-file private/compose.env down
~~~

For updates, pull with git pull --ff-only and rerun bash deploy.sh between calls. It recreates containers and retains the password. Private configuration is ignored by Git. The build runs unit tests and a network-isolated synthetic French speech check, failing if no choice routes correctly. A partial score below five prints a warning. CI runs a separate strict check requiring five of six correct routes and originates an internal test call. For a text-only preview, run python3 voice/games.py. Run tests with Python 3.12 from voice using python -m unittest.

## Design and credits

This is a source-level adaptation of [avr-infra at 93f608e](https://github.com/agentvoiceresponse/avr-infra/tree/93f608ef6b9ddb1baed6772a7130682cfc81896e). It retains AVR's Asterisk image, PJSIP and AudioSocket design, with an adapted local Compose stack and dialplan. The upstream MIT notice is in LICENSE.md. The GitHub repository was initialized separately. The AVR dashboard, cloud adapters, example passwords and exposed management ports are omitted.

The voice process runs on an internal Docker network only. It reads 8 kHz mono PCM, resamples to 16 kHz, uses the [TinyASR French/German model](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84) in French with Silero speech detection, passes final words to Python rules, and speaks through [Piper](https://github.com/OHF-Voice/piper1-gpl) and [SIWIS medium](https://huggingface.co/rhasspy/piper-voices/blob/main/fr/fr_FR/siwis/medium/MODEL_CARD). TinyASR includes Apache-2.0 models and credits Silero (MIT). The voice uses the [SIWIS French Speech Synthesis Database](https://datashare.is.ed.ac.uk/handle/10283/2353) under CC BY 4.0. Dependencies retain their own licenses. Model hashes and source revision are in voice/Dockerfile.

The bot keeps audio and transcripts in memory only. Asterisk can log call metadata. ONNX Runtime telemetry is disabled. Menu audio and other scripted responses are cached in memory. There is no generative model or connection to physical locks.

## More game ideas

* **Le standard de 1927** — connect callers using clues from voices and a changing switchboard directory.
* **Minuit à Matabiau** — reconcile three contradictory announcements to catch a phantom train from Toulouse.
* **Le mot interdit** — explain an object without using any of three forbidden words. The line counts slips.

## Translated calls on extension 5001

Each person calls 5001 on their own phone. Press **7**, then **1** for French or **2** for English, then the same four digits on each phone. For example, 710357 and 720357 join room 0357. Press **0** after joining to leave. Choose the language you speak and want translations in. Everyone in the room hears your microphone live, including background sounds. Use the RFC 4733 keypad setting in your softphone.

A room exists only while occupied. Share a fresh code privately. Anyone with line access who knows or guesses the code can join. This is for trusted users. The shared SIP account allows four registered contacts. After the microphone announcement, each listener receives a live mix of all other callers, excluding their own audio. Use headphones to prevent acoustic echo. Other-language listeners also receive a spoken translation after each phrase. Live voices take priority and pause translated playback when someone starts speaking. Same-language peers hear only the original. Press 0 to leave before having a private conversation. There is no recording or replay history. Slow listeners can miss turns if eight are already queued. Translation is approximate and latency depends on CPU load. Calls remain subject to the 15 minute limit.

The build adds TinyASR en-ru-uk, [Piper Lessac medium](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium) and both French–English [Argos Translate packages](https://github.com/argosopentech/argospm-index) v1.9, served with SentencePiece and CTranslate2 on CPU. OPUS-MT models by Jörg Tiedemann and Santhosh Thottingal (2020), CC BY 4.0. No external API or paid account. Run the synthetic bilingual G.711 test with docker compose --env-file private/compose.env exec voice python smoke.py --strict.
