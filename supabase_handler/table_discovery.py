"""
Utility functions for discovering and filtering Supabase tables based on disease name
"""

from typing import List, Dict, Any, Optional
from supabase_handler.service import SupabaseService


def normalize_disease_name(disease_name: str) -> str:
    """
    Normalize disease name for table matching.
    Converts "Crohn's Disease" -> "crohn", "Breast Cancer" -> "breast_cancer"
    
    Args:
        disease_name: Disease name from chat profile
        
    Returns:
        Normalized disease name for matching (just the main word, not the full phrase)
    """
    if not disease_name:
        return ""
    
    # Convert to lowercase and strip
    normalized = disease_name.lower().strip()
    # Remove common suffixes like "'s", "'", "disease", "cancer", etc.
    normalized = normalized.replace("'s", "").replace("'", "")
    # Remove common medical terms that appear at the end
    for suffix in [" disease", " cancer", " disorder", " syndrome", " condition"]:
        if normalized.endswith(suffix):
            normalized = normalized[:-len(suffix)].strip()
    
    # For multi-word diseases, take the first significant word
    # "Crohn's Disease" -> "crohn", "Breast Cancer" -> "breast"
    words = normalized.split()
    if words:
        # Take the first word (main identifier)
        normalized = words[0]
    else:
        normalized = normalized.replace(" ", "_").replace("-", "_")
    
    # Remove multiple underscores
    while "__" in normalized:
        normalized = normalized.replace("__", "_")
    # Remove leading/trailing underscores
    normalized = normalized.strip("_")
    
    return normalized


def discover_tables_for_disease(disease_name: str) -> List[Dict[str, Any]]:
    """
    Discover all Supabase tables that match the disease name.
    
    Args:
        disease_name: Disease name from chat profile (e.g., "Crohn's Disease")
        
    Returns:
        List of table info dicts with:
        - table_name: Full table name (e.g., "crohns_hospitalizations")
        - schema_name: Schema identifier (e.g., "hospitalizations")
        - columns: List of column names
        - description: Human-readable description
    """
    client = SupabaseService.get_client()
    normalized_disease = normalize_disease_name(disease_name)
    
    print(f"\n🔍 Discovering tables for disease: '{disease_name}' (normalized: '{normalized_disease}')")
    
    try:
        # Get all tables using RPC
        tables_response = client.rpc("list_tables").execute()
        all_tables = tables_response.data if tables_response.data else []
        
        print(f"  Found {len(all_tables)} total tables in database")
        if all_tables:
            print(f"  All tables in database:")
            for table_info in all_tables:
                print(f"    - {table_info.get('table_name', 'unknown')}")
        
        # Filter tables that match disease name
        matching_tables = []
        for table_info in all_tables:
            table_name = table_info.get("table_name", "").lower()
            
            # Check if table name contains normalized disease name
            # e.g., "crohn" matches "crohns_hospitalizations" (handles plural/singular variations)
            # Also check for plural form (crohn -> crohns)
            normalized_variations = [normalized_disease]
            if normalized_disease:
                # Add plural form if it doesn't end with 's'
                if not normalized_disease.endswith('s'):
                    normalized_variations.append(normalized_disease + 's')
                # Add singular form if it ends with 's'
                if normalized_disease.endswith('s'):
                    normalized_variations.append(normalized_disease[:-1])
            
            matches = False
            for variation in normalized_variations:
                if variation and variation in table_name:
                    matches = True
                    break
            
            if matches:
                # Get columns for this table
                try:
                    columns_response = client.rpc("list_columns", {"tbl_name": table_info["table_name"]}).execute()
                    columns = columns_response.data if columns_response.data else []
                    column_names = [col.get("column_name", "") for col in columns]
                except Exception as e:
                    print(f"  ⚠️  Could not get columns for {table_info['table_name']}: {e}")
                    column_names = []
                
                # Determine schema type from table name
                schema_name = _infer_schema_name(table_name, normalized_disease)
                description = _get_table_description(schema_name)
                
                matching_tables.append({
                    "table_name": table_info["table_name"],
                    "schema_name": schema_name,
                    "columns": column_names,
                    "description": description
                })
                print(f"  ✅ Matched: {table_info['table_name']} (schema: {schema_name})")
        
        print(f"  Found {len(matching_tables)} matching tables")
        if matching_tables:
            print(f"  Matching tables:")
            for table in matching_tables:
                print(f"    ✅ {table['table_name']} (schema: {table['schema_name']})")
        else:
            print(f"  ⚠️  No tables matched normalized disease: '{normalized_disease}'")
            print(f"  Trying fallback tables...")
            fallback_tables = _get_fallback_tables(normalized_disease)
            if fallback_tables:
                print(f"  ✅ Found {len(fallback_tables)} fallback tables")
                return fallback_tables
        
        print()  # Empty line for readability
        return matching_tables
        
    except Exception as e:
        print(f"  ❌ Error discovering tables: {e}")
        import traceback
        traceback.print_exc()
        print(f"  Trying fallback tables...")
        # Fallback: return known tables if RPC fails
        fallback_tables = _get_fallback_tables(normalized_disease)
        if fallback_tables:
            print(f"  ✅ Found {len(fallback_tables)} fallback tables")
        return fallback_tables


