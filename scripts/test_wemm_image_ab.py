import time
import torch
from pathlib import Path
from transformers import AutoModelForImageTextToText, AutoProcessor

MODEL = "tencent/WeMM-Video-2B"

TESTS = [
    ("A - Original", Path("/tmp/wemm-ab-frames/frame-25.jpg")),
    ("B - Upscaled", Path("/tmp/wemm-ab-enhanced/frame-25-upscaled.jpg")),
    ("C - Enhanced", Path("/tmp/wemm-ab-enhanced/frame-25-enhanced.jpg")),
]

PROMPT = (
    "Describe exactly what is visible in this image. "
    "Identify visible objects, their positions, and any apparent human activity. "
    "Distinguish clearly between what can be seen and what is uncertain. "
    "Do not invent details."
)

def main():
    for name, path in TESTS:
        if not path.is_file():
            raise FileNotFoundError(path)

    print("Loading processor...")
    processor = AutoProcessor.from_pretrained(
        MODEL, trust_remote_code=True
    )

    print("Loading model...")
    model = AutoModelForImageTextToText.from_pretrained(
        MODEL,
        trust_remote_code=True,
        dtype=torch.bfloat16,
        device_map="auto",
    )

    for name, path in TESTS:
        print("\n" + "=" * 70)
        print(name)
        print(f"Image: {path}")
        print(f"Size: {path.stat().st_size / 1024:.1f} KB")
        print("=" * 70)

        inputs = processor(
            question=PROMPT,
            images=str(path),
            return_tensors="pt",
        ).to(model.device)

        torch.cuda.synchronize()
        start = time.perf_counter()

        with torch.inference_mode():
            output = model.generate(
                **inputs,
                max_new_tokens=200,
                do_sample=False,
            )

        torch.cuda.synchronize()
        elapsed = time.perf_counter() - start

        completion = output[0, inputs.input_ids.shape[1]:]
        answer = processor.tokenizer.decode(
            completion, skip_special_tokens=True
        )

        print(answer)
        print(f"\nGenerated tokens: {completion.shape[0]}")
        print(f"Time: {elapsed:.2f}s")

if __name__ == "__main__":
    main()
