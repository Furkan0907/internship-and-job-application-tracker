// Google Analytics 4. Only event names and non-personal parameters are sent
// (no user id, name or e-mail).
const id = window.APP_CONFIG.gaMeasurementId;

window.dataLayer = window.dataLayer || [];
function gtag() {
  window.dataLayer.push(arguments);
}

if (id) {
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(id)}`;
  document.head.appendChild(script);
  gtag("js", new Date());
  gtag("config", id);
}

export function track(eventName, params = {}) {
  if (id) gtag("event", eventName, params);
}
