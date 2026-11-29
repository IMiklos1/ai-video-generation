# Run 5: Automate one clip through the ComfyUI API

[Project overview](./README.md) · [Next: editor demo](./6th-run.md)

The [V1 Python worker](./shorts_local_starter/README.md) automated the render tested in [run 4](./4th-run.md). The reference image still had to be available in ComfyUI. Instead of clicking through the interface, a local HTTP request supplied the image filename and motion prompt. The worker submitted the job, waited for ComfyUI, and saved the MP4 and job status.

The [worker-rendered Saturn clip](./shorts_local_starter/videos/saturn-test-001.mp4) matches the manual baseline's duration and frame size. It is a separate render file, not a byte-for-byte copy. The milestone was automating one scene, not assembling a complete Short.