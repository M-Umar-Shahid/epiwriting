"""
OpenAI Service for the Epiwriting application
Handles all OpenAI API interactions
"""

from openai import AsyncOpenAI, OpenAI
from core.config import settings
from utils.prompts import get_query_analysis_prompt
from typing import Dict, Any, Optional, Tuple
import json
import base64


class OpenAIService:
    """Service for managing OpenAI API interactions"""
    
    def __init__(self):
        """Initialize OpenAI clients"""
        try:
            self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            # Simple synchronous client for image generation (works fine in async context)
            self.image_client = OpenAI(api_key=settings.OPENAI_API_KEY)
        except Exception as e:
            print(f"Warning: Could not initialize OpenAI client: {e}")
            self.client = None
            self.image_client = None
    
    async def is_available(self) -> bool:
        """Check if OpenAI client is available"""
        return self.client is not None
    
    async def analyze_query(self, query_text: str, chat_history: Optional[list] = None) -> Tuple[bool, Optional[Dict[str, Any]], bool]:
        """
        Analyze user query to make three decisions:
        1. Whether RAG is needed
        2. What filters to apply (if any)
        3. Whether visualization is needed
        
        Args:
            query_text: User's query text
            chat_history: Previous conversation history for context (optional)
            
        Returns:
            Tuple of (needs_rag, filters, needs_visualization)
        """
        if not self.client:
            return (True, None, False)  # Default to RAG without filters
        
        try:
            print("\n" + "🤖"*40)
            print("🤖 OPENAI SERVICE - ANALYZE_QUERY START")
            print("🤖"*40)
            print(f"Query text: {query_text}")
            print(f"Chat history provided: {bool(chat_history and len(chat_history) > 0)}")
            if chat_history:
                print(f"Chat history length: {len(chat_history)} messages")
            print("🤖"*40 + "\n")
            
            # Format chat history for the prompt
            history_text = ""
            if chat_history and len(chat_history) > 0:
                history_messages = []
                for msg in chat_history[:-1]:  # Exclude current message
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                    if role != "system" and content:
                        history_messages.append(f"{role.capitalize()}: {content}")
                
                if history_messages:
                    history_text = "\n".join(history_messages)
                    
                print("\n" + "📝"*40)
                print("📝 FORMATTED HISTORY FOR PROMPT")
                print("📝"*40)
                print(f"History messages formatted: {len(history_messages)}")
                if history_text:
                    history_preview = history_text[:300].replace("\n", " ") + "..." if len(history_text) > 300 else history_text.replace("\n", " ")
                    print(f"History text preview: {history_preview}")
                print("📝"*40 + "\n")
            
            # Get the query analysis prompt with full history context
            analysis_prompt = get_query_analysis_prompt(query_text, history_text)
            
            print("\n" + "📄"*40)
            print("📄 ANALYSIS PROMPT GENERATED")
            print("📄"*40)
            print(f"Prompt length: {len(analysis_prompt)} characters")
            prompt_preview = analysis_prompt[:400].replace("\n", " ") + "..." if len(analysis_prompt) > 400 else analysis_prompt.replace("\n", " ")
            print(f"Prompt preview: {prompt_preview}")
            print("📄"*40 + "\n")
            
            # Simple message structure for analysis
            messages = [
                {"role": "system", "content": "You are a helpful assistant that analyzes user queries and makes structured decisions based on the conversation context. Return only valid JSON."},
                {"role": "user", "content": analysis_prompt}
            ]
            
            print("\n" + "🔮"*40)
            print("🔮 CALLING GPT-4O-MINI FOR ANALYSIS")
            print("🔮"*40)
            print("Model: gpt-4o-mini")
            print("Temperature: 0.1")
            print("Response format: JSON")
            print("🔮"*40 + "\n")
            
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            # Parse the response
            raw_response = response.choices[0].message.content
            
            print("\n" + "📦"*40)
            print("📦 RAW GPT RESPONSE")
            print("📦"*40)
            print(f"Response: {raw_response}")
            print("📦"*40 + "\n")
            
            result = json.loads(raw_response)
            
            # Extract the three decisions
            needs_rag = result.get("needs_rag", True)
            filters = result.get("filters", None)
            needs_visualization = result.get("needs_visualization", False)
            
            # Clean filters (remove None values)
            if filters and isinstance(filters, dict):
                filters = {k: v for k, v in filters.items() if v is not None}
                if not filters:
                    filters = None
            
            print("\n" + "🎯"*40)
            print("🎯 FINAL ANALYSIS DECISIONS")
            print("🎯"*40)
            print(f"  query_text: {query_text}")
            print(f"  needs_rag: {needs_rag}")
            print(f"  filters: {filters}")
            print(f"  needs_visualization: {needs_visualization}")
            print("🎯"*40 + "\n")
            
            return (needs_rag, filters, needs_visualization)
                
        except Exception as e:
            print("\n" + "❌"*40)
            print("❌ ANALYZE_QUERY ERROR")
            print("❌"*40)
            print(f"Error: {e}")
            print("Returning defaults: (True, None, False)")
            print("❌"*40 + "\n")
            return (True, None, False)  # Default to RAG without filters
    
    async def generate_chart_config(
        self,
        data_context: str,
        user_query: str,
        chat_history: Optional[str] = None
    ) -> Optional[Dict]:
        """
        Ask GPT to turn raw RAG data + query into a Plotly JSON spec.
        Uses gpt-4o-mini for fast, cheap chart configuration.
        
        Args:
            data_context: Raw data from knowledge base
            user_query: User's visualization request
            chat_history: Previous conversation history (optional)
            
        Returns:
            Dictionary with chart configuration or None on error
        """
        if not self.client:
            return None
        
        prompt = f"""You are a data-visualisation expert.  
Given the user query and the raw data below, output **only** a valid JSON object that
describes ONE Plotly chart.

User query: {user_query}
Chat history (for context, ignore if empty):
{chat_history or "None"}

Raw data (CSV-like or JSON-like, you must extract numbers):
{data_context[:8000]}

--- INSTRUCTIONS ---
* Choose the **best** chart type: "bar", "pie", "line", "scatter", "area", "heatmap", "choropleth"
* Provide **exact** numbers – never hallucinate.
* Return ONLY JSON, no markdown, no explanation.

For bar, line, scatter, area, and PIE charts (ALWAYS use x_data and y_data):
{{
  "chart_type": "bar|pie|line|scatter|area",
  "title": "Short descriptive title",
  "x_data": ["label1", "label2", ...],          # strings (for PIE: slice names)
  "y_data": [12, 34, ...],                     # numbers (for PIE: slice values)
  "labels": {{"x": "X-axis label", "y": "Y-axis label"}}   # optional
}}

For heatmaps (when comparing two dimensions):
{{
  "chart_type": "heatmap",
  "title": "Short descriptive title",
  "x_data": ["col1", "col2", ...],             # column labels
  "y_data": ["row1", "row2", ...],             # row labels  
  "z_data": [[v11, v12, ...], [v21, v22, ...]], # 2D array of values
  "labels": {{"x": "X-axis label", "y": "Y-axis label"}}
}}

For choropleth maps (geographic data by state/country):
{{
  "chart_type": "choropleth",
  "title": "Short descriptive title",
  "locations": ["SP", "RJ", "MG", ...],        # state/country codes
  "values": [100, 200, 150, ...],              # values for each location
  "locationmode": "Brazil"                     # "Brazil" or "USA-states"
}}"""

        try:
            print("\n" + "📊"*40)
            print("📊 GENERATING CHART CONFIG")
            print("📊"*40)
            print(f"User query: {user_query}")
            print(f"Data context length: {len(data_context)} chars")
            print("📊"*40 + "\n")
            
            resp = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                response_format={"type": "json_object"},
            )
            raw = resp.choices[0].message.content.strip()
            
            print("\n" + "✅"*40)
            print("✅ CHART CONFIG GENERATED")
            print("✅"*40)
            print(f"Response: {raw[:200]}..." if len(raw) > 200 else raw)
            print("✅"*40 + "\n")
            
            return json.loads(raw)
        except Exception as e:
            print(f"\n❌ Chart config error: {e}\n")
            return None
    
    def generate_image(self, prompt: str, size: str = "1792x1024") -> Optional[Dict[str, Any]]:
        """
        Generate an image using OpenAI's image generation API with HD quality
        
        Args:
            prompt: Image generation prompt
            size: Image size (default: 1792x1024 for HD)
            
        Returns:
            Dictionary with 'url' or 'content' (base64 bytes), or None if failed
        """
        if not self.image_client:
            return None
        
        # Enhanced prompt for better quality
        enhanced_prompt = (
            f"{prompt}\n"
            "Create a **high-resolution, professional, clean** image. "
            "Use **exact values** from the data above. "
            "No artistic flair, no 3-D, white background, crisp text."
        )
        
        try:
            print("\n" + "🎨"*40)
            print("🎨 OPENAI SERVICE - GENERATE_IMAGE START")
            print("🎨"*40)
            print(f"Prompt: {prompt[:200]}..." if len(prompt) > 200 else prompt)
            print(f"Size: {size}")
            print(f"Model: gpt-image-1")
            print(f"Quality: High")
            print("🎨"*40 + "\n")
            
            # Direct synchronous call with HD quality
            print("📞 Calling OpenAI Image API...")
            image_response = self.image_client.images.generate(
                model="gpt-image-1",
                prompt=enhanced_prompt,
                size=size,
                quality="high",
                n=1
            )
            
            print("✓ Image API call completed")
            
            # Handle both URL and base64 cases
            image_data = image_response.data[0]
            
            print("\n" + "🔍"*40)
            print("🔍 ANALYZING IMAGE RESPONSE")
            print("🔍"*40)
            print(f"Has URL attribute: {hasattr(image_data, 'url')}")
            print(f"Has b64_json attribute: {hasattr(image_data, 'b64_json')}")
            
            if hasattr(image_data, "url") and image_data.url:
                print(f"✅ Image returned as URL")
                print(f"URL: {image_data.url}")
                print("🔍"*40 + "\n")
                return {"type": "url", "data": image_data.url}
            elif hasattr(image_data, "b64_json") and image_data.b64_json:
                print(f"✅ Image returned as base64")
                print(f"Base64 length: {len(image_data.b64_json)} characters")
                print("🔍"*40 + "\n")
                image_bytes = base64.b64decode(image_data.b64_json)
                return {"type": "content", "data": image_bytes}
            
            print("❌ No valid image data in response")
            print("🔍"*40 + "\n")
            return None
                
        except Exception as e:
            print("\n" + "❌"*40)
            print("❌ GENERATE_IMAGE ERROR")
            print("❌"*40)
            print(f"Error: {e}")
            print(f"Error type: {type(e).__name__}")
            print("❌"*40 + "\n")
            return None
    
    async def stream_chat_completion(
        self,
        messages: list,
        model: str = "gpt-4o-mini",
        temperature: float = 0.1,
        max_completion_tokens: int = 2000
    ):
        """
        Stream chat completion from OpenAI
        
        Args:
            messages: List of message dictionaries
            model: Model to use (default: gpt-4o-mini)
            temperature: Temperature setting
            max_completion_tokens: Maximum completion tokens to generate
            
        Returns:
            Async generator of chat completion chunks
        """
        if not self.client:
            raise ValueError("OpenAI client is not available. Please check your API key configuration.")
        
        # Base parameters
        create_params = {
            "model": model,
            "messages": messages,
            "stream": True,
        }
        
        # GPT-5 has limited parameter support - only supports default values
        if "gpt-5" in model.lower():
            # GPT-5: Use defaults only (temperature=1, no max_tokens limit)
            pass
        else:
            # Other models: Support custom temperature and max_tokens
            create_params["temperature"] = temperature
            create_params["max_tokens"] = max_completion_tokens
        
        stream = await self.client.chat.completions.create(**create_params)
        
        return stream


# Singleton instance
_openai_service = None


def get_openai_service() -> OpenAIService:
    """Get or create OpenAI service singleton"""
    global _openai_service
    if _openai_service is None:
        _openai_service = OpenAIService()
    return _openai_service

