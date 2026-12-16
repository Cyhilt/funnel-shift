-- A visitor belongs to one period and one device, defined by the first view.
-- Collapse exact event replays. Conflicting IDs are rejected upstream.
WITH clean AS (
  SELECT DISTINCT event_id, uid, period, device, action, ts FROM events
), views AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY uid, period ORDER BY ts, event_id) AS rn
  FROM clean WHERE action='view'
), carts AS (
  SELECT v.period, v.uid, v.device, v.ts AS start_at, MIN(c.ts) AS cart_at
  FROM views v
  LEFT JOIN clean c ON c.uid=v.uid AND c.period=v.period AND c.action='cart'
    AND c.ts>v.ts AND c.ts<=v.ts+:window
  WHERE v.rn=1
  GROUP BY v.period, v.uid, v.device, v.ts
), payments AS (
  SELECT c.period, c.uid, c.device, c.cart_at, MIN(p.ts) AS paid_at
  FROM carts c
  LEFT JOIN clean p ON p.uid=c.uid AND p.period=c.period AND p.action='pay'
    AND p.ts>c.cart_at AND p.ts<=c.start_at+:window
  GROUP BY c.period, c.uid, c.device, c.cart_at
)
SELECT period, device, COUNT(*) AS viewers, COUNT(cart_at) AS carts, COUNT(paid_at) AS payers
FROM payments GROUP BY period, device ORDER BY period, device;
