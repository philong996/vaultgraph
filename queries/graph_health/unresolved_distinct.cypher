MATCH (n:Note)
UNWIND n.unresolved_targets AS target
RETURN count(DISTINCT target) AS targets;
