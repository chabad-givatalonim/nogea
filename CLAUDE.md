# נוגע בפרשה: the online editor

A static site on GitHub Pages. A person opens it on a phone or a computer, picks a raw clip, reviews for a few minutes, and gets a finished vertical Hebrew reel, a cover image and the texts for each network. Everything runs inside the visitor's browser. There is no server, no account and no paid service.

## The route: run the engine that exists

**Do not port the engine to JavaScript.** The owner asked for a professional result by the easiest and shortest way. The Python engine in `source/engine` already works and was tuned on real clips over many rounds, and its odd-looking constants and exceptions each fix a real mistake. So it runs in the browser **as it is**, in a worker, with Pyodide. Only what the browser has to do by itself is written new:

| Part | How |
|---|---|
| Decisions: cuts, captions, corrections, learning, moments, pictures rules, texts, cover, project files, and the drawing of captions, logos and cover | The Python modules unchanged, in Pyodide with numpy and Pillow |
| Sound | The same `audio.py`, `music.py` and `media.py`. A small stand-in for `subprocess.run` and `Popen` hands their ffmpeg commands to `@ffmpeg/core` (single thread) in the same worker, and copies the files between the two file systems. It also makes the AAC track, so no AAC encoder has to be written |
| Transcription | `w_ear.py`, `hear.py` and most of `ear.py` stay Python. Only the network itself, `ear.Net.run`, goes to `ear.js`: numpy in Pyodide would need minutes for it |
| Reading frames, writing the video | WebCodecs through Mediabunny, and one canvas function that follows `compose.py` |
| Faces | `w_faces.py` / `faces_np.py` on about a dozen frames |
| Screens | `source/web/app.js`, `app.css` and `index.html`, the screen of the computer program. `call('/api/...')` and the addresses under `/m/`, `/tune`, `/logo` are answered by the worker instead of by `server.py`, which is included as the reference for every route |

Expect about 1,000 to 1,500 new lines. If you find yourself rewriting a rule in JavaScript, stop: call the Python.

### Prove the risky parts first

In this order, each with a small script that prints the result and the time it took. None of this has been run yet, it was only planned from the documentation and from reading the code.

1. The engine in Pyodide, in headless Chrome: import the modules, build captions from a saved transcript, draw one caption. The result must equal the same call in ordinary Python.
2. `@ffmpeg/core` behind the stand-in: `audio.py` on a made-up clip gives the same length and loudness as with ordinary ffmpeg.
3. `ear.js` against `ear.py`: the encoder output, then the words. Measure one minute of speech.
4. WebCodecs and Mediabunny: ten seconds of a rotated phone clip in, 1080x1920 with sound out, in sync.

If one of them fails, solve that one part in another way and keep the rest.

Then the main path: choose a clip, wait, review, download or share. **Keep the placeholder page online until the whole path works.**

### What will not work in Pyodide as written

- Threads cannot start. `ThreadPoolExecutor` in `w_ear.main` and in `compose.Ahead`, and `threading.Thread` in `engine.start` and `chat.Busy`, need a stand-in that does the work at once. Never call `Engine.start()`: call the steps one after the other, as `chat.py` does.
- `common.run_worker` starts other Python processes. Call the functions of `w_ear` and `w_faces` directly.
- `lzma` may need its own Pyodide package.
- `drive.py` goes out to the internet, and the site never uses it. `net.py`, `services.py` and the maker in `pictures.py` do run here, because the owner wants the site to make pictures too (27 December 2026). Python cannot wait for an answer, so a request goes through `need("fetch")` in `site/site.py`, and the same round starts again with the answer in its hand. There is no account on the site: the quick painter is an open demonstration that gives each visitor a few pictures a day, and after it the volunteers of AI Horde paint. No clips are made.
- Not relevant on a site: `/api/open-raw`, `/api/open-music`, `/api/go`, `/api/brand/skill`, `/api/account`, opening folders. Hide those buttons.

### Libraries

