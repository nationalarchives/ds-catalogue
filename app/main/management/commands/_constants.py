from app.main.cache import get_collection_choices

# Register cache keys and their corresponding refresh functions
CACHE_HANDLERS = {
    "COLLECTION_CHOICES": get_collection_choices,
}
