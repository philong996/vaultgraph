MATCH (n:Note)
RETURN max(n.synced_at) AS last_synced_at;
