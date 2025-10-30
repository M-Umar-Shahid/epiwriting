# Utils Module Documentation

## Overview

The utils module contains all shared utility functions used across the application. Functions are organized by domain into separate files for better maintainability.

```
utils/
├── rag_utils.py          # RAG/Pinecone queries (SHARED by text & visualization)
├── chart_utils.py        # Plotly chart generation  
├── image_utils.py        # Image generation
├── visuals.py            # Dataframe utilities
├── prompts.py            # Prompt templates
└── constants.py          # Application constants
```

---

## 1. `rag_utils.py` - RAG & Knowledge Base

**Purpose:** Fetch and format data from Pinecone vector store

**Used by:** Both `text_handler.py` and `visualization_handler.py`

### Functions:

#### `perform_rag_query(query_text, top_k=1000, filter_dict=None)`
Fetches relevant documents from Pinecone using semantic search.

**Args:**
- `query_text`: User's query
- `top_k`: Number of results per namespace (default: 1000)
- `filter_dict`: Metadata filters (e.g., `{"city": "São Paulo", "year": 2020}`)

**Returns:** List of documents with metadata

**Example:**
```python
results = await asyncio.to_thread(
    perform_rag_query,
    "epilepsy hospitalizations in 2020",
    filter_dict={"year": 2020}
)
```

#### `format_context_for_openai(results)`
Formats Pinecone results into a context string for GPT.

**Returns:** Formatted string with sources and relevance scores

---

## 2. `chart_utils.py` - Plotly Chart Generation

**Purpose:** Create all types of Plotly charts from configuration

**Used by:** `visualization_handler.py`

### Main Functions:

#### `create_chart(chart_config)`
Main factory function that creates any chart type.

**Supported Types:**
1. `bar` - Bar charts
2. `pie` - Pie charts
3. `line` - Line charts
4. `scatter` - Scatter plots
5. `area` - Area charts
6. `heatmap` - 2D heatmaps
7. `choropleth` - Geographic maps

**Example:**
```python
from utils.chart_utils import create_chart

chart_config = {
    "chart_type": "bar",
    "title": "Hospitalizations by State",
    "x_data": ["SP", "RJ", "MG"],
    "y_data": [1200, 800, 600],
    "labels": {"x": "State", "y": "Count"}
}

fig = create_chart(chart_config)
```

#### `validate_chart_config(config)`
Validates chart configuration before creation.

**Returns:** `(is_valid: bool, error_message: str)`

**Example:**
```python
is_valid, error = validate_chart_config(chart_config)
if not is_valid:
    print(f"Invalid config: {error}")
```

### Individual Chart Functions:

- `create_bar_chart(config)` - Bar charts
- `create_pie_chart(config)` - Pie charts
- `create_line_chart(config)` - Line charts
- `create_scatter_chart(config)` - Scatter plots
- `create_area_chart(config)` - Area charts
- `create_heatmap(config)` - Heatmaps (requires `z_data`)
- `create_choropleth_map(config)` - Geographic maps (requires `locations` and `values`)

### Helper Functions:

- `get_supported_chart_types()` - Returns list of all supported types

---

## 3. `image_utils.py` - Image Generation

**Purpose:** HD image generation as fallback for visualizations

**Used by:** `visualization_handler.py`

### Functions:

#### `generate_hd_image(openai_service, prompt, size="1792x1024")`
Generates HD image using OpenAI's image API.

**Args:**
- `openai_service`: OpenAI service instance
- `prompt`: Image generation prompt
- `size`: Image dimensions (default: 1792x1024)

**Returns:** Dict with `{"type": "url|content", "data": ...}` or None

**Example:**
```python
image_result = await generate_hd_image(
    openai_service=openai_service,
    prompt="Create a bar chart showing epilepsy cases",
    size="1792x1024"
)
```

#### `enhance_image_prompt(base_prompt, data_context="")`
Enhances prompt with quality instructions.

#### `get_optimal_image_size(content_type="chart")`
Returns optimal size based on content type.

**Options:**
- `"chart"` → 1792x1024 (wide)
- `"infographic"` → 1024x1792 (tall)
- `"diagram"` → 1024x1024 (square)

#### `validate_image_result(image_result)`
Validates image generation result.

---

## 4. `visuals.py` - Dataframe Utilities

**Purpose:** Convert data to Chainlit dataframe elements

**Used by:** `visualization_handler.py`

### Functions:

#### `csv_to_cl_dataframe(csv_text, max_rows=100)`
Converts CSV text to Chainlit Dataframe.

**Example:**
```python
csv_data = "name,value\nA,10\nB,20"
dataframe = csv_to_cl_dataframe(csv_data)
```

