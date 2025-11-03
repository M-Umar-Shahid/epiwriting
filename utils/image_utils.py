"""
Image generation utility functions
Handles HD image generation as fallback for visualizations
"""

import asyncio
from typing import Dict, Any, Optional


async def generate_hd_image(
    openai_service,
    prompt: str,
    size: str = "1792x1024"
) -> Optional[Dict[str, Any]]:
    """
    Generate HD image using OpenAI's image generation API
    
    Args:
        openai_service: OpenAI service instance
        prompt: Image generation prompt
        size: Image size (default: 1792x1024 for HD)
        
    Returns:
        Dictionary with image data:
            - type: "url" or "content"
            - data: URL string or base64 bytes
        Returns None if generation fails
    """
    print("\n" + "🖼️ "*40)
    print("🖼️  GENERATING HD IMAGE")
    print("🖼️ "*40)
    print(f"Prompt length: {len(prompt)} characters")
    print(f"Size: {size}")
    print("🖼️ "*40 + "\n")
    
    # Generate in thread to avoid blocking
    image_result = await asyncio.to_thread(
        openai_service.generate_image,
        prompt,
        size
    )
    
    if image_result:
        print("\n" + "✅"*40)
        print("✅ HD IMAGE GENERATED SUCCESSFULLY")
        print("✅"*40)
        print(f"Type: {image_result['type']}")
        if image_result["type"] == "url":
            print(f"URL: {image_result['data']}")
        else:
            print(f"Content size: {len(image_result['data'])} bytes")
        print("✅"*40 + "\n")
    else:
        print("\n" + "❌"*40)
        print("❌ IMAGE GENERATION FAILED")
        print("❌"*40 + "\n")
    
    return image_result

