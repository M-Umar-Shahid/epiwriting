"""
OpenAI Service for the Epiwriting application
Handles all OpenAI API interactions
"""

from openai import AsyncOpenAI, OpenAI
from core.config import settings
from utils.prompts import get_query_analysis_prompt, get_dynamic_top_k_prompt
from typing import Dict, Any, Optional, Tuple, List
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
    
    async def analyze_query(self, query_text: str, chat_history: Optional[list] = None, available_namespaces: Optional[List[str]] = None, disease_name: str = "") -> Tuple[bool, Optional[Dict[str, Any]], bool, Optional[List[str]]]:
        """
        Analyze user query to make four decisions:
        1. Whether RAG is needed
        2. What filters to apply (if any)
        3. Whether visualization is needed
        4. Which namespaces to target (for faster queries)
        
        Args:
            query_text: User's query text
            chat_history: Previous conversation history for context (optional)
            available_namespaces: List of available namespace strings for the current disease (optional)
            disease_name: Name of the current disease profile (optional)
            
        Returns:
            Tuple of (needs_rag, filters, needs_visualization, target_namespaces)
        """
        if not self.client:
            return (True, None, False, None)  # Default to RAG without filters, all namespaces
        
        try:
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
            
            # Get the query analysis prompt with full history context and namespace info
            analysis_prompt = get_query_analysis_prompt(query_text, history_text, available_namespaces, disease_name)
            
            # Simple message structure for analysis
            messages = [
                {"role": "system", "content": "You are a helpful assistant that analyzes user queries and makes structured decisions based on the conversation context. Return only valid JSON."},
                {"role": "user", "content": analysis_prompt}
            ]
            
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            # Parse the response
            raw_response = response.choices[0].message.content
            
            # Log raw response for debugging
            print("\n" + "-"*80)
            print("📋 RAW QUERY ANALYSIS RESPONSE")
            print("-"*80)
            print(f"  Raw JSON Response: {raw_response}")
            print("-"*80 + "\n")
            
            result = json.loads(raw_response)
            
            # Extract the four decisions
            needs_rag = result.get("needs_rag", True)
            filters = result.get("filters", None)
            needs_visualization = result.get("needs_visualization", False)
            target_namespaces = result.get("target_namespaces", None)
            
            # Log parsed results before cleaning
            print("\n" + "-"*80)
            print("🔧 PARSED QUERY ANALYSIS")
            print("-"*80)
            print(f"  Needs RAG (raw): {needs_rag}")
            print(f"  Filters (raw): {filters}")
            print(f"  Needs Visualization (raw): {needs_visualization}")
            print(f"  Target Namespaces (raw): {target_namespaces}")
            print("-"*80 + "\n")
            
            # Clean filters (remove None values)
            if filters and isinstance(filters, dict):
                filters = {k: v for k, v in filters.items() if v is not None}
                if not filters:
                    filters = None
                else:
                    print(f"  ✅ Filters after cleaning: {filters}")
            else:
                print(f"  ⚠️  No filters extracted or filters is not a dict")
            
            # Validate target_namespaces
            if target_namespaces is not None:
                if not isinstance(target_namespaces, list):
                    print(f"  ⚠️  target_namespaces is not a list, setting to None")
                    target_namespaces = None
                elif len(target_namespaces) == 0:
                    print(f"  ⚠️  target_namespaces is empty list, setting to None (will query all)")
                    target_namespaces = None
                else:
                    print(f"  ✅ Target namespaces: {target_namespaces}")
            
            return (needs_rag, filters, needs_visualization, target_namespaces)
                
        except Exception as e:
            print(f"Error in analyze_query: {e}")
            return (True, None, False, None)  # Default to RAG without filters, all namespaces
    
    async def determine_top_k(self, query_text: str, chat_history: Optional[str] = None, is_visualization: bool = False) -> int:
        """
        Determine optimal top_k value for RAG queries based on query complexity.
        For visualizations, typically needs more records.
        
        Args:
            query_text: User's query text
            chat_history: Previous conversation history (formatted as string)
            is_visualization: Whether this is for a visualization request
            
        Returns:
            Optimal top_k value (between 100 and 10000)
        """
        if not self.client:
            # Default values based on visualization flag
            return 5000 if is_visualization else 1000
        
        try:
            # Format chat history for the prompt
            history_text = chat_history or ""
            
            # Get the dynamic top_k prompt
            analysis_prompt = get_dynamic_top_k_prompt(query_text, history_text)
            
            # Simple message structure for analysis
            messages = [
                {"role": "system", "content": "You are a helpful assistant that analyzes queries and determines optimal data retrieval parameters. Return only valid JSON."},
                {"role": "user", "content": analysis_prompt}
            ]
            
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            # Parse the response
            raw_response = response.choices[0].message.content
            result = json.loads(raw_response)
            
            # Extract top_k value
            top_k = result.get("top_k", 1000)
            
            # Clamp between 100 and 10000
            top_k = max(100, min(10000, int(top_k)))
            
            # For visualizations, ensure minimum of 2000
            if is_visualization and top_k < 2000:
                top_k = 2000
            
            print(f"Determined top_k: {top_k} (reasoning: {result.get('reasoning', 'N/A')})")
            
            return top_k
                
        except Exception as e:
            print(f"Error in determine_top_k: {e}")
            # Default values based on visualization flag
            return 5000 if is_visualization else 1000
    
    async def determine_top_k(self, query_text: str, chat_history: Optional[str] = None, is_visualization: bool = False) -> int:
        """
        Determine optimal top_k value for RAG queries based on query complexity.
        For visualizations, typically needs more records.
        
        Args:
            query_text: User's query text
            chat_history: Previous conversation history (formatted as string)
            is_visualization: Whether this is for a visualization request
            
        Returns:
            Optimal top_k value (between 100 and 10000)
        """
        if not self.client:
            # Default values based on visualization flag
            return 5000 if is_visualization else 1000
        
        try:
            # Format chat history for the prompt
            history_text = chat_history or ""
            
            # Get the dynamic top_k prompt
            analysis_prompt = get_dynamic_top_k_prompt(query_text, history_text)
            
            # Simple message structure for analysis
            messages = [
                {"role": "system", "content": "You are a helpful assistant that analyzes queries and determines optimal data retrieval parameters. Return only valid JSON."},
                {"role": "user", "content": analysis_prompt}
            ]
            
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            # Parse the response
            raw_response = response.choices[0].message.content
            result = json.loads(raw_response)
            
            # Extract top_k value
            top_k = result.get("top_k", 1000)
            
            # Clamp between 100 and 10000
            top_k = max(100, min(10000, int(top_k)))
            
            # For visualizations, ensure minimum of 2000
            if is_visualization and top_k < 2000:
                top_k = 2000
            
            print(f"Determined top_k: {top_k} (reasoning: {result.get('reasoning', 'N/A')})")
            
            return top_k
                
        except Exception as e:
            print(f"Error in determine_top_k: {e}")
            # Default values based on visualization flag
            return 5000 if is_visualization else 1000
    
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
            resp = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                response_format={"type": "json_object"},
            )
            raw = resp.choices[0].message.content.strip()
            return json.loads(raw)
        except Exception as e:
            print(f"Error generating chart config: {e}")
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
            # Direct synchronous call with HD quality
            image_response = self.image_client.images.generate(
                model="gpt-image-1",
                prompt=enhanced_prompt,
                size=size,
                quality="high",
                n=1
            )
            
            # Handle both URL and base64 cases
            image_data = image_response.data[0]
            
            if hasattr(image_data, "url") and image_data.url:
                return {"type": "url", "data": image_data.url}
            elif hasattr(image_data, "b64_json") and image_data.b64_json:
                image_bytes = base64.b64decode(image_data.b64_json)
                return {"type": "content", "data": image_bytes}
            
            return None
                
        except Exception as e:
            print(f"Error generating image: {e}")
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
        
        # GPT-5 has limited parameter support - does NOT support max_tokens or max_completion_tokens
        if "gpt-5" in model.lower():
            # GPT-5: No token limit parameter supported - uses model default (~32k output)
            # Temperature is also ignored by GPT-5, uses default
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

