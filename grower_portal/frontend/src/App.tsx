import { Routes, Route, Navigate } from 'react-router-dom';
import { RequireAuth } from './Shared/components/RequireAuth';
import { RequireGuest } from './Shared/components/RequireGuest';
import { NotFound } from './Shared/pages/NotFound';
import { Login } from './Account/pages/Login';
import { Feed } from './Feed/pages/Feed';
import { Calendar } from './Calendar/pages/Calendar';
import { Documents } from './Documents/pages/Documents';
import { Messages } from './Messages/pages/Messages';
import { GroupsListing } from './Groups/pages/GroupsListing';
import { GrowersListing } from './Growers/pages/GrowersListing';
import { CategoriesListing } from './Categories/pages/CategoriesListing';
import { Compose } from './Admin/pages/Compose';

export default function App() {
  return (
    <Routes>
      <Route element={<RequireGuest />}>
        <Route path="/" element={<Login />} />
      </Route>

      <Route element={<RequireAuth />}>
        <Route path="/feed" element={<Feed />} />
        <Route path="/calendar" element={<Calendar />} />
        <Route path="/documents" element={<Documents />} />
        <Route path="/messages" element={<Messages />} />
        <Route path="/admin/groups" element={<GroupsListing />} />
        <Route path="/admin/categories" element={<CategoriesListing />} />
        <Route path="/admin/growers" element={<GrowersListing />} />
        <Route path="/admin/compose" element={<Compose />} />
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
