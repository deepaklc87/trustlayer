"""Quick look at the retail database, and a demo of the join trap."""
import duckdb

con = duckdb.connect("data/retail.duckdb", read_only=True)

print("First 5 orders:")
print(con.sql("SELECT * FROM orders LIMIT 5"))

right = con.sql("""
    SELECT ROUND(SUM(order_total), 2)
    FROM orders
    WHERE status = 'completed' AND currency = 'GBP'
""").fetchall()[0][0]

wrong = con.sql("""
    SELECT ROUND(SUM(o.order_total), 2)
    FROM orders o
    JOIN shipments s ON s.order_id = o.order_id
    WHERE o.status = 'completed' AND o.currency = 'GBP'
""").fetchall()[0][0]

print(f"Correct GBP revenue:            £{right:,.2f}")
print(f"Wrong (joined to shipments):    £{wrong:,.2f}")
print(f"Overstated by:                  {100 * (wrong - right) / right:.1f}%")
con.close()
