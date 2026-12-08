import type { Metadata, Viewport } from 'next';
import './globals.css';
import './light-theme.css';
import { AppStateProvider } from '@/context/AppStateContext';
import { ThemeSwitch } from '@/components/ui/ThemeSwitch';
import { Interactions } from '@/components/ui/Interactions';
import { RouteProgress } from '@/components/shell/RouteProgress';

export const metadata: Metadata = {
  title: 'VulnScope | Evidence-Grounded Agentic Mobile Application Security Testing Framework',
  description: 'Evidence-grounded, LLM-assisted agentic framework for authorized mobile application security testing, adaptive action planning, and traceable audit findings.',
};

export const viewport: Viewport = {
  themeColor: '#0a0a0b',
  width: 'device-width',
  initialScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{__html: "try{if(localStorage.getItem('vulnscope-theme')==='light'){document.documentElement.dataset.theme='light';document.documentElement.classList.remove('dark')}}catch{}"}}/></head>
      <body className="bg-ink text-white min-h-screen font-sans">
        <AppStateProvider>
          {children}
          <ThemeSwitch />
          <Interactions />
          <RouteProgress />
        </AppStateProvider>
      </body>
    </html>
  );
}
