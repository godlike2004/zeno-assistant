<div align="center">

<img src="docs/images/zeno-banner.png" alt="ZENO: a privacy-first voice assistant for Windows" width="100%">

# ⚡ ZENO

### A privacy-first voice assistant for Windows

Say **"Hey Zeno"**. It listens, thinks, acts and talks back, while a glowing HUD pulses with your voice.

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4?logo=windows&logoColor=white)
![Brain](https://img.shields.io/badge/brain-Ollama%20%7C%20Claude-00C2FF)
![Privacy](https://img.shields.io/badge/privacy-local--first-2ea44f)
![Tests](https://img.shields.io/badge/tests-87%20passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

<img src="docs/images/hud-processing.png" alt="ZENO HUD while processing a request" width="820">

<!-- Record the demo (see docs/demo_script.md), save it as docs/demo.gif, then uncomment: -->
<!-- ![ZENO demo](docs/demo.gif) -->

</div>

---

## ✨ Why ZENO?

Most voice assistants send your life to the cloud. ZENO is built the other way round.

| | |
|---|---|
| 🔒 **Local-first** | Speech-to-text runs on your PC. Raw audio is never sent or saved. With a local Ollama model, nothing you say leaves your machine. |
| 🧠 **Your choice of brain** | A free local model through **Ollama**, or the **Claude API** for stronger replies. Switch with one line in `config.yaml`. |
| 🛡️ **Safe by design** | Whitelisted apps and folders, confirmation before risky actions, no shell access, and defences against prompt injection. |
| 🎛️ **Looks the part** | A custom-painted PyQt6 HUD with an audio-reactive core, live transcript, system stats and sensor indicators. |
| 🔍 **Auditable** | A local audit log records the type, size and destination of everything sent to the brain, never the content. |

## 🖼️ Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/hud-mic-active.png" alt="ZENO standby with the MIC indicator lit"><br>
      <sub><b>Live transcript and sensor indicators.</b> The MIC chip lights up whenever the microphone is in use.</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/hud-chat-mode.png" alt="ZENO in chat mode with a typed question"><br>
      <sub><b>Chat mode.</b> Type instead of talk. The microphone is paused.</sub>
    </td>
  </tr>
</table>

## 🧩 How it works

```mermaid
flowchart LR
    A["🎙️ Wake word<br/>'Zeno' (local)"] --> B["📝 Speech-to-text<br/>faster-whisper (local)"]
    B --> C["🧠 Brain<br/>Ollama or Claude"]
    C --> D["🛠️ Tool registry<br/>privacy, confirmation, audit"]
    D --> C
    C --> E["🔊 Text-to-speech<br/>edge-tts or offline"]
    E --> F["💠 HUD"]
```

Replies stream sentence by sentence, so ZENO starts speaking before the full answer is ready.

## 🗣️ What can it do?

| Try saying | What happens |
|---|---|
| "What time is it in Tokyo?" | Time zone lookup |
| "Weather in Jaipur" / "Daily briefing" | Weather, headlines, reminders and notes |
| "Open Notepad" | Opens whitelisted apps only |
| "Play lo-fi on YouTube" | Opens YouTube and plays the result |
| "Set a timer for ten minutes" | Timers and reminders that survive restarts |
| "Take a note: buy milk" | Saved to `zeno_workspace/notes.md` |
| "Volume to 30" / "Pause the music" | System volume, brightness and media keys |
| "What's in todo.txt?" | Reads files in allowed folders only |
| "Draft an email to ..." | Opens a draft in your mail app. **You** press Send |
| "Remember my favourite music is lo-fi" | Saved to local memory |
| "Look at my screen" | One capture, only when you ask |
| "Privacy mode on" | Blocks files, clipboard, screen and camera |
| "Forget everything" | Wipes history and memory after confirmation |

**28 tools** in total, all registered in [`tools/`](tools). See the [full guide](docs/GUIDE.md) for every command.

## 🚀 Quick start

**1. Install Python 3.11+** from [python.org](https://www.python.org/downloads/).

**2. Pick a brain**

- **Local and free (default):** install [Ollama](https://ollama.com), then run:
  ```
  ollama pull llama3.1:8b
  ```
- **Claude:** set `brain.provider: claude` in `config.yaml`, copy `.env.example` to `.env`, and add your `ANTHROPIC_API_KEY`.

**3. Run it**

```
run.bat
```

On first run it creates a virtual environment, asks before installing dependencies, and starts ZENO.

**4. Allow the microphone:** Windows Settings → Privacy & security → Microphone (including for desktop apps).

**5. Make it yours:** edit `config.yaml` to set `user.name` and `location.city`.

Check your setup any time with `run.bat --check`.

> ⏱️ The first request takes about 40 seconds while the local model loads. After that, replies take a few seconds.

<details>
<summary><b>Run modes</b></summary>

| Command | What you get |
|---|---|
| `run.bat` | HUD window and voice (default) |
| `run.bat --no-ui` | Voice in the terminal |
| `run.bat --text` | Typing in the terminal, no microphone |
| `run.bat --no-tts` | Don't speak replies |
| `run.bat --check` | Health report, then exit |
| `run.bat --config other.yaml` | Use a different config |

</details>

## 🔐 What leaves your PC

| What | Where it goes | When |
|---|---|---|
| Your request, recent chat, remembered facts, tool results | Your **local Ollama** (stays on the PC) **or** the Claude API | Every request. With Ollama, nothing here leaves your PC. |
| Reply text | Microsoft's edge-tts service | Each spoken reply. Set `tts.engine: offline` to keep speech fully local. |
| A screenshot or webcam photo | The vision model: local, or Claude if that's your brain | Only when you ask, and ZENO asks first before sending to Claude. |
| Search terms, city names, URLs | DuckDuckGo, Open-Meteo, the news feed, YouTube | Only when you use that tool. |

**Never leaves your PC:** raw audio, wake-word listening, your files (except one you ask ZENO to read), clipboard and screenshots (unless you ask), your API key, and the memory database and logs.

Verify it yourself. `logs/audit.jsonl` records every send:

```json
{"ts": "2026-12-09T17:41:19+00:00", "type": "image:screen", "size": 15027, "unit": "bytes", "to": "ollama_local"}
```

## 🛡️ Security by design

- **One choke point.** Every tool call goes through a single registry that applies privacy mode, confirmations and auditing, whatever the model asks for.
- **Whitelists, not blacklists.** Apps, folders and sites come from `config.yaml`. There is no shell tool.
- **Confirmation first** for anything destructive or outward-facing. ZENO never sends a message itself; it opens a draft.
- **Prompt-injection defence.** Web pages, files, clipboard and on-screen text are treated as untrusted data. After reading any of it, every side-effect tool asks you first.
- **Safe file access.** Paths are checked against symlinks and `..`. `.ssh`, `.env`, browser profiles and password, banking and ID-like names are always blocked.
- **Safe web access.** Fetches refuse private, loopback and link-local addresses.
- **Secrets stay secret.** The API key is scrubbed from logs, and memory refuses passwords, PINs, keys and ID numbers.
- **Visible sensors.** MIC, SCREEN and CAMERA chips light up in the HUD whenever a sensor is in use.

## ⚙️ Configuration

Everything lives in the commented [`config.yaml`](config.yaml).

| Setting | Purpose |
|---|---|
| `brain.provider` | `ollama` (local) or `claude` |
| `wake.phrases`, `wake.sensitivity` | Wake words and how eagerly they trigger |
| `stt.model` | Whisper size (`base.en` default, `small.en` is more accurate) |
| `tts.engine`, `tts.voice` | `edge` (natural) or `offline` |
| `files.allowed_folders` | The only folders file tools can read |
| `apps.allowed` | Apps ZENO may open and close |
| `vision.*` | Vision provider and local model |
| `memory.persistent` | Turn local memory on or off |

## 🗂️ Project structure

```
main.py            entry point and run modes
run.bat / run.sh   one-command launchers
config.yaml        all settings
core/              brain, audio, STT, wake word, TTS, memory, vision, privacy, audit, doctor
tools/             the registry plus apps, web, media, system, files, productivity, comms, memory, vision
ui/                console UI and the PyQt6 HUD
tests/             unit and integration tests
docs/              full guide and demo script
```

## 🧪 Tests

```
.venv\Scripts\python -m unittest discover -s tests -t .
```

87 tests use fakes for the model, network, camera and microphone, so they need no API key, Ollama or hardware.

## ⚠️ Known limitations

- Wake-word detection is keyword spotting, so it can trigger on similar-sounding words. Lower `wake.sensitivity` to reduce this.
- A local 8B model sometimes words replies oddly after running a tool. The action is correct, and Claude is better at this.
- Tested on Windows 11. Volume, brightness, app control and the microphone check are Windows-specific, and `run.sh` is untested.
- edge-tts is an online service. Use `tts.engine: offline` for fully local speech.

## 📚 More docs

- [Full guide](docs/GUIDE.md): every command, the HUD, vision, troubleshooting
- [Demo script](docs/demo_script.md): record your own demo GIF

## 🤝 Contributing

Issues and pull requests are welcome. Please run the test suite before opening a PR, and never commit `.env`, `data/`, `logs/` or `zeno_workspace/`.

## 📄 License

Released under the [MIT License](LICENSE).

<div align="center">

Built by **Harshit Singh Rathore** ([@godlike2004](https://github.com/godlike2004))

</div>
