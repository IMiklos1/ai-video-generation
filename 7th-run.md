# Run 7: Generate a Short from a storyboard or a topic

[Project overview](./README.md) · [Reproduce the workflow](./SETUP.md)

V3 removed the need to create reference images by hand. ComfyUI first uses SDXL to generate stills and then Wan 2.2 to animate them. The editing stage from V2 adds Windows narration and captions and exports the final video.

## Saturn: start with a prepared storyboard

The [Saturn project JSON](./shorts_auto_from_topic_v3/project_saturn.json) already defined the story. The single-scene test generated a [starting still](./shorts_auto_from_topic_v3/projects/saturn_rings/stills/01.png) and animated it into [scene 01](./shorts_auto_from_topic_v3/projects/saturn_rings/clips/01.mp4). The full run followed the same process for all 14 scenes, producing the [25.9-second Saturn Short](./shorts_auto_from_topic_v3/projects/saturn_rings/renders/saturn_rings.mp4).

## Roman Empire: start with a question

The input was **"Why did the Roman Empire fall?"** Ollama ran `qwen2.5:7b-instruct` locally to write the [narration and scene plan](./shorts_auto_from_topic_v3/project_why_did_the_roman_empire_fall_20261129_194312.json). The same image, motion, and editing stages produced the [21.3-second Roman Empire draft](./shorts_auto_from_topic_v3/projects/why_did_the_roman_empire_fall_20261129_194312/renders/why_did_the_roman_empire_fall_20261129_194312.mp4).

This demonstrated topic-to-draft generation, not automated fact-checking or publishing. The generated plan is marked unverified.