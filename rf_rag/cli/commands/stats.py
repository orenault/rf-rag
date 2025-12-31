def show_stats(client):
    stats = client.get("/stats").json()
    print("RF-RAG statistics")
    print("-----------------")
    print(f"Standard libraries indexed: {stats['standard_libraries']['count']}")
