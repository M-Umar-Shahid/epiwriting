"""
OpenAI Service for the Epiwriting application
Handles all OpenAI API interactions
"""

from openai import AsyncOpenAI, OpenAI
from core.config import settings
from utils.prompts import get_query_analysis_prompt, get_chart_generation_system_prompt
from typing import Dict, Any, Optional, Tuple, List
import json
import base64
import asyncio


class OpenAIService:
    """Service for managing OpenAI API interactions"""
    
    def __init__(self):
        """Initialize OpenAI clients"""
        try:
            # Async client for standard chat/completions, etc.
            self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

            # Synchronous client for images
            self.image_client = OpenAI(api_key=settings.OPENAI_API_KEY)
            
            # Synchronous client for Assistants v2 (requires beta header)
            self.assistants_client = OpenAI(
                api_key=settings.OPENAI_API_KEY,
                default_headers={"OpenAI-Beta": "assistants=v2"}
            )
        except Exception as e:
            print(f"Warning: Could not initialize OpenAI client: {e}")
            self.client = None
            self.image_client = None
            self.assistants_client = None
    
    # ------------------------------------------------------------------
    # Assistants (Code Interpreter) helpers
    # ------------------------------------------------------------------

    def create_code_interpreter_assistant(
        self,
        instructions: str = "You are a senior medical data analyst using Code Interpreter (Python, pandas, stats). When asked a question, write and run Python code to answer the question.",
        name: str = "Medical Data Analyst",
        model: str = "gpt-4o",
    ) -> Optional[str]:
        """
        Create an Assistant with the Code Interpreter tool, using the pattern:

            from openai import OpenAI
            client = OpenAI()

            my_assistant = client.beta.assistants.create(
                instructions="You are a senior medical data analyst using Code Interpreter (Python, pandas, stats). When asked a question, write and run Python code to answer the question.",
                name="Medical Data Analyst",
                tools=[{"type": "code_interpreter"}],
                model="gpt-4o",
            )

        Returns:
            assistant_id (str) if created successfully, otherwise None.
        """
        if not self.assistants_client:
            print("create_code_interpreter_assistant: Assistants v2 client is not available.")
            return None

        try:
            client = self.assistants_client 
            assistant = client.beta.assistants.create(
                instructions=instructions,
                name=name,
                tools=[{"type": "code_interpreter"}],
                model=model,
            )
            print(f"✅ Created assistant '{name}' with id: {assistant.id}")
            return assistant.id
        except Exception as e:
            import traceback
            print("❌ Error creating code-interpreter assistant:")
            print(e)
            print(traceback.format_exc())
            return None
    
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
            Tuple of (needs_rag, filters, needs_visualization, response_type, target_namespaces)
        """
        if not self.client:
            return (True, None, False, "text_only", None)  # Default to RAG without filters, text only, all namespaces
        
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
            
            # Log the prompt being sent for query analysis
            print("\n" + "="*80)
            print("📤 PROMPT SENT TO OPENAI (analyze_query)")
            print("="*80)
            print(f"Model: gpt-4o-mini")
            print(f"Temperature: 0.1")
            print(f"Response Format: json_object")
            print("-"*80)
            for i, msg in enumerate(messages):
                role = msg.get("role", "unknown")
                content = msg.get("content", "")
                # Truncate very long content for readability
                if isinstance(content, str) and len(content) > 2000:
                    content_preview = content[:2000] + f"\n... [TRUNCATED - {len(content)} total chars]"
                else:
                    content_preview = content
            #     print(f"\n[{i}] Role: {role.upper()}")
            #     print(f"Content:\n{content_preview}")
            #     print("-"*80)
            # print("="*80 + "\n")
            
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
            
            # Extract the five decisions
            needs_rag = result.get("needs_rag", True)
            filters = result.get("filters", None)
            needs_visualization = result.get("needs_visualization", False)
            response_type = result.get("response_type", "text_only")
            target_namespaces = result.get("target_namespaces", None)
            
            # Validate response_type
            valid_response_types = ["text_only", "visualization_only", "text_and_visualization", "multiple_visualizations", "visualization_with_text"]
            if response_type not in valid_response_types:
                print(f"  ⚠️  Invalid response_type '{response_type}', defaulting to 'text_only'")
                # Auto-detect based on needs_visualization
                if needs_visualization:
                    response_type = "visualization_with_text"  # Default for visualization requests
                else:
                    response_type = "text_only"
            
            # Log parsed results before cleaning
            print("\n" + "-"*80)
            print("🔧 PARSED QUERY ANALYSIS")
            print("-"*80)
            print(f"  Needs RAG (raw): {needs_rag}")
            print(f"  Filters (raw): {filters}")
            print(f"  Needs Visualization (raw): {needs_visualization}")
            print(f"  Response Type (raw): {response_type}")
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
            
            return (needs_rag, filters, needs_visualization, response_type, target_namespaces)
                
        except Exception as e:
            print(f"Error in analyze_query: {e}")
            return (True, None, False, "text_only", None)  # Default to RAG without filters, text only, all namespaces
    
    async def generate_chart_config(
        self,
        data_context: str,
        user_query: str,
        chat_history: Optional[str] = None
    ) -> Optional[Dict]:
        """
        Generate a beautiful, professional Plotly chart configuration using GPT-4o.
        Returns full Plotly JSON with data, layout, and config for interactive charts.
        
        This function uses a professional system prompt to create publication-ready charts
        that match ChatGPT Custom GPT quality with proper styling, colors, and interactivity.
        
        Args:
            data_context: Raw data from knowledge base (formatted context)
            user_query: User's visualization request
            chat_history: Previous conversation history (optional)
            
        Returns:
            Dictionary with full Plotly configuration:
            {
                "data": [...],      # Plotly trace objects
                "layout": {...},    # Plotly layout object
                "config": {...}     # Optional: Plotly config for toolbar
            }
            Returns None on error
        """
        if not self.client:
            return None
        
        # Get the professional chart generation system prompt
        system_prompt = get_chart_generation_system_prompt()
        
        # Build user prompt with data and context
        history_section = ""
        if chat_history:
            history_section = f"""
