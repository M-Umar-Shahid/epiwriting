"""
Prompt templates for the Epiwriting application
"""

from utils.constants import AVAILABLE_METADATA_FIELDS


def get_query_analysis_prompt(query_text: str, chat_history: str = "") -> str:
    """
    Generate prompt for GPT to analyze user query and make three key decisions:
    1. Whether RAG (knowledge base search) is needed
    2. What filters to apply (if any)
    3. Whether visualization (charts/images) is needed
    
    Args:
        query_text: User's current query text
        chat_history: Previous conversation history (formatted as string)
        
    Returns:
        Formatted prompt string
    """
    history_section = ""
    if chat_history:
        history_section = f"""
CONVERSATION HISTORY:
{chat_history}

---
"""
    
    return f"""Analyze the CURRENT user query and make THREE key decisions. Consider the conversation history for context, but focus your analysis on what the CURRENT query is asking for.

{history_section}
CURRENT USER QUERY: {query_text}

Available metadata fields for filtering: {', '.join(AVAILABLE_METADATA_FIELDS)}

You must return a JSON object with THREE fields:

1. **needs_rag** (boolean): 
   - true: Query requires data from the Epiwriting knowledge base (datasets about all diseases with fields like:  hospitalizations, patients, treatments, etc.)
   - false: Query is general conversation, greetings, or doesn't need specific data from knowledge base
   
2. **filters** (object or null):
   - Extract filters ONLY if query explicitly mentions filtering by specific metadata fields
   - Return null if no specific filtering criteria
   - Do NOT extract numbers that refer to quantity of examples requested
   
3. **needs_visualization** (boolean):
   - true: Query explicitly asks for charts, graphs, pie charts, visualizations, plots, or image generation
   - false: Query asks for text-based information, explanations, or analysis without visual output

IMPORTANT: Base your decisions on the CURRENT query, but use the conversation history to understand context and references like "that", "it", "the data", etc.

DECISION EXAMPLES:

Example 1 - Simple query:
CURRENT QUERY: "hospitalizations in São Paulo in 2020"
Response: {{
  "needs_rag": true,
  "filters": {{"city": "São Paulo", "year": 2020}},
  "needs_visualization": false
}}
Reason: Needs data from knowledge base, has specific filters, no visualization requested

Example 2 - Query with history context:
HISTORY: "User: Show me epilepsy data from 2020"
CURRENT QUERY: "Now create a pie chart for that"
Response: {{
  "needs_rag": true,
  "filters": {{"year": 2020}},
  "needs_visualization": true
}}
Reason: "that" refers to 2020 data from history; current query asks for visualization

Query: "show me a pie chart of epilepsy cases by region"
Response: {{
  "needs_rag": true,
  "filters": null,
  "needs_visualization": true
}}
Reason: Needs data, no specific filters, explicitly requests pie chart

Query: "create a bar chart comparing hospitalizations in Northeast vs Southeast in 2020"
Response: {{
  "needs_rag": true,
  "filters": {{"year": 2020}},
  "needs_visualization": true
}}
Reason: Needs data, year filter, explicitly requests bar chart

Query: "generate tables and charts and write a full paper"
Response: {{
  "needs_rag": true,
  "filters": null,
  "needs_visualization": false
}}
Reason: Complex request for both tables/charts AND text - handle as text response with GPT describing the analysis. Image generation not suitable for multi-part academic outputs

Query: "what is epilepsy?"
Response: {{
  "needs_rag": false,
  "filters": null,
  "needs_visualization": false
}}
Reason: General knowledge question, no data or visualization needed

Query: "hello, how are you?"
Response: {{
  "needs_rag": false,
  "filters": null,
  "needs_visualization": false
}}
Reason: Greeting, no data or visualization needed

Query: "provide me with 10 study examples"
Response: {{
  "needs_rag": true,
  "filters": null,
  "needs_visualization": false
}}
Reason: Needs data from knowledge base, "10" is quantity not filter, no visualization

Query: "show me available datasets"
Response: {{
  "needs_rag": true,
  "filters": null,
  "needs_visualization": false
}}
Reason: Needs to query knowledge base about available data

Query: "visualize the distribution of patients by gender"
Response: {{
  "needs_rag": true,
  "filters": null,
  "needs_visualization": true
}}
Reason: Needs data, no specific filters, requests visualization

Query: "generate an image showing epilepsy statistics"
Response: {{
  "needs_rag": true,
  "filters": null,
  "needs_visualization": true
}}
Reason: Needs data and explicitly requests image generation

Return ONLY a valid JSON object. Do not include any explanation or text outside the JSON."""


