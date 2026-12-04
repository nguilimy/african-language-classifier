// Talking to the Python server (webapp/server.py). Every call returns parsed JSON or throws an Error.
import { toast } from "./ui.js";

async function request(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let message = typeof data.detail === "string" ? data.detail : `Request failed (${res.status})`;
    if (res.status === 404 && data.detail === "Not Found") {
      // The page is newer than the server: the server window was started before the code was updated.
      message = "The server is running an older version of the app. Close its window and start start_app.bat again.";
    }
    toast(message, "error");
    throw new Error(message);
  }
  return data;
}

export const get = (url) => request("GET", url);
export const post = (url, body) => request("POST", url, body);

// The overview (languages, datasets, adapters) is used by several pages: fetch it once per visit.
let overviewPromise = null;
export function overview(refresh = false) {
  if (!overviewPromise || refresh) overviewPromise = get("/api/overview").catch((e) => { overviewPromise = null; throw e; });
  return overviewPromise;
}
