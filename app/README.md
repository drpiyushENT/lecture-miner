# Lecture Miner 1.0

*On a Mac, open the Lecture Miner app instead of the .cmd files below. Its engine is in `~/Library/Application Support/LectureMiner`, its log in `~/Library/Logs`, and **Check this copy** in its menu runs the self-test. Everything else is the same.*

**First public release, used so far by its author on one laptop. A study aid, not a medical device. Read NOTICE.txt before use.**

Turns lecture, workshop and surgical videos into a transcript, every slide, scan and surgical clip, a notebook you can write and draw in, complete structured notes and draft posts, on your own laptop.

## Start

1. Unzip to a normal folder such as `Documents\Lecture Miner` (not inside Google Drive).
2. Double-click **Start Lecture Miner.cmd**. The app is not signed, so Windows may warn you. If Windows or your hospital IT blocks it, leave it blocked.
3. First start installs about 300 MB. The app then asks three things: which engines to install, which AI writes your notes (on this laptop, cloud, or none), and you are ready.
4. Drop in `demo\Before sinus surgery - four checks (demo).mp4`, then your own lectures. Press **Download** when one is ready.

To queue a night's work, paste a folder path in the Library. Leave the laptop plugged in with the lid open. If it stops, start it again: it resumes where it left off.

## AI notes: laptop, cloud or none

- **On this laptop**: install Ollama, then run `ollama pull gemma4:e2b`. Free and private, but slow, and it makes more mistakes.
- **Cloud**: your own Claude, OpenAI or Gemini API key. The app shows the steps. An API account is separate from a chat subscription and is billed to you. Use a key made only for this app, set a spending limit at the provider, never share the key, and delete it at the provider if the laptop is lost. The key is encrypted for your Windows account. Only text is sent.
- **None**: slides, transcript and the speaker's own sentences.

## What the checks do and do not do

- "May be misheard" marks words that are in neither the English nor the medical list, plus known confusions. A real word heard wrongly (hypo for hyper, left for right) can pass unmarked.
- Draft warnings compare a draft with the lecturer's words. They do not test whether the lecturer is right. Run the clinical accuracy check before posting.
- Get permission before publishing clips or close wording from someone else's lecture. Do not load recordings that identify patients without consent.

## What is in version 1.0

This is the first public release.

- **Setup** asks which speech engines to install and which AI writes your notes, and explains how to get an API key and keep it safe. A key that does not work is not kept.
- **Library**: finished lectures are cards with a picture, date and specialty. Search covers every lecture, slide and note.
- **Download**: one PDF with slides, notes and transcript. The arrow lets you tick slides, notes, transcript, scan pictures or questions, as a PDF, a web page, separate files (ZIP) or text for another AI. Under Other formats: Anki cards, SRT and VTT subtitles, Markdown, Obsidian, study pack, slides PDF and JSON.
- **Delete** has Undo and a Recently deleted list. Your original video is never touched. Only the copy in the app's own Inbox can be deleted, and only if you tick it.
- **Notes**: key points, then slide by slide, each with its time. AI-written points are compared with the words they cite and marked "check" when they differ.
- **Clean transcript**: the speaker's own words without fillers. An AI's wording is used only if a word-by-word check finds nothing of substance added, dropped or moved. The original transcript is kept.
- **Questions**: Whisper writes the transcript; NVIDIA Parakeet and Google MedASR can listen again. Where they disagree on a term, number, side or negative, you hear the moment and choose. A misheard term can be corrected everywhere at once. Numbers, sides and negatives are always asked one by one.
- **Pictures**: slides, scans and operative views are sorted out of the video. Operative parts can be cut into clips with subtitles.
- **More tools**: a notebook with drawing on slides, transcript editing with undo, high-yield points, an index of the anatomy that was named, draft posts, and notes for YouTube links (it does not download the video).
- **Vocabulary** for 28 specialties, detected from the lecture.
- **Self-test.cmd** checks this copy on your computer without opening your library. **Start in test mode.cmd** opens the app on a separate, empty library.

## Limits to know

- The checks are word rules. They do not understand meaning and will miss some errors. Notes record what the lecturer said and are not checked against textbooks.
- Small AI models on a laptop reword a lot, so expect many points marked "check". A cloud AI usually writes better notes.
- Speech can land one slide late. Multi-column slides are read row by row. Pale or very dark footage may be sorted wrongly.
- The app does not recognise anatomy in the picture.
- English lectures work best. Hindi-English mixing has not been tested.
- Not tested: real Claude, OpenAI or Gemini replies (tested against stand-ins).

## Test results (24 Dec 2026)

On the author's laptop (Windows 11, Core Ultra 7 256V, 16 GB, no internet AI): the 2-minute demo lecture took about 5 minutes from adding it to finished notes. Slides, transcript and two cross-checks took about 80 seconds; a 4B model in Ollama took the rest.

Words wrong on 200 real clips of Indian lecturers (NPTEL, mostly engineering): Parakeet 12.2%, Whisper small 16.0%, Whisper turbo 18.4%, MedASR 35.1%. Clips are short and cut mid-sentence, so full lectures may differ.
Key medical terms right on 37 synthetic sentences in 14 specialties, US voice: Whisper small 66%, with the specialty hint 86%, MedASR 69%, Parakeet 66%.
Checking Whisper on those Indian clips, Parakeet raised 10 flags and 9 were real errors. MedASR's number flags were almost all false, so it does not judge numbers.

Visual sorting: two made-up test videos with real endoscopic textures were sorted correctly; 98% of 562 real surgical image patches passed the tissue test. Pale or very dark footage may land under "other parts".

## Privacy

The app listens only on this computer (127.0.0.1). It uses the internet for the one-time installs and model downloads. Intel's usage-statistics package is removed during setup.

## Files

Library: `C:\Users\<you>\Lecture Miner Library`. Original videos are never changed or deleted.
Program environment: `%LOCALAPPDATA%\LectureMiner`. Tests: `python -m unittest discover -s tests`.

English word list: an-array-of-english-words, MIT License, copyright (c) 2014 Zeke Sikelianos.

Medical word list: glutanimate/wordlist-medicalterms-en (OpenMedSpel by e-MedTools and Raj&Co-Med-Spel-Chek), GNU GPL v3; full text in `miner/medical-LICENSE.txt`. Lecture Miner is shared under the same licence, and its complete source is in this folder.
Speech models are downloaded, not included: OpenAI Whisper (converted by Intel), NVIDIA Parakeet TDT 0.6B v2 (CC BY 4.0), Google MedASR (Health AI Developer Foundations terms).
Slide reading: RapidOCR (Apache 2.0) with PaddleOCR models (Apache 2.0). Face detection: YuNet from OpenCV Zoo (MIT).
