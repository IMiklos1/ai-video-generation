# Local Shorts generator — Windows + ComfyUI

> **NEW: Fully automatic image creation is available.** Start with [`AUTOMATIC_FROM_TOPIC_GUIDE.md`](AUTOMATIC_FROM_TOPIC_GUIDE.md). The sections below describe the older single-clip worker, which remains available for testing but is no longer the recommended way to create a whole Short.

This starter is tailored to your **working Wan 2.2 TI2V 5B API workflow**.

- Python 3.12 standard library only; no pip installation needed.
- Connects to the running ComfyUI Desktop HTTP API on `127.0.0.1:8188`.
- Changes **only** the start image, positive/optional negative prompt, seed, and output filename.
- Preserves 512 x 896, 49 frames, 24 FPS, 20 steps, and the original model settings.
- Queues jobs **one at a time** to protect the RTX 3060's 12 GB VRAM.
- Downloads finished `.mp4` into `videos/` and writes status JSON to `jobs/`.
- Accepts an HTTP `POST /jobs` request suitable for n8n's **HTTP Request** node.
- **Does not publish anything to YouTube.** Human approval remains mandatory later.

## 1. Install the starter

Extract the ZIP, for example to `C:\ShortsAutomation`. Keep the following together:

```text
C:\ShortsAutomation\
  shorts_worker.py
  workflow_api.json
  sheet_template.csv
  README.md
  jobs\                 (created automatically)
  videos\               (created automatically)
```

Your Python `3.12.9` is already sufficient. Your FFmpeg `9.0.2` is installed and will be used for video assembly in the next milestone, not this one.

## 2. Start ComfyUI and check the reference image

Launch ComfyUI Desktop. Make sure the image named **`gemini-nano-banana-01.png`** is visible in its `Load Image` dropdown. If you've renamed it, use that exact new filename in the request instead.

In PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8188/system_stats
```

This should return the system summary (as it already did for you).

## 3. Start the Python worker (PowerShell window #1)

```powershell
cd C:\ShortsAutomation
py .\shorts_worker.py
```

Expected:

```text
Worker listening on http://127.0.0.1:8765
ComfyUI: http://127.0.0.1:8188 | One GPU generation at a time
```

Leave this PowerShell window open. This is a local-only listener by default.

## 4. Trigger one test render (PowerShell window #2)

```powershell
$body = @{
  job_id = "saturn-test-001"
  image_filename = "gemini-nano-banana-01.png"
  prompt = "Smooth visible camera tracking motion past Saturn. Stable rings and atmosphere, realistic astronomy documentary footage, no transitions or text."
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/jobs -ContentType 'application/json' -Body $body
```

The response should say `queued` or `running`. Then check:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/jobs/saturn-test-001
```

Repeat the status check after a few minutes. When `status` is `completed`, look in `C:\ShortsAutomation\videos\saturn-test-001.mp4`. You can use a different `job_id` for a new generation.

If it reports `failed`, the response has an `error` field and usually a `comfy_prompt_id`. Inspect ComfyUI's job history before retrying. **Never blindly retry a running/unknown GPU job**, since it may still be completing.

## 5. n8n + Google Sheets design (next milestone)

The starter CSV (`sheet_template.csv`) proposes these columns:

| Column | Example | Purpose |
|---|---|---|
| `job_id` | `saturn-test-002` | Unique stable ID; prevents accidental duplicate GPU work |
| `topic` | `Saturn's rings` | Research / narration topic, not sent to current worker |
| `image_filename` | `gemini-nano-banana-01.png` | Existing file in ComfyUI `input` |
| `motion_prompt` | `Slow orbit ...` | Sent as `prompt` |
| `status` | `READY` | Human-controlled state |
| `comfy_prompt_id` | | ComfyUI trace ID after queuing |
| `video_path` | | Windows path returned on completion |
| `review_decision` | | Later `APPROVED` / `REJECTED` |
| `youtube_url` | | Filled **only after approved upload** |

For n8n, use **Google Sheets Trigger** (row added/updated) or scheduled polling:

1. Only process rows with `status = READY` and a nonempty `image_filename` and `motion_prompt`.
2. HTTP Request `POST http://host.docker.internal:8765/jobs` with JSON: `job_id`, `image_filename`, `prompt` (from `motion_prompt`).
3. Immediately update the Sheet to `QUEUED` (store `comfy_prompt_id` when available).
4. A **separate scheduled n8n workflow** polls `GET /jobs/{job_id}` for rows in `QUEUED`/`RUNNING` and updates statuses.
5. On `completed`, mark `RENDERED`. Later, narration/subtitles/FFmpeg produce a `REVIEW` draft.
6. Upload only after a human explicitly sets the final review status to `APPROVED`.

This separation is intentional: ComfyUI takes minutes per render; don't leave a single n8n HTTP request waiting for an entire generation. The worker persists job state, including errors, in `jobs/*.json`.

### Important: when n8n runs inside Docker Desktop

Docker containers ordinarily cannot reach a service bound only to Windows `127.0.0.1` via `host.docker.internal`. The recommended production arrangement depends on your exact n8n deployment, so first finish the PowerShell-only localhost test.

If you self-host n8n in a Docker Desktop container, you can *later* allow the worker to listen on a Windows network interface:

```powershell
$env:SHORTS_API_KEY = "PASTE_A_LONG_RANDOM_SECRET_HERE"
py .\shorts_worker.py --host 0.0.0.0
```

Create a proper random secret with `py -c "import secrets; print(secrets.token_urlsafe(32))"`. Put it in n8n's encrypted credential configuration as the `X-API-Key` HTTP header, **not in Google Sheets**. Restrict inbound port `8765` using Windows Firewall to the trusted local Docker network; never forward the port on your router or expose it publicly. Use `http://host.docker.internal:8765` from the container and test with `/health` first.

If you run n8n directly on Windows instead, leave the safer default `127.0.0.1` binding and use `http://127.0.0.1:8765`.

## Workflow-specific node mappings

This worker uses the IDs from **your** `Wan2_2_5B_SecondTry.json` API export:

| Node ID | Class | What the script modifies |
|---|---|---|
| `6` | `CLIPTextEncode` | Positive/motion prompt |
| `7` | `CLIPTextEncode` | Optional negative prompt |
| `56` | `LoadImage` | Starting image filename |
| `3` | `KSampler` | Random or explicit seed |
| `58` | `SaveVideo` | Filename prefix |
| `55` | `Wan22ImageToVideoLatent` | Preserved: 512x896 and 49 frames |

If you substantially change the workflow later, export a new API JSON and update the node mapping after checking the new IDs.

## Reliability and limits

- Jobs are idempotent by `job_id`: posting the exact same input twice returns the same existing job; changing data under an existing ID is an error.
- Only one GPU job executes at a time. You can submit multiple jobs safely; they queue.
- On a worker restart, previously `queued` or `running` jobs become `failed` with a restart message. Inspect ComfyUI history; a GPU job could still be running. Create a new ID only when safe.
- The worker's default render timeout is 40 minutes per job. It never force-cancels a ComfyUI process.
- On the same Windows PC, keep the default listener local. There is deliberately no public internet access.
- `image_filename` must reference an image already in ComfyUI's `input` directory. The next milestone will automate generating and uploading start images.
- The `.mp4` download assumes ComfyUI's `SaveVideo` output is accessible through the standard `/view` endpoint. If your ComfyUI Desktop build returns a different output format, the worker will report a clear failure for troubleshooting.

## Next milestones

1. **Image creation**: automatically create the stills and upload them to ComfyUI.
2. **Narration and captions**: local TTS and transcription/caption timing.
3. **Final edit**: FFmpeg combines scenes, voice, music (licensed), and subtitles; output 1080x1920 H.264.
4. **Review**: local draft + approval recorded in the Sheet.
5. **YouTube upload**: n8n uploads via authenticated YouTube API only after approval; never automatically publish unreviewed videos.

