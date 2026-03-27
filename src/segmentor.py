"""
Removes the background from a clothing crop using rembg,
returning a transparent RGBA PNG image.
"""

import numpy as np
from PIL import Image
from rembg import remove


def remove_background(image_bgr: np.ndarray) -> Image.Image:
    """
    Takes a BGR numpy array (OpenCV format), removes the background,
    and returns a PIL Image in RGBA mode with a transparent background.
    """
    # Convert BGR → RGB for PIL
    image_rgb = image_bgr[:, :, ::-1]
    pil_image = Image.fromarray(image_rgb)

    # rembg handles model loading and inference
    result = remove(pil_image)
    return result


def save_transparent(image: Image.Image, output_path: str) -> None:
    """Save a PIL RGBA image as a PNG with transparency."""
    if image.mode != "RGBA":
        image = image.convert("RGBA")
    image.save(output_path, format="PNG")
    print(f"  Saved: {output_path}")
