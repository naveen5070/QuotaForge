// Example JavaScript (Node 22+) client for QuotaForge gateway.

const apiKey = process.env.QUOTAFORGE_API_KEY;
const baseUrl = process.env.QUOTAFORGE_BASE_URL || "http://localhost:8000";

if (!apiKey) {
  throw new Error("Set QUOTAFORGE_API_KEY environment variable first.");
}

const resp = await fetch(`${baseUrl}/v1/chat/completions`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${apiKey}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    model: "demo-chat",
    messages: [{ role: "user", content: "Explain retrieval augmented generation." }],
    max_tokens: 200,
    temperature: 0.7,
  }),
});

if (!resp.ok) {
  console.error("Gateway error:", resp.status, await resp.text());
  process.exit(1);
}

const data = await resp.json();
console.log("Reply:", data.choices[0].message.content);
console.log("QuotaForge Accounting:", data.quotaforge);
