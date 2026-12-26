# נוגע בפרשה: the online editor

A static site on GitHub Pages. A person opens it on a phone or a computer, picks a raw clip, reviews for a few minutes, and gets a finished vertical Hebrew reel, a cover image and the texts for each network. Everything runs inside the visitor's browser. There is no server, no account and no paid service.

## Where things stand

| In the repository | State |
|---|---|
| `ear.js` | Hebrew transcription for the browser. Written, **never run**. It imports `norm` and `rate` from `./he.js`, which does not exist yet |
| `source.zip` | The working Python engine, its review screen, fonts, logos, word list, face weights and licences |
| `ear.part0`, `ear.part1`, `ear.part2` | The transcription model `ear.bin`, cut in three because of an upload limit. SHA-256 of the joined file: `d5b205b2a4b5747f89a5d05e0bde36c701a4f3ec45eb5ba0f13c16de177df862` |

Everything else is still to be written.

First steps:
1. Unzip `source.zip` (it holds one folder, `source/`), join the three parts in order into `source/assets/ear.bin`, check the hash.
2. Run the Python engine once: `python3 source/scripts/nogea.py check`. It needs numpy, Pillow and ffmpeg. It was written for Linux too but was only ever run on Windows.
3. Commit the unpacked folder and delete the zip and the parts.

**The Python code is the specification.** It was tested on real clips and tuned over many rounds, and the odd-looking constants and exceptions each fix a real mistake. Port it, do not redesign it.

## What the owner asked for (binding)

- Cut silences, hesitations and repeated takes. Never cut in the middle of a word or a sentence.
- Accurate Hebrew transcription, on the device.
- Captions: right to left, readable on a phone, keywords highlighted. **Each caption is one unit of meaning**: never split a phrase, never join two sentences.
- One simple place to correct words and line division. Enter = a new caption. Corrections are saved by themselves and are never overwritten. Corrected words are learned for the next videos. Nothing is transcribed again after a correction.
- Pictures and clips that match exactly what is said at that moment, in gentle motion. Video is better than a picture. No generic text animation. The site proposes a list of moments with a description of a picture for each, and places the files that the person gives.
- Accuracy: the Temple looks like the Temple in Jerusalem, and the Tabernacle like the Tabernacle.
- People in the pictures are ordinary people of the general public, of all ages, in modest everyday clothes. No Haredi or Hasidic look unless a specific figure is meant, such as a chassid or a rabbi. The videos are for everyone, within Chabad's standards, and gently bring people closer to Torah and mitzvot, so viewers should see someone like themselves.
- An option, **on by default**: every man and boy in a picture has some head covering, from a kippah to a tarboosh, that fits the place, the weather and the period. `people.py` holds the rule. In the catalogues (`scenes.py`, `knowledge.py`) the covering stands in square brackets beside the person, so every description goes through `people.dress` before it is shown, copied or sent.
- One vertical 9:16 video for Instagram, TikTok, Facebook, Shorts and WhatsApp.
- Two logos. The animated logo and the second logo come in **together with the last words**. Nothing follows the last word: people scroll away when they see a logo on its own.
- Clean sound at an even loudness. An optional quiet melody, only from a file that the person picks.
- A cover image with the opening sentence, and texts with hashtags.
- Logo, colours, corner, fixed hashtags and a fixed closing line can be changed.
- Up to five minutes of review for a video.
- It works from several devices, without Claude and without the owner's computer. It is a separate system from the program on that computer. Moving the learned words and the brand details between the two is optional, by a small file, and only if the owner wants it.
- Keep the last 10 videos on the device. Texts and corrections are tiny, so keep all of them. Never delete an unfinished video without asking.
- A management screen, "ניהול", for the owner, while Claude can also keep improving the site through this repository.

## Hard limits

- No paid service and no API that can start to cost money.
- Clips, sound and transcripts never leave the device. No analytics, and no request to any other site while editing: fonts, model and logos are all served from here. The only exception is the management screen, which talks to `api.github.com`.
- This repository is public. Never commit clips, recordings, personal names, email addresses or anyone's learned words.
- The melodies the owner uses are recordings by artists, so none are bundled.
- Picture descriptions never ask for the Rebbe or any real person.

## Architecture

- ES modules, no bundler and no build step, flat files at the root, `.nojekyll`. `index.html` must open in a few hundred kilobytes; the model (about 23 MB) loads once, with a progress bar, and is cached.
- **Workers.** Transcription and faces run in workers. The model takes about 110 MB of memory: end the worker as soon as the transcript is ready.
- **Reading the clip.** An own MP4/MOV reader over `file.slice` (phones write `moov` at the end). Typical input: H.264 High or HEVC, 1920x1080 with a rotation of 90 degrees, 17 Mbps or more, 30 or 60 fps and slightly variable, AAC 48 kHz, 75 to 100 seconds, 150 to 200 MB. Respect rotation and edit lists. The timeline is a fixed 30 fps, and each output frame takes the source frame with the nearest time. No pre-encoding.
- **Memory.** Never hold the clip or many decoded frames in memory. Close every `VideoFrame`, keep the decoder queue short, write the output in chunks to OPFS or to Blobs. iPhones close a tab that takes too much.
- **Faces.** Decode only key frames, about one a second, and run the MTCNN port (`faces_np.py`, `w_faces.py`). They set the zoom centre, the free corner for the logo and the candidates for the cover.
- **One drawing function** on a canvas for the preview and for the final video, so that what is seen is what comes out: crop and zoom, caption, corner logo, ending, pictures.
- **Encoding.** WebCodecs, 1080x1920, 30 fps, H.264. Try `avc1.640028`, `avc1.4d0028`, `avc1.42e028` in that order with `isConfigSupported`. Bit rate and the 60 MB ceiling as in `compose.render`. Output is a fast-start MP4.
- **AAC.** `mp4a.40.2` encoding is missing in some browsers (Firefox, desktop Linux). Networks reject Opus in MP4, so write a small AAC-LC encoder as the fallback instead of falling back to Opus.
- **Sound.** Port `audio.py`: level curve, joins with 8 ms fades, high-pass, two equaliser bands, compressor, light de-esser, loudness −14 LUFS and a true-peak limit of −1.5 dB. The noise remover of the computer program is not available; use a gentle spectral one (at most 12 dB) that learns the noise from the parts without speech.
- **Result.** Download, and Web Share with files, so that a phone can send it straight to WhatsApp or Instagram.
- **While working** hold a screen wake lock and say so: a phone that goes dark stops the work.
- **Storage.** IndexedDB for projects, OPFS for clips, `navigator.storage.persist()`. Tell the person to save the finished video, because a browser may clear its storage.
- Say it plainly when the browser is too old, and what to open instead.

