import { useEffect, useState } from "react";

export type Route =
  | "overview"
  | "operations"
  | "scenarios"
  | "experiments"
  | "optimisation"
  | "results"
  | "documentation";

export const ROUTES: Route[] = [
  "overview",
  "operations",
  "scenarios",
  "experiments",
  "optimisation",
  "results",
  "documentation",
];

export function routeFromHash(hash: string): Route {
  const value = hash.replace(/^#\/?/, "").split("/")[0];
  return (ROUTES as string[]).includes(value) ? (value as Route) : "overview";
}

export function useRoute(): [Route, (route: Route) => void] {
  const [route, setRoute] = useState<Route>(() =>
    routeFromHash(window.location.hash),
  );
  useEffect(() => {
    const onChange = () => setRoute(routeFromHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  const navigate = (next: Route) => {
    window.location.hash = `#/${next}`;
    setRoute(next);
  };
  return [route, navigate];
}
