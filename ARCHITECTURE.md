# Epiwriting Application Architecture

## 📁 Complete Project Structure

```
epiwriting/
├── handlers/                    # Request handlers (routers & logic)
│   ├── chat_handler.py         # Main router (93 lines)
│   ├── text_handler.py         # Text responses (215 lines)
│   ├── visualization_handler.py # Visualizations (294 lines)
│   ├── auth_handler.py         # Authentication
│   └── README.md               # Handler documentation
│
├── utils/                       # Shared utilities
│   ├── rag_utils.py            # RAG queries (SHARED)
│   ├── chart_utils.py          # Plotly charts (NEW!)
│   ├── image_utils.py          # Image generation (NEW!)
│   ├── visuals.py              # Dataframes (ENHANCED!)
│   ├── prompts.py              # Prompt templates
│   ├── constants.py            # Constants
│   └── README.md               # Utils documentation (NEW!)
│
├── services/                    # External service clients
│   ├── openai.py               # OpenAI API client
│   └── db_service.py           # Database service
│
├── vectorstore/                 # Vector database
│   ├── embedding.py            # Embeddings
│   └── retrieval.py            # Pinecone queries
│
└── app.py                       # Application entry point
```

---

## 🎯 Architecture Highlights

### **Clean Separation of Concerns**

| Module | Responsibility | Dependencies |
|--------|---------------|--------------|
| `chat_handler` | Route requests | text_handler, visualization_handler |
| `text_handler` | Generate text | rag_utils, prompts |
| `visualization_handler` | Create visuals | chart_utils, image_utils, visuals, rag_utils |
| `rag_utils` | Fetch data | vectorstore |
| `chart_utils` | Create charts | plotly |
| `image_utils` | Generate images | openai service |
| `visuals` | Create tables | pandas, chainlit |

---

## 🔄 Request Flow

### **1. Text Request Flow**
```
User: "What causes epilepsy?"
    ↓
[app.py] → handle_message()
    ↓
[chat_handler.py] Router
    ├─ Get history
    ├─ Analyze query → needs_visualization=False
    ↓
[text_handler.py] handle_text_response()
    ├─ Check needs_rag=False
    ├─ Build messages [system + history]
    ├─ Stream GPT-5 response
    ↓
User sees: Formatted text with markdown tables
```

### **2. Visualization Request Flow**
```
User: "Show me a heatmap of procedures by state"
    ↓
[app.py] → handle_message()
    ↓
[chat_handler.py] Router
    ├─ Get history
    ├─ Analyze query → needs_visualization=True
    ↓
[visualization_handler.py] handle_visualization_request()
    ↓
    1. [_fetch_rag_data] → [rag_utils] → Pinecone
    2. [_try_plotly_chart] → [chart_utils] → create_chart()
       ├─ [text_handler] generate_text_analysis()
       ├─ Send text message
       └─ Send chart
    ↓
User sees:
    1. Text analysis
    2. Interactive heatmap
```

---

## 🛠️ Utility Functions Map

### **RAG Utilities** (`rag_utils.py`)
```python
perform_rag_query(query, top_k, filters)      # Fetch from Pinecone
format_context_for_openai(results)            # Format for GPT
```

**Used by:** `text_handler`, `visualization_handler` (SHARED!)

### **Chart Utilities** (`chart_utils.py`)
```python
create_chart(config)                           # Factory function
create_bar_chart(config)                       # Bar charts
create_pie_chart(config)                       # Pie charts
create_line_chart(config)                      # Line charts
create_scatter_chart(config)                   # Scatter plots
create_area_chart(config)                      # Area charts
create_heatmap(config)                         # Heatmaps
create_choropleth_map(config)                  # Geographic maps
validate_chart_config(config)                  # Validation
get_supported_chart_types()                    # List types
```

**Used by:** `visualization_handler`

### **Image Utilities** (`image_utils.py`)
```python
generate_hd_image(service, prompt, size)       # Generate image
enhance_image_prompt(prompt, context)          # Enhance prompt
get_optimal_image_size(content_type)           # Get size
validate_image_result(result)                  # Validate result
```

**Used by:** `visualization_handler`

### **Dataframe Utilities** (`visuals.py`)
```python
csv_to_cl_dataframe(csv_text)                  # CSV → Dataframe
dict_to_cl_dataframe(data)                     # Dict → Dataframe
is_tabular_data(text)                          # Check if tabular
format_dataframe_for_display(df, title)        # Format nicely
extract_tabular_data_from_text(text)           # Extract from text
get_dataframe_summary(df)                      # Get summary
```

**Used by:** `visualization_handler`

---

## 📊 Code Statistics

### **Before Refactoring:**
```
handlers/
└── chat_handler.py (549 lines) ❌ Monolithic
```

