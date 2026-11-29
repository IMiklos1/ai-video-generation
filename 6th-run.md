# Run 6: Assemble a full Short from a repeated clip

[Project overview](./README.md) · [Next: automatic generation](./7th-run.md)

[V2](./shorts_full_short_v2/FULL_SHORT_GUIDE.md) added a [Saturn storyboard](./shorts_full_short_v2/project_saturn.json) with narration and 14 scenes. Each scene describes what its starting image should show, how it should move, and which reference filename to use.

To test the editor without creating 14 separate shots, this run reused the [two-second Saturn clip](./shorts_full_short_v2/sample_saturn.mp4) in every scene slot. Windows SAPI generated the narration from the JSON, and FFmpeg assembled the clips with estimated captions. The [CSV template](./shorts_full_short_v2/sheet_template.csv) was for a possible spreadsheet integration, not the source of the narration or captions.

The [saved editor demo](./shorts_full_short_v2/renders/saturn_rings.mp4) runs about 25.9 seconds at 1080 × 1920. It proves the editing process, not the generation of distinct scenes.