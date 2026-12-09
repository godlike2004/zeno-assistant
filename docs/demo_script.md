# Demo GIF script

A 45–60 second screen recording that shows the HUD, voice, tools and the privacy story. Target: a GIF under 10 MB, 960 px wide, 12–15 fps.

## Setup (before recording)

1. `run.bat --check` shows no failures. Set `location.city` (or have remembered a home city).
2. Warm the model so there is no 40 s wait: start Zeno, say "Zeno, hello", and wait for the reply.
3. Put `zeno_workspace/todo.txt` in place with two or three lines ("call mum", "buy milk", "finish report").
4. Close Notepad. Set the system volume to about 40%. Use a quiet room and a Do Not Disturb status.
5. Leave only the Zeno HUD (right side) and the desktop (left) visible; keep Notepad's icon reachable.
6. Open `logs/audit.jsonl` in an editor tab, ready to show at the end.
7. Recorder: [ScreenToGif](https://www.screentogif.com/) (Windows) or `ffmpeg`. Record the HUD and the desktop with system audio if you want a video, but a GIF is silent, so the on-screen transcript carries the story.

## Shot list

| # | Time | You say | What the viewer sees | Why |
|---|---|---|---|---|
| 1 | 0–4 s | "Zeno." then "What time is it in Tokyo?" | Core pulses with your voice, transcript streams in, answer appears | Wake word, local STT, live transcript |
| 2 | 4–12 s | "Zeno, what's the weather?" | Core spins while thinking, then moves as Zeno speaks | Tools plus the audio-reactive core |
| 3 | 12–20 s | "Zeno, open Notepad." | Notepad opens | Whitelisted app control |
| 4 | 20–28 s | "Zeno, what's in my todo file?" | Zeno reads the three items | Folder-whitelisted file access |
| 5 | 28–36 s | "Zeno, remember that my favourite music is lo-fi." then "What do you remember about me?" | Zeno confirms, then recalls it | Persistent memory |
| 6 | 36–46 s | "Zeno, look at my screen." | A confirmation question (if using Claude) or the SCREEN chip lighting red, then a description | Vision with a visible indicator |
| 7 | 46–52 s | "Zeno, privacy mode on." then "Look at my screen." | PRIVACY chip turns amber; Zeno refuses to look | Privacy mode |
| 8 | 52–60 s | (switch to the editor tab) | `logs/audit.jsonl` lines such as `"type": "image:screen", "size": 15027, "unit": "bytes"` | Sizes only, never contents, and where each send went |

Optional closing beat (3 s): say "Zeno, forget everything", answer "yes", and let the confirmation show.

## Tips

- If a take goes wrong, press STOP in the HUD, and retake that shot. You can cut the GIF between beats.
- To avoid a wake-word miss on camera, say "Hey Zeno" with a short pause before the request.
- Keep replies short for the GIF: the system prompt already asks for one to three sentences.
- Do not record any real personal data. The demo uses only the todo file and the remembered music preference.

## Making the GIF

With ffmpeg, from a recorded `demo.mp4`:

```
ffmpeg -i demo.mp4 -vf "fps=14,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" demo.gif
```

Save it as `docs/demo.gif` and embed it at the top of the README with `![ZENO demo](docs/demo.gif)`.
