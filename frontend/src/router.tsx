import getRouterBasename from '@/lib/router';
import { Navigate, createBrowserRouter } from 'react-router-dom';

import AuthCallback from 'pages/AuthCallback';
import Element from 'pages/Element';
import Env from 'pages/Env';
import Home from 'pages/Home';
import Login from '@/override/pages/Login';
import Thread from 'pages/Thread';
import Dashboard from '@/override/pages/Dashboard';
import Plans from '@/override/pages/Plans';
import Success from '@/override/pages/Success';
import Cancel from '@/override/pages/Cancel';
import DiseasesList from '@/override/pages/ManageDisease';
import DiseaseDetail from '@/override/pages/DiseaseDetail';
import ProtectedRoute from '@/override/components/ui/protectedRoute';
import Profile from '@/override/pages/Profile';

export const router: ReturnType<typeof createBrowserRouter> =
  createBrowserRouter(
    [
      {
        path: '/',
        element: <Home />
      },
      {
        path: '/env',
        element: <Env />
      },
      {
        path: '/thread/:id?',
        element: <Thread />
      },
      {
        path: '/element/:id',
        element: <Element />
      },
      {
        path: '/auth',
        element: <Login />
      },
      {
        path: '/dashboard',
        element: <Dashboard />
      },
      {
        path: '/plans/:diseaseId',
        element: <Plans />
      },
      {
        path: '/auth/callback',
        element: <AuthCallback />
      },
      {
        path: '/share/:id',
        element: <Thread />
      },
      {
        path: '*',
        element: <Navigate replace to="/dashboard" />
      },
      {
        path: '/stripe-payment/success',
        element: <Success />
      },
      {
        path: '/stripe-payment/cancel',
        element: <Cancel />
      },
      {
        path: '/admin/diseases',
        element: (
          <ProtectedRoute requireAdmin>
            <DiseasesList />
          </ProtectedRoute>
        )
      },
      {
        path: '/admin/diseases/:id',
        element: (
          <ProtectedRoute requireAdmin>
            <DiseaseDetail />
          </ProtectedRoute>
        )
      },
      {
        path: '/profile',
        element: <Profile />
      },
    ],
    { basename: getRouterBasename() }
  );
