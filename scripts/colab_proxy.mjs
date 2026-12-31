#!/usr/bin/env node
/**
 * Lightweight loopback reverse proxy for Google Colab iframe port forwarding.
 *
 * Fixes three Colab + OmniRoute incompatibilities without modifying OmniRoute:
 * 1. Rewrites loopback Location redirects (`http://127.0.0.1:20128/...`) to
 *    origin-relative paths so browsers never hit ERR_CONNECTION_REFUSED.
 * 2. Strips X-Frame-Options, allows Colab framing in CSP, and upgrades cookies
 *    to `SameSite=None; Secure; Partitioned` for `serve_kernel_port_as_iframe`.
 * 3. Decodes `%28`/`%29` (and `%5B`/`%5D`) on `/_next/static/` paths because
 *    Colab's proxy percent-encodes Next.js route-group parens (`(dashboard)`),
 *    which causes Next.js's static server to return 404 / ChunkLoadError.
 */
import http from "node:http";
import net from "node:net";

const TARGET_HOST = process.env.OMNIROUTE_TARGET_HOST || "127.0.0.1";
const TARGET_PORT = Number(process.env.OMNIROUTE_TARGET_PORT || 20128);
const LISTEN_HOST = process.env.COLAB_PROXY_HOST || "127.0.0.1";
const LISTEN_PORT = Number(process.env.COLAB_PROXY_PORT || 20129);

const LOOPBACK_REDIRECT_RE = new RegExp(
  `^https?://(?:127\\.0\\.0\\.1|localhost|0\\.0\\.0\\.0|\\[::1\\]):${TARGET_PORT}(?=/|$|\\?|#)`,
  "i"
);

function normalizeNextStaticPath(rawUrl) {
  if (typeof rawUrl !== "string" || !rawUrl.startsWith("/_next/static/")) {
    return rawUrl;
  }
  const qIdx = rawUrl.indexOf("?");
  const pathname = qIdx === -1 ? rawUrl : rawUrl.slice(0, qIdx);
  const query = qIdx === -1 ? "" : rawUrl.slice(qIdx);
  const normalized = pathname
    .replace(/%28/gi, "(")
    .replace(/%29/gi, ")")
    .replace(/%5b/gi, "[")
    .replace(/%5d/gi, "]");
  return `${normalized}${query}`;
}

function rewriteLocation(value) {
  if (typeof value !== "string") return value;
  if (LOOPBACK_REDIRECT_RE.test(value)) {
    const rewritten = value.replace(LOOPBACK_REDIRECT_RE, "");
    return rewritten.startsWith("/") ? rewritten : `/${rewritten}`;
  }
  return value;
}

function rewriteCspForColabIframe(value) {
  if (typeof value !== "string") return value;
  return value.replace(
    /frame-ancestors\s+[^;]+/i,
    "frame-ancestors https://*.colab.research.google.com https://*.googleusercontent.com https://*.colab.dev https://colab.research.google.com 'self'"
  );
}

function rewriteSetCookieForIframe(cookie) {
  if (typeof cookie !== "string") return cookie;
  let updated = cookie.replace(/;\s*SameSite=(?:Lax|Strict|None)/gi, "");
  updated += "; SameSite=None";
  if (!/;\s*Secure\b/i.test(updated)) updated += "; Secure";
  if (!/;\s*Partitioned\b/i.test(updated)) updated += "; Partitioned";
  return updated;
}

const server = http.createServer((req, res) => {
  const headers = { ...req.headers };
  if (!headers["x-forwarded-proto"]) headers["x-forwarded-proto"] = "https";
  if (!headers["x-forwarded-host"] && headers.host) {
    headers["x-forwarded-host"] = headers.host;
  }
  const targetPath = normalizeNextStaticPath(req.url || "/");

  const proxyReq = http.request(
    {
      hostname: TARGET_HOST,
      port: TARGET_PORT,
      path: targetPath,
      method: req.method,
      headers,
    },
    (proxyRes) => {
      const outHeaders = { ...proxyRes.headers };
      delete outHeaders["x-frame-options"];
      if (outHeaders["content-security-policy"]) {
        outHeaders["content-security-policy"] = Array.isArray(outHeaders["content-security-policy"])
          ? outHeaders["content-security-policy"].map(rewriteCspForColabIframe)
          : rewriteCspForColabIframe(outHeaders["content-security-policy"]);
      }
      if (outHeaders["set-cookie"]) {
        outHeaders["set-cookie"] = Array.isArray(outHeaders["set-cookie"])
          ? outHeaders["set-cookie"].map(rewriteSetCookieForIframe)
          : rewriteSetCookieForIframe(outHeaders["set-cookie"]);
      }
      if (outHeaders.location) {
        outHeaders.location = Array.isArray(outHeaders.location)
          ? outHeaders.location.map(rewriteLocation)
          : rewriteLocation(outHeaders.location);
      }
      const status = proxyRes.statusCode || 502;
      if (!targetPath.startsWith("/_next/static/") || status >= 400) {
        console.log(
          `[colab-proxy] ${req.method} ${targetPath} -> ${status}${outHeaders.location ? ` (loc=${outHeaders.location})` : ""}`
        );
      }
      res.writeHead(status, proxyRes.statusMessage, outHeaders);
      proxyRes.pipe(res);
    }
  );

  proxyReq.on("error", (err) => {
    if (!res.headersSent) {
      res.writeHead(502, { "Content-Type": "text/plain; charset=utf-8" });
      res.end(`OmniRoute upstream unavailable on ${TARGET_HOST}:${TARGET_PORT}: ${err.message}\n`);
    } else {
      res.end();
    }
  });

  req.on("error", () => proxyReq.destroy());
  req.pipe(proxyReq);
});

server.on("upgrade", (req, clientSocket, head) => {
  const upstreamSocket = net.connect(TARGET_PORT, TARGET_HOST, () => {
    const lines = [`${req.method} ${req.url} HTTP/${req.httpVersion}`];
    for (let i = 0; i < req.rawHeaders.length; i += 2) {
      lines.push(`${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}`);
    }
    lines.push("", "");
    upstreamSocket.write(lines.join("\r\n"));
    if (head && head.length > 0) upstreamSocket.write(head);
    upstreamSocket.pipe(clientSocket);
    clientSocket.pipe(upstreamSocket);
  });

  const cleanup = () => {
    upstreamSocket.destroy();
    clientSocket.destroy();
  };
  upstreamSocket.on("error", cleanup);
  clientSocket.on("error", cleanup);
});

server.listen(LISTEN_PORT, LISTEN_HOST, () => {
  console.log(
    `[colab-proxy] Listening on http://${LISTEN_HOST}:${LISTEN_PORT} -> http://${TARGET_HOST}:${TARGET_PORT}`
  );
});

for (const sig of ["SIGTERM", "SIGINT"]) {
  process.on(sig, () => {
    server.close(() => process.exit(0));
    setTimeout(() => process.exit(0), 2000).unref();
  });
}
