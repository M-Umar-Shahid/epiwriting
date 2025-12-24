"""
Main handler for Supabase queries
Routes between SQL and semantic search based on query analysis
"""

import chainlit as cl
import asyncio
from typing import List, Dict, Any, Optional
import re
import pandas as pd
import traceback
import os
import glob
from utils.chart_utils import create_chart
from supabase_handler.query_analyzer import analyze_query_type
from supabase_handler.sql_query import execute_sql_query
from supabase_handler.semantic_search import execute_semantic_search
from services.openai import get_openai_service
from services.db_service import get_db_pool
from utils.message_utils import build_system_message, build_user_message, manage_token_budget, format_chat_history
from utils.prompts import get_base_system_prompt
import json

openai_service = get_openai_service()


async def handle_supabase_query(
    query: str, 
    chat_history: list, 
    loading_msg: cl.Message = None,
    disease_name: str = ""
):
    """
    Handle Supabase queries - routes to SQL or semantic search
    
    Args:
        query: User's query text
        chat_history: Previous conversation history
        loading_msg: Optional existing loading message
        disease_name: Disease name from chat profile (e.g., "Crohn's Disease")
    """
    try:
        if loading_msg is None:
            loading_msg = cl.Message(content="Analyzing your question...")
            await loading_msg.send()
            print("✅ Created loading message")
        
        # Initialize defaults and cap history to avoid oversized prompts
        results: List[Dict[str, Any]] = []
        MAX_HISTORY_MESSAGES = 12
        MAX_HISTORY_CHARS = 12000

        # Prepare compact recent chat history
        recent_history = (chat_history or [])[-MAX_HISTORY_MESSAGES:]
        history_text = format_chat_history(recent_history, exclude_last=False) if recent_history else ""
        if len(history_text) > MAX_HISTORY_CHARS:
            history_text = history_text[-MAX_HISTORY_CHARS:]


        # Step 1: Analyze query to decide between SQL and semantic search, and which tables to use
        print("📊 Step 1: Analyzing query type and table selection...")
        await loading_msg.update()
        
        # Discover available tables for this disease
        from supabase_handler.table_discovery import discover_tables_for_disease
        available_tables = discover_tables_for_disease(disease_name)
        
        # Get dataset metadata for intelligent selection
        data_files = get_disease_data_files(disease_name)
        available_datasets = []
        
        if data_files:
            for idx, file_path in enumerate(data_files):
                try:
                    df_sample = pd.read_csv(file_path, nrows=0)
                    file_name = file_path.split('/')[-1]
                    columns = df_sample.columns.tolist()
                    
                    # Determine dataset type from file name
                    file_lower = file_name.lower()
                    if 'ans' in file_lower and 'hospital' in file_lower:
                        dataset_type = "ANS Hospitalizations (emergency/urgent inpatient admissions)"
                    elif 'hospital' in file_lower:
                        dataset_type = "Hospitalizations (general inpatient admissions)"
                    elif 'outpatient' in file_lower and 'drug' in file_lower:
                        dataset_type = "Outpatient Drug Distribution (medication prescriptions)"
                    elif 'outpatient' in file_lower and 'specialty' in file_lower:
                        dataset_type = "Outpatient Specialty Care (specialist visits)"
                    elif 'outpatient' in file_lower:
                        dataset_type = "Outpatients (ambulatory/clinic visits)"
                    else:
                        dataset_type = "General medical data"
                    
                    available_datasets.append({
                        'index': idx,
                        'description': dataset_type,
                        'columns': columns,
                        'file_path': file_path
                    })
                except Exception as e:
                    print(f"⚠️ Could not read metadata from {file_path}: {e}")

        query_type, selected_tables, needs_visualization, column_error_reasoning, refined_query = await analyze_query_type(
            query, 
            disease_name=disease_name,
            available_tables=available_tables,
            chat_history=history_text
        )
        print(f"✅ Selected tables: {selected_tables}")

        # Use refined query for SQL execution if refinement was applied
        # if refined_query and refined_query != query:
        #     print(f"  ✨ Using refined query: {refined_query}")
        #     query = refined_query
        # # Track if we generated a narrative (for hybrid queries)
        # narrative_generated = False
        
        # query_type = "sql"

        # Step 2: Execute appropriate query
        if query_type == "sql":
            # NEW: Use OpenAI Code Interpreter on disease CSV files instead of running SQL
            print("📊 Step 2: Executing Code Interpreter data analysis instead of SQL...")
            loading_msg.content = "Thinking..."
            await loading_msg.update()

            # Resolve CSV files for this disease from the local data folder
            data_files = get_disease_data_files(disease_name)
            if not data_files:
                print(f"⚠️ No CSV files found for disease '{disease_name}'. Falling back to SQL query.")

                # Fallback to original SQL behavior if no files are found
                async def update_status(message: str):
                    loading_msg.content = message
                    await loading_msg.update()

                results = await execute_sql_query(
                    query,
                    selected_tables=selected_tables,
                    available_tables=available_tables,
                    status_callback=update_status
                )
                print(f"✅ SQL query executed (fallback). Results: {len(results)} records")

                # Preserve existing narrative flow in fallback case
                is_aggregate = results and any(r.get("_is_aggregate", False) for r in results)
                if results:
                    if is_aggregate:
                        print("📊 Step 2.5: Processing aggregate results (fallback)...")
                        loading_msg.content = "Thinking..."
                        await loading_msg.update()

                        aggregate_text = format_aggregate_results(results)
                        narrative_generated = await generate_aggregate_narrative(
                            query=query,
                            aggregate_results=aggregate_text,
                            chat_history=history_text
                        )
                        if narrative_generated:
                            print("✅ Aggregate narrative generated and displayed (fallback)")
                    else:
                        print("🧠 Step 2.5: Generating hybrid response (fallback)...")
                        loading_msg.content = "Analyzing patterns and generating insights..."
                        await loading_msg.update()
                        try:
                            insights = extract_insights_from_records(results)
                            print(f"✅ Insights extracted: {len(insights)} characters (fallback)")

                            TOP_K_FOR_LLM = 1000
                            top_records = results[:TOP_K_FOR_LLM]

                            print("📝 Calling GPT to generate narrative (fallback)...")
                            narrative_generated = await generate_hybrid_narrative(
                                query=query,
                                insights=insights,
                                top_records=top_records,
                                total_records=len(results),
                                chat_history=history_text
                            )
                            if narrative_generated:
                                print("✅ Narrative response generated and displayed (fallback)")
                            else:
                                print("⚠️ Narrative generation failed - no narrative to display (fallback)")
                        except Exception as e:
                            print(f"❌ Error in narrative generation flow (fallback): {e}")
                            traceback.print_exc()
            else:
                # Map selected tables to corresponding CSV files using schema_name
                def map_table_to_dataset(table_name: str, available_tables: List[Dict], available_datasets: List[Dict]) -> Optional[Dict]:
                    """Map database table name to corresponding CSV dataset using schema_name"""
                    # Find the table info to get schema_name
                    table_info = next((t for t in available_tables if t.get("table_name") == table_name), None)
                    if not table_info:
                        print(f"⚠️ Table '{table_name}' not found in available_tables")
                        return None
                    
                    schema_name = table_info.get("schema_name", "").lower()
                    if not schema_name:
                        print(f"⚠️ Table '{table_name}' has no schema_name")
                        return None
                    
                    # Strip 's_' prefix if present (e.g., "s_ans_hospitalizations" -> "ans_hospitalizations")
                    # This happens when table name is "crohns_ans_hospitalizations" and prefix is "crohn"
                    if schema_name.startswith("s_"):
                        schema_name = schema_name[2:]  # Remove "s_" prefix
                    
                    # Map schema_name to file name patterns
                    schema_to_patterns = {
                        "ans_hospitalizations": ["ans", "hospital"],
                        "hospitalizations": ["hospital"],  # Must NOT have "ans"
                        "outpatients_drug_distribution": ["outpatient", "drug"],
                        "out_specialty": ["out", "specialty"],
                        "outpatients": ["outpatient"],  # Must NOT have "drug" or "specialty"
                    }
                    
                    # Get matching patterns for this schema
                    patterns = schema_to_patterns.get(schema_name, [])
                    if not patterns:
                        print(f"⚠️ Unknown schema_name '{schema_name}' for table '{table_name}'")
                        # Fallback: try to infer patterns from schema_name
                        # Split by underscore and use meaningful parts
                        parts = schema_name.split("_")
                        patterns = [p for p in parts if len(p) > 2]  # Filter out short parts like "s"
                        if not patterns:
                            patterns = [schema_name.replace("_", " ")]
                    
                    # Find matching dataset
                    for ds in available_datasets:
                        file_lower = ds['file_path'].lower()
                        file_name = ds['file_path'].split('/')[-1].lower()
                        
                        # Check all patterns match
                        all_match = all(pattern in file_lower or pattern in file_name for pattern in patterns)
                        
                        # Special handling for hospitalizations (exclude ANS)
                        if schema_name == "hospitalizations":
                            if "ans" in file_lower or "ans" in file_name:
                                continue
                        
                        # Special handling for outpatients (exclude drug and specialty)
                        if schema_name == "outpatients":
                            if "drug" in file_lower or "drug" in file_name:
                                continue
                            if "specialty" in file_lower or "specialty" in file_name:
                                continue
                        
                        if all_match:
                            print(f"✅ Matched table '{table_name}' (schema: {schema_name}) → {ds['file_path'].split('/')[-1]}")
                            return ds
                    
                    print(f"⚠️ No matching file found for table '{table_name}' (schema: {schema_name})")
                    return None
                
                # Map selected tables to datasets
                selected_datasets = []
                for table in selected_tables:
                    ds = map_table_to_dataset(table, available_tables, available_datasets)
                    if ds and ds not in selected_datasets:
                        selected_datasets.append(ds)
                    elif not ds:
                        print(f"❌ Failed to map table '{table}' to any dataset")
                
                # If no mapping found, use all datasets as fallback
                if not selected_datasets:
                    print("⚠️ No table-to-file mapping found, using all datasets")
                    selected_datasets = available_datasets
                
                selected_files = [ds['file_path'] for ds in selected_datasets]
                
                
                if len(selected_tables) != len(selected_files):
                    print(f"   Selected tables: {selected_tables}")
                
                print(f"\n✅ Table-to-File Mappings:")
                for i, table in enumerate(selected_tables):
                    if i < len(selected_datasets):
                        ds = selected_datasets[i]
                        print(f"   {i+1}. {table} → {ds['file_path'].split('/')[-1]}")
                    else:
                        print(f"   {i+1}. {table} → ❌ NO MATCH FOUND")
                
                # Build dataset info for instructions (only selected datasets)
                dataset_info = []
                for i, ds in enumerate(selected_datasets):
                    dataset_info.append(f"  Dataset {i+1} - {ds['description']}")
                    dataset_info.append(f"    Columns: {', '.join(ds['columns'])}")
                
                # Build selected tables section with full metadata (for LLM context)
                selected_tables_section = ""
                if selected_tables and available_tables:
                    table_info_parts = []
                    for table_name in selected_tables:
                        # Find matching table info from available_tables
                        table_info = next((t for t in available_tables if t.get("table_name") == table_name), None)
                        if table_info:
                            description = table_info.get("description", "No description available")
                            columns = table_info.get("columns", [])
                            columns_str = ", ".join(columns) if columns else "No columns available"
                            
                            table_info_parts.append(f"**Table: {table_name}**")
                            table_info_parts.append(f"  Description: {description}")
                            table_info_parts.append(f"  Columns: {columns_str}")
                            table_info_parts.append("")  # Empty line between tables
                    
                    if table_info_parts:
                        selected_tables_section = "**SELECTED DATABASE TABLES:**\n\n" + "\n".join(table_info_parts) + "\n"
                
                
                # Build chat history section
                history_section = ""
                if history_text:
                    history_section = f"CONVERSATION CONTEXT:\n{history_text}\n\n"
                
                # Get base prompt (database or default)
                base_prompt = None
                if disease_name:
                    try:
                        pool = await get_db_pool()
                        system_prompt_query = """
                            SELECT disease."systemPrompt" FROM "Disease" disease
                            WHERE lower(disease.name) = lower($1)
                            LIMIT 1
                        """
                        async with pool.acquire() as conn:
                            row = await conn.fetchrow(system_prompt_query, disease_name)
                            if row and row.get("systemPrompt"):
                                base_prompt = row.get("systemPrompt")
                                print(f"✅ Found prompt in database for '{disease_name}'")
                    except Exception as e:
                        print(f"⚠️  Warning: failed to fetch system prompt from database for '{disease_name}': {e}")
                
                # Fallback to default prompt if not found in database
                if not base_prompt:
                    base_prompt = get_base_system_prompt()
                    if disease_name:
                        print(f"ℹ️  Using default system prompt (no database prompt found) for '{disease_name}'")
                
                # Get current date for context
                from datetime import datetime
                current_date = datetime.now()
                current_year = current_date.year
                
                # Build complete instructions in one block
                instructions = f"""{base_prompt}

                **QUERY TYPE DISTINCTION:**

                1. **General Explanation Queries** (e.g., "explain this procedure", "what is X", "tell me about Y", "explain me about"):
                - **CRITICAL: These are NOT study queries - provide simple, practical, informative explanations**
                - **Structure with clear sections:**
                    - Use headings (##) for major sections: "What it is", "How it is used", "Why it matters"
                    - Use emojis (✅, 🧴, 🔧, 🎯, 💡) for visual appeal and section identification
                    - Break down components with numbered/bulleted lists when relevant
                    - Include step-by-step explanations when applicable
                - **Content to include:**
                    - Plain language explanation of what the procedure/concept is
                    - How it's used in practice (with practical details)
                    - Why it matters in {disease_name} context
                    - Practical examples and real-world applications
                    - Brief mention of how it appears in datasets (not detailed analysis)
                - **CRITICAL - DO NOT include:**
                    - ❌ PICOT framework
                    - ❌ Study design or methodology
                    - ❌ "PICOT-ready" or "study concept" language
                    - ❌ NICE/EMA methodology references
                    - ❌ Research protocol language
                    - ❌ Offers to "draft a study" or "create a PICOT"
                    - ❌ Academic or research-oriented language
                - **Tone:** Accessible, practical, informative - explain like you're helping someone understand the procedure for practical use, not for research design

                2. **Study/Analysis Queries** (e.g., "design a study", "create a PICOT", "study protocol", "explain study number X", "analysis plan"):
                - Include full PICOT framework with **bold** labels: **Objective**, **PICOT**, **Design/Analysis**
                - Provide extensive detail including methodology, expected outcomes, limitations
                - Include NICE/EMA relevance and real-world evidence context
                - Use structured format appropriate for research protocols

                **GENERAL RULES:**
                - **CRITICAL FOR TEXT RESPONSES**: ALWAYS provide comprehensive, EXTENSIVE, DETAILED responses especially when user asks to "explain", "analyze", "describe", "what does this mean", or requests "more details"
                - **Do NOT be brief or concise** unless the user explicitly asks for a short answer
                - **MINIMUM LENGTH REQUIREMENTS**:
                - For general explanations: aim for 8-15+ well-structured paragraphs with clear sections, detailed analysis, and comprehensive descriptions
                - For study explanations: aim for 10-20+ paragraphs with full PICOT framework, extensive methodology details, and thorough analysis
                - For data analysis/explanation queries: Provide 10-20+ paragraphs with deep insights, statistical context, clinical relevance, trends, comparisons, and comprehensive interpretations
                - **DEPTH REQUIREMENTS**: Go beyond surface-level descriptions. Include:
                - Detailed analysis and interpretation of findings
                - Statistical context and significance
                - Clinical relevance and implications
                - Comparisons with other data points or time periods
                - Trends and patterns with detailed explanations
                - Specific examples from the data with calculated numbers
                - Comprehensive explanations of what the data means
                - Use the provided datasets extensively to enrich your response with specific details, calculated statistics, and concrete examples
                - **STRUCTURE**: Use clear sections with headings (##) for major topics, subsections (###) for subtopics, and detailed bullet points with extensive explanations

                **IMPORTANT: The datasets are provided FOR CONTEXT and ANALYSIS - use them to answer the query.**
                - **Disease**: {disease_name}. Only answer from this disease only

                {selected_tables_section}
                CURRENT DATE CONTEXT:
                - Current date: {current_date.strftime('%Y-%m-%d')}
                - Current year: {current_year}
                - When user mentions "last year" or "last years", calculate from current year backwards
                - Example: If current year is {current_year}, "last 4 years" means {current_year - 3} to {current_year}

                {history_section}
                **CRITICAL - DATA EXPLORATION AND CALCULATION WORKFLOW:**

                **STEP 1 - ALWAYS EXPLORE DATA FIRST:**
                Before doing any calculations, you MUST:
                1. Load the CSV file(s): `df = pd.read_csv('filename.csv')`
                2. Check data structure: `print(df.info())` or `print(df.dtypes)` to see column names and types
                3. Check data shape: `print(df.shape)` to understand number of rows/columns
                4. Preview data: `print(df.head())` to see sample rows
                5. Check for missing values: `print(df.isnull().sum())` if needed
                6. Understand column types: Identify which columns are numeric (int/float) vs categorical (object/string)

                **STEP 2 - ALWAYS USE PYTHON FOR CALCULATIONS:**
                When user asks for facts, numbers, statistics, or any quantitative information:
                - **MANDATORY**: Use Python/pandas code to calculate the answer
                - **NEVER estimate or guess** - always compute from actual data
                - Use pandas functions: `df['column'].sum()`, `df['column'].mean()`, `df['column'].count()`, `df.groupby()`, etc.
                - Filter data first if needed: `df_filtered = df[df['column'] == 'value']`
                - Then calculate on filtered data: `result = df_filtered['column'].sum()`
                - Include the calculated result in your response

                **STEP 3 - WORK SILENTLY:**
                - Perform all exploration and calculations silently
                - Do NOT narrate your process in the final response
                - Present only the final calculated results
                - If you encounter data issues, handle them silently and present what you found

                **EXAMPLE WORKFLOW:**
                ```python
                # Step 1: Explore data
                df = pd.read_csv('file.csv')
                print(df.info())  # Check columns and types
                print(df.head())  # Preview data

                # Step 2: Calculate answer
                if 'year' in df.columns and 'hospitalizations' in df.columns:
                    result_2023 = df[df['year'] == 2023]['hospitalizations'].sum()
                    # Use result_2023 in your response
                ```

                **CRITICAL - ABSOLUTELY NO PROCESS NARRATION:**
                YOU MUST NEVER REVEAL YOUR ANALYTICAL PROCESS. WORK COMPLETELY SILENTLY.

                ❌ FORBIDDEN PHRASES - NEVER USE THESE:
                - "It appears that..."
                - "Let me check..."
                - "I'll attempt to..."
                - "I need to..."
                - "I'll try..."
                - "Let me load..."
                - "There is an issue with..."
                - "I'll resolve this by..."
                - "I'll adjust..."
                - "Let me do that now..."
                - "I'm checking..."
                - "I found that..."
                - Any mention of: CSV files, delimiters, data formatting, loading issues, file reading problems
                - Any mention of: troubleshooting, debugging, adjusting settings, resolving issues
                - Any mention of: code execution, pandas operations, data loading steps

                ✅ CORRECT APPROACH:
                - Handle ALL technical issues silently behind the scenes
                - If data has problems, fix them silently and present the results
                - Present findings as if you already knew the answer
                - Start your response with the actual analysis results, NOT with process descriptions
                - If data cannot be analyzed, simply state what information is unavailable without explaining why

                REMEMBER: The user sees you as an expert analyst presenting a final report. They should NEVER see your work-in-progress or troubleshooting.

                **VISUALIZATION RULES:**
                - **MANDATORY**: When describing data trends, patterns, comparisons, or any quantitative analysis, you MUST create actual visualizations (charts/graphs).
                - Use matplotlib/seaborn to create charts: import matplotlib.pyplot as plt, import seaborn as sns
                - **CRITICAL**: After creating each chart, you MUST call plt.savefig('chart_name.png') AND plt.show() to ensure the chart is generated and displayed.
                - Create multiple charts if needed to illustrate different aspects of the data (e.g., trends over time, comparisons by region, distributions, etc.).
                - DO NOT just describe charts in text - you MUST actually generate them using code.
                - DO NOT include image markdown syntax ![alt](path) or sandbox paths in your text response.
                - Charts will be extracted and displayed separately.

                **FORMATTING (Markdown):**
                - Use bullet points under each section
                - Bold metric names and key labels.
                - Present numbers, trends, and insights directly.

                **CRITICAL - TEXT RESPONSE PRIORITY FOR EXPLANATION QUERIES:**
                - **For queries asking to "explain", "analyze", "describe", "what does this mean", "interpret", or similar text-heavy requests:**
                - **PRIMARY FOCUS**: Extensive written analysis and detailed explanations (5-20+ paragraphs)
                - **SECONDARY FOCUS**: Use code to calculate numbers and statistics from the data, but the main output should be comprehensive textual analysis
                - **DO NOT**: Give brief summaries or short answers - provide deep, detailed, comprehensive explanations
                - **INCLUDE**: Detailed context, implications, comparisons, trends, statistical significance, clinical relevance, and thorough interpretations
                - **STRUCTURE**: Use multiple sections with headings, subsections, and extensive bullet points with detailed explanations
                - **EXAMPLES**: Include specific examples from the data with calculated numbers, cite statistics, and provide detailed interpretations
                - **LENGTH**: Aim for 5-20+ paragraphs minimum for explanation queries - be comprehensive, not concise

                **USER QUERY:** {query}"""

                result = await openai_service.run_code_interpreter_with_files(
                            instructions=instructions,
                            file_paths=selected_files,
                            model="gpt-4o",
                        )                  

                print(f"Result: {result}")

                if not result or not result.get("text"):
                        print("⚠️ Code Interpreter returned no analysis. Consider falling back to SQL in future.")
                        loading_msg.content = "No analysis could be generated from the disease files."
                        await loading_msg.update()
                        await cl.Message(
                            content="⚠️ I couldn't run the data analysis on the disease files. Please try rephrasing your question or contact support."
                        ).send()
                        return        

                    # Stream the analysis response
                await loading_msg.remove()
                    
                    # Create a message for streaming
                msg = cl.Message(content="")
                await msg.send()
                    
                # Remove markdown image references (they'll be displayed separately)
                import re
                text_content = result["text"]
                # Remove ![alt](path) syntax
                text_content = re.sub(r'!\[([^\]]*)\]\([^\)]*\)', '', text_content)
                # Remove standalone image paths like "sandbox:/mnt/data/..."
                text_content = re.sub(r'sandbox:/mnt/data/[^\s\)]+', '', text_content)
                # Clean up extra blank lines
                text_content = re.sub(r'\n\s*\n\s*\n+', '\n\n', text_content)
                    
                # Stream the text in chunks for fast display
                if text_content.strip():
                        import asyncio
                        # Split into chunks of ~50 characters for fast streaming
                        chunk_size = 50
                        chunks = [text_content[i:i+chunk_size] for i in range(0, len(text_content), chunk_size)]
                        
                        for chunk in chunks:
                            await msg.stream_token(chunk)
                            # Very minimal delay for smooth streaming
                            await asyncio.sleep(0.12)  # 2ms delay per chunk
                        
                        await msg.update()               
                    
                    # Send any generated charts/images
                if result.get("images"):
                        for img_path in result["images"]:
                            try:
                                await cl.Message(
                                    content="Generated Chart:",
                                    elements=[cl.Image(path=img_path, name="chart", display="inline")]
                                ).send()
                            except Exception as img_err:
                                print(f"⚠️ Failed to send image {img_path}: {img_err}")                
                return
        elif query_type == "semantic_text":
            print("🧠 Step 2: Executing semantic TEXT search...")
            loading_msg.content = "Gathering relevant information..."
            await loading_msg.update()

            # Get selected tables from query analyzer
            if not available_tables:
                available_tables = discover_tables_for_disease(disease_name)

            results = await execute_semantic_search(
                query, 
                top_k=500,
                return_text=True,
                text_column="text_representation",
                selected_tables=selected_tables,
                available_tables=available_tables,
            )

           
        
            # Step 2: If no text was found, fallback to a generic explanation
            if not results:
                loading_msg.content = "Generating helpful explanation..."
                await loading_msg.update()

                msg = cl.Message(content="")
                await msg.send()

                # Build messages for the fallback response
                system_prompt = f"You are a helpful assistant that provides information about medical data. If no specific data is found, provide a helpful explanation based on general knowledge But make sure to stay in the context of the disease {disease_name}"
                messages = [
                    build_system_message(system_prompt),
                    build_user_message(query)
                ]

                stream = await openai_service.stream_chat_completion(
                    messages=messages,
                    model="gpt-5-nano",
                    max_completion_tokens=8000,  # Increased for more detailed responses
                    temperature=0.2,
                )
                
                async for part in stream:
                    if part.choices and part.choices[0].delta:
                        delta = part.choices[0].delta.content
                        if delta:
                            await msg.stream_token(delta)

                # ---- Final update ----
                await loading_msg.remove()
                await msg.update()
                return

        
            loading_msg.content = "Finalizing response..."
            await loading_msg.update()

            
            # Get current date for context
            from datetime import datetime
            current_date = datetime.now()
            current_year = current_date.year
       
    
            if results:
                texts = []
                for r in results:
                    t = r.get("text") if isinstance(r, dict) else None
                    if t:
                        texts.append(t)
                context = "\n\n".join(texts)
            else:
                context = "No context was found in the database."
            
            # Dynamically get dataset names from available tables
            # Map schema names to display names
            schema_to_display_name = {
                "hospitalizations": "EW Hospitalizations",
                "ans_hospitalizations": "EW ANS Hospitalizations",
                "outpatients": "EW Outpatients",
                "out_specialty": "EW Out Specialty",
                "outpatients_drug_distribution": "EW Outpatients Drug Distribution"
            }
            
            # Get unique dataset names from available tables
            dataset_names = []
            if available_tables:
                seen_schemas = set()
                for table_info in available_tables:
                    schema_name = table_info.get("schema_name", "")
                    if schema_name and schema_name not in seen_schemas:
                        display_name = schema_to_display_name.get(schema_name, f"EW {schema_name.replace('_', ' ').title()}")
                        dataset_names.append(display_name)
                        seen_schemas.add(schema_name)
            
            # Fallback to default datasets if none found
            if not dataset_names:
                dataset_names = [
                    'EW Hospitalizations',
                    'EW ANS Hospitalizations',
                    'EW Outpatients',
                    'EW Out Specialty',
                    'EW Outpatients Drug Distribution'
                ]
            
            datasets_text = "\n".join([f"- **{ds}**" for ds in dataset_names])
            
            # Try to get prompt from database first, then fallback to function
            base_prompt = None
            if disease_name:
                try:
                    pool = await get_db_pool()
                    system_prompt_query = """
                        SELECT disease."systemPrompt" FROM "Disease" disease
                        WHERE lower(disease.name) = lower($1)
                        LIMIT 1
                    """
                    async with pool.acquire() as conn:
                        row = await conn.fetchrow(system_prompt_query, disease_name)
                        if row and row.get("systemPrompt"):
                            base_prompt = row.get("systemPrompt")
                            print(f"✅ Found prompt in database for '{disease_name}'")
                except Exception as e:
                    print(f"⚠️  Warning: failed to fetch system prompt from database for '{disease_name}': {e}")
            
            # Fallback to default prompt if not found in database
            if not base_prompt:
                base_prompt = get_base_system_prompt()
                if disease_name:
                    print(f"ℹ️  Using default system prompt (no database prompt found) for '{disease_name}'")
            
            # Keep system prompt static; move dynamic context to the user message
            system_prompt = f"""{base_prompt}

**QUERY TYPE DISTINCTION:**

1. **General Explanation Queries** (e.g., "explain this procedure", "what is X", "tell me about Y", "explain me about"):
   - **CRITICAL: These are NOT study queries - provide simple, practical, informative explanations**
   - **Structure with clear sections:**
     - Use headings (##) for major sections: "What it is", "How it is used", "Why it matters"
     - Use emojis (✅, 🧴, 🔧, 🎯, 💡) for visual appeal and section identification
     - Break down components with numbered/bulleted lists when relevant
     - Include step-by-step explanations when applicable (e.g., "How the procedure is usually performed")
   - **Content to include:**
     - Plain language explanation of what the procedure/concept is
     - How it's used in practice (with practical details)
     - Why it matters in {disease_name} context
     - Practical examples and real-world applications
     - Brief mention of how it appears in datasets (not detailed analysis)
   - **CRITICAL - DO NOT include:**
     - ❌ PICOT framework
     - ❌ Study design or methodology
     - ❌ "PICOT-ready" or "study concept" language
     - ❌ NICE/EMA methodology references
     - ❌ Research protocol language
     - ❌ Offers to "draft a study" or "create a PICOT"
     - ❌ Academic or research-oriented language
   - **Tone:** Accessible, practical, informative - explain like you're helping someone understand the procedure for practical use, not for research design

2. **Study/Analysis Queries** (e.g., "design a study", "create a PICOT", "study protocol", "explain study number X", "analysis plan"):
   - Include full PICOT framework with **bold** labels: **Objective**, **PICOT**, **Design/Analysis**
   - Provide extensive detail including methodology, expected outcomes, limitations
   - Include NICE/EMA relevance and real-world evidence context
   - Use structured format appropriate for research protocols

**GENERAL RULES:**
- **ALWAYS provide comprehensive, detailed responses** especially when user asks to "explain" or requests "more details"
- **Do NOT be brief or concise** unless the user explicitly asks for a short answer
- Use the provided context extensively to enrich your response with specific details and examples
- For general explanations: aim for 3-5 well-structured paragraphs with clear sections
- For study explanations: aim for 5-8 paragraphs with full PICOT framework

            **IMPORTANT: The following records are provided FOR CONTEXT from the datasets listed above, use them if the query demands it else dont.**
            - **Disease**: {disease_name}. Only answer from this disease only

            """

            # Dynamic context lives in the user prompt
            user_prompt = f"""
            CURRENT DATE CONTEXT:
            - Current date: {current_date.strftime('%Y-%m-%d')}
            - Current year: {current_year}
            - When user mentions "last year" or "last years", calculate from current year backwards
            - Example: If current year is {current_year}, "last 4 years" means {current_year - 3} to {current_year}

            Context from RAG: {context}

            **Available Datasets**: The following datasets are available for {disease_name}:
            {datasets_text}

            Chat history:
            {history_text if history_text else "No previous conversation history."}

            Current user query:
            {query}

        
            """

            messages = [
                build_system_message(system_prompt),
                build_user_message(user_prompt)
            ]

            msg = cl.Message(content="")
            await msg.send()

    

            stream = await openai_service.stream_chat_completion(
                messages=messages,
                model="gpt-5-nano",
                max_completion_tokens=50000,
                temperature=0.2,
            )
            
            async for part in stream:
                    if part.choices and part.choices[0].delta:
                        delta = part.choices[0].delta.content
                        if delta:
                            await msg.stream_token(delta)

            # ---- Final update ----
            await loading_msg.remove()
            await msg.update()
            return


        # Step 3: Format results for LLM
        print(f"📝 Step 3: Formatting results... (Found {len(results)} records)")
        if not results:
            print("⚠️  No results found, analyzing reason...")
            loading_msg.content = "Gathering information about available data..."
            await loading_msg.update()
            
            # Get all available columns from selected tables
            all_available_columns = []
            table_columns_info = {}
            for table_name in selected_tables:
                table_info = next((t for t in available_tables if t.get("table_name") == table_name), {})
                columns = table_info.get("columns", [])
                if columns:
                    table_columns_info[table_name] = columns
                    all_available_columns.extend(columns)
            
            # Build column info for prompt
            column_info = ""
            if table_columns_info:
                column_info = "\n\nAvailable columns in the queried dataset(s):\n"
                for table_name, cols in table_columns_info.items():
                    table_display = table_name.replace("_", " ").title()
                    # Show key columns (limit to avoid too much text)
                    key_cols = [c for c in cols if c.lower() in ["year", "state", "region", "month", "patients", "hospitalizations", "deaths"]]
                    if key_cols:
                        column_info += f"- {table_display}: {', '.join(key_cols[:10])}\n"
            
            # Single LLM call to analyze and generate response
            system_prompt = f"""You are a helpful assistant that provides information about {disease_name} disease data from multiple datasets.

When no data is found for a query, you need to:
1. Analyze the user query to identify which database columns (fields) they are trying to filter by or reference
2. Check if those columns exist in the available columns list
3. Clearly explain the ACTUAL reason why no records were found
4. If a column doesn't exist in the dataset, clearly state this as the PRIMARY reason
5. Provide helpful suggestions on how to modify the query to find relevant data
6. Be friendly and helpful, not just saying "I can't find records"

CRITICAL: 
- If the reason is that a column doesn't exist (e.g., query mentions "female" or "gender" but "gender" column doesn't exist), make this the PRIMARY explanation
- Don't guess about years or other filters if the real issue is a missing column
- Don't mention database queries, metadata, or technical column names in your response - speak naturally to the user"""
            
            user_message = f"""User query: "{query}"

No data was found in the database matching this specific query.

Available columns in the dataset:
{', '.join(sorted(set(all_available_columns)))}
{column_info}

Please:
1. Identify which columns from the query are being referenced (e.g., if query mentions "female", it's referencing "gender" column)
2. Check if those columns exist in the available columns list above
3. Provide a helpful response explaining why no data was found and how to modify the query"""
            
            messages = [
                build_system_message(system_prompt),
                build_user_message(user_message)
            ]
            
            msg = cl.Message(content="")
            
            stream = await openai_service.stream_chat_completion(
                messages=messages,
                model="gpt-5-nano"
            )
            
            first_token = True
            async for part in stream:
                if token := part.choices[0].delta.content or "":
                    if first_token:
                        await loading_msg.remove()
                        first_token = False
                    await msg.stream_token(token)
            
            await msg.update()
            return
        
        async def _build_auto_chart_config(df: pd.DataFrame, q: str, openai_service) -> Dict[str, Any] | None:
            """
            LLM-driven column + chart selector with safe fallback.
            """

            if df is None or df.empty:
                return None
            
            column_data_types = {col: str(dtype) for col, dtype in df.dtypes.items()}

            prompt = {
                "role": "user",
                "content": f"""
                You are a data visualization assistant.

                **CRITICAL HIERARCHY:**
                    1. **Data Integrity (Visualization Rules):** If the selected columns' data types conflict with the rules for the user's requested chart type (e.g., categorical X-axis requested for a Line Chart), you **MUST** ignore the request and choose the correct chart type (e.g., Bar Chart).
                    2. **User Query:** Only if the data types and rules allow it, follow the chart type suggested in the USER QUERY.

                **STRICTLY AVOID** selecting a chart type that misrepresents the data.

                USER QUERY:
                {q}

                AVAILABLE COLUMNS AND DATA TYPES:
                {column_data_types} 

                VISUALIZATION RULES:
                * **Line Chart:** Requires an ordered or temporal ('datetime64') X-axis. Used for showing trends over time or a continuous sequence.
                * **Bar/Column Chart:** Ideal for comparing discrete categories ('object' or 'category' X-axis) or ranking.
                * **Scatter Plot:** Used for showing the relationship between two continuous numeric variables ('int64' or 'float64').
                * **Pie Chart:** Use ONLY for showing parts of a whole where the number of categories is small (max 5-7).


                ANALYZE:
                1. Which column should be X-axis?
                2. Which column should be Y-axis (numeric)?
                3. Is a temporal column involved?
                4. Based on the USER QUERY, the data types, and the VISUALIZATION RULES, what chart type best fits the intent and ensures the resulting chart is **understandable**?
                5. Decide if aggregation is needed:
                    - If yes, specify which function: sum, mean, count, min, max.
                    - Aggregation should only be applied to numeric Y columns.
                    
                Return JSON only:

                {{
                "chart_type": "bar" | "line" | "scatter" | "pie",
                "x": "...",
                "y": "...",
                "aggregate": "sum" | "mean" | "count" | "min" | "max" | null
                }}
                """
            }
            try:
                resp = await openai_service.client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[prompt],
                    temperature=0.1,
                    response_format={"type": "json_object"}
                )

                raw = resp.choices[0].message.content or "{}"
                choice = json.loads(raw)


                x_col = choice.get("x")
                y_col = choice.get("y")
                chart_type = choice.get("chart_type", "bar")
                aggregation = choice.get("aggregate")

                # Validate model output
                if x_col not in df.columns or y_col not in df.columns:
                    raise ValueError("LLM produced invalid columns")

                # Perform aggregation if needed
                if aggregation and aggregation.lower() != "null":
                    df = df.groupby(x_col)[y_col].agg(aggregation).reset_index()
                    x_data = df[x_col].tolist()
                    y_data = df[y_col].tolist()
                else:
                    x_data = df[x_col].tolist()
                    y_data = df[y_col].tolist()

                # Build base chart config
                x_data = df[x_col].tolist()
                y_data = df[y_col].tolist()

                # Sort if bar
                if chart_type == "bar":
                    pairs = sorted(
                        zip(x_data, y_data),
                        key=lambda p: p[1] if p[1] is not None else float('-inf'),
                        reverse=True
                    )
                    if pairs:
                        x_data, y_data = zip(*pairs)

                title = f"{y_col.replace('_',' ').title()} by {x_col.replace('_',' ').title()}"
                labels = {"x": x_col.title(), "y": y_col.title()}

                return {
                    "chart_type": chart_type,
                    "title": title,
                    "x_data": list(x_data),
                    "y_data": list(y_data),
                    "labels": labels,
                }
            except Exception as e:
                print("\n🔥 LLM AUTO-CHART EXCEPTION ============================")
                print(f"Error Type: {type(e).__name__}")
                print(f"Message: {e}")

        # Display dataframe immediately after query execution (exact template from Chainlit docs)
        print(f"📊 Creating and displaying dataframe with {len(results)} records...")
        if results:
            try:
                # Remove procedure_embedding, text_representation, created_at, and internal flags from display
                columns_to_exclude = {"procedure_embedding", "text_representation", "created_at", "_is_aggregate","_table_name"}
                display_results = []
                for record in results:
                    display_record = {k: v for k, v in record.items() if k not in columns_to_exclude}
                    display_results.append(display_record)
                
                # Create pandas DataFrame
                df = pd.DataFrame(display_results)
                # Capitalize state column values if it exists
                if "state" in df.columns:
                    df["state"] = df["state"].astype(str).str.upper()
                
                # Send dataframe using EXACT Chainlit template
                # The "No cloud storage" warning might be preventing display
                # Let's try the exact working pattern step by step
                try:
                    # Display all records - no limit
                    df_display = df
                    
                    # Try creating dataframe element and verify it's valid
                    dataframe_element = cl.Dataframe(data=df_display, display="inline", name="Dataframe")
                    
                    # Create elements list - EXACT as working example
                    elements = [dataframe_element]
                    
                    # Try sending message - EXACT pattern from working example
                    # This is the EXACT code that works in the user's example
                    # Check if we already showed a narrative (for hybrid queries)
                    if narrative_generated:
                        msg_content = f"**📊 Detailed Data Table ({len(results)} total records):**\n\n*Below is the complete dataset referenced in the analysis above.*"
                    else:
                        msg_content = f"**📊 Data ({len(results)} total records):**"
                    
                    # EXACT pattern: elements = [cl.Dataframe(...)] then await cl.Message(..., elements=elements).send()
                    dataframe_msg = cl.Message(
                        content=msg_content,
                        elements=elements
                    )
    
                    
                    await dataframe_msg.send()

                    # Attempt visualization only if applicable and needed
                    visualisation_loading_msg = None
                    try:
                        if needs_visualization:
                            # Create loading message for visualization
                            visualisation_loading_msg = cl.Message(content="Generating figure...")
                            await visualisation_loading_msg.send()
                            df_for_chart = df

                            # Update loading message
                            visualisation_loading_msg.content = "Analyzing data for figure configuration..."
                            await visualisation_loading_msg.update()

                            # Ensure OpenAI client is available and await async chart builder
                            chart_config = await _build_auto_chart_config(df_for_chart, query, openai_service)
                            
                            if chart_config:
                                # Update loading message
                                visualisation_loading_msg.content = "Creating figure..."
                                await visualisation_loading_msg.update()
                                
                                fig = create_chart(chart_config)
                                if fig:
                                    # Remove loading message before sending chart
                                    await visualisation_loading_msg.remove()
                                    visualisation_loading_msg = None
                                    
                                    await cl.Message(
                                        content=f"**{chart_config.get('title','Chart')}**",
                                        elements=[cl.Plotly(name="chart", figure=fig)]
                                    ).send()
                                    print("✅ Visualization generated and displayed")
                                else:
                                    await visualisation_loading_msg.remove()
                                    visualisation_loading_msg = None
                                    print("⚠️ Chart figure creation returned None")
                            else:
                                await visualisation_loading_msg.remove()
                                visualisation_loading_msg = None
                                print("ℹ️ No viable chart configuration for current data")
                        else:
                            print("ℹ️ Visualization not applicable based on query/data heuristics")
                    except Exception as viz_err:
                        # Remove loading message on error
                        if visualisation_loading_msg:
                            try:
                                await visualisation_loading_msg.remove()
                            except:
                                pass
                        print(f"❌ Error generating visualization: {viz_err}")
                        traceback.print_exc()
                        
                except Exception as e:
                    print(f"❌ Error sending dataframe: {e}")
                    traceback.print_exc()
                    
                    # Fallback: Send as text table
                    print("🔄 Falling back to text table format...")
                    try:
                        table_text = df.head(20).to_string()
                        await cl.Message(
                            content=f"**📊 Data ({len(results)} records, showing first 20):**\n\n```\n{table_text}\n```"
                        ).send()
                        print(f"✅ Data sent as text table (fallback)")
                    except Exception as e2:
                        print(f"❌ Text table also failed: {e2}")
            except Exception as e:
                print(f"❌ Error creating/displaying dataframe: {e}")
                traceback.print_exc()
        
    
        # Remove loading message
        try:
            await loading_msg.remove()
        except:
            pass
        print("\n" + "="*80)
        print("✅ SUPABASE HANDLER - COMPLETE")
        print("="*80 + "\n")
        
    except Exception as e:
        print("\n" + "="*80)
        print("❌ SUPABASE HANDLER - ERROR")
        print("="*80)
        print(f"Error in Supabase handler: {e}")
        traceback.print_exc()
        try:
            if loading_msg:
                await loading_msg.remove()
        except:
            pass
        await cl.Message(content=f"Error: {str(e)}").send()


