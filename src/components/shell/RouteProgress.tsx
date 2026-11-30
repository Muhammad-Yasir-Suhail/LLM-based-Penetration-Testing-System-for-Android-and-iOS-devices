'use client';

import { useEffect, useRef, useState } from 'react';
import { usePathname } from 'next/navigation';

/**
 * Immediate feedback for in-app navigation. Next's client router keeps the old page on screen until
 * the next one is ready, so without this a click on a nav item (whose menu closes at once) looks like
 * it did nothing. A thin bar starts on the click and finishes when the new route renders.
 */
export function RouteProgress() {
  const pathname = usePathname();
  const [state, setState] = useState<'idle' | 'loading' | 'done'>('idle');
  const startPath = useRef(pathname);
  const doneTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Start on any same-origin link click that goes to a different page.
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = (e.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null;
      if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download')) return;
      const url = new URL(a.href, window.location.href);
      if (url.origin !== window.location.origin || url.pathname === window.location.pathname) return;
      if (doneTimer.current) clearTimeout(doneTimer.current);
      startPath.current = window.location.pathname;
      setState('loading');
    };
    // Capture phase: next/link calls preventDefault() (it navigates client-side), so a bubble-phase
    // listener would see every link click as cancelled. A navigation that never happens is covered
    // by the safety timeout below.
    document.addEventListener('click', onClick, true);
    return () => document.removeEventListener('click', onClick, true);
  }, []);

  // Finish once the route has changed.
  useEffect(() => {
    if (state !== 'loading' || pathname === startPath.current) return;
    setState('done');
    doneTimer.current = setTimeout(() => setState('idle'), 350);
  }, [pathname, state]);

  // Never get stuck (navigation cancelled, or an error page kept the same path).
  useEffect(() => {
    if (state !== 'loading') return;
    const t = setTimeout(() => setState('idle'), 20000);
    return () => clearTimeout(t);
  }, [state]);

  useEffect(() => {
    document.documentElement.classList.toggle('route-loading', state === 'loading');
  }, [state]);

  return (
    <div className="route-progress" data-state={state} aria-hidden="true">
      <div className="route-progress__bar" />
    </div>
  );
}
