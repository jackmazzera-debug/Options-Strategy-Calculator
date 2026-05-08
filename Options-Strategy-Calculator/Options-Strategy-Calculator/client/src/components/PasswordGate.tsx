import { useState } from 'react';
import { authenticate, getStoredToken } from '../utils/api';

export function isAccessGranted(): boolean {
  return !!getStoredToken();
}

interface Props {
  onGranted: () => void;
}

export default function PasswordGate({ onGranted }: Props) {
  const [input, setInput] = useState('');
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      await authenticate(input.trim());
      onGranted();
    } catch {
      setError(true);
      setInput('');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-900 flex items-center justify-center">
      <div className="bg-white rounded-2xl shadow-2xl p-10 w-full max-w-sm">
        <h1 className="text-2xl font-bold text-slate-900 mb-1 text-center">Options Overlay Analyzer</h1>
        <p className="text-sm text-slate-500 mb-8 text-center">Internal use only — enter access code to continue</p>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <input
            type="password"
            autoFocus
            autoComplete="current-password"
            placeholder="Access code"
            value={input}
            onChange={e => { setInput(e.target.value); setError(false); }}
            disabled={loading}
            className={`border rounded-lg px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-blue-500 transition ${
              error ? 'border-red-400 bg-red-50' : 'border-slate-300'
            }`}
          />
          {error && (
            <p className="text-red-500 text-xs -mt-2">Incorrect code. Please try again.</p>
          )}
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold py-3 rounded-lg text-sm transition-colors"
          >
            {loading ? 'Checking...' : 'Continue'}
          </button>
        </form>
      </div>
    </div>
  );
}
