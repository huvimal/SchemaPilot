# Accuracy of qwen2.5-coder:7b

| Prompt | Correct | Correct on the first try | Wrong result, no error | Still failing after repair | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| schema only | 21/40 | 20/40 | 18 | 1 | 11.9 |
| + business rules | 30/40 | 27/40 | 9 | 1 | 14.0 |
| + rules and similar examples | 36/40 | 36/40 | 4 | 0 | 34.3 |

## Questions missed with the full prompt

- q26 (wrong result): Có bao nhiêu chuyến đã giao mà khách chưa trả đồng nào?  
  `SELECT COUNT(*) FROM fleet.trips AS t JOIN (SELECT trip_id, SUM(amount) AS paid FROM fleet.payments GROUP BY trip_id) AS p ON p.trip_id = t.id WHERE t.status = 'delivered' AND p.paid < t.price LIMIT 200`
- q28 (wrong result): Tổng số tiền khách đã thanh toán trong năm 2026  
  `SELECT SUM(p.amount) FROM fleet.payments AS p JOIN fleet.trips AS t ON t.id = p.trip_id WHERE t.departed_at >= '2026-01-01' AND t.departed_at < '2027-01-01' LIMIT 200`
- q44 (wrong result): So sánh doanh thu năm 2025 và năm 2026  
  `SELECT (SELECT SUM(price) FROM fleet.trips WHERE status = 'delivered' AND departed_at >= '2025-01-01' AND departed_at < '2026-01-01') AS revenue_2025, (SELECT SUM(price) FROM fleet.trips WHERE status = 'delivered' AND departed_at >= '2026-01-01' AND departed_at < '2027-01-01') AS revenue_2026 LIMIT 200`
- q53 (wrong result): Chi phí trung bình cho mỗi km của các chuyến đã giao  
  `SELECT AVG(x.cost / r.distance_km) AS avg_cost_per_km FROM fleet.trips AS t JOIN (SELECT trip_id, SUM(amount) AS cost FROM fleet.expenses GROUP BY trip_id) AS x ON x.trip_id = t.id JOIN fleet.routes AS r ON r.id = t.route_id WHERE t.status = 'delivered' LIMIT 200`
