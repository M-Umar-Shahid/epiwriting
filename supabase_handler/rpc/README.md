# RPC Functions for Vector Similarity Search

This directory contains SQL files to create RPC (Remote Procedure Call) functions for efficient vector similarity search on all Crohn's disease tables.

## What are RPC Functions?

RPC functions are PostgreSQL functions that you can call from Supabase. They allow you to perform complex database operations (like vector similarity search) directly in PostgreSQL, which is **much faster** than fetching all records and computing similarity in Python.

## Why Do I Need These?

**Without RPC functions:**
- Your code fetches ALL records from the database
- Computes similarity in Python for every record
- Sorts and returns top_k results
- **Very slow** for large datasets

**With RPC functions:**
- Database finds top_k similar records directly using vector indexes
- Only returns the results you need
- **Much faster** - especially with large datasets

## Setup Instructions

1. **Open Supabase SQL Editor**
   - Go to your Supabase project dashboard
   - Navigate to SQL Editor

2. **Run each SQL file**
   - Copy the contents of each `.sql` file
   - Paste into SQL Editor
   - Click "Run" to create the function

3. **Files to run (in any order):**
   - `match_hospitalizations.sql` → Creates `match_crohns_hospitalizations()`
   - `match_outpatients.sql` → Creates `match_crohns_outpatients()`
   - `match_outpatients_drug_distribution.sql` → Creates `match_crohns_outpatients_drug_distribution()`
   - `match_out_specialty.sql` → Creates `match_crohns_out_specialty()`
   - `match_ans_hospitalizations.sql` → Creates `match_crohns_ans_hospitalizations()`

## How It Works

Each RPC function:
- Takes a `query_embedding` (vector) and `match_count` (number of results)
- Uses PostgreSQL's `<->` operator (Euclidean distance) to find similar vectors
- Orders by distance (closest first)
- Returns top `match_count` results with similarity scores
- Converts distance to similarity: `1.0 / (1.0 + distance)`

## Usage in Code

Once created, your Python code will automatically use these RPC functions when calling semantic search. The code will:
1. Try to use the RPC function first (fast)
2. Fall back to Python-based search if RPC function doesn't exist (slower)

## Notes

- All functions use **256-dimensional vectors** (matching your embedding model)
- All functions use **Euclidean distance** (`<->`) as requested
- You can adjust `match_count` when calling the function
- The functions only return records that have embeddings (`WHERE procedure_embedding IS NOT NULL`)

