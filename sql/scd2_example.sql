SELECT b.branch_id, b.region, b.valid_from, b.valid_to, b.is_current,
       MIN(t.date) AS first_txn, MAX(t.date) AS last_txn, COUNT(*) AS txns
FROM fact_transaction f
JOIN dim_time t   USING (time_key)
JOIN dim_branch b USING (branch_key)
WHERE b.branch_id = (SELECT branch_id FROM dim_branch WHERE branch_id > 0
                     GROUP BY branch_id HAVING COUNT(*) > 1 ORDER BY branch_id LIMIT 1)
GROUP BY 1, 2, 3, 4, 5
ORDER BY b.valid_from;
