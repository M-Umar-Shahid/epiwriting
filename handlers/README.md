# Handlers Module Structure

## Overview

The handlers module is now refactored into a clean, modular architecture with three main components:

```
handlers/
├── chat_handler.py          # Main router (orchestrator)
├── text_handler.py           # Text response handler
├── visualization_handler.py  # Visualization handler (charts, dataframes, images)
└── auth_handler.py          # Authentication handler (existing)
```

---

## Architecture Flow

```
User Message
     ↓
chat_handler.py (Router)
     ├── Retrieve chat history
     ├── Analyze query (GPT-4o-mini)
     │   ↓
     │   Returns: needs_rag, filters, needs_visualization
     ↓
     ├─── needs_visualization = True? ──→ visualization_handler.py
     │                                         ├── Try Plotly chart
     │                                         ├── Try Dataframe
     │                                         └── Fallback: HD Image
     │
     └─── needs_visualization = False? ──→ text_handler.py
                                               ├── Fetch RAG data (if needed)
                                               ├── Build message array
                                               └── Stream GPT-5 response
```

---

## Module Responsibilities

### 1. `chat_handler.py` - Main Router (93 lines)

**Purpose:** Orchestrate the flow and delegate to appropriate handlers

**Responsibilities:**

- Receive incoming messages
- Check OpenAI service availability
- Retrieve chat history
- Analyze query to determine routing
- Delegate to text_handler or visualization_handler
- Handle top-level errors

**Key Function:**

- `handle_message(message)` - Entry point

---

### 2. `text_handler.py` - Text Response Handler (232 lines)

**Purpose:** Handle all text-based responses with optional RAG integration

**Responsibilities:**

- Fetch RAG data when needed
- Build message array with system instructions + RAG context + history
- Stream responses from GPT-5
- Generate brief text analysis for visualizations

**Key Functions:**

- `handle_text_response(query, needs_rag, filters, openai_service, chat_history)` - Main text handler
- `generate_text_analysis(query, data_context, openai_service, chat_history)` - Generate brief analysis for visualizations

**Models Used:**

- GPT-5-2025-08-07 for main text responses
- GPT-4o-mini for brief visualization analysis

---

### 3. `visualization_handler.py` - Visualization Handler (424 lines)

**Purpose:** Handle all visualization requests (charts, tables, images)

**Responsibilities:**

- Fetch RAG data for visualizations
- Generate interactive Plotly charts (7 types)
- Convert CSV data to Dataframe tables
- Generate HD images as fallback
- Add text analysis before each visualization

**Key Functions:**

- `handle_visualization_request(...)` - Main orchestrator
- `_fetch_rag_data(query, filters)` - Fetch data from knowledge base
- `_format_chat_history(chat_history)` - Format history as text
- `_try_plotly_chart(...)` - Attempt Plotly chart generation
- `_try_dataframe(...)` - Attempt dataframe generation
- `_generate_hd_image(...)` - Generate HD image fallback

**Supported Chart Types:**

1. Bar charts
2. Pie charts
3. Line charts
4. Scatter plots
5. Area charts
6. Heatmaps
7. Choropleth maps (geographic)

**Priority Order:**

1. 🥇 Interactive Plotly chart (best UX)
2. 🥈 CSV Dataframe (tabular data)
3. 🥉 HD Image (fallback only)

---

## Benefits of This Architecture

### ✅ Separation of Concerns

- Each module has a single, clear responsibility
- Easy to understand what each file does

### ✅ Maintainability

- Changes to text handling don't affect visualization logic
- Easy to add new chart types in visualization_handler
- Easy to modify streaming logic in text_handler

### ✅ Testability

- Each handler can be tested independently
- Clear interfaces between modules

### ✅ Readability

- Main router is only 93 lines (was 549!)
- Each handler focuses on one thing
- Private helper functions (`_fetch_rag_data`, etc.) keep code clean

### ✅ Extensibility

- Easy to add new visualization types
- Easy to add new text response modes
- Easy to add new routing logic

---

## Code Statistics

| File                       | Lines   | Purpose                   |
| -------------------------- | ------- | ------------------------- |
| `chat_handler.py`          | 93      | Router/Orchestrator       |
| `text_handler.py`          | 232     | Text responses + Analysis |
| `visualization_handler.py` | 424     | Charts + Tables + Images  |
| **Total**                  | **749** | (was 549 in one file)     |

**Note:** Total lines increased because we added proper documentation, spacing, and helper functions for better organization.

---

## Example Usage Flow

### Text Query Example

```
User: "What causes epilepsy?"
    ↓
chat_handler: analyze_query() → needs_visualization=False
    ↓
text_handler: handle_text_response()
    ↓
    - needs_rag=False (general knowledge)
    - Build messages: [system + history]
    - Stream GPT-5 response
    ↓
User sees: Formatted text with Markdown tables
```

### Visualization Query Example

```
User: "Show me a heatmap of procedures by state"
    ↓
chat_handler: analyze_query() → needs_visualization=True
    ↓
visualization_handler: handle_visualization_request()
    ↓
    - Fetch RAG data
    - Try Plotly chart → Success (heatmap)
    - Generate text analysis
    ↓
User sees:
    1. Text analysis (2-3 sentences)
    2. Interactive heatmap
```

---

## Error Handling

Each module has its own error handling:

- **chat_handler:** Top-level catch-all
- **text_handler:** Text generation errors
- **visualization_handler:** Chart/image generation errors

Errors are logged with clear emoji markers (❌) and sent to user as messages.

---

## Future Enhancements

Possible additions with this architecture:

- [ ] Add `audio_handler.py` for voice responses
- [ ] Add `export_handler.py` for PDF/Excel exports
- [ ] Add more chart types in visualization_handler
- [ ] Add caching in text_handler for common queries
- [ ] Add metrics/analytics tracking per handler

---

## Dependencies

```python
# chat_handler.py
- chainlit
- services.openai
- handlers.text_handler
- handlers.visualization_handler

# text_handler.py
- chainlit
- asyncio
- services.openai
- utils.prompts
- utils.rag_utils

# visualization_handler.py
- chainlit
- asyncio
- plotly.express
- plotly.graph_objects
- utils.prompts
- utils.rag_utils
- utils.visuals
- handlers.text_handler (for analysis)
```

---

## Migration Notes

**Before:**

```python
# All in one file: chat_handler.py (549 lines)
handle_message()
generate_text_analysis()
handle_visualization_request()
```

**After:**

```python
# Modular structure:
chat_handler.py: handle_message()
text_handler.py: handle_text_response(), generate_text_analysis()
visualization_handler.py: handle_visualization_request() + helpers
```

**No API Changes:** The external interface remains the same - `handle_message()` is still the entry point.
