"""
Application constants for the Epiwriting application
"""

# Available metadata fields for filtering
AVAILABLE_METADATA_FIELDS = [
    "month", "year", "state", "region", "city", 
    "icd_description", "gender", "specialty", "drug",
    "number_of_hospitalizations", "number_of_procedures",
    "number_of_patients", "number_of_new_patients",
    "average_age", "average_hospitalization_amount",
    "average_stay", "number_of_deaths", "number_of_readmissions",
    "average_icu_amount", "main_procedure", "procedure",
    "approved_value", "dispensed_units", "sku"
]

# Application messages
DISCLAIMER = (
    "Disclaimer Importante: Muito obrigado por usar o Epiwriting! "
    "Este produto utiliza inteligência artificial (IA) de última geração. "
    "Mesmo assim, os resultados, análises e interpretações apresentados devem ser cuidadosamente revisados "
    "por um(a) especialista humano(a) antes de qualquer uso científico, clínico ou editorial. "
    "A utilização dos materiais e insights aqui produzidos deve estar em conformidade com o Guia de Uso da Epiwriting "
    "para publicações científicas e geração de conteúdo.\n"
    ":point_right: Consulte o Guia de Uso da Epiwriting em: "
    "https://epiwriting-researchers-zyfe7d8.gamma.site/"
)

WELCOME_MESSAGE = (
    "Olá, obrigado por usar o Epiwriting! "
    "Deseja que eu mostre alguns exemplos de análises que podemos fazer juntos?"
)



def get_table_display_name(table_name: str) -> str:
    """
    Get user-friendly display name for a database table name.
    
    Args:
        table_name: Database table name (e.g., "crohns_outpatients")
        
    Returns:
        Display name (e.g., "EW Outpatients")
    """
    table_display_names = {
        "crohns_hospitalizations": "EW Hospitalizations",
        "crohns_ans_hospitalizations": "EW ANS Hospitalizations",
        "crohns_outpatients": "EW Outpatients",
        "crohns_out_specialty": "EW Out Specialty",
        "crohns_outpatients_drug_distribution": "EW Outpatients Drug Distribution"
    }
    return table_display_names.get(table_name, table_name)