#### `dict_to_cl_dataframe(data, max_rows=100)`
Converts list of dicts to Chainlit Dataframe.

**Example:**
```python
data = [
    {"name": "A", "value": 10},
    {"name": "B", "value": 20}
]
dataframe = dict_to_cl_dataframe(data)
```

#### `is_tabular_data(data_text)`
Checks if text appears to be tabular (CSV-like).

**Returns:** Boolean

#### `format_dataframe_for_display(df, title="Data Table")`
Formats pandas DataFrame with nice formatting.

#### `extract_tabular_data_from_text(text)`
Attempts to extract DataFrame from various text formats.

**Supports:**
- CSV (comma-separated)
- TSV (tab-separated)
- Whitespace-separated

#### `get_dataframe_summary(df)`
Returns markdown summary of dataframe.

**Output:**
```
**Dataframe Summary:**
- Rows: 100
- Columns: 5
- Columns: name, value, date, city, state
```

---

## 5. `prompts.py` - Prompt Templates

**Purpose:** All GPT prompt templates

### Key Functions:

- `get_system_instructions()` - Main system prompt with markdown formatting rules
- `get_query_analysis_prompt(query, history)` - Query analysis for routing
- `format_rag_context_message(context)` - Format RAG context
- `get_image_generation_prompt(query, data, history)` - Image generation prompt

---

## 6. `constants.py` - Application Constants

**Purpose:** Shared constants across the app

---

## Utility Usage Map

### Text Responses Use:
```python
# text_handler.py
from utils.rag_utils import perform_rag_query, format_context_for_openai
from utils.prompts import get_system_instructions, format_rag_context_message
```

### Visualizations Use:
```python
# visualization_handler.py
from utils.rag_utils import perform_rag_query, format_context_for_openai  # SHARED!
from utils.chart_utils import create_chart, validate_chart_config
from utils.visuals import csv_to_cl_dataframe, is_tabular_data
from utils.image_utils import generate_hd_image
from utils.prompts import get_image_generation_prompt
```

---

## Benefits of This Structure

### ✅ DRY (Don't Repeat Yourself)
- Chart logic in one place (`chart_utils.py`)
- Image logic in one place (`image_utils.py`)
- Dataframe logic in one place (`visuals.py`)
- RAG logic shared by both handlers!

### ✅ Testability
- Each utility function can be unit tested
- Mock data can be easily provided

### ✅ Extensibility
- Add new chart types in `chart_utils.py`
- Add new dataframe formats in `visuals.py`
- Add new image enhancements in `image_utils.py`

### ✅ Maintainability
- Bug fixes in one place affect all users
- Easy to find and update specific functionality

---

## Example: Adding a New Chart Type

1. **Add to `chart_utils.py`:**
```python
def create_box_chart(config: Dict[str, Any]) -> go.Figure:
    """Create a box plot"""
    return px.box(
        x=config.get("x_data", []),
        y=config.get("y_data", []),
        title=config.get("title", "Box Plot"),
        labels=config.get("labels", {})
    )
```

2. **Update `create_chart()`:**
```python
def create_chart(chart_config: Dict[str, Any]) -> Optional[go.Figure]:
    # ... existing code ...
    elif chart_type == "box":
        return create_box_chart(chart_config)
```

3. **Update `get_supported_chart_types()`:**
```python
def get_supported_chart_types() -> list:
    return [
        "bar", "pie", "line", "scatter", "area",
        "heatmap", "choropleth", "box"  # Added!
    ]
```

4. **Update GPT prompt in `services/openai.py`:**
```python
* Choose the **best** chart type: "bar", "pie", "line", "scatter", "area", "heatmap", "choropleth", "box"
```

Done! The new chart type is now available everywhere.

---

## Testing Examples

### Test Chart Creation:
```python
from utils.chart_utils import create_chart, validate_chart_config

config = {"chart_type": "bar", "x_data": ["A"], "y_data": [10]}
is_valid, _ = validate_chart_config(config)
assert is_valid

fig = create_chart(config)
assert fig is not None
```

### Test Dataframe:
```python
from utils.visuals import is_tabular_data, csv_to_cl_dataframe

csv = "name,value\nA,10"
assert is_tabular_data(csv)

df = csv_to_cl_dataframe(csv)
assert df is not None
```

---

## Performance Notes

- All chart creation is synchronous (fast, in-memory)
- Image generation is async (slow, API call)
- RAG queries are async (medium, database query)
- Dataframe conversion is synchronous (fast, pandas)

---

## Error Handling

All utility functions:
- Return `None` on failure (never raise)
- Log errors with descriptive messages
- Allow graceful degradation

Example:
```python
chart = create_chart(invalid_config)
if not chart:
    # Try next visualization method
    pass
```

