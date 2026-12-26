# Progress

What was done, what it showed, and how long it took. Times are from the build machine (4 cores, headless Chrome 64-bit), not from a phone.

| Step | Result | Time |
|---|---|---|
| Engine unpacked into `source/`, model joined into `source/assets/ear.bin` | SHA-256 equals the expected `d5b205b2…f862`. `nogea.py check` on Linux: ready to work | check: 1 s of work |
| Proof 1: the engine in the browser (`tests/proof1.mjs`) | Cuts, captions, cover and texts from a saved transcript: identical to ordinary Python. A drawn caption: 0 of 551,784 values differ with the same font library (FreeType 2.13.3). Against a newer one (2.14.3) the edges of a few letters move by a quarter of a pixel, and the layout is the same | start 2.6 s, captions 0.55 s, one drawn caption 0.05 to 0.17 s |
| Proof 2: the sound, ffmpeg core behind `subprocess` (`tests/proof2.mjs`) | On a made-up talk: the same number of samples, the same speech map, the final sound at -14.2 LUFS with peaks at -1.8, exactly as with ordinary ffmpeg. The same with a melody underneath, and as AAC | cleaning 0.5 s, final sound 1.5 s, AAC 1.3 s for 44 s of sound. ffmpeg starts in 2.7 s, beside Python |
| Proof 3: the transcription (`tests/kernels.mjs`, `tests/proof3.mjs`, `tools/pack_ear.py`) | Each machine-code loop is right against plain JavaScript. The network differs from the Python one by 0.046% of the signal. On a minute of made-up speech: the same 99 words, times 1 ms apart at most, the same doubts and suggestions. The network and one matrix product of the decoder are in `site/ear.js`, everything else is the Python as it is | 7.4 s for 60 s of sound, in one thread (ordinary Python with 4 cores: 10 s). The transcriber's worker starts in 2.9 s |
