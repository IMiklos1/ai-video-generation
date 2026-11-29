# Automatic Shorts v3: no manual scene images

This update fixes the manual image bottleneck. After one-time installations, the whole chain can run on your Windows PC using your RTX 3060:

**Topic -> local Ollama script/storyboard -> SDXL text-to-image -> Wan 2.2 image-to-video -> Windows TTS -> FFmpeg final 1080x1920 Short.**

There is **no n8n dependency and no paid API call**. You only choose a topic and watch/review the resulting video. Human approval is still required before publishing.

## One-time setup: install SDXL into your existing ComfyUI

1. Download this model from its original publisher (approximately **6.94 GB**):
   [SDXL Base 1.0 — `sd_xl_base_1.0.safetensors`](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/sd_xl_base_1.0.safetensors).
2. Place the exact `.safetensors` file in the **`models/checkpoints` directory used by ComfyUI Desktop** (the actual directory depends on your ComfyUI Desktop installation/settings).
3. Restart or refresh ComfyUI so it detects the checkpoint.
4. Keep the existing Wan 2.2 and text encoder files untouched.

Model license: CreativeML Open RAIL++-M. Review its terms and restrictions before publishing/monetizing. We use the SDXL *base* only; no refiner or paid image API is required.

The included `sdxl_image_workflow_api.json` uses built-in ComfyUI nodes:

- SDXL checkpoint loader
- positive and negative prompts
- 768x1344 **portrait** still image (aspect ratio matches your 512x896 video workflow)
- 24 sampling steps
- SaveImage

Since your RTX 3060 has 12 GB of VRAM, **test one image before the full batch**. If you get an out-of-memory error, stop and tell me; we'll lower the still size to 640x1152 or change to a lighter quantized model. Don't install other image-generation software on top of ComfyUI yet.

## A. Generate all Saturn images and the Short automatically

Open ComfyUI Desktop, then PowerShell in the extracted project folder:

```powershell
cd C:\ShortsAutomation
```

**First test one scene** (creates one SDXL still and one Wan clip):

```powershell
py .\make_short.py --scene 01
```

Expected outputs:

```text
C:\ShortsAutomation\projects\saturn_rings\stills\01.png
C:\ShortsAutomation\projects\saturn_rings\clips\01.mp4
```

The script automatically uploads each SDXL-generated still to ComfyUI's `input` folder for Wan to use. No manual dragging or image selection.

If the first scene succeeds, run **the complete Short**:

```powershell
py .\make_short.py
```

Existing scene files are reused, so the earlier first test won't be rendered again. It generates the remaining 13 images and videos, makes narration using the installed Windows SAPI voice, applies timed captions, and creates:

```text
C:\ShortsAutomation\projects\saturn_rings\renders\saturn_rings.mp4
```

All 14 image generations run first, then all 14 Wan clips, to avoid needless model switching. On the measured 132 seconds per Wan clip, the video stage should take about 31 minutes total, plus SDXL image time, one-time model loading, TTS and editing.

If something crashes, rerun the same command: completed stills and video clips are reused. ComfyUI jobs that were already queued but not saved locally may still need manual inspection before restarting.

**No other worker process is needed.** `make_short.py` directly calls your existing local ComfyUI at `http://127.0.0.1:8188`.

## B. Optional: create scripts/storyboards automatically from just a topic

For new videos, you don't even have to type 14 prompts. Install [Ollama for Windows](https://ollama.com/download/windows) once, then download the local 7B model:

```powershell
ollama pull qwen2.5:7b-instruct
```

This local language model download is approximately **4.7 GB**. Ollama normally exposes its API at `http://127.0.0.1:11434`. The planner requests JSON-constrained output and unloads the model afterward to leave GPU resources free for ComfyUI.

Then one command starts from a topic and creates the whole local draft:

```powershell
py .\create_short.py --topic "Why does Saturn have rings?"
```

The program creates a project manifest with a narration and 14 image/motion prompts, generates every still and video, assembles captions/narration, and leaves the final MP4 for human review. Each new project gets its own subfolder under `projects`.

To see/review the planned script *before* spending 30+ minutes of GPU generation:

```powershell
py .\create_short.py --topic "Why does Saturn have rings?" --plan-only
```

This writes a project JSON and prints its location. To render that planned project later:

```powershell
py .\make_short.py --project .\project_YOUR_TOPIC_ID.json
```

The last filename is the one printed by the planner.

### Science/history accuracy warning

**Ollama is a writing/planning model, not a verified research source.** It can produce wrong dates, claims, and cause-and-effect explanations. The script marks generated projects `fact_check_status: UNVERIFIED` and never uploads them.

For more trustworthy narration, supply your own verified fact notes:

```powershell
py .\create_short.py --topic "Saturn's rings" --facts-file .\verified_facts.txt
```

We will add automated source retrieval and fact checking as a separate future stage. Until then, don't publish a generated science/history Short without checking the factual claims and the AI illustrations.

## What is still worth upgrading?

1. The basic Windows SAPI voice is *offline and free*, but may sound robotic. Next we'll add a higher-quality local neural voice.
2. Captions are timed by text length, not precisely aligned to speech. A local subtitle aligner is planned.
3. Visual factual accuracy and story pacing require review, particularly when images depict science, history, instruments, or physical processes.
4. The final file requires **human approval** before upload. Nothing publishes automatically.

All of these can be improved without changing the `SDXL -> Wan -> FFmpeg` architecture.

