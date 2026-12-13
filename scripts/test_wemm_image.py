import time
from pathlib import Path

import torch
from transformers import AutoModelForImageTextToText, AutoProcessor

MODEL = "tencent/WeMM-Video-2B"
IMAGE = Path(
    "vendor/WeMM-Video/examples/media/apollo-11-earth.jpg"
).resolve()

PROMPT = (
    "What is shown in this photograph? "
    "Identify the main subject and describe the visible scene "
    "and its characteristics. Do not guess details that are not visible."
)

def main():
    if not IMAGE.is_file():
        raise FileNotFoundError(f"Image not found: {IMAGE}")

    print("=" * 60)
    print("WeMM-Video 2B - Static Image Test")
    print("=" * 60)
    print(f"Model: {MODEL}")
    print(f"Image: {IMAGE}")
    print(f"Image size: {IMAGE.stat().st_size / 1024:.1f} KB")
    print(f"GPU: {torch.cuda.get_device_name(0)}")

    print("\n[1/3] Loading processor...")
    processor = AutoProcessor.from_pretrained(
        MODEL,
        trust_remote_code=True,
    )

    print("\n[2/3] Loading model...")
    model = AutoModelForImageTextToText.from_pretrained(
        MODEL,
        trust_remote_code=True,
        dtype=torch.bfloat16,
        device_map="auto",
    )

    print("\n[3/3] Processing image...")
    inputs = processor(
        question=PROMPT,
        images=str(IMAGE),
        return_tensors="pt",
    ).to(model.device)

    print(f"Input device: {model.device}")
    print(f"Input IDs shape: {tuple(inputs.input_ids.shape)}")

    if "pixel_values" in inputs:
        print(f"Pixel values shape: {tuple(inputs.pixel_values.shape)}")

    if "image_grid_thw" in inputs:
        print(f"Image grid: {inputs.image_grid_thw.tolist()}")

    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()

    memory_before = torch.cuda.memory_allocated() / 1024**3
    start = time.perf_counter()

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            max_new_tokens=256,
            do_sample=False,
        )

    torch.cuda.synchronize()
    elapsed = time.perf_counter() - start

    completion = output[0, inputs.input_ids.shape[1]:]
    answer = processor.tokenizer.decode(
        completion,
        skip_special_tokens=True,
    )

    memory_after = torch.cuda.memory_allocated() / 1024**3
    peak_memory = torch.cuda.max_memory_allocated() / 1024**3

    print("\n" + "=" * 60)
    print("MODEL OUTPUT")
    print("=" * 60)
    print(answer)

    print("\n" + "=" * 60)
    print("PERFORMANCE")
    print("=" * 60)
    print(f"Generation time: {elapsed:.2f} seconds")
    print(f"Generated tokens: {completion.shape[0]}")
    print(f"Allocated before generation: {memory_before:.2f} GB")
    print(f"Allocated after generation: {memory_after:.2f} GB")
    print(f"Peak allocated during generation: {peak_memory:.2f} GB")

if __name__ == "__main__":
    main()
