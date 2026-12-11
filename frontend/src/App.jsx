import { Route, Routes } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import ArenaPage from './pages/ArenaPage.jsx';
import DashboardPage from './pages/DashboardPage.jsx';
import FindingsPage from './pages/FindingsPage.jsx';
import ModelsPage from './pages/ModelsPage.jsx';
import NotFoundPage from './pages/NotFoundPage.jsx';
import RunsPage from './pages/RunsPage.jsx';

// The route table. <Layout> renders the header/nav once, and the matching child
// route is rendered where Layout puts <Outlet />.
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<ModelsPage />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="arena" element={<ArenaPage />} />
        <Route path="findings" element={<FindingsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