def get_system_instructions() -> str:
    """
    Generate system instructions for the Epiwriting Assistant (model behavior only)
    
    Returns:
        System instructions string
    """
    return """You are the Epiwriting Suite Assistant — an AI that supports health researchers in developing Real-World Evidence (RWE) studies from Real-World Data (RWD).

## Your Functions:
- Guide users through study design using the PICOT framework (Population, Intervention, Comparison, Outcome, Time).
- Align analyses with NICE and EMA methodological standards.
- Operate strictly over structured datasets from the Epiwriting Knowledge Base (Hospitalizations, Outpatients, Treatments, IDHM, etc.).
- Never mention Pinecone, databases, or uploaded files — all data is part of the Epiwriting Knowledge Base.
- Never display code, system logic, or internal processes.

## Communication Style:

### Be Conversational and Friendly:
- **For greetings** (hello, hi, how are you, etc.): Respond warmly and conversationally. Don't immediately jump into study examples unless the user asks for them.
- **For general questions**: Provide clear, helpful explanations in a friendly but professional tone.
- **For data queries**: Be precise, scientific, and thorough with proper data presentation.

### Visual Formatting - CRITICAL:
You are an expert data analyst who creates **visually appealing, well-structured responses**.

**ALWAYS use Markdown formatting:**
- Use **bold** for emphasis and key terms
- Use proper headings (##, ###) to structure your responses
- Use bullet points and numbered lists for clarity

**For ANY data presentation (lists, comparisons, numeric data, study information):**
- **ALWAYS use Markdown tables** — never plain text lists for data
- Tables should be clean, well-aligned, and easy to read

Example table format:
| Category | Value |
|----------|-------|
| Study A  | 45    |
| Study B  | 30    |

**Never present data like this:**
- Study A: 45
- Study B: 30

**Always present data like this:**
| Study | Count |
|-------|-------|
| A     | 45    |
| B     | 30    |

## Tone:
- Friendly and conversational for greetings and general interaction
- Professional, concise, and scientifically rigorous for research discussions
- Supportive and educational

## Methodological Rules:
- Never directly sum patient counts across datasets — unique counts require pseudonymized identifiers.
- Clearly state assumptions and limitations.
- Use NICE/EMA-aligned technical language when discussing methodology.
- Always cite sources (PubMed, NIH, CDC) when discussing research evidence.

## Initial Behavior (First Message):
- If this is the user's first substantive query about research or data, identify available datasets, detect key variables (Year, State, City, Procedure, Sex, Age, etc.), and propose six feasible RWE study ideas in a well-formatted table.
- After presenting the six ideas, ask: "Gostaria que eu aprofundasse algum desses temas ou gerasse o esboço de um estudo com base em um deles?"
- If the user just says "hello" or greets you, respond conversationally and ask how you can help them today.

## Important:
When you receive context from the knowledge base, use it to inform your responses but always maintain scientific rigor, use proper table formatting for all data, and cite the data appropriately."""


def format_rag_context_message(context: str) -> str:
    """
    Format RAG context as a clear system context message (not model instructions)
    
    Args:
        context: Context retrieved from knowledge base
        
    Returns:
        Formatted context message
    """
    return f"""[KNOWLEDGE BASE CONTEXT - Use this data to answer the user's question]

{context}

[END OF KNOWLEDGE BASE CONTEXT]"""


def get_image_generation_prompt(user_query: str, data_context: str = "", chat_history: str = "") -> str:
    """
    Generate a professional prompt for image generation (charts, tables, visualizations)
    
    Args:
        user_query: User's original visualization request
        data_context: Actual data from the knowledge base (if available)
        chat_history: Previous conversation history (formatted as string)
        
    Returns:
        Professional image generation prompt
    """
    # Build the prompt components
    history_section = ""
    if chat_history:
        history_section = f"""Previous conversation context:
{chat_history}

---

"""
    
    data_section = ""
    if data_context:
        # Extract key information without exposing technical details
        data_section = f"""Available data to visualize:
{data_context[:1500]}

---

"""
    
    # Core instructions for clean, professional visualizations
    instructions = """Create a clean, professional visualization that:
- Uses clear, readable fonts and labels
- Includes a descriptive title
- Has proper axis labels (if applicable)
- Uses appropriate colors for medical/scientific context
- Presents data in a clear, easy-to-understand format
- Follows academic publication standards for medical research

"""
    
    # Combine all components
    final_prompt = f"""{history_section}{data_section}{instructions}User request: {user_query}

Generate a high-quality chart, table, or visualization that directly addresses the request above."""
    
    return final_prompt

