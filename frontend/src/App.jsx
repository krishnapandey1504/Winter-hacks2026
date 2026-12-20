import { Route, Routes } from 'react-router-dom';
import { OpsLayout, PublicLayout } from './components/Layout';
import LandingPage from './pages/LandingPage';
import DashboardPage from './pages/DashboardPage';
import DonatePage from './pages/DonatePage';
import VolunteerPage from './pages/VolunteerPage';
import SheltersPage from './pages/SheltersPage';
import InventoryPage from './pages/InventoryPage';
import DistributionsPage from './pages/DistributionsPage';

export default function App() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={<LandingPage />} />
      </Route>

      <Route element={<OpsLayout />}>
        <Route path="/ops" element={<DashboardPage />} />
        <Route path="/donate" element={<DonatePage />} />
        <Route path="/volunteer" element={<VolunteerPage />} />
        <Route path="/shelters" element={<SheltersPage />} />
        <Route path="/inventory" element={<InventoryPage />} />
        <Route path="/distributions" element={<DistributionsPage />} />
      </Route>

      <Route element={<PublicLayout />}>
        <Route path="*" element={<LandingPage />} />
      </Route>
    </Routes>
  );
}