def _infer_schema_name(table_name: str, disease_prefix: str) -> str:
    """
    Infer schema name from table name by removing disease prefix.
    e.g., "crohns_hospitalizations" -> "hospitalizations"
    """
    if disease_prefix and table_name.startswith(disease_prefix):
        # Remove disease prefix and leading underscore
        remaining = table_name[len(disease_prefix):].lstrip("_")
        return remaining if remaining else "unknown"
    return "unknown"


def _get_table_description(schema_name: str) -> str:
    """
    Get human-readable description for a table schema.
    Similar to namespace descriptions in prompts.py
    """
    descriptions = {
        "hospitalizations": "**EW Hospitalizations** dataset - Contains standard hospitalization/inpatient data. Key fields: Year, Region, State, Procedure, Gender, **Number of Patients** (string with commas, e.g., '6,716'), **Number of Hospitalizations** (string with commas, e.g., '6,864' - THIS is the key field for hospitalization counts), Average Age (decimal, e.g., 56.32), Average Stay (decimal, e.g., 1.38), Average Hospitalization Amount (currency string, e.g., 'R$5,259.60'), Deaths (integer, e.g., 2), Average Number of Readmissions (may be empty). Use 'Number of Hospitalizations' field for hospitalization count queries. This is the PRIMARY hospitalization dataset.",
        "outpatients": "**EW Outpatients** dataset - Contains outpatient consultation and procedure data. Key fields: Year, Region, State, Procedure, Gender, Race, **Number of Procedures** (string with commas, e.g., '27,422'), **Number of Patients** (string with commas, e.g., '8,122'), Approved Amount (currency string, e.g., 'R$317,223.83'). Use 'Number of Procedures' for procedure counts and 'Number of Patients' for patient counts.",
        "outpatients_drug_distribution": "**EW Outpatients Drug Distribution** dataset - Contains outpatient medication distribution data. Key fields: Year, Region, State, Drug (medication name), **Number of Patients** (string with commas), Dispensed Units (integer). Use 'Number of Patients' for patient counts and 'Dispensed Units' for medication quantities.",
        "out_specialty": "**EW Out Specialty** dataset - Contains specialized outpatient procedures and consultations. Key fields: Year, Region, State, Procedure, **Number of Procedures** (string with commas), **Number of Patients** (string with commas). Use 'Number of Procedures' for procedure counts.",
        "ans_hospitalizations": "**EW ANS Hospitalizations** dataset - Contains ANS (Agência Nacional de Saúde) hospitalization data. This is DIFFERENT from regular hospitalizations - it's from the ANS health agency. Key fields: Year, Region, State, Procedure, Gender, **Number of Patients** (string with commas), **Number of Hospitalizations** (string with commas - THIS is the key field for ANS hospitalization counts), Average Age, Average Stay, Average Hospitalization Amount, Deaths. Use 'Number of Hospitalizations' field for ANS hospitalization count queries. IMPORTANT: This is a SEPARATE dataset from regular hospitalizations - do not mix them when user asks for specific dataset."
    }
    
    return descriptions.get(schema_name, f"Contains data related to {schema_name.replace('_', ' ')}")


