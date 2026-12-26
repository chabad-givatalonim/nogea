# Progress

What was done, what it showed, and how long it took. Times are from the build machine (4 cores, headless Chrome 64-bit), not from a phone.

| Step | Result | Time |
|---|---|---|
| Engine unpacked into `source/`, model joined into `source/assets/ear.bin` | SHA-256 equals the expected `d5b205b2…f862`. `nogea.py check` on Linux: ready to work | check: 1 s of work |
| Proof 1: the engine in the browser (`tests/proof1.mjs`) | Cuts, captions, cover and texts from a saved transcript: identical to ordinary Python. A drawn caption: 0 of 551,784 values differ with the same font library (FreeType 2.13.3). Against a newer one (2.14.3) the edges of a few letters move by a quarter of a pixel, and the layout is the same | start 2.6 s, captions 0.55 s, one drawn caption 0.05 to 0.17 s |
