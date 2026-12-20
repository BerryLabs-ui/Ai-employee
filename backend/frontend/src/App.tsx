import { useEffect, useState } from "react";

type Product = { name: string; item_name: string; item_group?: string };
type Stock = { item_code: string; warehouse: string; actual_qty: number };
type Price = { item_code: string; price_list_rate: number; currency?: string };

export default function App() {
  const [products, setProducts] = useState<Product[]>([]);
  const [bins, setBins] = useState<Stock[]>([]);
  const [prices, setPrices] = useState<Price[]>([]);

  useEffect(() => {
    Promise.all([
      fetch("/api/v1/products").then((r) => r.json()),
      fetch("/api/v1/stock").then((r) => r.json()),
      fetch("/api/v1/prices").then((r) => r.json()),
    ]).then(([p, s, pr]) => {
      setProducts(p.items || []);
      setBins(s.stock || []);
      setPrices(pr.prices || []);
    });
  }, []);

  const totalStock = bins.reduce((a, b) => a + Number(b.actual_qty || 0), 0);

  return (
    <div style={{ fontFamily: "Inter, system-ui, sans-serif", padding: 24, background: "#0b1220", color: "#e2e8f0", minHeight: "100vh" }}>
      <h1>AI Employee — Company Dashboard</h1>
      <p>Products: {products.length} · Total stock: {totalStock} Nos · Prices: {prices.length}</p>
      <table style={{ width: "100%", borderCollapse: "collapse", marginTop: 16 }}>
        <thead>
          <tr><th align="left">SKU</th><th align="left">Name</th><th align="left">Group</th></tr>
        </thead>
        <tbody>
          {products.map((p) => (
            <tr key={p.name}>
              <td>{p.name}</td><td>{p.item_name}</td><td>{p.item_group || "-"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