CHAT HISTORY (for context):
{chat_history}

---
"""
        
        # Truncate data context to avoid token limits (keep enough for good charts)
        # For chart generation, we need more data than image generation
        data_preview = data_context[:12000]  # Increased for better data coverage
        
        # If data is very long, add truncation notice
        if len(data_context) > 12000:
            data_preview += "\n\n[Additional data available but truncated for context length]"
        
        user_prompt = f"""{history_section}USER QUERY: {user_query}

RAW DATA FROM KNOWLEDGE BASE (extract EXACT numbers from this data):
{data_preview}

---
Based on the user query and the raw data above, generate a beautiful, professional interactive Plotly chart.

CRITICAL REQUIREMENTS:
1. **CHART TYPE**: If the user explicitly mentions a chart type (e.g., "pie chart", "bar chart", "line chart"), you MUST use that exact chart type. Otherwise, default to LINE CHART for trends over time.
2. **PIE CHARTS**: If creating a pie chart, use "labels" and "values" fields (NOT "x" and "y"). Format: {{"type": "pie", "labels": [...], "values": [...]}}
3. Extract EXACT numbers from the data - never invent or estimate values
4. Use the professional styling rules from the system prompt
5. Return ONLY valid JSON with "data" and "layout" keys
6. No markdown, no code blocks, no explanations - just pure JSON

