const KEY = "minoport.token";
let memoryToken: string | null = null;

function hasStorage(): boolean {
  try { return typeof window !== "undefined" && !!window.localStorage; } catch { return false; }
}

export const TokenStore = {
  getToken(): string | null {
    if (memoryToken) return memoryToken;
    if (hasStorage()) memoryToken = window.localStorage.getItem(KEY);
    return memoryToken;
  },
  setToken(token: string): void {
    memoryToken = token;
    if (hasStorage()) window.localStorage.setItem(KEY, token);
  },
  clear(): void {
    memoryToken = null;
    if (hasStorage()) window.localStorage.removeItem(KEY);
  },
  hasToken(): boolean { return !!TokenStore.getToken(); },
};
