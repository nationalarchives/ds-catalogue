# Caching

# Overview

| Key                        | Description                      |
| -------------------------- | -------------------------------- |
| SUBJECTS_GROUPED_BY_LETTER | Cached data for grouped subjects |
| COLLECTION_CHOICES         | Cached collection choices        |
| HELD_BY_CHOICES            | Cached held by choices           |

# Cache invalidation

- Expires automatically after TTL
- Can be manually cleared using:
  - Django shell - `docker compose exec app poetry run python manage.py shell`

## Debugging

### Verify a cache exists

```
from django.core.cache import cache

cache.get("<KEY>")
```

Alternatively, use the cache_manage management command:

```
docker compose exec app poetry run python manage.py cache_manage get COLLECTION_CHOICES
```

### Clear a specific cache

```
from django.core.cache import cache

cache.delete("<KEY>")
```

Alternatively, use the cache_manage management command:

```
docker compose exec app poetry run python manage.py cache_manage delete COLLECTION_CHOICES
```

### Clear all caches

```
from django.core.cache import cache

cache.clear()
```

Alternatively, use the cache_manage management command:

```
docker compose exec app poetry run python manage.py clearcache
```

### Refresh a specific cache

```
docker compose exec app poetry run python manage.py refresh_cache COLLECTION_CHOICES
```

## Available management commands

| Command                     | Description                                        |
| --------------------------- | -------------------------------------------------- |
| `cache_manage get <KEY>`    | View a specific cache entry                        |
| `cache_manage delete <KEY>` | Delete a specific cache entry                      |
| `refresh_cache <KEY>`       | Fetch fresh data and update a specific cache entry |
