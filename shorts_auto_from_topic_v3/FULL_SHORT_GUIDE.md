# Make a complete 20–30-second YouTube Short on Windows

> **Updated:** You no longer need to make 14 images manually. The newer [`AUTOMATIC_FROM_TOPIC_GUIDE.md`](AUTOMATIC_FROM_TOPIC_GUIDE.md) shows the automatic SDXL image creation and optional Ollama script generator. This older guide remains useful for testing the video editor and narration alone.

Your earlier 2-second Wan 2.2 tests were *scene generation benchmarks*, not finished Shorts. We now use **14 short shots + one narration + timed captions + FFmpeg** to make a complete vertical video.

This is the second milestone of the project, with no n8n dependency.

## Current status and honest limits

**Working building blocks:** Python 3.12, FFmpeg 9, local ComfyUI Wan 2.2 image-to-video, ComfyUI API, single-GPU queue, audio/video assembler.

**Not automated yet:** research/fact-checking, generating all 14 *starting images*, high-quality neural TTS, precise speech-to-text subtitle alignment, music selection, human review, and YouTube upload. We will add these later. The end-to-end pipeline is the target, but the first full draft still uses manually supplied reference images.

At the measured 131.58 seconds per 49-frame clip, 14 scene renders take roughly 31 minutes plus image creation and video assembly. Each clip is about 2.04 seconds; 14 total approximately 28.6 seconds before trimming to the narration.

## Test the entire editor now, using one existing clip

This smoke test will create a real ~20–30-second vertical MP4 with Windows narration and captions, **but it will repeat your existing Saturn video 14 times**. The ZIP already includes your fourth uploaded video as `sample_saturn.mp4`, so you don't have to find the original on disk. It's for validating the editing pipeline, not for publishing.

1. Extract the ZIP and place the files together in `C:\ShortsAutomation`.
2. Open Windows PowerShell 5.1:

```powershell
cd C:\ShortsAutomation
py .\assemble_short.py --demo-clip .\sample_saturn.mp4
```

For a different input video, replace `sample_saturn.mp4` with its path on your PC.

The program automatically:

- Uses Windows' installed offline SAPI voice to narrate `project_saturn.json`.
- Converts the narration into a WAV and measures its duration.
- Generates approximately timed word-group captions.
- Joins the clips, crops/resizes to 1080x1920, burns captions, and adds audio.
- Creates `renders\saturn_rings.mp4` for human review.

If the voice is not between 20 and 30 seconds, increase/decrease `tts_rate` in `project_saturn.json` or edit the narration text. If the voice is longer than 14 clips combined, shorten it or add another scene. The script will refuse to cut narration mid-sentence.

If your Windows system doesn't have an English SAPI voice, it may speak English poorly. To use your own recorded narration instead:

```powershell
py .\assemble_short.py --demo-clip .\sample_saturn.mp4 --voice "C:\path\to\narration.wav"
```

**Audio sync limitation:** The caption timings are estimated from word lengths, not forced-aligned to the WAV. Review them before uploading. We can later install a local aligner/transcriber for accurate word timing.

## Create the actual 14 different scenes

The included `project_saturn.json` defines:

- A fact-checked narration about Saturn's rings.
- 14 separate AI still-image prompts (`image_prompt`).
- 14 image-to-video motion prompts (`motion_prompt`).
- The source-image filenames (`saturn_01.png` through `saturn_14.png`).

For each scene:

1. Generate a **vertical 9:16 still image** using an image model (for now your existing Gemini/ChatGPT tools); use that scene's `image_prompt`.
2. Save it under the specified filename, such as `saturn_01.png`.
3. Import it into ComfyUI's input images (for example through `Load Image`). Verify it appears by filename.
4. Keep the current Wan 2.2 workflow settings: **512 x 896, 49 frames, 24 FPS, 20 steps**.

Do not make 14 stills showing the *same* Saturn composition. The storyboard deliberately includes macro ring ice, wide shots, magnetic field visualization, atmospheric ring rain, and future Saturn to make a proper edited story.

### Generate a single scene with the worker

Run the original worker in PowerShell window #1:

```powershell
cd C:\ShortsAutomation
py .\shorts_worker.py
```

In PowerShell window #2:

```powershell
cd C:\ShortsAutomation
py .\batch_render.py --scene 01
```

The script waits for ComfyUI and copies the result into `clips\01.mp4`.

### Generate all missing clips

After the 14 reference images have been imported into ComfyUI:

```powershell
py .\batch_render.py --all
```

This explicitly runs all remaining scene jobs sequentially (approximately half an hour of GPU activity at today's benchmark). Existing `clips\NN.mp4` are left untouched. If you want to regenerate one clip, first manually move your old clip aside and change `--revision v2` so the worker gets a fresh unique job ID.

Do not run other GPU-intensive models at the same time—your RTX 3060 has nearly reached its VRAM limit on previous tests.

### Compose the final Short

After all 14 `.mp4` files exist in `clips`:

```powershell
py .\assemble_short.py
```

Optional royalty-free background music that you have rights to use:

```powershell
py .\assemble_short.py --music "C:\path\to\licensed_music.mp3"
```

The finished video will be:

```text
C:\ShortsAutomation\renders\saturn_rings.mp4
```

Technical export: **1080x1920**, H.264 video, 24 FPS, AAC narration, high-contrast burned captions. No watermarks, platform API calls, or automatic uploads.

## Narrative example and sourcing

The sample script covers:

1. Hook: Saturn's rings are disappearing.
2. They're separate pieces of ice, not solid rings.
3. Some charged particles spiral into Saturn's atmosphere ('ring rain').
4. Over astronomically long times, the rings may fade; estimates and models vary.

Sources:

- [NASA: Saturn losing its rings](https://science.nasa.gov/solar-system/planets/saturn/rings-of-saturn/nasa-research-reveals-saturn-is-losing-its-rings-at-worst-case-scenario-rate/)
- [NASA Ames: The rings may last only a few hundred million years](https://www.nasa.gov/centers-and-facilities/ames/nasa-ames-astrogram-may-june-2023/)

The exact timescale is uncertain; avoid treating one estimate as a precise countdown.

## What makes a Short engaging?

- **First 2 seconds:** Bold opening visual and a concise hook; no long intro/logo.
- **Every 2 seconds:** Meaningful visual change, not merely a copy of Saturn orbiting.
- **Narration:** 20–30 seconds with a deliberate reveal at the end.
- **Captions:** 3–6 words at a time, readable on a phone, inside safe margins.
- **Audio:** Consistent narration loudness; optional licensed music kept quiet.
- **Accuracy:** Verify science/history claims and inspect AI-generated illustrations for misleading details.
- **Approval:** Watch the complete local MP4 before upload. No automated publishing yet.

## Next feature after the first full video works

Replace manual reference-image generation with a local text-to-image ComfyUI workflow, then replace Windows SAPI with offline neural TTS (for example a suitable Piper voice), and finally add automatic sentence/word alignment. The existing Wan video renderer and FFmpeg editor can remain unchanged.

