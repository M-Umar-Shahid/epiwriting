-- Direct Index Creation - Run this in Supabase SQL Editor
-- If indexes exist, you'll get "already exists" errors (that's OK)
-- If they don't exist, they'll be created

CREATE INDEX idx_vector ON crohns_outpatients USING hnsw (procedure_embedding vector_cosine_ops);
CREATE INDEX idx_vector ON crohns_outpatients_drug_distribution USING hnsw (procedure_embedding vector_cosine_ops);
CREATE INDEX idx_vector ON crohns_out_specialty USING hnsw (procedure_embedding vector_cosine_ops);
CREATE INDEX idx_vector ON crohns_ans_hospitalizations USING hnsw (procedure_embedding vector_cosine_ops);

-- Then verify
SELECT 
    tablename,
    indexname,
    CASE 
        WHEN indexdef LIKE '%vector_cosine_ops%' THEN '✅ Cosine (Correct)'
        ELSE '❌ Wrong'
    END AS status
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

