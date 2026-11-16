"""Curated analytics contract, not unrestricted LLM-generated SQL."""
PLANS={
 'revenue': {'anchors':['What is total paid revenue?','Sum the value of completed sales.','How much money did paid orders generate?'],'tables':['orders','order_items'],
 'sql':"SELECT COALESCE(SUM(i.quantity*i.unit_price),0) AS revenue FROM sales.orders o JOIN sales.order_items i ON i.order_id=o.id WHERE o.status='paid' {dates}"},
 'monthly': {'anchors':['Show paid revenue by month.','Monthly sales totals over time.','Break down sales income for each calendar month.'],'tables':['orders','order_items'],
 'sql':"SELECT DATE_TRUNC('month',o.ordered_at)::date AS month,SUM(i.quantity*i.unit_price) AS revenue FROM sales.orders o JOIN sales.order_items i ON i.order_id=o.id WHERE o.status='paid' {dates} GROUP BY DATE_TRUNC('month',o.ordered_at)::date ORDER BY month"},
 'status': {'anchors':['Count orders grouped by status.','How many paid, pending, cancelled and refunded orders are there?','Order counts by payment status.'],'tables':['orders'],
 'sql':"SELECT o.status,COUNT(*) AS order_count FROM sales.orders o WHERE TRUE {dates} GROUP BY o.status ORDER BY o.status"},
 'top_products': {'anchors':['Top five products by units sold on paid orders.','Which products sold the most units?','Rank the best selling products by quantity.'],'tables':['orders','order_items','products'],
 'sql':"SELECT p.id,p.name,SUM(i.quantity) AS units FROM sales.products p JOIN sales.order_items i ON i.product_id=p.id JOIN sales.orders o ON o.id=i.order_id WHERE o.status='paid' {dates} GROUP BY p.id,p.name ORDER BY units DESC,p.id LIMIT 5"},
 'customer_spend': {'anchors':['Top five customers by paid spending.','Which customers have spent the most money?','Rank customers by paid purchase value.'],'tables':['orders','order_items','customers'],
 'sql':"SELECT c.id,c.name,SUM(i.quantity*i.unit_price) AS spend FROM sales.customers c JOIN sales.orders o ON o.customer_id=c.id JOIN sales.order_items i ON i.order_id=o.id WHERE o.status='paid' {dates} GROUP BY c.id,c.name ORDER BY spend DESC,c.id LIMIT 5"},
 'region': {'anchors':['Paid revenue by customer region.','Break down sales income across regions.','Compare the total paid sales for each region.'],'tables':['orders','order_items','customers'],
 'sql':"SELECT c.region,SUM(i.quantity*i.unit_price) AS revenue FROM sales.customers c JOIN sales.orders o ON o.customer_id=c.id JOIN sales.order_items i ON i.order_id=o.id WHERE o.status='paid' {dates} GROUP BY c.region ORDER BY c.region"},
 'customer_count': {'anchors':['How many customers are registered in total?','Count all customers.','Total number of customer records.'],'tables':['customers'],
 'sql':"SELECT COUNT(*) AS customer_count FROM sales.customers"},
 'products': {'anchors':['List all products with their prices and categories.','Show the product catalog.','What products and prices are in the database?'],'tables':['products'],
 'sql':"SELECT p.id,p.name,p.category,p.price FROM sales.products p ORDER BY p.id"},
}


def compile_plan(plan,year=None):
    if plan not in PLANS or year is not None and year not in (2024,2025):
        raise ValueError('Unsupported plan/year')
    dates='' if year is None else f"AND o.ordered_at >= DATE '{year}-01-01' AND o.ordered_at < DATE '{year+1}-01-01'"
    return PLANS[plan]['sql'].format(dates=dates)