Everything is committed here and served from here, with its licence. Checked in their documentation on 27 December 2026:
- Pyodide 314.0.8 (MPL-2.0) has numpy 2.4.6 and Pillow 12.2.0. npm `pyodide` holds the core: `pyodide.asm.mjs`, `pyodide.asm.wasm`, `pyodide.mjs`, `python_stdlib.zip`, `pyodide-lock.json`. The wheels are in the full release on GitHub, `pyodide-314.0.8.tar.bz2` (over 200 MB; take only the wheels that are needed).
- Mediabunny 1.66.8 (MPL-2.0), npm `mediabunny`: reads MP4 and MOV lazily from a `Blob`, gives the rotation, writes a fast-start MP4.
- `@ffmpeg/core` on npm, the single-thread build. Read its licence before publishing and add it to the credits.
- In a Claude cloud environment npm, PyPI and GitHub releases can be reached. jsDelivr and unpkg cannot.

## Where things stand

| In the repository | State |
|---|---|
| `ear.js` | The transcription network for the browser. Written, **never run**. It imports `norm` and `rate` from `./he.js`; now that `hear.py` stays Python, only the network part of it is needed |
| `source.zip` | The working Python engine, `server.py`, the review screen, fonts, logos, word list, face weights and licences |
| `ear.part0`, `ear.part1`, `ear.part2` | The transcription model `ear.bin`, cut in three because of an upload limit. SHA-256 of the joined file: `d5b205b2a4b5747f89a5d05e0bde36c701a4f3ec45eb5ba0f13c16de177df862` |

First steps:
1. Unzip `source.zip` (it holds one folder, `source/`), join the three parts in order into `source/assets/ear.bin`, check the hash.
2. Run the Python engine once: `python3 source/scripts/nogea.py check`. It needs numpy, Pillow and ffmpeg. It was written for Linux too but was only ever run on Windows.
3. Commit the unpacked folder and delete the zip and the parts.

A newer `source.zip` in the repository means that the engine changed: unpack it over `source/`, look at the difference, and publish the same behaviour on the site.

## What the owner asked for (binding)

