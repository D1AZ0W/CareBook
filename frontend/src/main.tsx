import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClientProvider } from '@tanstack/react-query';
import { RouterProvider } from '@tanstack/react-router';
import { queryClient } from '@/api/queries';
import { ToastProvider } from '@/components/layout/ToastContext';
import { LiveChecksProvider } from '@/components/safety/LiveChecksContext';
import { router } from '@/router';
import '@/styles/index.css';

const rootEl = document.getElementById('root');
if (!rootEl) {
  throw new Error('Root element #root not found');
}

createRoot(rootEl).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <LiveChecksProvider>
          <RouterProvider router={router} />
        </LiveChecksProvider>
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>
);
