from app.main.cache import get_collection_choices, get_held_by_choices

# Register cache keys and their corresponding refresh functions
CACHE_HANDLERS = {
    "COLLECTION_CHOICES": get_collection_choices,
    "HELD_BY_CHOICES": get_held_by_choices,
}
