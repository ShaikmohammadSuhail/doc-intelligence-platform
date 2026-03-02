import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App.tsx';
import './index.css';

class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; error: string }
> {
  constructor(props: any) {
    super(props);
    this.state = { hasError: false, error: '' };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, error: error.message };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-cream p-8 font-mono">
          <div className="max-w-2xl mx-auto">
            <div className="bg-off-white border-2 border-near-black p-8 shadow-[6px_6px_0px_0px_#1A1A1A]">
              <h1 className="font-display text-4xl font-bold mb-4">DOCVERIFY ERROR</h1>
              <div className="w-16 h-1 bg-red-500 mb-6" />
              <p className="text-dark-gray mb-4">Something crashed. Error details:</p>
              <pre className="bg-cream border-2 border-near-black p-4 font-mono text-sm text-near-black whitespace-pre-wrap mb-6">
                {this.state.error}
              </pre>
              <p className="text-dark-gray text-sm mb-6">Check browser console (F12) for more details</p>
              <button
                onClick={() => window.location.reload()}
                className="bg-near-black text-cream px-6 py-3 font-mono text-xs uppercase tracking-wider border-2 border-near-black shadow-[4px_4px_0px_0px_#E0E0E0] hover:shadow-[2px_2px_0px_0px_#E0E0E0] hover:translate-x-[2px] hover:translate-y-[2px] transition-all duration-150"
              >
                Reload Page
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <ErrorBoundary>
    <App />
  </ErrorBoundary>
);
