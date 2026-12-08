'use client';

import { useEffect, useState } from 'react';
import { Moon, Sun } from 'lucide-react';

export function ThemeSwitch() {
  const [light, setLight] = useState(false);
  useEffect(() => {
    setLight(document.documentElement.dataset.theme === 'light');
  }, []);
  function toggle() {
    const next = !light;
    document.documentElement.dataset.theme = next ? 'light' : 'dark';
    document.documentElement.classList.toggle('dark', !next);
    try { localStorage.setItem('vulnscope-theme', next ? 'light' : 'dark'); } catch {}
    setLight(next);
  }
  return <button type="button" className="vs-theme-switch" onClick={toggle}
    aria-label="Light mode" aria-pressed={light} title={light ? 'Switch to dark mode' : 'Switch to light mode'}>
    {light ? <Moon size={17}/> : <Sun size={17}/>}
  </button>;
}
