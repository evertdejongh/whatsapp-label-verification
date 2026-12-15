import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { AccountLayout } from './AccountLayout';

export function RequireGuest() {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) return null;
  if (isAuthenticated) return <Navigate to="/documents" replace />;
  return (
    <AccountLayout>
      <Outlet />
    </AccountLayout>
  );
}
