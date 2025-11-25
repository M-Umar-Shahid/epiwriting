# Migration Guide: Switch to Cosine Similarity

## Overview

This migration switches all vector similarity operations from Euclidean distance (`<->`) to Cosine similarity (`<=>`), which is the standard for text embeddings.

## ✅ What You Need to Do

### **NO DATA DELETION REQUIRED!**

You do **NOT** need to delete tables or reinsert data. This migration only updates:

1. Vector indexes (drop old, create new)
2. RPC functions (update SQL)

---

## Step-by-Step Instructions

### Step 1: Run the Migration Script

1. Open **Supabase SQL Editor**
2. Copy and paste the contents of `migrate_to_cosine_similarity.sql`
3. Run the script

This will:

- ✅ Drop old indexes (if they exist)
- ✅ Create new indexes with `vector_cosine_ops`
- ✅ Verify all indexes are correct

### Step 2: Update All RPC Functions

Run each of these RPC function SQL files in Supabase SQL Editor (in any order):

1. `supabase_handler/rpc/match_hospitalizations.sql`
2. `supabase_handler/rpc/match_outpatients.sql`
3. `supabase_handler/rpc/match_outpatients_drug_distribution.sql`
4. `supabase_handler/rpc/match_out_specialty.sql`
5. `supabase_handler/rpc/match_ans_hospitalizations.sql`

All RPC functions have been updated to:

- Use `<=>` (cosine distance) instead of `<->` (Euclidean)
- Calculate similarity as `1.0 - (embedding <=> query)`

---

## What Changed

### Before (Euclidean Distance)

```sql
ORDER BY procedure_embedding <-> query_embedding
similarity = 1.0 / (1.0 + (procedure_embedding <-> query_embedding))
Index: vector_l2_ops
```

### After (Cosine Similarity)

```sql
ORDER BY procedure_embedding <=> query_embedding
similarity = 1.0 - (procedure_embedding <=> query_embedding)
Index: vector_cosine_ops
```

---

## Verification

After migration, verify indexes are correct:

```sql
SELECT
    tablename,
    indexname,
    CASE
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Correct'
        WHEN indexdef LIKE '%vector_l2_ops%' THEN '❌ Wrong'
        ELSE '❓ Unknown'
    END AS status
FROM pg_indexes
WHERE tablename LIKE 'crohns_%'
  AND indexname = 'idx_vector'
ORDER BY tablename;
```

All should show `✅ Correct`.

---

## Benefits

1. **Better for Text Embeddings**: Cosine similarity is the standard for semantic search
2. **No Index Mismatches**: Index operator class matches the query operator
3. **Consistent**: All tables use the same similarity metric
4. **Safe for Large Tables**: Works efficiently even with millions of records

---

## Troubleshooting

### If indexes fail to create:

- Check that the `vector` extension is enabled: `CREATE EXTENSION IF NOT EXISTS vector;`
- Ensure tables have the `procedure_embedding` column with type `vector(256)`

### If RPC functions fail:

- Make sure you run the migration script first
- Check that indexes exist: `SELECT * FROM pg_indexes WHERE tablename LIKE 'crohns_%';`

### If queries are slow:

- Index creation may take time for large tables (this is normal)
- Wait for index creation to complete before testing queries

---

## Rollback (if needed)

If you need to rollback, you would:

1. Drop cosine indexes
2. Create L2 indexes
3. Update RPC functions back to Euclidean

But this should not be necessary - cosine similarity is the correct choice for text embeddings.
