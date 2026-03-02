import React from 'react';
import { cn } from '@/lib/utils';

// Film Grain Overlay Component
export function FilmGrain() {
  return (
    <div 
      className="fixed inset-0 pointer-events-none z-[9999]"
      style={{
        opacity: 0.035,
        backgroundImage: `url("data:image/svg+xml,%3Csvg viewBox='0 0 400 400' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noiseFilter'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noiseFilter)'/%3E%3C/svg%3E")`,
        animation: 'grain 8s steps(10) infinite',
      }}
    />
  );
}

// Brutalist Card Component
interface BrutalistCardProps {
  children: React.ReactNode;
  className?: string;
  hover?: boolean;
}

export function BrutalistCard({ children, className, hover = true }: BrutalistCardProps) {
  return (
    <div
      className={cn(
        'bg-off-white border-2 border-near-black p-6',
        hover && 'hover:shadow-[6px_6px_0px_0px_#1A1A1A] hover:translate-x-[-2px] hover:translate-y-[-2px]',
        'transition-all duration-200',
        'shadow-[4px_4px_0px_0px_#1A1A1A]',
        className
      )}
    >
      {children}
    </div>
  );
}

// Brutalist Button Component
interface BrutalistButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'solid' | 'outline' | 'accent';
  children: React.ReactNode;
}

export function BrutalistButton({ 
  children, 
  variant = 'solid', 
  className,
  ...props 
}: BrutalistButtonProps) {
  const variants = {
    solid: 'bg-near-black text-cream border-2 border-near-black shadow-[4px_4px_0px_0px_#E0E0E0] hover:shadow-[2px_2px_0px_0px_#E0E0E0]',
    outline: 'bg-cream text-near-black border-2 border-near-black shadow-[4px_4px_0px_0px_#1A1A1A] hover:bg-near-black hover:text-cream hover:shadow-[2px_2px_0px_0px_#1A1A1A]',
    accent: 'bg-accent text-white border-2 border-accent shadow-[4px_4px_0px_0px_#0044AA] hover:shadow-[2px_2px_0px_0px_#0044AA]',
  };

  return (
    <button
      className={cn(
        'px-6 py-3 font-mono text-xs uppercase tracking-wider',
        'transition-all duration-150',
        'active:shadow-none active:translate-x-[4px] active:translate-y-[4px]',
        variants[variant],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

// Brutalist Input Component
export function BrutalistInput({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        'bg-cream border-2 border-near-black px-4 py-3 font-mono text-sm w-full',
        'shadow-[4px_4px_0px_0px_#E0E0E0]',
        'focus:outline-none focus:shadow-[2px_2px_0px_0px_#0066FF] focus:border-accent',
        'transition-all duration-150',
        'placeholder:text-dark-gray',
        className
      )}
      {...props}
    />
  );
}

// Brutalist Badge Component
interface BrutalistBadgeProps {
  children: React.ReactNode;
  variant?: 'solid' | 'outline' | 'accent';
  className?: string;
}

export function BrutalistBadge({ children, variant = 'solid', className }: BrutalistBadgeProps) {
  const variants = {
    solid: 'bg-near-black text-cream border-2 border-near-black',
    outline: 'bg-cream text-near-black border-2 border-near-black',
    accent: 'bg-accent text-white border-2 border-accent',
  };

  return (
    <span
      className={cn(
        'inline-block px-3 py-1 font-mono text-[10px] uppercase tracking-wider',
        variants[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

// Brutalist Label Component
export function Label({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span className={cn('font-mono text-[11px] uppercase tracking-wider text-dark-gray', className)}>
      {children}
    </span>
  );
}

// Section Header Component
export function SectionHeader({ 
  title, 
  subtitle,
  className 
}: { 
  title: string; 
  subtitle?: string;
  className?: string;
}) {
  return (
    <div className={cn('mb-12', className)}>
      <span className="label-mono block mb-2">{subtitle}</span>
      <h2 className="text-display">{title}</h2>
      <div className="w-24 h-1 bg-near-black mt-4" />
    </div>
  );
}

// Stat Card Component
interface StatCardProps {
  label: string;
  value: string;
  className?: string;
}

export function StatCard({ label, value, className }: StatCardProps) {
  return (
    <BrutalistCard className={className}>
      <Label className="block mb-2">{label}</Label>
      <div className="text-display text-4xl">{value}</div>
    </BrutalistCard>
  );
}
