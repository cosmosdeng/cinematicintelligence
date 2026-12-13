import os
import torch
from pathlib import Path
from transformers import AutoProcessor, AutoModelForImageTextToText

VIDEO = Path("/tmp/test.mov")
OUTPUT = Path("/tmp/wemm-test")

TIMES = {
    "frame-32": 32.17,
    "frame-45": 45.03,
}

MODEL_ID = "tencent/WeMM-Video-2B"

PROMPT = """Describe the image in detail.

Identify:
1. The people and their visible physical appearance.
2. Clothing and other visible objects.
3. The surrounding environment.
4. Their posture, facial expression, and apparent activity.
5. The spatial relationships between the subjects and objects.

Focus exclusively on visual evidence.
Do not use subtitles or infer information from text.
Do not guess identities, occupations, or events that cannot be established visually.
"""

OUTPUT.mkdir(parents=True, exist_ok=True)

for name, timestamp in TIMES.items():
    image_path = OUTPUT / f"{name}.jpg"

    import subprocess
    subprocess.run([
        "/usr/bin/ffmpeg", "-y",
        "-ss", str(timestamp),
        "-i", str(VIDEO),
        "-frames:v", "1",
        "-q:v", "2",
        str(image_path),
        "-loglevel", "error"
    ], check=True)

print("Loading processor...")
processor = AutoProcessor.from_pretrained(
    MODEL_ID,
    trust_remote_code=True
)

print("Loading model...")
model = AutoModelForImageTextToText.from_pretrained(
    MODEL_ID,
    trust_remote_code=True,
    dtype=torch.bfloat16,
    device_map="auto"
)

for name in TIMES:
    image_path = OUTPUT / f"{name}.jpg"

    print(f"\n{'='*60}")
    print(f"Testing: {name}")
    print(f"{'='*60}")

    inputs = processor(
        question=PROMPT,
        images=str(image_path),
        return_tensors="pt"
    ).to(model.device)

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            max_new_tokens=512,
            do_sample=False
        )

    completion = output[0, inputs.input_ids.shape[1]:]
    result = processor.tokenizer.decode(
        completion,
        skip_special_tokens=True
    )

    print(result)

    with open(OUTPUT / f"{name}.txt", "w", encoding="utf-8") as f:
        f.write(result)

print("\nAll tests completed.")
print(f"Results saved to: {OUTPUT}")
