const listeners = new Map();

window.__teapickDispatch = (eventName, payload) => {
  const cbs = listeners.get(eventName);
  if (!cbs) return;
  for (const cb of cbs) {
    try {
      cb(payload);
    } catch (err) {
      console.error("event listener error:", eventName, err);
    }
  }
};

export function onEvent(eventName, callback) {
  if (!listeners.has(eventName)) {
    listeners.set(eventName, new Set());
  }
  listeners.get(eventName).add(callback);
  return () => listeners.get(eventName)?.delete(callback);
}

export function waitForApi() {
  if (window.pywebview && window.pywebview.api) {
    return Promise.resolve(window.pywebview.api);
  }
  return new Promise((resolve) => {
    window.addEventListener(
      "pywebviewready",
      () => resolve(window.pywebview.api),
      { once: true }
    );
  });
}

export async function callApi(method, ...args) {
  const api = await waitForApi();
  if (!api || typeof api[method] !== "function") {
    return { ok: false, error: `API method unavailable: ${method}` };
  }
  return api[method](...args);
}
