import time
from pathlib import Path

import torch
from transformers import AutoModelForImageTextToText, AutoProcessor

MODEL = "tencent/WeMM-Video-2B"
FRAME_DIR = Path("/tmp/wemm-ab-frames")
TIMES = [5, 25, 45, 55]

PROMPT = (
    "Describe exactly what is visible in this image. "
    "Identify visible objects, their positions, and any apparent human activity. "
    "Distinguish clearly between what can be seen and what is uncertain. "
    "Do not invent details."
)

def main():
    print("Loading processor...")
    processor = AutoProcessor.from_pretrained(
        MODEL,
        trust_remote_code=True,
    )

    print("Loading model...")
    model = AutoModelForImageTextToText.from_pretrained(
        MODEL,
        trust_remote_code=True,
        dtype=torch.bfloat16,
        device_map="auto",
    )

    for t in TIMES:
        image = FRAME_DIR / f"frame-{t}.jpg"

        if not image.is_file():
            print(f"Missing image: {image}")
            continue

        print("\n" + "=" * 65)
        print(f"FRAME: {t} seconds")
        print("=" * 65)

        inputs = processor(
            question=PROMPT,
            images=str(image),
            return_tensors="pt",
        ).to(model.device)

        torch.cuda.synchronize()
        start = time.perf_counter()

        with torch.inference_mode():
            output = model.generate(
                **inputs,
                max_new_tokens=160,
                do_sample=False,
            )

        torch.cuda.synchronize()
        elapsed = time.perf_counter() - start

        completion = output[0, inputs.input_ids.shape[1]:]
        answer = processor.tokenizer.decode(
            completion,
            skip_special_tokens=True,
        )

        print(answer)
        print(f"\nTokens: {completion.shape[0]}")
        print(f"Time: {elapsed:.2f}s")

if __name__ == "__main__":
    main()
