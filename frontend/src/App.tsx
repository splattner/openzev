import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import { ReauthenticationDialog } from './components/ReauthenticationDialog'
import { AppRoutes } from './components/AppRoutes'

const router = createBrowserRouter([{ path: '*', element: <><ReauthenticationDialog /><AppRoutes /></> }])

function App() {
  return <RouterProvider router={router} />
}

export default App