- Cut silences, hesitations and repeated takes. Never cut in the middle of a word or a sentence.
- Accurate Hebrew transcription, on the device.
- Captions: right to left, readable on a phone, keywords highlighted. **Each caption is one unit of meaning**: never split a phrase, never join two sentences.
- One simple place to correct words and line division. Enter = a new caption. Corrections are saved by themselves and are never overwritten. Corrected words are learned for the next videos. Nothing is transcribed again after a correction.
- Pictures and clips that match exactly what is said at that moment, in gentle motion. Video is better than a picture. No generic text animation. The site proposes a list of moments with a description of a picture for each, puts pictures in by itself as the computer program does, and places the files that the person gives.
- Accuracy: the Temple looks like the Temple in Jerusalem, and the Tabernacle like the Tabernacle.
- People in the pictures are ordinary people of the general public, of all ages, in modest everyday clothes. No Haredi or Hasidic look unless a specific figure is meant, such as a chassid or a rabbi. The videos are for everyone, within Chabad's standards, and gently bring people closer to Torah and mitzvot, so viewers should see someone like themselves.
- An option, **on by default**: every man and boy in a picture has some head covering, from a kippah to a tarboosh, that fits the place, the weather and the period. **The rule is about Jews only.** Figures of gentiles (Pharaoh, Egyptians, Greeks, Romans and others) are dressed as fits the person, the place and the period, and nothing is added to them. `people.py` holds all of it. In the catalogues (`scenes.py`, `knowledge.py`) the covering stands in square brackets beside the person, so every description goes through `people.dress` before it is shown, copied or sent.
- One vertical 9:16 video for Instagram, TikTok, Facebook, Shorts and WhatsApp.
- Two logos. The animated logo and the second logo come in **together with the last words**. Nothing follows the last word: people scroll away when they see a logo on its own.
- Clean sound at an even loudness. An optional quiet melody, only from a file that the person picks.
- A cover image with the opening sentence, and texts with hashtags.
- Logo, colours, corner, fixed hashtags and a fixed closing line can be changed.
- Up to five minutes of review for a video.
- It works from several devices, without Claude and without the owner's computer. It is a separate system from the program on that computer. Moving the learned words and the brand details between the two is optional, by a small file, and only if the owner wants it.
- Keep the last 10 videos on the device. Texts and corrections are tiny, so keep all of them. Never delete an unfinished video without asking.
- **Every device stands by itself** (the owner's decision, 27 December 2026): the logo, the details and the learned words that a person sets on a device hold on that device only, each as they like. Claude keeps improving the site through this repository.
- A place for notes, "הערות לשיפור": the owner writes a note whenever something comes to mind and chooses where the fix belongs: the site, the chat skill, the computer program, or several of them. When it is needed, all the waiting notes go out together as one message. See below.

## Hard limits

- No paid service and no API that can start to cost money.
- Clips, sound and transcripts never leave the device. No analytics, and no request to any other site while editing: code, fonts, model and logos are all served from here. The only exception is a new picture: its description, and nothing else, goes to the free services in `services.py`. That can be turned off in "הגדרות".
- This repository is public. Never commit clips, recordings, personal names, email addresses, notes or anyone's learned words.
- The melodies the owner uses are recordings by artists, so none are bundled.
- Picture descriptions never ask for the Rebbe or any real person.

## The browser side

- ES modules, no bundler and no build step, `.nojekyll`. `index.html` must open in a few hundred kilobytes and show the screen at once. The engine, ffmpeg and the model (tens of megabytes together) load once per device, with a progress bar and a plain sentence about it, and are cached for later visits.
- **Workers.** The engine and ffmpeg share one worker. The transcription network runs in its own, takes about 110 MB of memory, and is ended as soon as the transcript is ready.
- **The clip.** Typical input: H.264 High or HEVC, 1920x1080 with a rotation of 90 degrees, 17 Mbps or more, 30 or 60 fps and slightly variable, AAC 48 kHz, 75 to 100 seconds, 150 to 200 MB, `moov` at the end of the file. The timeline is a fixed 30 fps, and each output frame takes the source frame with the nearest time. No pre-encoding.
- **Memory.** Never hold the clip or many decoded frames in memory. Close every `VideoFrame`, keep the decoder queue short, and write the output in chunks to OPFS or to Blobs. iPhones close a tab that takes too much. Give ffmpeg only the sound track, never the whole clip.
- **Faces.** They set the zoom centre, the free corner for the logo and the candidates for the cover.
- **One drawing function** on a canvas for the preview and for the final video, so that what is seen is what comes out: crop and zoom, caption, corner logo, ending, pictures. The formulas are in `compose.py` (`_view`, `ImageClip.frame`, `Layer.draw`, `Anim.draw`, `rise`), and the preview in `web/app.js` already has the same ones.
- **Encoding.** 1080x1920, 30 fps, H.264. Try `avc1.640028`, `avc1.4d0028`, `avc1.42e028` in that order with `isConfigSupported`. Bit rate and the 60 MB ceiling as in `compose.render`. AAC sound, never Opus: the networks reject it.
- **Sound.** The noise remover of the computer program is not available here; `clean_voice` falls back by itself to ffmpeg's `afftdn`.
- **Result.** Download, and Web Share with files, so that a phone can send it straight to WhatsApp or Instagram.
- **While working** hold a screen wake lock and say so: a phone that goes dark stops the work.
- **Storage.** IndexedDB for the project files of the engine, OPFS for clips, `navigator.storage.persist()`. Tell the person to save the finished video, because a browser may clear its storage.
- Say it plainly when the browser is too old, and what to open instead.
- Phone first. Hebrew, right to left, few words, no technical terms.

## Transcription

`ear.bin` ("EAR1") = magic, uint32 header size, xz-compressed JSON header, then the blobs `[ints, freq, far, small]` (xz), the rANS state (uint32) and the words (uint16). Read `source/engine/ear.py` for the meaning of each part.

Browsers cannot open xz, so `ear.js` expects "EAR2": the same file with a **plain** JSON header and with the first four blobs compressed by zlib (`zlib.compress(x, 9)`, read by `DecompressionStream('deflate')`). `H.blobs` must hold the new sizes. Write `tools/pack_ear.py` for this.

How it computes: int8 weights in panels of 8 outputs, activations rounded to 12 bits per row, 4 rows at a time, in a WebAssembly module that `ear.js` assembles at run time (SIMD). `far` holds the few hundred weights that do not fit in int8. Attention, softmax and the depthwise convolutions are float kernels in the same module. Check each kernel on its own first, against plain JavaScript.

`source/engine/w_ear.py` is the flow around it: windows of up to 18 seconds cut at the quietest moment, 0.32 s of silence before and 0.5 s after, corrected word times, a second look at words that do not exist, dropping words heard in noise, and settling words into islands of speech. The search over the network's output is Python too. Measure it, and only if it is slow use the JavaScript search that `ear.js` already has.

The computer program also has a grammar model that helps to divide captions. It is not available here. `builder.build` already works without it (`parse = None`).

## Review screen

`source/web/app.js` already has all of it: the list of captions with editing in place, Enter to split, Backspace at the start to join, a tap on a doubtful word for its alternatives, tap to highlight, remove and bring back a line, what was cut and why, the moments with their descriptions, melody, cover, texts with a copy button, "לוגו ופרטים", "הערות לשיפור", and undo. The work is to make it comfortable on a phone.

## The shelf of ready pictures

`shelf/` holds the pictures that were made ahead and looked at, for the ideas the engine offers (`scenes.py` and `knowledge.py`). The owner's decision of 27 December 2026: **no picture is made ahead any more.** Every video gets new pictures, painted for what is said in it, and waiting up to an hour for a good result is fine. The ready ones that were already checked stay, and nothing is added to them.

- Automatically, the shelf is used only for what has an exact form (`pictures.PRECISE`: the Temple, the Tabernacle, the Menorah, and the like). Other ready pictures are offered under the moment card, and a person chooses them by hand.
- `shelf/shelf.json` is the list, `shelf/small/` holds small copies for the screen. `python3 tools/shelf.py` says what is missing, `add` and `out` change it. A number is never used twice, because a phone may still hold the old picture under that name.
- **Whoever changes the shelf looks at each picture first**, against the rules above: the form of holy things, head coverings, ordinary modest people, whole hands and faces, no writing that a reader would take for real letters, no crosses or statues. Pictures with a defect (a wrong number of hands or fingers, limbs in the wrong place, objects that are not what they should be) are taken out, not kept.
- Several pictures for one idea are welcome: "תמונה אחרת" goes through them, and one that was in a video lately is not taken again by itself for a month.

## Notes for improvement

`notes.py` keeps them and writes the message, `notesBox()` in `web/app.js` shows them. On the site they stay in that browser. "לשלוח לשיפור" opens the share sheet on a phone, and copies the message on a computer, for the owner to paste into a conversation with Claude. Nothing is sent by itself, and no note is ever committed here.

A message with such notes may arrive in a session that works on this repository. Handle here only the notes marked "האתר". Notes for "המערכת במחשב" and "הסקיל לצ'אט" belong to files on the owner's computer: leave them, and say so.

## Settings

- "לוגו ופרטים", "המילון שלי" and "הגדרות" are kept in the browser of each device, next to its videos, and no other device sees them. What every device starts with is `brand.DEFAULT` and the logos in `source/assets/logos`.
- There was a window "ניהול" that saved settings for all the devices together through GitHub, with a personal key. The owner does not want one device to change another, so it was taken out. Do not bring it back.
- An edit made in the editor for one video never changes these settings.

## Tests

- The four proofs above, kept as scripts. The rules themselves need no comparison tests: it is the same code.
- No test reaches the free picture services. What they answer is made up in `tests/pictures.mjs`.
- The whole path in headless Chrome, at phone size too, on a made-up clip with speech. Check the output with ffmpeg: length, sync of picture and sound, loudness, that the last frame shows both logos. Look at the frames with your own eyes.
- **The owner's real clips are not here, on purpose.** Before the site is called ready, the owner tries one real clip on a real phone. Until then say plainly that this has not been checked.

## Publishing

GitHub Pages from `main`, folder `/ (root)`. The address is `https://<owner>.github.io/<repository>/`. Every change that reaches `main` is live within a few minutes, so `main` must always work. All paths in the site are relative.

## Credits (the site needs a page for them)

The texts and licence files are in `source/assets`. Model: ivrit-ai/zipformer2-66m-streaming-he, CC BY 4.0, changed (compressed, Hebrew symbols only). Word list: Dicta, dictabert-joint, CC BY 4.0, normalised. Face weights: facenet-pytorch, MIT. Fonts Rubik and Heebo: SIL OFL. pyluach: MIT. Pyodide and Mediabunny: MPL-2.0. ffmpeg core: see its own licence.
