import { useEffect, useState } from "react";

/** The current "screen" is kept in the URL hash, so the browser's back button works. */
export function useView(): [string, (next: string) => void, () => void] {
  const read = () => window.location.hash.replace(/^#\/?/, "");
  const [view, setView] = useState(read);

  useEffect(() => {
    const onChange = () => setView(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const go = (next: string) => {
    window.location.hash = next ? `/${next}` : "";
  };
  const back = () => {
    if (window.history.length > 1) window.history.back();
    else go("");
  };
  return [view, go, back];
}
