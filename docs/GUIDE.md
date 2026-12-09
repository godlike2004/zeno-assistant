# ZENO: full guide

A privacy-first AI desktop assistant for Windows. Say **"Zeno"** or **"Hey Zeno"**, speak a request, and Zeno answers out loud while a cyan HUD pulses with your voice.

- **Brain:** a local Ollama model (free, nothing leaves your PC) or the Claude API.
- **Ears:** speech-to-text runs locally (faster-whisper). Raw audio is never sent or saved.
- **Voice:** natural male voice via edge-tts, with an offline fallback.
- **Hands:** a whitelisted set of tools: apps, web, weather, music, volume, files in one folder, timers, notes, email/WhatsApp drafts, screen and webcam vision.
- **Memory:** remembers facts you ask it to keep, in a local SQLite file.

## Quick start

1. Install **Python 3.11+** (python.org).
2. Pick a brain:
   - **Local (default):** install [Ollama](https://ollama.com), then `ollama pull llama3.1:8b`. Plain `llama3` can't use tools.
   - **Claude:** set `brain.provider: claude` in `config.yaml`, and put your key in `.env` (`ANTHROPIC_API_KEY=...`).
3. Double-click **`run.bat`** (or `./run.sh` on macOS/Linux). On first run it creates `.venv`, asks before installing the dependencies (a few hundred MB), and starts Zeno.
4. In Windows **Settings > Privacy & security > Microphone**, allow microphone access, including for desktop apps.
5. Edit `config.yaml`: set `user.name`, and optionally `location.city`.

Check your setup any time with `run.bat --check`. It lists missing packages, whether Ollama and the model are present, mic permission and more.

The first request after starting is slow (about 40 s on CPU) while the local model loads. After that, replies take a few seconds.

### Run modes

| Command | What you get |
|---|---|
| `run.bat` | HUD window + voice (the default) |
| `run.bat --no-ui` | voice in the terminal |
| `run.bat --text` | typing in the terminal, no microphone |
| `run.bat --no-tts` | don't speak replies |
| `run.bat --check` | health report, then exit |
| `run.bat --config other.yaml` | use a different config |

## Using Zeno

Say "Zeno, ..." followed by your request. If you only say "Zeno", it replies "Yes?" and listens.

| Try saying | What happens |
|---|---|
| "What time is it in Tokyo?" | time zone lookup |
| "Weather in Jaipur" / "daily briefing" | weather, headlines, reminders, notes |
| "Open Notepad" / "close Notepad" | only apps listed in `apps.allowed`; closing asks first |
| "Open YouTube" / "play lo-fi on YouTube" | known sites open directly, others ask first |
| "Set a timer for ten minutes" / "remind me at 6:30 to call mum" | timers and reminders survive restarts |
| "Take a note: buy milk" / "read my notes" | saved in `zeno_workspace/notes.md` |
| "Volume to 30" / "mute" / "brightness up" | system controls |
| "Pause the music" / "next track" | media keys |
| "What's in todo.txt?" | reads files in `zeno_workspace` only |
| "Draft an email to ..." | opens a draft in your mail app; **you** press Send |
| "Remember my favourite music is lo-fi" | saved to local memory |
| "What do you remember about me?" | lists saved facts |
| "Look at my screen" / "look through the camera" | one capture, only on request (see Vision) |
| "Privacy mode on" / "off" | blocks files, clipboard, screen and camera |
| "Chat mode" / "voice mode" | type instead of talk (mic is paused) / back to voice |
| "Forget everything" | wipes conversation history and saved memory, after confirmation |
| "Goodbye" | quits |

### The HUD

- A glowing core: breathes when idle, pulses with your voice while listening, spins while thinking, moves with its voice while speaking.
- Live transcript, CPU / RAM / battery stats.
- **Indicator chips:** MIC, SCREEN and CAMERA light up red whenever that sensor is in use, and PRIVACY lights up when privacy mode is on.
- Buttons: CHAT MODE, PRIVACY, STOP (cuts off speech). Closing the window minimises Zeno to the system tray; the tray menu has show/hide, chat mode, privacy mode and quit.

### Vision

Vision is **manual only**: Zeno never watches your screen or camera in the background.

- It captures one image when you ask, shrinks it, and holds it in memory only. It is never written to disk.
- The SCREEN or CAMERA chip stays lit for the whole capture and analysis.
- If the image would go to Claude, Zeno asks first. The camera always asks first.
- Locally: `ollama pull llava:7b` (about 4.7 GB) keeps images on your PC. Webcam support needs `pip install -r requirements-optional.txt` (OpenCV).
- Privacy mode blocks both.

## What data leaves your PC

This is the complete list. Everything else stays on your machine.

| What | Where it goes | When |
|---|---|---|
| **Your transcribed request**, the last few turns of chat (default 10), remembered facts, and results from tools you triggered | The **brain**: your local Ollama (stays on the PC) **or** the Claude API | Every request. With `brain.provider: ollama` nothing here leaves your PC. |
| **Reply text** (what Zeno says) | Microsoft's edge-tts service, to synthesise the voice | Each spoken reply. Set `tts.engine: offline` to keep speech fully local. |
| **A screenshot or webcam photo** (shrunk JPEG) | The vision model: local Ollama, or Claude if that's your provider | Only when you ask Zeno to look, and Zeno asks first before sending to Claude (always for the camera). |
| **Search terms, city names, URLs** | DuckDuckGo (web search), Open-Meteo (weather), the news feed in `news.feed`, YouTube (music search), and any page you ask Zeno to read | Only when you ask for that tool. |
| **Contents of one file** | The brain | Only when you ask Zeno to read a file in an allowed folder. Blocked in privacy mode. |

### What never leaves your PC

- **Raw audio.** It is transcribed locally by Whisper, then discarded. It is never saved or sent.
- **Wake-word listening.** A tiny local model checks for "Zeno". Nothing is transmitted until you've said it.
- **Your files**, except a file you explicitly ask Zeno to read. There is no read-any-file tool: file tools only see the folders in `files.allowed_folders` (default: just `zeno_workspace`). Always blocked, even inside allowed folders: `.ssh`, `.env`, browser profiles, and password / credential / banking / ID-like names.
- **Clipboard and screenshots**, unless you ask.
- **Your API key.** It lives in `.env` only. It is scrubbed from every log line, including tracebacks.
- **The memory database, logs and audit log.** They stay in `data/` and `logs/`, which are git-ignored.

### Check it yourself

Zeno keeps a local **audit log** at `logs/audit.jsonl` recording the *type and size* (never the content) of everything sent to the brain, for example:

```json
{"ts": "2026-12-09T17:41:19+00:00", "type": "image:screen", "size": 15027, "unit": "bytes", "to": "ollama_local"}
```

`"to"` is `ollama_local` or `claude_api`. Reading `logs/audit.jsonl` shows exactly what a session sent, and where.

## Security model

- **One choke point.** Every tool call passes through a registry that applies privacy mode, confirmations, auditing and untrusted-content handling, whatever the model asks for.
- **Whitelists, not blacklists.** Apps come from `apps.allowed`. Folders come from `files.allowed_folders`. Websites outside `websites.shortcuts` need your confirmation. There is no shell tool, and Zeno cannot run arbitrary commands.
- **Confirmation before anything destructive or outward-facing:** closing apps, opening unknown sites, drafting messages, the camera, and sending a screen image to Claude. Zeno never sends messages itself; it opens a draft and you press Send. Confirm by voice ("yes" / "no") or by typing in chat mode.
- **Untrusted content is data.** Web pages, files, clipboard, news, and text seen on screen are wrapped as untrusted. If any was read during a request, every side-effect tool (open, close, play, remember, look...) asks for confirmation. Zeno tells you when content appears to contain instructions. Web fetches refuse private, loopback and link-local addresses (SSRF protection).
- **Privacy mode** (voice or button) disables file, clipboard, screenshot and camera tools. Say "privacy mode off" to re-enable.
- **Memory refuses secrets.** Passwords, PINs, API keys and ID numbers are never stored.
- **Forget everything** wipes history and the SQLite file (rows are overwritten and the file compacted).

### Known limits

- A local 8B model sometimes words replies oddly after a tool runs (the action itself is correct). Claude is noticeably better at this.
- edge-tts is an online service: the *text of replies* reaches Microsoft unless you switch to `tts.engine: offline`.
- Wake-word detection is keyword spotting with Whisper, so it can false-trigger on similar words. Lower `wake.sensitivity` to reduce that.
- Developed and tested on Windows 11. `run.sh` exists, but volume, brightness, app control and the microphone-permission check are Windows-specific.

## Configuration

Everything is in `config.yaml` (commented). The important parts:

| Setting | Purpose |
|---|---|
| `brain.provider` | `ollama` (local) or `claude` |
| `ollama.model`, `claude.model` | which model to use |
| `wake.phrases`, `wake.sensitivity` | wake words and how eagerly they trigger |
| `stt.model` | Whisper size (`base.en` is a good default; `small.en` is more accurate and slower) |
| `tts.engine`, `tts.voice` | `edge` (natural) or `offline`; any edge-tts voice name |
| `files.allowed_folders` | the only folders file tools can read |
| `apps.allowed` | apps Zeno may open and close (name: executable) |
| `websites.shortcuts` | sites that open without asking |
| `vision.*` | enable vision, choose provider and local model |
| `memory.persistent` | turn the SQLite memory off entirely |
| `privacy.audit_log`, `logging.*` | log locations and level |

## Project layout

```
main.py            entry point and run modes
run.bat / run.sh   one-command launchers (create .venv, install, run)
config.yaml        all settings        .env  API key (git-ignored)
core/              brain, audio, STT, wake word, TTS, memory store, vision, privacy, audit, doctor
tools/             registry (the choke point) + apps, web, media, system, files, productivity, comms, memory, vision
ui/                console UI and the PyQt6 HUD
tests/             unit and integration tests
docs/              demo script
```

## Development

```
.venv\Scripts\python -m unittest discover -s tests -t .
```

Tests use fakes for the model, network, camera and microphone, so they need no API key, Ollama or hardware.

## Troubleshooting

| Problem | Fix |
|---|---|
| `run.bat --check` shows problems | follow the message on each line |
| Zeno doesn't hear me | Windows Settings > Privacy & security > Microphone: allow access (and "desktop apps"); check the right input device is default |
| Zeno mishears "Zeno" | raise `wake.sensitivity` slightly, or use `stt.model: small.en` |
| "I can't reach Ollama" | start Ollama (`ollama serve`) and make sure the model is pulled |
| First answer takes ~40 s | the local model is loading; later answers are quick |
| Weather says no city | set `location.city`, or say "remember my home city is ..." |
| Vision says no model | `ollama pull llava:7b` (or use `brain.provider: claude`) |
| Camera says OpenCV missing | `pip install -r requirements-optional.txt` |
| Something crashed | see `logs/zeno.log` (it never records your speech, Zeno's replies, audio or API keys) |

A scripted walkthrough for recording a demo GIF is in [docs/demo_script.md](demo_script.md).