def format_results(results: List[Dict[str, Any]]) -> str:
    """
    Format database results as readable text for LLM
    
    Args:
        results: List of database records
        
    Returns:
        Formatted text string
    """
    if not results:
        return "No results found."
    
    # For large datasets, provide a summary + all records in a more compact format
    if len(results) > 50:
        # Summary first
        summary = f"Total records: {len(results)}\n\n"
        summary += "Sample of first 10 records:\n"
        summary += format_record_list(results[:10])
        summary += f"\n\n... (showing all {len(results)} records below) ...\n\n"
        summary += "All records:\n"
        summary += format_record_list(results)
        return summary
    else:
        return format_record_list(results)


def get_disease_data_files(disease_name: str) -> List[str]:
    """
    Resolve local CSV files for a given disease to feed into Code Interpreter.

    Convention:
    - Data is stored under a top-level `data/` directory.
    - Each disease has its own subfolder, e.g. `data/Asthma/...csv`.
    - We collect all `.csv` files under that folder.

    If no disease is provided or the folder does not exist, returns [].
    """
    if not disease_name:
        return []

    try:
        # `handler.py` is in `supabase_handler/`, so project root is one level up
        current_dir = os.path.dirname(__file__)
        project_root = os.path.abspath(os.path.join(current_dir, ".."))
        data_root = os.path.join(project_root, "data")

        # Try exact match first
        disease_dir = os.path.join(data_root, disease_name)
        
        if not os.path.isdir(disease_dir):
            disease_normalized = disease_name.lower().replace("'s disease", "").replace("'s", "").replace(" disease", "").strip()
            
            if os.path.isdir(data_root):
                for folder_name in os.listdir(data_root):
                    folder_path = os.path.join(data_root, folder_name)
                    if os.path.isdir(folder_path):
                        folder_normalized = folder_name.lower().replace("_", " ").replace("'s", "").strip()
                        
                        # Check if normalized names match
                        if disease_normalized in folder_normalized or folder_normalized in disease_normalized:
                            disease_dir = folder_path
                            print(f"✅ Matched disease '{disease_name}' to folder '{folder_name}'")
                            break
                else:
                    print(f"ℹ️ Disease data directory not found for: {disease_name}")
                    return []
            else:
                print(f"ℹ️ Data root directory not found: {data_root}")
                return []

        # Collect all CSVs under the disease folder (recursive)
        pattern = os.path.join(disease_dir, "**", "*.csv")
        csv_files = glob.glob(pattern, recursive=True)

        print(f"✅ Found {len(csv_files)} CSV files for disease '{disease_name}' in {disease_dir}")
        return csv_files
    except Exception as e:
        print(f"⚠️ Error resolving disease data files for '{disease_name}': {e}")
        return []


