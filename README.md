# AI short video generation

A Windows project that started with manually rendering Saturn clips in ComfyUI and grew into a local workflow that turns a topic into a narrated, captioned vertical video draft. The early experiments tested framing and motion; the Python versions automated rendering, editing, and finally storyboard and image generation.

The current workflow can take either a prepared storyboard or a single topic. It saves an MP4 for review; it does not fact-check the script or publish the video.

## What was built

| Stage | What changed | Saved example |
| --- | --- | --- |
| **Manual ComfyUI, runs 1-4** | Tested text prompts for Saturn, then used a Gemini-generated reference image to guide the composition. | [Fourth Saturn clip](./video/result-04.mp4) |
| **[V1: Local render worker](./shorts_local_starter/), run 5** | Replaced the manual render submission with a Python worker that sends one clip job at a time to ComfyUI and saves the result. | [Worker-rendered clip](./shorts_local_starter/videos/saturn-test-001.mp4) |
| **[V2: Full Short assembly](./shorts_full_short_v2/), run 6** | Added a scene plan, narration, captions, and FFmpeg editing. The saved demo repeats one clip to prove the editing process. | [Saturn editor demo](./shorts_full_short_v2/renders/saturn_rings.mp4) |
| **[V3: Automatic generation](./shorts_auto_from_topic_v3/), run 7** | Added SDXL still generation and optional Ollama storyboard generation. The pipeline can now make separate shots from a prepared plan or start with a topic. | [Saturn Short](./shorts_auto_from_topic_v3/projects/saturn_rings/renders/saturn_rings.mp4) · [Roman Empire draft](./shorts_auto_from_topic_v3/projects/why_did_the_roman_empire_fall_20261129_194312/renders/why_did_the_roman_empire_fall_20261129_194312.mp4) |

## Start here

- [Workflow](./WORKFLOW.md) explains how the production stages fit together, which tools do what, and what still needs human review.
- [Windows setup and running](./SETUP.md) covers the ComfyUI models, local dependencies, and commands for one scene, a storyboard, or a new topic.
- **Experiment notes:** [1: First text prompt](./1st-run.md) · [2: Wider framing](./2nd-run.md) · [3: Reference image](./3rd-run.md) · [4: Manual baseline](./4th-run.md) · [5: API render](./5th-run.md) · [6: Editor demo](./6th-run.md) · [7: Topic-to-video](./7th-run.md).

The root is the starting point for the documentation. The version folders preserve the Python tools and their examples; [img/](./img/) holds the setup and experiment screenshots and the Gemini reference image, and [video/](./video/) holds the original manual renders.
