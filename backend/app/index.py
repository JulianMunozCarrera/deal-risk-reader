"""Puts the pieces and their embeddings into Azure AI Search."""


def make_index(settings, size):
    """Create the index. Running it twice is safe."""
    from azure.core.credentials import AzureKeyCredential
    from azure.search.documents.indexes import SearchIndexClient
    from azure.search.documents.indexes.models import (
        HnswAlgorithmConfiguration,
        SearchableField,
        SearchField,
        SearchFieldDataType,
        SearchIndex,
        SimpleField,
        VectorSearch,
        VectorSearchProfile,
    )

    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SimpleField(name="company", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="year", type=SearchFieldDataType.Int32, filterable=True),
        SimpleField(name="page", type=SearchFieldDataType.Int32, filterable=True),
        SearchableField(name="section", type=SearchFieldDataType.String, analyzer_name="en.microsoft"),
        SearchableField(name="text", type=SearchFieldDataType.String, analyzer_name="en.microsoft"),
        SearchField(
            name="vector",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=size,
            vector_search_profile_name="default",
        ),
    ]
    vectors = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[VectorSearchProfile(name="default", algorithm_configuration_name="hnsw")],
    )
    index = SearchIndex(name=settings.search_index, fields=fields, vector_search=vectors)
    client = SearchIndexClient(settings.search_endpoint, AzureKeyCredential(settings.search_key))
    client.create_or_update_index(index)
    return index


def upload(settings, chunks, vectors, batch=100):
    from azure.core.credentials import AzureKeyCredential
    from azure.search.documents import SearchClient

    client = SearchClient(
        settings.search_endpoint, settings.search_index, AzureKeyCredential(settings.search_key)
    )
    for start in range(0, len(chunks), batch):
        documents = [
            {**chunk, "vector": [float(v) for v in vector]}
            for chunk, vector in zip(chunks[start : start + batch], vectors[start : start + batch])
        ]
        results = client.upload_documents(documents=documents)
        failed = [r.key for r in results if not r.succeeded]
        if failed:
            raise RuntimeError(f"These pieces were not saved: {failed[:5]}")
