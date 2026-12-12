function backendUrl(request, path) {
  const configuredUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";
  const baseUrl = configuredUrl.endsWith("/") ? configuredUrl : `${configuredUrl}/`;
  const suffix = path.map((segment) => encodeURIComponent(segment)).join("/");
  const url = new URL(suffix, baseUrl);
  url.search = new URL(request.url).search;
  return url;
}

async function proxy(request, context) {
  const { path = [] } = await context.params;
  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  if (process.env.API_AUTH_TOKEN) headers.set("x-api-key", process.env.API_AUTH_TOKEN);

  let upstream;
  try {
    upstream = await fetch(backendUrl(request, path), {
      method: request.method,
      headers,
      body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
      cache: "no-store",
      duplex: request.body ? "half" : undefined,
    });
  } catch {
    return Response.json({ detail: "The backend API is unavailable." }, { status: 502 });
  }

  const responseHeaders = new Headers();
  for (const name of ["content-type", "cache-control"]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new Response(upstream.status === 204 ? null : upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
export const PUT = proxy;
export const DELETE = proxy;