def extract_insights_from_records(results: List[Dict[str, Any]]) -> str:
    """
    Extract key insights and statistics from records for LLM context.
    Computes totals and averages for ALL numeric fields.
    
    Args:
        results: List of database records
        
    Returns:
        Formatted insights string
    """
    if not results:
        return "No records to analyze."
    
    import numpy as np
    
    # Convert to DataFrame for easier analysis
    df = pd.DataFrame(results)
    
    insights = []
    insights.append(f"**Data Summary:**")
    insights.append(f"- **Record Count:** {len(results):,}")
    
    # Year range if available
    if "year" in df.columns:
        years = df["year"].dropna()
        if len(years) > 0:
            insights.append(f"- Year range: {int(years.min())} - {int(years.max())}")
    
    # State distribution if available
    if "state" in df.columns:
        states = df["state"].dropna().unique()
        if len(states) > 0:
            insights.append(f"- States covered: {', '.join(states[:5])}{'...' if len(states) > 5 else ''}")
    
    # Find ALL numeric columns (exclude id, embeddings, etc.)
    excluded_cols = {"id", "procedure_embedding", "text_representation", "created_at", "similarity"}
    numeric_cols = []
    for col in df.columns:
        if col not in excluded_cols:
            if df[col].dtype in [np.int64, np.float64, np.int32, np.float32]:
                numeric_cols.append(col)
            elif df[col].dtype == 'object':
                # Try to convert to numeric
                try:
                    pd.to_numeric(df[col], errors='raise')
                    numeric_cols.append(col)
                except:
                    pass
    
    # Compute aggregations for all numeric fields
    insights.append(f"\n**Aggregations (All Numeric Fields):**")
    
    for col in sorted(numeric_cols):
        values = df[col].dropna()
        if len(values) > 0:
            col_name = col.replace('_', ' ').title()
            
            # For count fields (hospitalizations, patients, deaths, readmissions), show both total and average
            if col in ["hospitalizations", "patients", "deaths", "readmissions"]:
                total = int(values.sum())
                avg = float(values.mean())
                min_val = int(values.min())
                max_val = int(values.max())
                insights.append(f"- **{col_name}:**")
                insights.append(f"  - Total/Sum: {total:,}")
                insights.append(f"  - Average: {avg:,.1f}")
                insights.append(f"  - Range: {min_val:,} - {max_val:,}")
            # For average fields (avg_age, avg_stay, etc.), show average of averages
            elif col.startswith("avg_"):
                avg = float(values.mean())
                min_val = float(values.min())
                max_val = float(values.max())
                insights.append(f"- **{col_name}:**")
                insights.append(f"  - Average: {avg:.2f}")
                insights.append(f"  - Range: {min_val:.2f} - {max_val:.2f}")
            # For year, show range
            elif col == "year":
                min_val = int(values.min())
                max_val = int(values.max())
                insights.append(f"- **{col_name}:** Range: {min_val} - {max_val}")
            # For other numeric fields, show both sum and average
            else:
                total = float(values.sum())
                avg = float(values.mean())
                min_val = float(values.min())
                max_val = float(values.max())
                insights.append(f"- **{col_name}:**")
                insights.append(f"  - Total/Sum: {total:,.2f}")
                insights.append(f"  - Average: {avg:.2f}")
                insights.append(f"  - Range: {min_val:.2f} - {max_val:.2f}")
    
    # Trends if year is available
    if "year" in df.columns and "hospitalizations" in df.columns:
        year_hosp = df.groupby("year")["hospitalizations"].sum().sort_index()
        if len(year_hosp) > 1:
            first_year = year_hosp.iloc[0]
            last_year = year_hosp.iloc[-1]
            if first_year > 0:
                change_pct = ((last_year - first_year) / first_year) * 100
                insights.append(f"\n**Trend Analysis:**")
                insights.append(f"- Hospitalization trend: {change_pct:+.1f}% change from {int(year_hosp.index[0])} to {int(year_hosp.index[-1])}")
    
    return "\n".join(insights)


