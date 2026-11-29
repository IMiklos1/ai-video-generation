# How the video workflow works

[Back to the project overview](./README.md) · [Windows setup and commands](./SETUP.md)

## From topic to draft

| Stage | Tool | What happens |
| --- | --- | --- |
| **1. Plan the story** | Ollama with `qwen2.5:7b-instruct`, or a prepared JSON storyboard | The topic-based route writes a narration and a 14-scene plan. Each scene has an image prompt for what to show and a motion prompt for how to animate it. The prepared [Saturn storyboard](./shorts_auto_from_topic_v3/project_saturn.json) lets you skip Ollama. |
| **2. Generate starting images** | ComfyUI Desktop with Stable Diffusion XL Base 1.0 | SDXL creates a portrait still from each image prompt. The pipeline saves the PNG and uploads it to ComfyUI as the starting image for the video stage. This replaces the earlier practice of creating and importing reference images by hand. |
| **3. Animate the scenes** | ComfyUI Desktop with Wan 2.2 TI2V 5B | Wan animates each still using its motion prompt. The saved workflow renders 49 frames at 24 fps and 512 × 896, giving about two seconds per shot. V3 makes all requested stills before animating them to avoid switching models for every scene. |
| **4. Narrate and caption** | Windows PowerShell with an installed Windows SAPI voice | The assembler turns the narration into a WAV file, measures its length with FFprobe, and estimates caption timings from the text. These are not speech-aligned captions. |
| **5. Edit and export** | FFmpeg | The assembler joins the clips in storyboard order, crops and scales them to 1080 × 1920, burns in captions, adds narration, and exports an H.264/AAC MP4 at 24 fps. It expects 20–30 seconds of narration and enough footage to cover it. |
| **6. Review** | Human review | Check the claims, visual accuracy, pacing, voice, and caption timing before sharing. Uploading is outside the pipeline. |

Python coordinates the steps and talks to the local services. V3 calls ComfyUI directly; it does not require the separate V1 render worker, n8n, Google Sheets, or a hosted generation API. The Gemini Nano Banana image belongs to the manual experiment, not the current local pipeline.

## What the experiments established

- **It helps to separate composition from motion.** The first two manual runs described both in a text prompt. In [run 3](./3rd-run.md), a reference image supplied the composition while the prompt focused on camera movement and preserving the reference.
- **Rendering a scene and editing a Short are separate milestones.** [V1](./5th-run.md) reproduced the single-clip workflow through the API. [V2](./6th-run.md) tested narration, captions, and export without spending GPU time on 14 new shots: the same clip was repeated in every scene slot.
- **V3 removed the manual image step and added topic planning.** [Run 7](./7th-run.md) saved two different demonstrations: a Saturn Short from a prepared storyboard and a Roman Empire draft from a topic. The saved final MP4s run about 25.9 and 21.3 seconds respectively.

## Where V3 puts the results

For a storyboard stored in the V3 folder, outputs go under `projects\<project-id>\`:

| Path within the project | Contents |
| --- | --- |
| `stills\` | SDXL starting images, one PNG per scene |
| `clips\` | Wan-generated shots, one MP4 per scene |
| `project_generated.json` | Working copy of the storyboard with ComfyUI's uploaded image names |
| `build\<project-id>\` | Narration text and WAV, caption file, and clip list |
| `renders\<project-id>.mp4` | Final draft for review |

Completed stills and clips are reused on a rerun. If generation was interrupted before a result was saved locally, check ComfyUI's queue and history before retrying. If you want to test new prompts without reusing the old media, use a new project ID.

## What is not automated

Topic-generated scripts are marked **unverified**. You can supply verified notes with `--facts-file`, but that does not verify the model's output. The Windows voice is a basic offline voice, and caption timing is approximate. The [V1 integration notes](./shorts_local_starter/README.md#5-n8n--google-sheets-design-next-milestone) describe a possible n8n and Google Sheets setup; it is not part of the current production flow. No version uploads to YouTube.
