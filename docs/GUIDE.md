# User guide

## 1. Install

**Mac:** follow the steps on the [Mac download page](https://github.com/drpiyushENT/lecture-miner/releases/tag/mac-1.0), then carry on from step 3 here.

**Windows:**

1. Download `Lecture-Miner-Setup-1.0.exe` from the [latest release](https://github.com/drpiyushENT/lecture-miner/releases/latest) and open it.
2. The first start downloads about 300 MB.
3. The app asks which speech engines you want. **Whisper small** writes the transcript. **NVIDIA Parakeet** and **Google MedASR** are optional second listeners. They are about 500, 660 and 130 MB. MedASR asks you to accept Google's terms first.
4. The app asks which AI should write your notes. See step 3 below.

The installer is not signed. If Windows or your workplace blocks it, leave it blocked.

## 2. Make notes from a video

1. Drop a video in, or press **Choose video**.
2. Wait. Keep the lid open and the laptop plugged in.
3. Press **Download**. You get one PDF: slides, notes and transcript.

To try it safely, use the demo lecture in `app/demo`.

How long it takes depends on the laptop. On the author's laptop the 2-minute demo took about 5 minutes with an AI running on the laptop itself.

## 3. Choose the AI for the notes

| Choice | Cost | What leaves your laptop | Good to know |
|---|---|---|---|
| On this laptop (Ollama) | Free | Nothing | Slower, and it rewords more |
| Claude, OpenAI or Gemini | Billed to you by that company | Transcript and slide text | Usually better notes. Needs your own API key |
| None | Free | Nothing | The speaker's own sentences, sorted under the slides |

For a cloud key: make one only for this app, set a spending limit, and never share it. The app stores it encrypted for your Windows account, or on a Mac with a secret kept in your Keychain.

## 4. Answer its questions

Open **Questions**. Each card shows two versions of the same moment. Press play, listen, and pick one. The app never changes a number, a side or a "not" by itself.

## 5. Read the notes

- Click any time, such as `01:20`, to hear that moment.
- **check** means the AI's wording differs from the transcript. Click it to see how.
- **Completeness check** at the end lists any number, name or medical term the notes missed.

## 6. Export

Press the arrow beside **Download**. Choose PDF, web page, separate files (ZIP) or text for another AI. Under **Other formats**: Anki cards, SRT and VTT subtitles, Markdown, Obsidian, study pack and more.

## Subjects other than medicine

It works on any video with clear English speech. The word lists and automatic spelling repairs are medical, so other subjects get fewer corrections.

## Remove it

Use **Settings > Apps** in Windows, or run `Uninstall Lecture Miner.cmd` in the program folder. Your library is kept.

On a Mac, quit the app and move Lecture Miner from Applications to the Bin. Also move `~/Library/Application Support/LectureMiner` there (in Finder: **Go > Go to Folder**).

## If something goes wrong

- Run `Self-test.cmd` in the program folder. It checks the app without opening your library. On a Mac, choose **Check this copy** in the Lecture Miner menu.
- Tell us in [Issues](https://github.com/drpiyushENT/lecture-miner/issues). Do not attach a recording, a transcript with patient details, or an API key.
