-- Q01
SELECT e.unit_id FROM scope e
LEFT JOIN ledger l USING (order_id, source_seq)
WHERE l.order_id IS NULL OR e.amount_vnd IS DISTINCT FROM l.amount_vnd
-- Q02
SELECT e.unit_id FROM scope e
LEFT JOIN status_snapshot s USING (order_id, cutoff_utc)
WHERE s.order_id IS NULL OR e.status IS DISTINCT FROM s.status
-- Q03
SELECT unit_id FROM scope
WHERE customer_id IS NULL OR regexp_replace(customer_id, '\s', '', 'g') = ''
-- Q04
SELECT unit_id FROM scope
WHERE NOT coalesce(amount_is_integer, FALSE)
   OR amount_vnd IS NULL
   OR amount_vnd < 0
   OR status IS NULL
   OR status NOT IN ('pending', 'paid', 'cancelled', 'refunded')
-- Q05
SELECT unit_id FROM scope
GROUP BY order_id, source_seq, unit_id
HAVING count(*) > 1
-- Q06
SELECT unit_id FROM scope
WHERE ingest_ts IS NULL
   OR event_at IS NULL
   OR date_diff('microsecond', event_at, ingest_ts) < 0
   OR date_diff('microsecond', event_at, ingest_ts) > 300000000
