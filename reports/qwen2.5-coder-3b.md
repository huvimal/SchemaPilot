# Accuracy of qwen2.5-coder:3b

| Prompt | Correct | Correct on the first try | Wrong result, no error | Still failing after repair | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| schema only | 14/40 | 14/40 | 18 | 8 | 3.4 |
| + business rules | 20/40 | 19/40 | 16 | 4 | 3.5 |
| + rules and similar examples | 28/40 | 28/40 | 9 | 3 | 6.9 |

## Questions missed with the full prompt

- q15 (wrong result): Doanh thu theo loại xe  
  `SELECT v.type, SUM(t.price) AS total_revenue FROM fleet.trips AS t JOIN fleet.vehicles AS v ON t.vehicle_id = v.id WHERE t.status = 'delivered' AND t.departed_at >= '2026-01-01' AND t.departed_at < '2027-01-01' GROUP BY v.type LIMIT 200`
- q28 (wrong result): Tổng số tiền khách đã thanh toán trong năm 2026  
  `SELECT SUM(p.amount) FROM fleet.payments AS p JOIN fleet.trips AS t ON t.id = p.trip_id WHERE t.departed_at >= '2026-01-01' AND t.departed_at < '2027-01-01' LIMIT 200`
- q29 (wrong result): Năm 2025 có bao nhiêu chuyến giao trễ?  
  `SELECT COUNT(*) FROM fleet.trips AS t WHERE t.status = 'delivered' AND t.departed_at < t.promised_at AND t.departed_at >= '2025-01-01' AND t.departed_at < '2026-01-01' LIMIT 200`
- q39 (error): Tổng quãng đường các chuyến đã giao của tài xế Lê Minh Tuấn  
  `SELECT SUM(t.distance_km) AS total_distance FROM fleet.trips t JOIN fleet.drivers d ON d.id = t.driver_id WHERE d.name = 'Lê Minh Tuấn' AND t.status = 'delivered'`
- q41 (wrong result): Những xe nào chở trung bình dưới 56% tải trọng? Chỉ tính chuyến đã giao, cho biết biển số  
  `SELECT v.plate FROM fleet.trips AS t JOIN fleet.vehicles AS v ON v.id = t.vehicle_id WHERE t.status = 'delivered' AND v.capacity_tons * 0.56 < t.cargo_tons GROUP BY v.id, v.plate LIMIT 200`
- q44 (error): So sánh doanh thu năm 2025 và năm 2026  
  `SELECT '2025' AS year, SUM(t.price) AS revenue_2025, '2026' AS year_2026, SUM(t.price) AS revenue_2026 FROM fleet.trips t WHERE t.status = 'delivered' AND t.departed_at >= '2025-01-01' AND t.departed_at < '2027-01-01' GROUP BY 1, 2, 3`
- q48 (wrong result): Khách hàng nào không có chuyến nào bị hủy trong quý 3 năm 2026?  
  `SELECT c.name FROM fleet.trips AS t JOIN fleet.customers AS c ON c.id = t.customer_id WHERE t.status = 'cancelled' AND t.departed_at >= '2026-04-01' AND t.departed_at < '2026-07-01' GROUP BY c.id, c.name HAVING COUNT(*) = 0 LIMIT 200`
- q50 (wrong result): Ngày 30/4/2026 có bao nhiêu chuyến xuất phát?  
  `SELECT COUNT(*) FROM fleet.trips WHERE departed_at = '2026-04-30' LIMIT 200`
- q51 (wrong result): Tài xế nào vào làm lâu nhất mà vẫn còn làm việc?  
  `SELECT d.name, MAX(d.hired_on) AS hired_on FROM fleet.drivers AS d WHERE d.active GROUP BY d.name ORDER BY hired_on DESC LIMIT 1`
- q53 (wrong result): Chi phí trung bình cho mỗi km của các chuyến đã giao  
  `SELECT AVG(e.amount / r.distance_km) AS avg_cost_per_km FROM fleet.expenses AS e JOIN fleet.trips AS t ON e.trip_id = t.id JOIN fleet.routes AS r ON t.route_id = r.id WHERE t.status = 'delivered' LIMIT 200`
- q59 (error): Xe nào chạy được nhiều km nhất trong năm 2025, tính các chuyến đã giao?  
  `SELECT v.plate, SUM(t.distance_km) AS total_distance FROM fleet.trips t JOIN fleet.vehicles v ON v.id = t.vehicle_id WHERE t.status = 'delivered' AND t.departed_at >= '2025-01-01' AND t.departed_at < '2026-01-01' GROUP BY v.id, v.plate ORDER BY total_distance DESC LIMIT 1`
- q60 (wrong result): Có bao nhiêu chuyến khách chỉ mới trả một phần?  
  `SELECT COUNT(*) FROM fleet.trips AS t JOIN fleet.payments AS p ON t.id = p.trip_id WHERE t.status = 'delivered' AND p.amount < t.price LIMIT 200`