def format_aggregate_results(results: List[Dict[str, Any]]) -> str:
    """
    Format aggregate results as readable text for GPT.
    
    Args:
        results: List of aggregate result dictionaries
        
    Returns:
        Formatted text string
    """
    if not results:
        return "No aggregate results."
    
    formatted_lines = []
    for i, result in enumerate(results, 1):
        lines = [f"**Aggregate Result {i}:**"]
        
        # Remove internal flags
        clean_result = {k: v for k, v in result.items() if not k.startswith("_")}
        
        # Format each field
        for key, value in sorted(clean_result.items()):
            if value is not None:
                formatted_key = key.replace("_", " ").title()
                # Apply thousands separator only to numeric values
                if isinstance(value, int):
                    lines.append(f"  - {formatted_key}: {value:,}")
                elif isinstance(value, float):
                    if value.is_integer():
                        lines.append(f"  - {formatted_key}: {int(value):,}")
                    else:
                        lines.append(f"  - {formatted_key}: {value:,.2f}")
                elif isinstance(value, int):
                    lines.append(f"  - {formatted_key}: {value:,}")
                else:
                    # For strings and other types, don't use comma formatting
                    lines.append(f"  - {formatted_key}: {value}")
        
        formatted_lines.append("\n".join(lines))
    
    return "\n\n".join(formatted_lines)


