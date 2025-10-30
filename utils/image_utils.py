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


def enhance_image_prompt(base_prompt: str, data_context: str = "") -> str:
    """
    Enhance image generation prompt with quality instructions
    
    Args:
        base_prompt: Base prompt from user/system
        data_context: Optional data context to include
        
    Returns:
        Enhanced prompt string
    """
    enhancements = [
        "Create a **high-resolution, professional, clean** image.",
        "Use **exact values** from the data above.",
        "No artistic flair, no 3-D, white background, crisp text.",
        "Follow academic publication standards for medical research."
    ]
    
    parts = [base_prompt]
    
    if data_context:
        parts.append(f"\nData context:\n{data_context[:500]}")  # Limit context
    
    parts.extend(enhancements)
    
    return "\n".join(parts)


def get_optimal_image_size(content_type: str = "chart") -> str:
    """
    Get optimal image size based on content type
    
    Args:
        content_type: Type of content (chart, infographic, diagram)
        
    Returns:
        Size string (e.g., "1792x1024")
    """
    size_map = {
        "chart": "1792x1024",        # Wide format for charts
        "infographic": "1024x1792",  # Tall format for infographics
        "diagram": "1024x1024",      # Square for diagrams
        "default": "1792x1024"       # Default HD size
    }
    
    return size_map.get(content_type, size_map["default"])


def validate_image_result(image_result: Optional[Dict[str, Any]]) -> bool:
    """
    Validate image generation result
    
    Args:
        image_result: Result dictionary from image generation
        
    Returns:
        True if valid, False otherwise
    """
    if not image_result:
        return False
    
    if "type" not in image_result or "data" not in image_result:
        return False
    
    if image_result["type"] not in ["url", "content"]:
        return False
    
    if not image_result["data"]:
        return False
    
    return True

