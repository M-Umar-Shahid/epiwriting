# Supabase Integration for Crohn's Disease Hospitalization Data

This module (located in `supabase_handler/`) handles queries to the `crohns_hospitalizations` table in Supabase, supporting both SQL queries and semantic search.

**Note:** The folder is named `supabase_handler` to avoid conflicts with the installed `supabase` Python package.

## Architecture

1. **Query Analyzer** (`query_analyzer.py`): Uses GPT to decide between SQL query or semantic search
2. **SQL Query Handler** (`sql_query.py`): Executes structured queries using Supabase query builder
3. **Semantic Search Handler** (`semantic_search.py`): Performs vector similarity search using embeddings
4. **Main Handler** (`handler.py`): Orchestrates the flow and generates responses

## Setup

1. Set environment variables:
   - `SUPABASE_URL`: Your Supabase project URL
   - `SUPABASE_KEY`: Your Supabase anon/service key

2. Install dependencies:
   ```bash
   pip install supabase
   ```

## Semantic Search Setup (Optional but Recommended)

For optimal semantic search performance, create an RPC function in Supabase:

```sql
CREATE OR REPLACE FUNCTION match_crohns_hospitalizations(
  query_embedding vector(256),
  match_threshold float DEFAULT 0.7,
  match_count int DEFAULT 10
)
RETURNS TABLE (
  id bigint,
  year int,
  month text,
  region text,
  state text,
  main_procedure text,
  hospitalizations int,
  patients int,
  avg_age float,
  avg_stay float,
  avg_hosp_amount float,
  avg_icu_amount float,
  deaths float,
  readmissions int,
  similarity float
)
AS $$
BEGIN
  RETURN QUERY
  SELECT
    ch.*,
    1 - (ch.procedure_embedding <=> query_embedding) as similarity
  FROM crohns_hospitalizations ch
  WHERE ch.procedure_embedding IS NOT NULL
  ORDER BY ch.procedure_embedding <=> query_embedding
  LIMIT match_count;
END;
$$ LANGUAGE plpgsql;
```

If the RPC function is not set up, the code will fall back to a Python-based similarity calculation (slower but functional).

## Usage

The handler is automatically invoked when queries match Crohn's disease hospitalization keywords:
- "crohn"
- "hospitalization"
- "são paulo" / "rio de janeiro"
- "case study"
- "regional variation"

## Query Types

### SQL Queries
Used for structured queries with specific filters:
- "What are the hospitalization numbers in São Paulo and Rio de Janeiro for the last 4 years?"

### Semantic Search
Used for conceptual/exploratory queries:
- "provide case study details for Regional variation in outpatient procedure burden"