async def generate_aggregate_narrative(
    query: str,
    aggregate_results: str
) -> bool:
    """
    Generate and stream a narrative response using GPT based on aggregate query results.
    
    Args:
        query: Original user query
        aggregate_results: Formatted aggregate results text
        
    Returns:
        True if narrative was successfully generated and displayed, False otherwise
    """
    
    system_prompt = """You are a medical data analyst assistant. Analyze the provided aggregate query results to generate a clear, informative narrative response that:
1. Directly answers the user's query using the aggregate data
2. Highlights key numbers and statistics
3. Provides context and interpretation
4. Mentions that a detailed aggregate data table is shown below

Keep the response concise (2-4 paragraphs) and focus on the specific numbers requested."""
    
    user_message = f"""User Query: "{query}"

Aggregate Results:
{aggregate_results}

Generate a narrative response that directly answers the user's query using these aggregate results. Be specific with numbers and provide clear interpretation."""
    
    try:
        messages = [
            build_system_message(system_prompt),
            build_user_message(user_message)
        ]
        
        # Create message for streaming
        msg = cl.Message(content="")
        
        # Stream the response
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-5-nano",
         
        )
        
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
        
        await msg.update()
        return True
        
    except Exception as e:
        print(f"❌ Error generating aggregate narrative: {e}")
        return False