def _get_fallback_tables(normalized_disease: str) -> List[Dict[str, Any]]:
    """
    Fallback: return known table structure if RPC discovery fails.
    This uses the hardcoded table names from setup_schemas.py
    """
    # Known table patterns for different diseases
    # For now, we'll use Crohn's as the default pattern
    known_tables = {
        "crohn": [
            {
                "table_name": "crohns_hospitalizations",
                "schema_name": "hospitalizations",
                "columns": ["id", "year", "month", "region", "state", "main_procedure", "hospitalizations", "patients", "avg_age", "avg_stay", "avg_hosp_amount", "avg_icu_amount", "deaths", "readmissions", "text_representation", "procedure_embedding", "created_at"],
                "description": _get_table_description("hospitalizations")
            },
            {
                "table_name": "crohns_outpatients",
                "schema_name": "outpatients",
                "columns": ["id", "year", "month", "region", "state", "icd_description", "gender", "procedure", "patients", "new_patients", "procedures", "avg_age", "approved_value", "text_representation", "procedure_embedding", "created_at"],
                "description": _get_table_description("outpatients")
            },
            {
                "table_name": "crohns_outpatients_drug_distribution",
                "schema_name": "outpatients_drug_distribution",
                "columns": ["id", "year", "month", "region", "state", "icd_description", "drug", "sku", "gender", "patients", "dispensed_units", "text_representation", "procedure_embedding", "created_at"],
                "description": _get_table_description("outpatients_drug_distribution")
            },
            {
                "table_name": "crohns_out_specialty",
                "schema_name": "out_specialty",
                "columns": ["id", "year", "month", "region", "state", "icd_description", "gender", "specialty", "patients", "new_patients", "procedures", "avg_age", "text_representation", "procedure_embedding", "created_at"],
                "description": _get_table_description("out_specialty")
            },
            {
                "table_name": "crohns_ans_hospitalizations",
                "schema_name": "ans_hospitalizations",
                "columns": ["id", "year", "month", "region", "state", "city", "icd_description", "hospitalizations", "procedures", "avg_hosp_amount", "text_representation", "procedure_embedding", "created_at"],
                "description": _get_table_description("ans_hospitalizations")
            }
        ]
    }
    
    # Check if normalized disease matches any known pattern
    for disease_key, tables in known_tables.items():
        if disease_key in normalized_disease or normalized_disease in disease_key:
            print(f"  ✅ Fallback: Matched '{normalized_disease}' to '{disease_key}' pattern")
            return tables
    
    # If no exact match, try partial matching (e.g., "crohn" should match "crohn" tables)
    # This handles cases where normalization might produce slightly different results
    if normalized_disease:
        for disease_key, tables in known_tables.items():
            # Check if the first few characters match (handles variations)
            if len(normalized_disease) >= 3 and normalized_disease[:3] in disease_key:
                print(f"  ✅ Fallback: Partial match '{normalized_disease}' to '{disease_key}' pattern")
                return tables
    
    # Default: return empty list
    print(f"  ⚠️  Fallback: No match found for '{normalized_disease}'")
    return []


