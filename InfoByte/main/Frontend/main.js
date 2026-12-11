async function updateAccountActions() {
  try {
    const response = await fetch("/api/me", { credentials: "same-origin", cache: "no-store" });
    if (!response.ok && response.status !== 401) return;
    document.getElementById("guest-actions").hidden = response.ok;
    document.getElementById("account-link").hidden = !response.ok;
    document.getElementById("search-account-hint").hidden = response.ok;
  } catch {
    // Keep the guest links available when the session cannot be checked.
  }
}

void updateAccountActions();
window.addEventListener("pageshow", event => {
  if (event.persisted) void updateAccountActions();
});