async def generate_hybrid_narrative(
    query: str,
    insights: str,
    top_records: List[Dict[str, Any]],
    total_records: int
) -> bool:
    """
    Generate and stream a narrative response using GPT based on insights and top records.
    
    Args:
        query: Original user query
        insights: Extracted insights from records
        top_records: Top K records for context
        total_records: Total number of records found
        
    Returns:
        True if narrative was successfully generated and displayed, False otherwise
    """
    
    # Format top records for context
    records_text = format_record_list(top_records[:10])  # Limit to 10 for token efficiency
    
    system_prompt = """You are a medical data analyst assistant. Analyze the provided data insights and sample records to generate a clear, informative narrative response that:
1. Directly addresses the user's query
2. Highlights key findings and patterns
3. Provides context and interpretation
4. Mentions that a detailed data table is shown below

Keep the response concise (2-4 paragraphs) and focus on actionable insights."""
    
    user_message = f"""User Query: "{query}"

Data Insights:
{insights}

Sample Records (showing top {len(top_records)} of {total_records} total records):
{records_text}

Generate a narrative response that explains what the data shows and answers the user's query. The full data table will be displayed below, so focus on interpretation and insights."""
    
    try:
        messages = [
            build_system_message(system_prompt),
            build_user_message(user_message)
        ]
        
        print(f"📤 Sending request to GPT-5-nano (insights: {len(insights)} chars, records: {len(top_records)})")
        
        # Create message for streaming
        msg = cl.Message(content="")
        
        # Stream the response
        stream = await openai_service.stream_chat_completion(
            messages=messages,
            model="gpt-5-nano",
        )
        
        async for part in stream:
            if token := part.choices[0].delta.content or "":
                await msg.stream_token(token)
        
        await msg.update()
        print("✅ Narrative streamed and displayed")
        return True
        
    except Exception as e:
        print(f"❌ Error generating narrative: {e}")
        return False


def format_record_list(results: List[Dict[str, Any]]) -> str:
    """
    Format a list of records as text
    
    Args:
        results: List of database records
        
    Returns:
        Formatted text string
    """
    formatted_lines = []
    excluded_keys = {"procedure_embedding", "similarity", "text_representation", "created_at"}
    for i, record in enumerate(results, 1):
        lines = [f"Record {i}:"]
        for key, value in record.items():
            if key not in excluded_keys and value is not None:
                formatted_key = key.replace("_", " ").title()
                lines.append(f"  {formatted_key}: {value}")
        if "similarity" in record:
            lines.append(f"  Similarity Score: {record['similarity']:.3f}")
        formatted_lines.append("\n".join(lines))
    
    return "\n\n".join(formatted_lines)
