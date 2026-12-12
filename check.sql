SELECT o.id, o.status_code, p.article, p.stock_quantity, r.number, r.quantity, r.unit_price, r.total_amount
FROM brilliant.orders o JOIN brilliant.products p ON p.id=o.product_id
LEFT JOIN brilliant.receipts r ON r.order_id=o.id
WHERE o.id='33333333-3333-4333-8333-333333333303';
