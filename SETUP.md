# Windows setup and running

[Back to the project overview](./README.md) · [How the workflow works](./WORKFLOW.md)

## One-time setup

1. Install [ComfyUI Desktop](https://comfy.org/download). The original setup used `C:\Program Files\Comfy Desktop` for the application; the model files go in the **active models directory** used by ComfyUI, which can be elsewhere. [Original installation screenshot](./img/comfy_ui_01.png).
2. Install or check Python 3.12 (`py --version`) and FFmpeg (`ffmpeg -version` and `ffprobe -version`). The Python tools use the standard library, so there is no `pip` setup. For assembly, FFmpeg must support ASS subtitles and `libx264`. Default narration also needs Windows PowerShell and an installed Windows SAPI voice in the narration language.
3. Install the model files below, then restart ComfyUI so it can find them. Use the exact filenames expected by the supplied workflows.

| Model file | Subfolder of ComfyUI's active `models` directory | Needed for |
| --- | --- | --- |
| `wan2.2_ti2v_5B_fp16.safetensors` | `diffusion_models\` | Wan 2.2 video generation |
| `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | `text_encoders\` | Wan 2.2 video generation |
| `wan2.2_vae.safetensors` | `vae\` | Wan 2.2 video generation |
| `sd_xl_base_1.0.safetensors` | `checkpoints\` | V3 still-image generation |

Download sources: [ComfyUI's Wan 2.2 guide](https://docs.comfy.org/tutorials/video/wan/wan2_2) and [Stability AI's SDXL Base 1.0 checkpoint](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/sd_xl_base_1.0.safetensors). Review the model terms before publishing or monetizing outputs.

The project notes record an RTX 3060 with 12 GB of VRAM. Start with one scene on your machine before committing to a full render. An earlier benchmark was about 132 seconds per Wan clip, or about 31 minutes for 14 clips, excluding image generation and assembly.

## Run a prepared storyboard

Open ComfyUI Desktop and leave it running. In PowerShell, from the project root:

```powershell
Invoke-RestMethod http://127.0.0.1:8188/system_stats
Set-Location .\shorts_auto_from_topic_v3
py .\make_short.py --scene 01
py .\make_short.py
```

The first Python command creates or reuses the first Saturn still and clip without assembling a final video. Run the second when you're ready for the whole [Saturn storyboard](./shorts_auto_from_topic_v3/project_saturn.json). It saves the draft to `projects\saturn_rings\renders\saturn_rings.mp4`. The copy already included here has completed scene files, so rerunning the sample can reuse them rather than measure a fresh render.

## Start from a topic

Install [Ollama for Windows](https://ollama.com/download/windows) and make sure it is running locally. From the V3 folder:

```powershell
ollama pull qwen2.5:7b-instruct
py .\create_short.py --topic "Why does Saturn have rings?" --plan-only
```

Ollama runs locally at `127.0.0.1:11434` by default. `--plan-only` writes a storyboard JSON without rendering. Review the narration and scene prompts, then use the exact filename printed by the planner:

```powershell
py .\make_short.py --project .\project_YOUR_TOPIC_ID.json
```

Replace `project_YOUR_TOPIC_ID.json` with the actual name. To generate and render in one command instead, omit `--plan-only` from `create_short.py`. You can pass `--facts-file` with a path to your own verified notes; still review the generated claims before publication.

## Try an earlier milestone

- [V1 worker guide](./shorts_local_starter/README.md): submit a single render using an image already available in ComfyUI.
- [V2 editor guide](./shorts_full_short_v2/FULL_SHORT_GUIDE.md): test narration, captions, and assembly with the included clip without running ComfyUI, or render your own scenes from manually supplied stills.
- [V3 automatic guide](./shorts_auto_from_topic_v3/AUTOMATIC_FROM_TOPIC_GUIDE.md): more detail on local still generation and topic planning.
