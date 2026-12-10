import { createBrowserRouter, Navigate } from 'react-router-dom'

import { RequireAuth } from './auth/RequireAuth'
import AppShell from './layouts/AppShell'
import EvaluationPage from './pages/EvaluationPage'
import LoginPage from './pages/LoginPage'
import NotFoundPage from './pages/NotFoundPage'
import ProjectsPage from './pages/ProjectsPage'
import ReviewHistoryPage from './pages/ReviewHistoryPage'
import SystemStatusPage from './pages/SystemStatusPage'
import WorkspacePage from './pages/WorkspacePage'
import {
  ScanLegacyRedirect,
  ToHistory,
} from './pages/LegacyRedirects'

export const router = createBrowserRouter([
  {
    path: '/login',
    element: <LoginPage />,
  },
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    errorElement: <NotFoundPage />,
    children: [
      { index: true, element: <Navigate to="/projects" replace /> },
      { path: 'projects', element: <ProjectsPage /> },
      { path: 'projects/:projectId', element: <WorkspacePage /> },
      { path: 'history', element: <ReviewHistoryPage /> },
      { path: 'evaluation', element: <EvaluationPage /> },
      { path: 'status', element: <SystemStatusPage /> },
      { path: 'scans', element: <ToHistory /> },
      { path: 'scans/:scanId', element: <ScanLegacyRedirect /> },
      { path: 'scans/:scanId/report', element: <ScanLegacyRedirect report /> },
      { path: 'approvals', element: <ToHistory /> },
      { path: 'reports', element: <ToHistory /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
])
