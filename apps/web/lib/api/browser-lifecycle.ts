type BrowserLogoutListener = () => void;

const LOGOUT_CHANNEL_NAME = "lagrange.browser-logout.v1";
const LOGOUT_INTENT_MESSAGE = "logout-intent";
const logoutListeners = new Set<BrowserLogoutListener>();
let logoutChannel: BroadcastChannel | null = null;

function dispatchBrowserLogout(): void {
  for (const listener of [...logoutListeners]) listener();
}

function browserLogoutChannel(): BroadcastChannel | null {
  if (typeof window === "undefined" || typeof BroadcastChannel === "undefined") return null;
  if (logoutChannel === null) {
    logoutChannel = new BroadcastChannel(LOGOUT_CHANNEL_NAME);
    logoutChannel.addEventListener("message", (event: MessageEvent<unknown>) => {
      if (event.data === LOGOUT_INTENT_MESSAGE) dispatchBrowserLogout();
    });
  }
  return logoutChannel;
}

/** Subscribe to the local logout boundary without carrying auth or product data. */
export function subscribeToBrowserLogout(listener: BrowserLogoutListener): () => void {
  logoutListeners.add(listener);
  browserLogoutChannel();
  return () => {
    logoutListeners.delete(listener);
  };
}

/** Notify browser-only consumers before the logout request begins. */
export function notifyBrowserLogout(): void {
  dispatchBrowserLogout();
  browserLogoutChannel()?.postMessage(LOGOUT_INTENT_MESSAGE);
}

export const onBrowserLogout = subscribeToBrowserLogout;
