import assert from "node:assert/strict";
import { test } from "node:test";

test("API proxy forwards the private token and request path server-side", async () => {
  const previousUrl = process.env.NEXT_PUBLIC_API_URL;
  const previousToken = process.env.API_AUTH_TOKEN;
  const previousFetch = globalThis.fetch;
  let capturedUrl;
  let capturedOptions;

  process.env.NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000/api/v1";
  process.env.API_AUTH_TOKEN = "proxy-test-token";
  globalThis.fetch = async (url, options) => {
    capturedUrl = url.toString();
    capturedOptions = options;
    return new Response(JSON.stringify({ forwarded: true }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };

  try {
    const { GET } = await import("../src/app/api/backend/[...path]/route.js");
    const request = new Request("http://localhost:3000/api/backend/search?q=INV-9");
    const response = await GET(request, { params: Promise.resolve({ path: ["search"] }) });

    assert.equal(capturedUrl, "http://127.0.0.1:8000/api/v1/search?q=INV-9");
    assert.equal(capturedOptions.headers.get("x-api-key"), "proxy-test-token");
    assert.deepEqual(await response.json(), { forwarded: true });
  } finally {
    globalThis.fetch = previousFetch;
    if (previousUrl === undefined) delete process.env.NEXT_PUBLIC_API_URL;
    else process.env.NEXT_PUBLIC_API_URL = previousUrl;
    if (previousToken === undefined) delete process.env.API_AUTH_TOKEN;
    else process.env.API_AUTH_TOKEN = previousToken;
  }
});
