import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
// Inter with its optical-size axis: headings get the display cut automatically.
import '@fontsource-variable/inter/opsz.css'
import './styles/index.css'
import App from './App.tsx'
import { i18nReady } from './i18n'
import { DateLocaleProvider } from './components/DateLocaleProvider'
import { preloadRoute } from './components/AppRoutes'
import { AuthProvider } from './lib/auth'
import { fetchMe } from './lib/api/auth'
import { retryTransient } from './lib/api/retryTransient'
import { AppSettingsProvider } from './lib/appSettings'
import { ToastProvider } from './lib/toast'
import { mantineTheme } from './lib/mantineTheme'

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: retryTransient } } })

// Who is signed in, and the chunk of the page the URL names: fetched now, in parallel, not after rendering.
const bootUser = fetchMe()
bootUser.catch(() => undefined) // AuthProvider handles the failure (signed out).
preloadRoute(window.location.pathname)

void i18nReady.then(() => createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider bootUser={bootUser}>
        <AppSettingsProvider>
          <ToastProvider>
            <MantineProvider theme={mantineTheme}>
              <DateLocaleProvider>
                <App />
              </DateLocaleProvider>
            </MantineProvider>
          </ToastProvider>
        </AppSettingsProvider>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
))
