# Lecture Miner

**Drop in any lecture video. Get the slides, notes and transcript.** On your own Windows laptop or Mac, free.

Made by a surgeon for medical lectures. It works on any video with clear English speech.

### [Download for Windows](https://github.com/drpiyushENT/lecture-miner/releases/latest) · [Download for Mac](https://github.com/drpiyushENT/lecture-miner/releases/tag/mac-1.0)

![Notes made from a short ENT lecture](docs/notes.jpg)

## What it does

- **One step.** Drop in a video and press Download. You get one PDF with slides, notes and transcript.
- **Every note has a time.** Click a line and hear the speaker say it.
- **It keeps the pictures.** Slides, scans and operative views are pulled out of the video.
- **It asks instead of guessing.** Several speech models can listen to the same words. Where they disagree on a term, a number, a side or a "not", you decide.
- **Your choice of AI for the notes.** A free one on your laptop through Ollama, your own Claude, OpenAI or Gemini key, or none.
- **One library.** Search every lecture at once. Export to PDF, web page, ZIP, Markdown, Anki or subtitles.

![The AI doubts a word in the transcript, so the app asks](docs/question.jpg)

## Install on Windows

1. Open the [latest release](https://github.com/drpiyushENT/lecture-miner/releases/latest) and download `Lecture-Miner-Setup-….exe`.
2. Open it. The first start downloads about 300 MB, then asks which speech engines and which AI you want.

The installer is not signed, so Windows may warn you. If Windows or your hospital IT blocks it, leave it blocked.

## Install on a Mac

Needs an Apple chip (M1 or newer) and macOS 15 or newer. Intel Macs are not supported.

1. Download [`Lecture-Miner-1.0-Mac.dmg`](https://github.com/drpiyushENT/lecture-miner/releases/download/mac-1.0/Lecture-Miner-1.0-Mac.dmg), open it, and drag Lecture Miner onto Applications.
2. Open it. Your Mac will say it could not verify the app, because it is free and not registered with Apple. Press **Done**.
3. Go to **System Settings > Privacy & Security**, scroll down, and press **Open Anyway**. You do this once. If a hospital or university manages your Mac and blocks it, leave it blocked.
4. The first start downloads about 300 MB, then asks which speech engines and which AI you want.

The Mac version is new. It has been tested on GitHub's Macs, not yet on anyone's own MacBook. [Tell us](https://github.com/drpiyushENT/lecture-miner/issues) how it goes.

**More:** [User guide](docs/GUIDE.md) · [Privacy](PRIVACY.md) · [Helping out](CONTRIBUTING.md)

## Know before you use it

- It is a study aid, not a medical device. It makes mistakes. Check every number, side and dose against the recording.
- Accuracy on real medical lectures has not been measured. In a small test on 200 clips of Indian lecturers, the main speech model got 16% of words wrong and the second one 12%.
- Do not load recordings that identify a patient unless you have consent.
- Lectures belong to their teachers. Ask before you share their slides or clips. The app does not download videos.
- Audio and video stay on your laptop. If you choose a cloud AI, only the transcript and slide text are sent, with your own key.

## Source

- `app/` is the whole program (Python and one HTML page). `app/README.md` has the notes for each version.
- `installer/` is the small Windows installer (Go). `mac/` is the small Mac app that starts the program (Swift).
- Every change is tested on a Windows computer at GitHub, which also builds the installer, and on Macs with macOS 15 and 26. See `.github/workflows`.

Licence: GNU GPL v3. Third-party parts are listed in `app/NOTICE.txt`.
The pictures and the demo lecture were made for this project (original script and drawings, computer voice): CC BY 4.0, Dr Piyush.

Copyright (C) 2026 Dr Piyush. Product names belong to their owners and only say what the app works with. This is an independent project, not connected with or approved by any of them.

Built by Dr Piyush, ENT surgeon ([@drpiyushENT](https://x.com/drpiyushENT)), with Claude.
