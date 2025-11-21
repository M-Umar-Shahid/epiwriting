-- Migration Script: Switch All Tables to Cosine Similarity
-- 
-- This script updates all vector indexes to use vector_cosine_ops
-- and ensures all RPC functions use cosine distance (<=>)
--
-- IMPORTANT: You do NOT need to delete tables or reinsert data!
-- This only updates indexes and RPC functions.
--
-- Run this SQL in your Supabase SQL Editor

-- ============================================================================
-- STEP 1: Check current index status
-- ============================================================================

SELECT 
    'BEFORE MIGRATION' AS status,
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Already Cosine'
        WHEN indexdef LIKE '%vector_l2_ops%' THEN '❌ L2 (Needs Update)'
        ELSE '❓ Unknown'
    END AS current_type
FROM pg_indexes
WHERE tablename IN (
    'crohns_hospitalizations',
    'crohns_outpatients',
    'crohns_outpatients_drug_distribution',
    'crohns_out_specialty',
    'crohns_ans_hospitalizations'
)
AND indexname = 'idx_vector'
ORDER BY tablename;

-- ============================================================================
-- STEP 2: Drop ALL existing indexes (to recreate with correct type)
-- ============================================================================

-- Drop all idx_vector indexes regardless of type (we'll recreate them)
DO $$
DECLARE
    idx_record record;
    drop_count int := 0;
BEGIN
    FOR idx_record IN 
        SELECT 
            n.nspname as schema_name,
            c.relname as index_name,
            t.relname as table_name,
            c.oid as index_oid
        FROM pg_index i
        JOIN pg_class c ON c.oid = i.indexrelid
        JOIN pg_class t ON t.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE t.relname IN (
            'crohns_hospitalizations',
            'crohns_outpatients',
            'crohns_outpatients_drug_distribution',
            'crohns_out_specialty',
            'crohns_ans_hospitalizations'
        )
        AND c.relname = 'idx_vector'
    LOOP
        -- Drop all indexes (we'll recreate them with correct type)
        EXECUTE format('DROP INDEX %I.%I', idx_record.schema_name, idx_record.index_name);
        RAISE NOTICE 'Dropped index: %.% (for table: %)', 
            idx_record.schema_name, 
            idx_record.index_name, 
            idx_record.table_name;
        drop_count := drop_count + 1;
    END LOOP;
    
    IF drop_count = 0 THEN
        RAISE NOTICE 'No indexes found to drop';
    ELSE
        RAISE NOTICE 'Dropped % index(es)', drop_count;
    END IF;
END $$;

-- ============================================================================
-- STEP 3: Create new indexes with vector_cosine_ops
-- ============================================================================

-- Create indexes (they should have been dropped in step 2)
-- Use a more aggressive drop-check-create pattern
DO $$
DECLARE
    table_name text;
    idx_oid oid;
    schema_name text;
    index_name text;
BEGIN
    FOR table_name IN 
        SELECT unnest(ARRAY[
            'crohns_hospitalizations',
            'crohns_outpatients',
            'crohns_outpatients_drug_distribution',
            'crohns_out_specialty',
            'crohns_ans_hospitalizations'
        ])
    LOOP
        -- Find the index with full schema qualification
        SELECT 
            i.indexrelid,
            n.nspname,
            c.relname
        INTO idx_oid, schema_name, index_name
        FROM pg_index i
        JOIN pg_class c ON c.oid = i.indexrelid
        JOIN pg_class t ON t.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE t.relname = table_name
        AND c.relname = 'idx_vector';
        
        -- Drop if exists (using fully qualified name with CASCADE to handle dependencies)
        IF idx_oid IS NOT NULL THEN
            BEGIN
                EXECUTE format('DROP INDEX IF EXISTS %I.%I CASCADE', schema_name, index_name);
                RAISE NOTICE 'Dropped existing index: %.% (for table: %)', schema_name, index_name, table_name;
            EXCEPTION
                WHEN OTHERS THEN
                    RAISE NOTICE 'Warning: Could not drop index %.% - %', schema_name, index_name, SQLERRM;
            END;
        END IF;
        
        -- Now create the new index
        BEGIN
            EXECUTE format('CREATE INDEX idx_vector ON %I USING hnsw (procedure_embedding vector_cosine_ops)', table_name);
            RAISE NOTICE 'Created index for table: %', table_name;
        EXCEPTION
            WHEN SQLSTATE '42P07' THEN
                -- Index already exists (error code 42P07)
                RAISE WARNING 'Index still exists for table: %, attempting force drop and recreate...', table_name;
                BEGIN
                    -- Force drop using the OID we found earlier (or find it again)
                    IF idx_oid IS NULL THEN
                        SELECT i.indexrelid INTO idx_oid
                        FROM pg_index i
                        JOIN pg_class c ON c.oid = i.indexrelid
                        JOIN pg_class t ON t.oid = i.indrelid
                        WHERE t.relname = table_name
                        AND c.relname = 'idx_vector'
                        LIMIT 1;
                    END IF;
                    
                    IF idx_oid IS NOT NULL THEN
                        EXECUTE format('DROP INDEX %s CASCADE', idx_oid::regclass);
                        RAISE NOTICE 'Force dropped index for table: %', table_name;
                    END IF;
                    
                    -- Try creating again
                    EXECUTE format('CREATE INDEX idx_vector ON %I USING hnsw (procedure_embedding vector_cosine_ops)', table_name);
                    RAISE NOTICE 'Successfully recreated index for table: %', table_name;
                EXCEPTION
                    WHEN OTHERS THEN
                        RAISE WARNING 'Could not recreate index for table: % - %', table_name, SQLERRM;
                END;
            WHEN OTHERS THEN
                RAISE WARNING 'Error creating index for table: % - %', table_name, SQLERRM;
        END;
    END LOOP;
END $$;

-- ============================================================================
-- STEP 4: Verify all indexes were created correctly
-- ============================================================================

SELECT 
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        WHEN indexdef LIKE '%vector_l2_ops%' THEN '❌ L2 (Wrong!)'
        ELSE '❓ Unknown'
    END AS index_type,
    indexdef
FROM pg_indexes
WHERE tablename LIKE 'crohns_%'
  AND indexname = 'idx_vector'
ORDER BY tablename;

-- ============================================================================
-- STEP 5: Update all RPC functions (run the individual RPC SQL files)
-- ============================================================================

-- After running this migration, you need to run each RPC function SQL file:
-- 1. supabase_handler/rpc/match_hospitalizations.sql
-- 2. supabase_handler/rpc/match_outpatients.sql
-- 3. supabase_handler/rpc/match_outpatients_drug_distribution.sql
-- 4. supabase_handler/rpc/match_out_specialty.sql
-- 5. supabase_handler/rpc/match_ans_hospitalizations.sql
--
-- All RPC functions have been updated to use <=> (cosine distance)

