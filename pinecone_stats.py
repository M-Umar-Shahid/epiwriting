"""
Script to display Pinecone index statistics and namespaces
"""
import os
# Disable Pinecone plugin discovery to avoid repeated loading
os.environ["PINECONE_DISABLE_PLUGIN_DISCOVERY"] = "true"
from pinecone import Pinecone
from core.config import settings


def main():
    """Display Pinecone index statistics and namespaces"""
    # Check if API key is configured
    if not settings.PINECONE_API_KEY:
        print("❌ Error: PINECONE_API_KEY is not set in environment variables")
        return
    
    if not settings.PINECONE_INDEX_NAME:
        print("❌ Error: PINECONE_INDEX_NAME is not set in environment variables")
        return
    
    try:
        # Initialize Pinecone client
        print("🔗 Connecting to Pinecone...")
        pc = Pinecone(api_key=settings.PINECONE_API_KEY)
        
        # Get a handle to the index
        index_name = settings.PINECONE_INDEX_NAME
        print(f"📊 Accessing index: {index_name}\n")
        index = pc.Index(index_name)
        
        # Get index statistics
        stats = index.describe_index_stats()
        
        # Display general index stats
        print("=" * 60)
        print("📈 INDEX STATISTICS")
        print("=" * 60)
        print(f"Index Name: {index_name}")
        print(f"Total Vectors: {stats.get('total_vector_count', 0):,}")
        print(f"Dimension: {stats.get('dimension', 'N/A')}")
        print(f"Index Fullness: {stats.get('index_fullness', 0):.2%}")
        print()
        
        # Get namespaces
        namespaces_dict = stats.get("namespaces", {})
        namespaces = list(namespaces_dict.keys())
        
        print("=" * 60)
        print(f"📁 NAMESPACES ({len(namespaces)} total)")
        print("=" * 60)
        print()
        
        # Display each namespace with its vector count and one line gap
        for namespace in sorted(namespaces):
            namespace_stats = namespaces_dict.get(namespace, {})
            vector_count = namespace_stats.get("vector_count", 0)
            print(f"Namespace: {namespace}")
            print(f"  Vector Count: {vector_count:,}")
            print()  # One line gap after each namespace
        
        print("=" * 60)
        print("✅ Statistics retrieved successfully")
        print("=" * 60)
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