def select_tables_for_query(query: str, available_tables: List[Dict[str, Any]]) -> List[str]:
    """
    Deterministically select the most relevant tables based on the user query.

    Heuristics:
    - If query mentions a specific dataset type, prefer that schema:
      * "ANS" → ans_hospitalizations
      * "hospitalizations", "admissions", "inpatient" → hospitalizations
      * "outpatient", "outpatients", "consultation", "procedures" → outpatients or out_specialty
      * "drug", "medication", "distribution" → outpatients_drug_distribution
    - If query explicitly says "search all tables", return all tables.
    - Otherwise, score tables by presence of metric keywords in their column lists and descriptions
      and return the highest‑scoring schema(s).

    Args:
        query: Raw user query string
        available_tables: Table info dicts from discovery

    Returns:
        List of table names to prioritize. Empty list means "no narrowing".
    """
    if not query or not available_tables:
        return []

    q = query.lower()

    def derive_required_columns_from_query(qtext: str) -> set:
        """Infer required columns from query keywords (minimal, precise rules)."""
        rq = set()
        qt = qtext.lower()
        if "gender" in qt:
            rq.add("gender")
        if "city" in qt:
            rq.add("city")
        # Note: state/year/month are broadly available; no strict requirement here
        return rq

    required_cols = derive_required_columns_from_query(q)

    def has_required_columns(tbl: Dict[str, Any]) -> bool:
        if not required_cols:
            return True
        cols = set(tbl.get("columns") or [])
        return all(rc in cols for rc in required_cols)

    # If user explicitly asks to search all tables
    if "search all tables" in q or "all tables" in q:
        return [t["table_name"] for t in available_tables]

    # Map schema keywords
    schema_priority: list[str] = []
    if "ans" in q:
        schema_priority.append("ans_hospitalizations")
    # Prefer hospitalization if mentioned without ANS
    if any(k in q for k in ["hospitalization", "hospitalizations", "admission", "admissions", "inpatient"]):
        schema_priority.append("hospitalizations")
    if any(k in q for k in ["outpatient", "outpatients", "consultation", "consultations", "procedure", "procedures"]):
        schema_priority.append("outpatients")
        schema_priority.append("out_specialty")
    if any(k in q for k in ["drug", "medication", "medications", "pharma", "distribution", "dispensed"]):
        schema_priority.append("outpatients_drug_distribution")

    # If any schema priorities matched, return those tables
    prioritized_tables = [t for t in available_tables if t.get("schema_name") in schema_priority]
    # If required columns are specified, filter prioritized candidates accordingly
    if required_cols:
        prioritized_tables = [t for t in prioritized_tables if has_required_columns(t)] or prioritized_tables
        # Special guard: if gender is required, avoid ANS if it lacks gender
        if "gender" in required_cols:
            prioritized_tables = [t for t in prioritized_tables if t.get("schema_name") != "ans_hospitalizations"] or prioritized_tables

    prioritized = [t["table_name"] for t in prioritized_tables]
    if prioritized:
        return prioritized

    # Otherwise, score tables by metric/field hints
    metric_keywords = [
        "hospitalizations", "patients", "procedures", "deaths", "readmissions",
        "avg_age", "avg_stay", "avg_hosp_amount", "avg_icu_amount", "approved_value",
        "dispensed_units"
    ]

    def score_table(t: Dict[str, Any]) -> int:
        score = 0
        cols = set((t.get("columns") or []))
        desc = (t.get("description") or "").lower()
        for kw in metric_keywords:
            if kw in q:
                # Boost if column exists
                if kw in cols:
                    score += 3
                # Boost if description references the keyword context
                if kw.replace("_", " ") in desc:
                    score += 1
        # General context boosts
        if "state" in q and "state" in cols:
            score += 1
        if "year" in q and "year" in cols:
            score += 1
        if "month" in q and "month" in cols:
            score += 1
        return score

    # Apply scoring only to tables that satisfy required columns when present
    candidate_tables = [t for t in available_tables if has_required_columns(t)] or available_tables
    scored = [(t["table_name"], score_table(t)) for t in candidate_tables]
    max_score = max((s for _, s in scored), default=0)
    if max_score <= 0:
        # No strong signal → do not narrow
        return []
    # Return all tables that share the max score (ties allowed)
    winners = [name for name, s in scored if s == max_score]
    return winners




