export const IS_DEMO = import.meta.env.VITE_DEMO_MODE === "true";

export function isAdminRoute(): boolean {
  if (IS_DEMO) {
    return window.location.hash.startsWith("#/admin");
  }
  return window.location.pathname.startsWith("/admin");
}

export function isDropRoute(): boolean {
  if (IS_DEMO) {
    return window.location.hash.startsWith("#/drop");
  }
  return window.location.pathname.startsWith("/drop");
}

export function boardHref(): string {
  return IS_DEMO ? "#/" : "/";
}

export function adminHref(): string {
  return IS_DEMO ? "#/admin" : "/admin";
}

export function dropHref(): string {
  return IS_DEMO ? "#/drop" : "/drop";
}