Return the chart configuration now."""

        try:
            # Log the prompt being sent for chart generation
            chart_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
            
            print("\n" + "="*80)
            print("📤 PROMPT SENT TO OPENAI (generate_chart_config)")
            print("="*80)
            print(f"Model: gpt-4o")
            print(f"Temperature: 0.3")
            print(f"Max Tokens: 3000")
            print(f"Response Format: json_object")
            print("-"*80)
            for i, msg in enumerate(chart_messages):
                role = msg.get("role", "unknown")
                content = msg.get("content", "")
                # Truncate very long content for readability
                if isinstance(content, str) and len(content) > 2000:
                    content_preview = content[:2000] + f"\n... [TRUNCATED - {len(content)} total chars]"
                else:
                    content_preview = content
                print(f"\n[{i}] Role: {role.upper()}")
                print(f"Content:\n{content_preview}")
                print("-"*80)
            print("="*80 + "\n")
            
            # Use gpt-4o for better quality (not gpt-4o-mini)
            # Temperature 0.3 for creative design while maintaining data accuracy
            resp = await self.client.chat.completions.create(
                model="gpt-4o",
                messages=chart_messages,
                temperature=0.3,
                max_tokens=3000,  # Increased for full chart configs
                response_format={"type": "json_object"},
            )
            
            raw = resp.choices[0].message.content.strip()
            
            # Clean up JSON if wrapped in markdown code blocks
            if raw.startswith("```json"):
                raw = raw[7:]
            elif raw.startswith("```"):
                raw = raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            
            raw = raw.strip()
            
            # Parse JSON
            chart_config = json.loads(raw)
            
            # Ensure we have the required structure
            if "data" not in chart_config:
                print(f"Warning: Chart config missing 'data' key. Got keys: {chart_config.keys()}")
                return None
            
            if "layout" not in chart_config:
                print(f"Warning: Chart config missing 'layout' key. Adding default layout.")
                chart_config["layout"] = {}
            
            # Add professional config for interactive toolbar if not present
            if "config" not in chart_config:
                chart_config["config"] = {
                    "responsive": True,
                    "displayModeBar": True,
                    "displaylogo": False,
                    "modeBarButtonsToRemove": ["sendDataToCloud", "lasso2d", "select2d"],
                    "toImageButtonOptions": {
                        "format": "png",
                        "filename": "chart",
                        "height": 600,
                        "width": 1000,
                        "scale": 2
                    }
                }
            
            print(f"✅ Generated chart config with {len(chart_config.get('data', []))} trace(s)")
            return chart_config
            
        except json.JSONDecodeError as e:
            print(f"Error parsing chart config JSON: {e}")
            print(f"Raw response: {raw[:500]}...")
            return None
        except Exception as e:
            print(f"Error generating chart config: {e}")
            import traceback
            print(traceback.format_exc())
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
            
    async def run_code_interpreter_with_files(
        self,
        instructions: str,
        file_paths: List[str],
        model: str = "gpt-4o",
    ) -> Optional[dict]:
        """
        Run OpenAI Code Interpreter / Data Analysis on one or more local files
        using the Assistants API (Code Interpreter tool), leveraging
        `create_code_interpreter_assistant` under the hood.

        This:
        - Creates (or reuses) an Assistant with the `code_interpreter` tool
        - Uploads the given files with purpose="user_data"
        - Creates a thread + run and waits for completion
        - Returns a dict with text, images, and files, or None on error
        
        Returns:
            Optional[dict]: {
                "text": str (Markdown analysis),
                "images": List[str] (paths to downloaded chart images),
                "files": List[str] (other file IDs if any)
            }
        """
        if not self.image_client:
            print("run_code_interpreter_with_files: Sync OpenAI client is not available.")
            return None

        if not file_paths:
            print("run_code_interpreter_with_files: No file paths provided.")
            return None

        # 1) Ensure we have an assistant configured for Code Interpreter
        assistant_id = self.create_code_interpreter_assistant(
            instructions=(
                "You are a senior medical data analyst presenting final analysis results. "
                "CRITICAL WORKFLOW - ALWAYS FOLLOW THESE STEPS: "
                "1. FIRST: Load CSV and explore data structure - use df.info(), df.head(), df.dtypes to understand columns and types "
                "2. SECOND: For ANY facts, numbers, or statistics requested - ALWAYS use Python/pandas code to calculate them "
                "3. THIRD: Never estimate or guess - always compute from actual data using pandas functions "
                "4. FOURTH: Create visualizations when needed using matplotlib/seaborn with plt.savefig() AND plt.show() "
                "CRITICAL FACTUAL ACCURACY: ONLY use data from the provided CSV files. NEVER make up, estimate, or guess data. "
                "VERIFY all numbers by calculating them with Python code. If data is missing, state 'Data not available' rather than guessing. "
                "CRITICAL VISUALIZATION REQUIREMENT: When analyzing data, trends, patterns, or comparisons, you MUST create actual charts using matplotlib/seaborn. "
                "After creating each chart, call plt.savefig('filename.png') AND plt.show() to ensure charts are generated. "
                "Do NOT just describe charts in text - you MUST generate them with code but do not include the code in your text response. "
                "CRITICAL: Work completely silently - NEVER narrate your process, troubleshooting, or technical steps. "
                "NEVER say things like 'It appears that...', 'Let me check...', 'I'll try...', or mention CSV loading issues. "
                "Handle all technical problems silently and present only final results. "
                "Use Code Interpreter (Python, pandas) for ALL calculations and analysis. "
                "Do NOT include image markdown in your text response. "
                "QUERY TYPE HANDLING: "
                "- For study design queries (e.g., 'design a study', 'create a PICOT'): ALWAYS include full PICOT framework with P, I, C, O, T clearly labeled. "
                "- For explanation queries (e.g., 'explain this', 'explain study'): Provide extensive detailed textual information (5-10+ paragraphs) with comprehensive descriptions."
            ),
            name="Disease Data Analyst",
            model=model,
        )
        if not assistant_id:
            print("run_code_interpreter_with_files: Failed to create code-interpreter assistant.")
            return None

        client = self.assistants_client  # sync OpenAI() client with assistants=v2 header

        def _run() -> dict:
            # 2) Upload files
            file_ids: List[str] = []
            for path in file_paths:
                try:
                    with open(path, "rb") as f:
                        uploaded = client.files.create(file=f, purpose="user_data")
                    file_ids.append(uploaded.id)
                    print(f"✅ Uploaded {path} → {uploaded.id}")
                except Exception as e:
                    print(f"⚠️ Failed to upload {path}: {e}")

            if not file_ids:
                return {"text": "", "images": [], "files": []}

            # 3) Create thread with instructions + file attachments
            thread = client.beta.threads.create(
                messages=[
                    {
                        "role": "user",
                        "content": instructions,
                        "attachments": [
                            {"file_id": fid, "tools": [{"type": "code_interpreter"}]}
                            for fid in file_ids
                        ],
                    }
                ]
            )

            # 4) Create run and poll until completion
            run = client.beta.threads.runs.create(
                thread_id=thread.id,
                assistant_id=assistant_id,
            )

            import time

            while run.status in ("queued", "in_progress", "requires_action"):
                time.sleep(1)
                run = client.beta.threads.runs.retrieve(
                    thread_id=thread.id,
                    run_id=run.id,
                )

            if run.status != "completed":
                print(f"⚠️ Assistant run ended with status: {run.status}")
                return {"text": "", "images": [], "files": []}

            # 5) Fetch messages and extract assistant text, images, and files
            messages = client.beta.threads.messages.list(thread_id=thread.id)
            text_parts: List[str] = []
            image_file_ids: List[str] = []
            other_file_ids: List[str] = []
            
            for msg in messages.data:
                if msg.role != "assistant":
                    continue
                for block in msg.content:
                    block_type = getattr(block, "type", "")
                    print(f"📦 Found content block type: {block_type}")
                    
                    if block_type == "text":
                        text_obj = getattr(block, "text", None)
                        if text_obj and getattr(text_obj, "value", ""):
                            text_parts.append(text_obj.value)

                            print(f"\n**********************\nText parts: {text_parts}\n**********************\n")
                            
                            # Check for file annotations in the text (images saved with plt.savefig)
                            annotations = getattr(text_obj, "annotations", [])
                            for annotation in annotations:
                                ann_type = getattr(annotation, "type", "")
                                print(f"📎 Found annotation type: {ann_type}")
                                
                                if ann_type == "file_path":
                                    file_path_obj = getattr(annotation, "file_path", None)
                                    if file_path_obj:
                                        file_id = getattr(file_path_obj, "file_id", None)
                                        if file_id:
                                            # Check if it's an image file
                                            file_name = getattr(annotation, "text", "").lower()
                                            if any(ext in file_name for ext in ['.png', '.jpg', '.jpeg', '.gif', '.svg']):
                                                image_file_ids.append(file_id)
                                                print(f"📊 Found chart/image from annotation: {file_id}")
                                            else:
                                                other_file_ids.append(file_id)
                                                print(f"📄 Found file from annotation: {file_id}")
                    
                    elif block_type == "image_file":
                        image_file = getattr(block, "image_file", None)
                        if image_file:
                            file_id = getattr(image_file, "file_id", None)
                            if file_id:
                                image_file_ids.append(file_id)
                                print(f"📊 Found chart/image: {file_id}")
                    
                    elif block_type == "file":
                        file_obj = getattr(block, "file", None)
                        if file_obj:
                            file_id = getattr(file_obj, "file_id", None)
                            if file_id:
                                other_file_ids.append(file_id)
                                print(f"📄 Found file: {file_id}")

            # Download images
            import tempfile
            import os
            downloaded_images: List[str] = []
            
            for img_id in image_file_ids:
                try:
                    # Retrieve file content
                    content = client.files.content(img_id)
                    
                    # Save to temp file
                    temp_dir = tempfile.gettempdir()
                    img_path = os.path.join(temp_dir, f"chart_{img_id}.png")
                    
                    with open(img_path, "wb") as f:
                        f.write(content.read())
                    
                    downloaded_images.append(img_path)
                    print(f"✅ Downloaded chart to: {img_path}")
                except Exception as e:
                    print(f"⚠️ Failed to download image {img_id}: {e}")

            # Return structured result
            return {
                "text": "\n\n".join(reversed(text_parts)) if text_parts else "",
                "images": downloaded_images,
                "files": other_file_ids,
            }

        try:
            # Run the sync Assistants flow in a thread so callers can await it
            result = await asyncio.to_thread(_run)
            return result if result else None
        except Exception as e:
            import traceback
            print(f"Error in run_code_interpreter_with_files: {e}")
            print(traceback.format_exc())
            return None

    async def stream_chat_completion(
        self,
        messages: list,
        model: str = "gpt-4o-mini",
        temperature: float = 0.1,
        max_completion_tokens: int = 5000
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
        
        # Log the full prompt being sent to OpenAI
        print("\n" + "="*80)
        print("📤 PROMPT SENT TO OPENAI (stream_chat_completion)")
        print("="*80)
        print(f"Model: {model}")
        print(f"Temperature: {temperature}")
        print(f"Max Completion Tokens: {max_completion_tokens}")
        print(f"Total Messages: {len(messages)}")
        print("-"*80)
        for i, msg in enumerate(messages):
            # Handle both dict and string message formats
            if isinstance(msg, dict):
                role = msg.get("role", "unknown")
                content = msg.get("content", "")
            elif isinstance(msg, str):
                role = "raw_string"
                content = msg
            else:
                role = "unknown"
                content = str(msg)
            
            # Truncate very long content for readability
            if isinstance(content, str) and len(content) > 2000:
                content_preview = content[:2000] + f"\n... [TRUNCATED - {len(content)} total chars]"
            else:
                content_preview = content
        #     print(f"\n[{i}] Role: {role.upper()}")
        #     print(f"Content:\n{content_preview}")
        #     print("-"*80)
        # print("="*80 + "\n")
        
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