Planned files: `index.html`, `style.css`, `app.js` (screens), `he.js` (Hebrew and word list), `rules.js` (all word lists, exported from Python by a script, never retyped), `speech.js`, `ear.js`, `listen.js` (worker), `cuts.js`, `captions.js`, `doc.js` (building, edits, learning), `texts.js`, `moments.js`, `people.js`, `mp4.js`, `sound.js`, `faces.js`, `draw.js`, `render.js`, `store.js`, `admin.js`, `settings.json`, `vocab.txt`, the model, fonts, logos, `credits.html`.

## Transcription

`ear.bin` ("EAR1") = magic, uint32 header size, xz-compressed JSON header, then the blobs `[ints, freq, far, small]` (xz), the rANS state (uint32) and the words (uint16). Read `source/engine/ear.py` for the meaning of each part.

Browsers cannot open xz, so `ear.js` expects "EAR2": the same file with a **plain** JSON header and with the first four blobs compressed by zlib (`zlib.compress(x, 9)`, read by `DecompressionStream('deflate')`). `H.blobs` must hold the new sizes. Write `tools/pack_ear.py` for this.

How it computes: int8 weights in panels of 8 outputs, activations rounded to 12 bits per row, 4 rows at a time, in a WebAssembly module that `ear.js` assembles at run time (SIMD). `far` holds the few hundred weights that do not fit in int8. Attention, softmax and the depthwise convolutions are float kernels in the same module. Check each kernel on its own first, against plain JavaScript.

`source/engine/w_ear.py` is the flow around it: windows of up to 18 seconds cut at the quietest moment, 0.32 s of silence before and 0.5 s after, corrected word times, a second look at words that do not exist, dropping words heard in noise, and settling words into islands of speech.

`he.js` needs `norm`, `rate` and the rest of `hebrew.py` and `lexicon.py`. In JavaScript `\w` does not match Hebrew: use `[\p{L}\p{N}_]` with the `u` flag. For `vocab.txt` keep the line number of every word, since it stands for how common the word is.

The computer program also has a grammar model that helps to divide captions. It is not available here. `builder.build` already works without it (`parse = None`).

For the weekly portion, export a table of dates from `lite/pyluach` (Israel) for the next twenty years.

## Review screen

Start from `source/web/app.js`, `app.css` and `index.html`, the screen of the computer program, and make it work on a phone first. Hebrew, right to left, few words, no technical terms. Needed: the list of captions with editing in place, Enter to split, Backspace at the start to join, a tap on a doubtful word for its alternatives, tap to highlight, remove and bring back a line, what was cut and why, the moments with their descriptions, melody, cover, texts with a copy button, "לוגו ופרטים" (it also holds the switch for head coverings in pictures), and undo.

## Management

- `settings.json` and the logo files in this repository are the general settings for every device: colours, corner, head coverings in pictures (`hats`), hashtags, closing line, shared corrections of words, logos. Defaults and checks are in `brand.py`. The site reads them at start.
- "ניהול" asks once for a personal GitHub key, which stays only in that browser. "שמירה לכולם" commits through the GitHub REST API. The list of commits gives "חזרה לגרסה קודמת".
- Link that opens the key form already filled: `https://github.com/settings/personal-access-tokens/new?name=nogea&description=...&target_name=<owner>&expires_in=none&contents=write`. The choice of the repository cannot be filled in advance, so explain that one step with a picture.
- Claude never asks for the key and never handles it.
- An edit made in the editor for one video never changes the general settings.

## Tests

- Unit and comparison tests in Node against the Python engine on the same input: encoder output, tokens, words and times; then cuts, captions, texts, learning and edits on many transcripts. Any speech will do for comparisons.
- The whole path in headless Chrome, at phone size too, on a made-up clip with speech. Check the output with ffmpeg: length, sync of picture and sound, loudness, that the last frame shows both logos. Look at the frames with your own eyes.
- **The owner's real clips are not here, on purpose.** Before the site is called ready, the owner tries one real clip on a real phone. Until then say plainly that this has not been checked.

## Publishing

GitHub Pages from `main`, folder `/ (root)`. The address is `https://<owner>.github.io/<repository>/`. Every change that reaches `main` is live within a few minutes, so `main` must always work. All paths in the site are relative.

## Credits (the site needs a page for them)

The texts and licence files are in `source/assets`. Model: ivrit-ai/zipformer2-66m-streaming-he, CC BY 4.0, changed (compressed, Hebrew symbols only). Word list: Dicta, dictabert-joint, CC BY 4.0, normalised. Face weights: facenet-pytorch, MIT. Fonts Rubik and Heebo: SIL OFL. pyluach: MIT.
