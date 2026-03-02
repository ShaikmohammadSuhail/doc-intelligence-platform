import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { LayoutDashboard, List, BarChart3, CloudOff, Settings, Wallet, Bell, User, X } from 'lucide-react';
import { useStore } from '@/hooks/useStore';
import { cn } from '@/lib/utils';
import { FilmGrain } from './Brutalist';

interface LayoutProps {
  children: React.ReactNode;
}

const navItems = [
  { path: '/', label: 'Dashboard', icon: LayoutDashboard },
  { path: '/queue', label: 'Queue', icon: List },
  { path: '/analytics', label: 'Analytics', icon: BarChart3 },
  { path: '/digital-wallet', label: 'Digital Wallet', icon: Wallet },
  { path: '/offline', label: 'Offline', icon: CloudOff },
  { path: '/settings', label: 'Settings', icon: Settings },
];

const titles: Record<string, string> = {
  '/': 'Dashboard',
  '/queue': 'Document Queue',
  '/analytics': 'Analytics',
  '/digital-wallet': 'Digital Wallet',
  '/offline': 'Offline Mode',
  '/settings': 'System Settings',
};

export function Layout({ children }: LayoutProps) {
  const location = useLocation();
  const { isOnline, pendingCount, notifications, removeNotification } = useStore();

  return (
    <div className="min-h-screen bg-cream text-near-black">
      <FilmGrain />
      <div className="fixed top-0 left-0 right-0 h-1 bg-saffron z-50" aria-hidden="true" />

      <aside className="fixed left-0 top-0 h-full w-20 lg:w-64 bg-near-black text-cream border-r border-dark-gray z-40">
        <div className="p-6 border-b border-dark-gray">
          <div className="font-display font-bold text-2xl tracking-tight">
            DOC<span className="text-accent">/</span>VER
          </div>
          <div className="hidden lg:block text-caption uppercase text-medium-gray mt-1">AI Verification</div>
        </div>

        <nav className="py-8">
          <ul className="space-y-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = location.pathname === item.path;
              const showBadge = item.path === '/queue' && pendingCount > 0;
              return (
                <li key={item.path}>
                  <Link
                    to={item.path}
                    className={cn(
                      'flex items-center gap-4 px-6 py-4 font-mono text-xs uppercase tracking-wider transition-all',
                      isActive ? 'bg-cream text-near-black font-medium' : 'text-medium-gray hover:text-cream hover:bg-dark-gray'
                    )}
                  >
                    <Icon size={18} strokeWidth={1.5} />
                    <span className="hidden lg:block">{item.label}</span>
                    {showBadge && <span className="hidden lg:inline bg-accent text-white px-1.5 py-0.5 text-[10px]">{pendingCount}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="absolute bottom-0 left-0 right-0 p-6 border-t border-dark-gray">
          <div className="flex items-center gap-3">
            <div className={cn('w-2 h-2 rounded-full', isOnline ? 'bg-green-400' : 'bg-danger')} />
            <span className="hidden lg:block font-mono text-xs uppercase text-medium-gray">
              {isOnline ? 'System Online' : 'Offline Mode'}
            </span>
          </div>
          <div className="hidden lg:flex gap-1 mt-4 pt-4 border-t border-dark-gray" aria-hidden="true">
            <div className="w-1/3 h-0.5 bg-saffron" />
            <div className="w-1/3 h-0.5 bg-off-white" />
            <div className="w-1/3 h-0.5 bg-green" />
          </div>
        </div>
      </aside>

      <main className="ml-20 lg:ml-64 min-h-screen">
        <header className="sticky top-1 z-30 bg-cream/95 backdrop-blur-sm border-b border-light-gray">
          <div className="flex items-center justify-between px-6 lg:px-10 py-4">
            <h1 className="font-display text-2xl lg:text-3xl font-bold tracking-tight uppercase">
              {titles[location.pathname] || 'DocVerify'}
            </h1>
            <div className="flex items-center gap-3">
              <button className="p-2 border border-near-black hover:bg-near-black hover:text-cream transition-colors">
                <Bell size={18} />
              </button>
              <button className="flex items-center gap-2 px-3 py-2 border border-near-black font-mono text-xs uppercase hover:bg-near-black hover:text-cream transition-colors">
                <User size={14} />
                <span className="hidden sm:inline">Operator</span>
              </button>
            </div>
          </div>
        </header>

        <div className="p-6 lg:p-10">{children}</div>
      </main>

      <div className="fixed top-16 right-4 z-[80] space-y-3 max-w-sm">
        {notifications.map((notification) => (
          <div key={notification.id} className="border border-near-black bg-off-white p-3 shadow-hard text-sm">
            <div className="flex items-start gap-3">
              <div className="font-mono uppercase text-[11px] tracking-wider text-dark-gray">{notification.type}</div>
              <div className="flex-1 font-mono text-xs">{notification.message}</div>
              <button onClick={() => removeNotification(notification.id)} className="text-dark-gray hover:text-near-black">
                <X size={14} />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