### **After Refactoring:**
```
handlers/
├── chat_handler.py          (93 lines)  ✅ Clean router
├── text_handler.py          (215 lines) ✅ Focused
└── visualization_handler.py (294 lines) ✅ Modular

utils/
├── rag_utils.py             (117 lines) ✅ Shared
├── chart_utils.py           (209 lines) ✅ NEW!
├── image_utils.py           (131 lines) ✅ NEW!
└── visuals.py               (155 lines) ✅ Enhanced

Total: 1,214 lines (organized & documented)
```

**Code Growth:** 549 → 1,214 lines  
**Reason:** Better organization, documentation, utility functions, validation

---

## 🎨 Visualization Priority System

```
User requests visualization
        ↓
  1. Try Plotly Chart 📊
     - Interactive
     - 7 chart types
     - Fast & cheap
     ↓ (if fails)
  2. Try Dataframe 📋
     - Tabular data
     - Sortable
     - Good for CSV
     ↓ (if fails)
  3. Generate HD Image 🖼️
     - Fallback only
     - High quality
     - Slower & expensive
```

---

## 🔑 Key Design Principles

### **1. Single Responsibility**
- Each module does ONE thing well
- `chat_handler`: Routes
- `text_handler`: Generates text
- `visualization_handler`: Creates visuals
- `chart_utils`: Makes charts

### **2. DRY (Don't Repeat Yourself)**
- RAG logic shared between text & visualization
- Chart creation centralized in utilities
- Image generation in one place

### **3. Fail Gracefully**
- All utilities return None on failure
- Multiple fallback options for visualizations
- Clear error messages

### **4. Easy to Extend**
- Add new chart type → Update `chart_utils.py`
- Add new handler → Create in `handlers/`
- Add new utility → Create in `utils/`

### **5. Testable**
- Each function has clear inputs/outputs
- No hidden dependencies
- Easy to mock

---

## 🚀 Benefits Achieved

| Benefit | Before | After |
|---------|--------|-------|
| **Modularity** | One 549-line file | Multiple focused files |
| **Reusability** | Code duplication | Shared utilities |
| **Maintainability** | Hard to navigate | Clear structure |
| **Testability** | Difficult | Each function testable |
| **Extensibility** | Add to monolith | Add to specific module |
| **Documentation** | Inline only | README files |

---

## 📚 Documentation Structure

```
/
├── ARCHITECTURE.md          # This file (overview)
├── handlers/
│   └── README.md            # Handler documentation
└── utils/
    └── README.md            # Utilities documentation
```

---

## 🧪 Testing Strategy

### **Unit Tests**
- Test each utility function independently
- Mock external dependencies (OpenAI, Pinecone)
- Test validation functions

### **Integration Tests**
- Test handler flows
- Test with real data
- Test error scenarios

### **Example Test:**
```python
# Test chart creation
from utils.chart_utils import create_chart

def test_bar_chart_creation():
    config = {
        "chart_type": "bar",
        "x_data": ["A", "B", "C"],
        "y_data": [10, 20, 30],
        "title": "Test Chart"
    }
    
    fig = create_chart(config)
    assert fig is not None
    assert fig.layout.title.text == "Test Chart"
```

---

## 🔮 Future Enhancements

### **Potential Additions:**

1. **Export Handler** (`handlers/export_handler.py`)
   - PDF exports
   - Excel exports
   - Report generation

2. **Audio Handler** (`handlers/audio_handler.py`)
   - Voice responses
   - Audio transcription

3. **More Chart Types** (`utils/chart_utils.py`)
   - Box plots
   - Violin plots
   - Sankey diagrams
   - Network graphs

4. **Caching** (`utils/cache_utils.py`)
   - Cache RAG results
   - Cache chart configs
   - Reduce API calls

5. **Analytics** (`utils/analytics_utils.py`)
   - Track usage
   - Performance metrics
   - User behavior

---

## 💡 Usage Examples

### **Adding a New Chart Type:**

1. Add function to `utils/chart_utils.py`:
```python
def create_box_chart(config):
    return px.box(...)
```

2. Update `create_chart()` dispatcher

3. Update `get_supported_chart_types()`

4. Update GPT prompt in `services/openai.py`

Done! Available everywhere.

### **Adding a New Handler:**

1. Create `handlers/new_handler.py`:
```python
async def handle_new_request(query, ...):
    # Your logic
    pass
```

2. Import in `chat_handler.py`:
```python
from handlers.new_handler import handle_new_request
```

3. Add routing logic in `handle_message()`

---

## 📞 Support & Maintenance

**Questions about:**
- Handlers → See `handlers/README.md`
- Utilities → See `utils/README.md`
- Architecture → This file
- Specific function → Inline docstrings

---

## ✅ Checklist for New Features

- [ ] Determine which module(s) affected
- [ ] Create utility functions if reusable
- [ ] Update handlers if new routing needed
- [ ] Add validation where appropriate
- [ ] Update documentation
- [ ] Write tests
- [ ] Run linter
- [ ] Test end-to-end

---

**Last Updated:** October 30, 2025  
**Architecture Version:** 2.0 (Modular Refactor)

